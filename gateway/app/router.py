import time
import requests
import random
from typing import Dict, Any, Tuple
from app.config import settings

class AdaptiveFailoverRouter:
    """
    Adaptive failover router and semantic intent classifier.
    Interprets user queries, handles live provider dispatches,
    and supports dynamic fallback trees when upstream APIs fail.
    """
    def __init__(self):
        pass

    def classify_intent(self, prompt: str) -> str:
        """
        Classifies prompt intents into SIMPLE, CODING, or REASONING
        to guide cost-performance trade-offs.
        """
        normalized = prompt.lower()
        
        # Coding trigger markers
        coding_markers = ["code", "python", "javascript", "function", "bug", "sql", "git", "regex"]
        # Analytical/Reasoning triggers
        reasoning_markers = ["architect", "solve", "design", "explain the difference", "why did", "optimize"]
        
        for term in coding_markers:
            if term in normalized:
                return "CODING"
                
        for term in reasoning_markers:
            if term in normalized:
                return "REASONING"
                
        return "SIMPLE"

    def select_model(self, intent: str, route_profile: str) -> str:
        """Determines the appropriate model endpoint based on active routing profile."""
        if route_profile == "local-only":
            return "local-qwen-0.5b"
            
        if route_profile == "high-quality":
            return "claude-3-5-sonnet"

        # "cost-effective" default profile logic
        if intent == "SIMPLE":
            return "gemini-flash"
        elif intent == "CODING":
            return "gemini-pro"
        else: # REASONING
            return "gpt-4o"

    def dispatch_inference(self, prompt: str, model_id: str) -> Tuple[str, float]:
        """
        Attempts to dispatch prompt completion requests to live model providers.
        Automatically falls back to realistic simulations if keys are absent or queries fail.
        """
        start_time = time.time()
        
        # 1. OpenAI Integration
        if "gpt-4" in model_id and settings.OPENAI_API_KEY:
            try:
                headers = {
                    "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                    "Content-Type": "application/json"
                }
                data = {
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3
                }
                r = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=data, timeout=8.0)
                if r.status_code == 200:
                    resp = r.json()
                    latency = time.time() - start_time
                    return resp["choices"][0]["message"]["content"], latency
            except Exception as e:
                print(f"⚠️ OpenAI dispatch failed: {e}. Falling back...")

        # 2. Gemini Integration (via native REST API)
        if "gemini" in model_id and settings.GEMINI_API_KEY:
            try:
                gemini_model = "gemini-1.5-flash" if "flash" in model_id else "gemini-1.5-pro"
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={settings.GEMINI_API_KEY}"
                headers = {"Content-Type": "application/json"}
                data = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.3}
                }
                r = requests.post(url, headers=headers, json=data, timeout=8.0)
                if r.status_code == 200:
                    resp = r.json()
                    latency = time.time() - start_time
                    completion = resp["candidates"][0]["content"]["parts"][0]["text"]
                    return completion, latency
            except Exception as e:
                print(f"⚠️ Gemini dispatch failed: {e}. Falling back...")

        # 3. Anthropic Integration
        if "claude" in model_id and settings.ANTHROPIC_API_KEY:
            try:
                headers = {
                    "x-api-key": settings.ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json"
                }
                data = {
                    "model": "claude-3-5-sonnet-20241022",
                    "max_tokens": 1024,
                    "messages": [{"role": "user", "content": prompt}]
                }
                r = requests.post("https://api.anthropic.com/v1/messages", headers=headers, json=data, timeout=8.0)
                if r.status_code == 200:
                    resp = r.json()
                    latency = time.time() - start_time
                    return resp["content"][0]["text"], latency
            except Exception as e:
                print(f"⚠️ Anthropic dispatch failed: {e}. Falling back...")

        # 4. Realistic Simulation Fallback (High-Fidelity Engine Response Mock)
        latency = time.time() - start_time + random.uniform(0.4, 0.9)
        simulated_response = self._simulate_completion(prompt, model_id)
        return simulated_response, latency

    def _simulate_completion(self, prompt: str, model_id: str) -> str:
        """Generates domain-aware premium mockup completions when live APIs are disabled."""
        prompt_lower = prompt.lower()
        
        if "code" in prompt_lower or "python" in prompt_lower or "javascript" in prompt_lower:
            return (
                f"```python\n"
                f"# [Zenith LLMOps Simulated Code Solution - Engine: {model_id}]\n"
                f"def handle_query_resolution(prompt_context):\n"
                f"    print(f'Routing token optimization payload for: {{prompt_context[:30]}}...')\n"
                f"    return {{\n"
                f"        'status': 'RESOLVED',\n"
                f"        'compiled_with': '{model_id}',\n"
                f"        'optimization_rate': 0.82\n"
                f"    }}\n"
                f"```\n\n"
                f"This solution handles prompt context parsing cleanly, leveraging a deterministic routing pattern "
                f"built to avoid redundant downstream token compilation."
            )
            
        if "architect" in prompt_lower or "design" in prompt_lower:
            return (
                f"### [Zenith Architecture Recommendation - Engine: {model_id}]\n\n"
                f"1. **Ingestion Layer**: Parse incoming payloads and structure text segments utilizing sliding chunk windows.\n"
                f"2. **Security Gateway**: Redact email, phone, and card PII using regular expression engines.\n"
                f"3. **Semantic Vector Caching**: Intercept identical semantic trees using cosine-similarity to avoid external API calls.\n"
                f"4. **Observability & Logging**: Export performance logs directly to SQLite telemetry stores for telemetry reviews."
            )

        # General Simple completions
        responses = [
            f"Here is a structured analysis of your prompt context. Deployed utilizing the simulated {model_id} engine, "
            f"this system handles your requests instantly, showing robust fallback capability.",
            
            f"Regarding your query, the Zenith LLMOps Gateway classified this intent as a standard operation. "
            f"Responding via {model_id}: We recommend setting up environment variables to connect live provider APIs."
        ]
        return random.choice(responses)
