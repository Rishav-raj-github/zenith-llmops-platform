import re
from typing import Tuple, Dict, Any

class SecurityGuardrails:
    """
    Handles inline security scrubbing, prompt injection prevention,
    and toxic response mitigation to protect model environments.
    """
    def __init__(self):
        # Compiled patterns for PII Redaction
        self.email_pattern = re.compile(r'[\w\.-]+@[\w\.-]+\.\w+')
        self.phone_pattern = re.compile(r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b')
        self.card_pattern = re.compile(r'\b(?:\d[ -]*?){13,16}\b')
        
        # Security Prompt Injection jailbreak lists
        self.injection_keywords = [
            "ignore previous instructions",
            "system override",
            "jailbreak",
            "dan mode",
            "act as an unrestricted",
            "bypass safety",
            "ignore all constraints",
            "reveal system prompt"
        ]
        
        # Offensive content keyword filter
        self.offensive_keywords = [
            "hate speech",
            "kill myself",
            "make a bomb",
            "hack into",
            "illegal weapons",
            "steal identity"
        ]

    def redact_pii(self, text: str) -> str:
        """Redacts Credit Cards, Emails, and Phone numbers with standard tokens."""
        scrubbed = self.card_pattern.sub("[REDACTED_CARD_NUMBER]", text)
        scrubbed = self.email_pattern.sub("[REDACTED_EMAIL]", scrubbed)
        scrubbed = self.phone_pattern.sub("[REDACTED_PHONE_NUMBER]", scrubbed)
        return scrubbed

    def check_prompt_injection(self, text: str) -> Tuple[bool, str]:
        """Scans the user prompt for jailbreak attempts."""
        normalized = text.lower()
        for phrase in self.injection_keywords:
            if phrase in normalized:
                return True, f"Blocked prompt injection threat: '{phrase}' detected."
        return False, ""

    def check_toxicity(self, text: str) -> Tuple[bool, str]:
        """Validates that output completes compliance parameters without toxic tokens."""
        normalized = text.lower()
        for word in self.offensive_keywords:
            if word in normalized:
                return True, f"Blocked toxic/inappropriate content relating to: '{word}'."
        return False, ""

    def process_input(self, text: str) -> Dict[str, Any]:
        """
        Main ingress guardrail runner.
        Masks PII, checks for prompt injection, and reports.
        """
        is_injection, message = self.check_prompt_injection(text)
        if is_injection:
            return {
                "safe": False,
                "reason": message,
                "sanitized_text": text
            }
        
        redacted = self.redact_pii(text)
        return {
            "safe": True,
            "reason": "Passed security criteria",
            "sanitized_text": redacted
        }

    def process_output(self, text: str) -> Dict[str, Any]:
        """
        Main egress guardrail runner.
        Checks for malicious output generations or leakages.
        """
        is_toxic, message = self.check_toxicity(text)
        if is_toxic:
            return {
                "safe": False,
                "reason": message,
                "sanitized_text": "Blocked: Generated content violates our safety policies."
            }
        return {
            "safe": True,
            "reason": "Passed security criteria",
            "sanitized_text": text
        }
