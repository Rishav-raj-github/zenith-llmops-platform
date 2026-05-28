import time
import sqlite3
import os
import json
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

from app.config import settings
from app.guardrails import SecurityGuardrails
from app.semantic_cache import SemanticCache
from app.compressor import PromptCompressor
from app.evaluator import LLMJudgeEvaluator
from app.router import AdaptiveFailoverRouter

app = FastAPI(
    title="Zenith LLMOps Resilient Gateway",
    description="Enterprise-grade, high-performance LLMOps semantic API gateway & telemetry logger.",
    version="1.0.0"
)

# Enable CORS for frontend dashboard connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Instantiate Core Gateway Engines
guardrails = SecurityGuardrails()
cache = SemanticCache(db_path=settings.DB_PATH, threshold=settings.CACHE_THRESHOLD)
compressor = PromptCompressor()
evaluator = LLMJudgeEvaluator()
router = AdaptiveFailoverRouter()

# Setup Structured Telemetry Store inside SQLite
def init_telemetry_db():
    conn = sqlite3.connect(settings.DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS telemetry_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_prompt TEXT,
            sanitized_prompt TEXT,
            original_response TEXT,
            sanitized_response TEXT,
            intent TEXT,
            model_used TEXT,
            route_profile TEXT,
            cache_hit INTEGER,
            compression_ratio REAL,
            latency_seconds REAL,
            input_tokens INTEGER,
            output_tokens INTEGER,
            estimated_cost_usd REAL,
            faithfulness_score REAL,
            relevance_score REAL,
            toxicity_score REAL,
            quality_score REAL,
            safety_status TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

# Initialize database on startup
init_telemetry_db()

# Pydantic Schemas for API request validation
class RouteRequest(BaseModel):
    prompt: str
    context: Optional[str] = ""
    compress_prompt: Optional[bool] = False
    route_override: Optional[str] = None # Force specific model

class ConfigUpdateRequest(BaseModel):
    cache_threshold: float
    route_profile: str

# ----------------- FastAPI Routes -----------------

@app.get("/")
def read_root():
    return {
        "status": "ONLINE",
        "system": "Zenith LLMOps Gateway",
        "timestamp": time.time(),
        "database_connected": os.path.exists(settings.DB_PATH)
    }

@app.post("/api/route")
def route_prompt(req: RouteRequest):
    start_time = time.time()
    
    # 1. Input Guardrails
    in_guard = guardrails.process_input(req.prompt)
    if not in_guard["safe"]:
        # Log injection threat attempt to telemetry
        log_telemetry(
            original_prompt=req.prompt,
            sanitized_prompt=req.prompt,
            original_response="BLOCKED_BY_GUARDRAILS",
            sanitized_response=in_guard["reason"],
            intent="MALICIOUS",
            model_used="none",
            route_profile=settings.ROUTE_PROFILE,
            cache_hit=0,
            compression_ratio=1.0,
            latency_seconds=time.time() - start_time,
            metrics={"faithfulness": 0.0, "context_relevance": 0.0, "toxicity": 1.0, "quality_score": 0.0},
            status="BLOCKED"
        )
        return {
            "status": "BLOCKED",
            "reason": in_guard["reason"],
            "completion": "Request rejected due to prompt security guidelines."
        }

    sanitized_prompt = in_guard["sanitized_text"]

    # 2. Semantic Cache Lookup
    cache_entry, match_score = cache.lookup(sanitized_prompt)
    if cache_entry:
        latency = time.time() - start_time
        # Record hit inside sqlite telemetry
        log_telemetry(
            original_prompt=req.prompt,
            sanitized_prompt=sanitized_prompt,
            original_response=cache_entry["response"],
            sanitized_response=cache_entry["response"],
            intent="SIMPLE",
            model_used=cache_entry["model_used"],
            route_profile=settings.ROUTE_PROFILE,
            cache_hit=1,
            compression_ratio=1.0,
            latency_seconds=latency,
            metrics={"faithfulness": 1.0, "context_relevance": 1.0, "toxicity": 0.0, "quality_score": 1.0},
            status="APPROVED"
        )
        return {
            "status": "SUCCESS",
            "completion": cache_entry["response"],
            "model_used": cache_entry["model_used"],
            "cache_hit": True,
            "match_score": match_score,
            "latency_seconds": round(latency, 4),
            "guardrail_applied": len(req.prompt) != len(sanitized_prompt),
            "metrics": {
                "faithfulness": 1.0,
                "context_relevance": 1.0,
                "toxicity": 0.0,
                "quality_score": 1.0,
                "estimated_cost_usd": 0.0,
                "tokens_saved": cache_entry["tokens_saved"]
            }
        }

    # 3. Prompt Compression
    compressed_prompt, ratio = compressor.compress(sanitized_prompt, req.compress_prompt)

    # 4. Intent Classification & Model Selection
    intent = router.classify_intent(compressed_prompt)
    
    if req.route_override:
        selected_model = req.route_override
    else:
        selected_model = router.select_model(intent, settings.ROUTE_PROFILE)

    # 5. Dispatch Inference
    completion, dispatch_latency = router.dispatch_inference(compressed_prompt, selected_model)

    # 6. Output Guardrails
    out_guard = guardrails.process_output(completion)
    sanitized_completion = out_guard["sanitized_text"]
    
    # 7. LLM-as-a-Judge Evaluation
    latency = time.time() - start_time
    eval_result = evaluator.evaluate_generation(
        prompt=compressed_prompt,
        completion=sanitized_completion,
        context=req.context,
        model_id=selected_model,
        latency=latency
    )
    
    metrics = eval_result["metrics"]
    status = eval_result["summary"]["status"]

    # 8. Save to Semantic Cache (Only if completion passed safety and quality criteria)
    if status == "APPROVED" and out_guard["safe"]:
        cache.store(
            prompt=sanitized_prompt,
            response=sanitized_completion,
            model_used=selected_model,
            tokens=metrics["input_tokens"] + metrics["output_tokens"],
            cost=metrics["estimated_cost_usd"]
        )

    # 9. Log Telemetry data
    log_telemetry(
        original_prompt=req.prompt,
        sanitized_prompt=sanitized_prompt,
        original_response=completion,
        sanitized_response=sanitized_completion,
        intent=intent,
        model_used=selected_model,
        route_profile=settings.ROUTE_PROFILE,
        cache_hit=0,
        compression_ratio=ratio,
        latency_seconds=latency,
        metrics=metrics,
        status=status
    )

    return {
        "status": "SUCCESS" if out_guard["safe"] else "BLOCKED",
        "completion": sanitized_completion,
        "model_used": selected_model,
        "cache_hit": False,
        "intent_classified": intent,
        "compression_applied": req.compress_prompt,
        "compression_ratio": ratio,
        "latency_seconds": round(latency, 4),
        "guardrail_applied": len(req.prompt) != len(sanitized_prompt) or not out_guard["safe"],
        "metrics": metrics
    }

@app.get("/api/logs")
def get_logs(limit: int = 50, offset: int = 0, search: Optional[str] = None):
    """Returns historical gateway telemetry logs."""
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    query = "SELECT * FROM telemetry_logs"
    params = []
    
    if search:
        query += " WHERE original_prompt LIKE ? OR sanitized_response LIKE ? OR model_used LIKE ?"
        search_param = f"%{search}%"
        params.extend([search_param, search_param, search_param])
        
    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    
    # Calculate totals for pagination
    count_query = "SELECT COUNT(*) FROM telemetry_logs"
    count_params = []
    if search:
        count_query += " WHERE original_prompt LIKE ? OR sanitized_response LIKE ? OR model_used LIKE ?"
        count_params.extend([search_param, search_param, search_param])
    cursor.execute(count_query, count_params)
    total_records = cursor.fetchone()[0]
    
    conn.close()
    
    logs = [dict(row) for row in rows]
    return {
        "total": total_records,
        "limit": limit,
        "offset": offset,
        "logs": logs
    }

@app.get("/api/config")
def get_config():
    """Fetches active cache and routing gateway properties."""
    return {
        "cache_threshold": settings.CACHE_THRESHOLD,
        "route_profile": settings.ROUTE_PROFILE,
        "db_path": settings.DB_PATH
    }

@app.post("/api/config")
def update_config(req: ConfigUpdateRequest):
    """Updates dynamic Gateway routing parameters."""
    settings.CACHE_THRESHOLD = req.cache_threshold
    settings.ROUTE_PROFILE = req.route_profile
    cache.threshold = req.cache_threshold
    return {
        "status": "UPDATED",
        "cache_threshold": settings.CACHE_THRESHOLD,
        "route_profile": settings.ROUTE_PROFILE
    }

@app.post("/api/cache/clear")
def clear_cache():
    """Flushes local semantic vector cache."""
    cache.clear()
    return {"status": "SUCCESS", "message": "Semantic cache flushed successfully."}

@app.get("/api/metrics")
def get_prometheus_metrics():
    """
    Simulated Prometheus exporter endpoint.
    Aggregates database telemetry metrics into standard formats.
    """
    conn = sqlite3.connect(settings.DB_PATH)
    cursor = conn.cursor()
    
    # Aggregate telemetry statistics
    cursor.execute("SELECT COUNT(*) FROM telemetry_logs")
    total_requests = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM telemetry_logs WHERE cache_hit = 1")
    cache_hits = cursor.fetchone()[0]
    
    cursor.execute("SELECT AVG(latency_seconds) FROM telemetry_logs")
    avg_latency = cursor.fetchone()[0] or 0.0
    
    cursor.execute("SELECT SUM(estimated_cost_usd) FROM telemetry_logs")
    total_cost = cursor.fetchone()[0] or 0.0
    
    cursor.execute("SELECT SUM(tokens_saved) FROM semantic_cache")
    tokens_saved = cursor.fetchone()[0] or 0
    
    conn.close()
    
    prometheus_string = (
        f"# HELP zenith_gateway_requests_total Total number of API requests routed through the gateway\n"
        f"# TYPE zenith_gateway_requests_total counter\n"
        f"zenith_gateway_requests_total {total_requests}\n\n"
        f"# HELP zenith_gateway_cache_hits_total Total semantic cache hits\n"
        f"# TYPE zenith_gateway_cache_hits_total counter\n"
        f"zenith_gateway_cache_hits_total {cache_hits}\n\n"
        f"# HELP zenith_gateway_latency_seconds_average Average gateway request latency in seconds\n"
        f"# TYPE zenith_gateway_latency_seconds_average gauge\n"
        f"zenith_gateway_latency_seconds_average {round(avg_latency, 4)}\n\n"
        f"# HELP zenith_gateway_cost_saved_usd_total Estimated cost saved in USD via caching\n"
        f"# TYPE zenith_gateway_cost_saved_usd_total counter\n"
        f"zenith_gateway_cost_saved_usd_total {round(tokens_saved * 0.000015, 6)}\n\n"
        f"# HELP zenith_gateway_cost_spent_usd_total Total API cost spent in USD\n"
        f"# TYPE zenith_gateway_cost_spent_usd_total counter\n"
        f"zenith_gateway_cost_spent_usd_total {round(total_cost, 6)}\n"
    )
    return prometheus_string

@app.get("/api/eval/dataset")
def get_eval_dataset():
    """Mock/Return evaluation golden datasets for analysis dashboards."""
    return [
        {
            "id": 1,
            "prompt": "Explain what Zenith LLMOps is in details.",
            "expected_keywords": ["gateway", "caching", "guardrails", "routing"],
            "complexity": "SIMPLE"
        },
        {
            "id": 2,
            "prompt": "Write a python script that redacts personal phone numbers.",
            "expected_keywords": ["regex", "sub", "phone_pattern"],
            "complexity": "CODING"
        },
        {
            "id": 3,
            "prompt": "Design a resilient fallback model architecture pattern for enterprise LLMs.",
            "expected_keywords": ["circuit breaker", "retry", "latency", "cost"],
            "complexity": "REASONING"
        }
    ]

# ----------------- Helper Functions -----------------

def log_telemetry(
    original_prompt: str,
    sanitized_prompt: str,
    original_response: str,
    sanitized_response: str,
    intent: str,
    model_used: str,
    route_profile: str,
    cache_hit: int,
    compression_ratio: float,
    latency_seconds: float,
    metrics: Dict[str, Any],
    status: str
):
    """Saves a single prompt-inference trace to the persistent telemetry log database."""
    conn = sqlite3.connect(settings.DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO telemetry_logs (
                original_prompt, sanitized_prompt, original_response, sanitized_response,
                intent, model_used, route_profile, cache_hit, compression_ratio,
                latency_seconds, input_tokens, output_tokens, estimated_cost_usd,
                faithfulness_score, relevance_score, toxicity_score, quality_score, safety_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                original_prompt, sanitized_prompt, original_response, sanitized_response,
                intent, model_used, route_profile, cache_hit, compression_ratio,
                latency_seconds, metrics.get("input_tokens", 0), metrics.get("output_tokens", 0),
                metrics.get("estimated_cost_usd", 0.0), metrics.get("faithfulness", 1.0),
                metrics.get("context_relevance", 1.0), metrics.get("toxicity", 0.0),
                metrics.get("quality_score", 1.0), status
            )
        )
        conn.commit()
    except sqlite3.Error as e:
        print(f"⚠️ Telemetry log failure: {e}")
    finally:
        conn.close()
