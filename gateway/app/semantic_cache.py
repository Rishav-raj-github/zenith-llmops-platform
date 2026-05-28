import sqlite3
import json
import math
import re
from typing import Optional, Dict, Any, List, Tuple

class SemanticCache:
    """
    High-fidelity semantic cache using TF-IDF cosine-similarity representation.
    Saves API latency, token overhead, and billing expenditure.
    Uses SQLite for persistent local database storage.
    """
    def __init__(self, db_path: str = "llmops_gateway.db", threshold: float = 0.85):
        self.db_path = db_path
        self.threshold = threshold
        self._init_db()

    def _init_db(self):
        """Creates the cache table inside SQLite if not already created."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS semantic_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prompt TEXT UNIQUE,
                response TEXT,
                model_used TEXT,
                tokens_saved INTEGER,
                cost_saved REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()

    def _tokenize(self, text: str) -> List[str]:
        """Cleans and tokenizes text into lowercased word lists."""
        text = text.lower()
        words = re.findall(r'\w+', text)
        return words

    def _calculate_tf(self, words: List[str]) -> Dict[str, float]:
        """Calculates Term Frequency for a list of words."""
        tf = {}
        if not words:
            return tf
        for word in words:
            tf[word] = tf.get(word, 0.0) + 1.0
        # Normalize by length
        length = len(words)
        for word in tf:
            tf[word] /= length
        return tf

    def _cosine_similarity(self, tf1: Dict[str, float], tf2: Dict[str, float]) -> float:
        """Calculates cosine similarity between two TF frequency bags."""
        all_words = set(tf1.keys()).union(set(tf2.keys()))
        if not all_words:
            return 0.0
            
        dot_product = 0.0
        norm_a = 0.0
        norm_b = 0.0
        
        for word in all_words:
            v1 = tf1.get(word, 0.0)
            v2 = tf2.get(word, 0.0)
            dot_product += v1 * v2
            norm_a += v1 ** 2
            norm_b += v2 ** 2
            
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
            
        return dot_product / (math.sqrt(norm_a) * math.sqrt(norm_b))

    def lookup(self, prompt: str) -> Tuple[Optional[Dict[str, Any]], float]:
        """
        Searches the SQLite database for a semantically similar prompt.
        Returns the cached payload and computed similarity score.
        """
        words_input = self._tokenize(prompt)
        tf_input = self._calculate_tf(words_input)
        
        if not tf_input:
            return None, 0.0

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT prompt, response, model_used, tokens_saved, cost_saved FROM semantic_cache")
        rows = cursor.fetchall()
        conn.close()

        best_score = 0.0
        best_row = None

        for row in rows:
            cached_prompt = row["prompt"]
            words_cached = self._tokenize(cached_prompt)
            tf_cached = self._calculate_tf(words_cached)
            
            similarity = self._cosine_similarity(tf_input, tf_cached)
            if similarity > best_score:
                best_score = similarity
                best_row = row

        if best_score >= self.threshold and best_row is not None:
            return {
                "response": best_row["response"],
                "model_used": best_row["model_used"] + " (Semantic Cache Hit)",
                "tokens_saved": best_row["tokens_saved"],
                "cost_saved": best_row["cost_saved"],
                "cached": True
            }, best_score

        return None, best_score

    def store(self, prompt: str, response: str, model_used: str, tokens: int, cost: float):
        """Stores a new verified prompt-response resolution into the database cache."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT OR REPLACE INTO semantic_cache (prompt, response, model_used, tokens_saved, cost_saved) VALUES (?, ?, ?, ?, ?)",
                (prompt, response, model_used, tokens, cost)
            )
            conn.commit()
        except sqlite3.Error as e:
            print(f"⚠️ Cache store failure: {e}")
        finally:
            conn.close()
            
    def clear(self):
        """Flushes the semantic cache table."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM semantic_cache")
        conn.commit()
        conn.close()
