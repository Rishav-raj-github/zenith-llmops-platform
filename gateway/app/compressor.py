import re
from typing import Tuple

class PromptCompressor:
    """
    A lightweight, rule-based prompt compressor that reduces downstream token payload
    without sacrificing core semantic context. Useful for high-volume enterprise integrations.
    """
    def __init__(self):
        # High-frequency filler words that add little semantic weight in bulk queries
        self.stop_words = {
            "please", "kindly", "could", "would", "you", "mind", "actually",
            "basically", "literally", "totally", "extremely", "honestly"
        }

    def compress(self, prompt: str, enabled: bool = True) -> Tuple[str, float]:
        """
        Compresses input prompt by filtering common fluff.
        Returns the compressed text and the compression ratio achieved.
        """
        if not enabled or not prompt:
            return prompt, 1.0

        # Replace excessive whitespace or carriage returns
        cleaned = re.sub(r'\s+', ' ', prompt).strip()
        
        words = cleaned.split(' ')
        compressed_words = []
        
        for idx, word in enumerate(words):
            stripped_word = word.lower().strip(".,?!:;()")
            
            # Keep capitalized nouns, technical identifiers, numbers, or non-stopwords
            if stripped_word in self.stop_words and not word[0].isupper():
                continue
                
            compressed_words.append(word)

        compressed_text = " ".join(compressed_words)
        
        # Ensure we don't over-compress to an empty string
        if not compressed_text:
            return prompt, 1.0
            
        ratio = len(compressed_text) / len(prompt)
        return compressed_text, round(ratio, 4)

if __name__ == "__main__":
    compressor = PromptCompressor()
    sample = "Could you please kindly explain the basic core features of Zenith? Honestly, I would totally love to know!"
    compressed, ratio = compressor.compress(sample)
    print(f"Original: {sample}")
    print(f"Compressed: {compressed}")
    print(f"Ratio: {ratio} (Saved {round((1 - ratio) * 100, 2)}% characters)")
