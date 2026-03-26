"""Local LLM client using MLX on Apple Silicon."""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Try to import MLX
try:
    from mlx_lm import load, generate
    HAS_MLX = True
except ImportError:
    HAS_MLX = False
    logger.info("MLX not available — LLM features disabled")


class LocalLLM:
    """LLM inference via MLX on Apple Silicon.

    Falls back gracefully when MLX is not available.
    """

    DEFAULT_MODEL = "mlx-community/Qwen2.5-3B-Instruct-4bit"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or self.DEFAULT_MODEL
        self.model = None
        self.tokenizer = None
        self._loaded = False

    @property
    def available(self) -> bool:
        return HAS_MLX and self._loaded

    def load(self) -> bool:
        """Load model. Returns True if successful."""
        if not HAS_MLX:
            logger.warning("MLX not installed. pip install mlx mlx-lm")
            return False

        if self._loaded:
            return True

        try:
            logger.info(f"Loading LLM: {self.model_id}")
            self.model, self.tokenizer = load(self.model_id)
            self._loaded = True
            logger.info("LLM loaded successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to load LLM: {e}")
            return False

    def generate(
        self,
        prompt: str,
        max_tokens: int = 512,
        temperature: float = 0.3,
    ) -> Optional[str]:
        """Generate text. Returns None if LLM unavailable."""
        if not self.available:
            if not self.load():
                return None

        try:
            response = generate(
                self.model,
                self.tokenizer,
                prompt=prompt,
                max_tokens=max_tokens,
            )
            return response.strip()
        except Exception as e:
            logger.error(f"Generation failed: {e}")
            return None

    def chat(self, messages: list[dict], max_tokens: int = 512) -> Optional[str]:
        """Chat-style generation with message list."""
        if not self.available:
            if not self.load():
                return None

        try:
            prompt = self.tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            return self.generate(prompt, max_tokens=max_tokens)
        except Exception as e:
            # Fallback: manual prompt construction
            parts = []
            for msg in messages:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if role == "system":
                    parts.append(f"[INST] {content} [/INST]")
                elif role == "user":
                    parts.append(f"[INST] {content} [/INST]")
                elif role == "assistant":
                    parts.append(content)
            prompt = "\n".join(parts)
            return self.generate(prompt, max_tokens=max_tokens)

    def verify_entity(self, entity_text: str, entity_type: str, context: str) -> dict:
        """Ask LLM to verify/correct an entity classification.

        Returns dict with 'verified' (bool), 'corrected_type' (optional), 'confidence'.
        """
        result = {"verified": True, "corrected_type": None, "confidence": 0.85}

        if not self.available:
            return result

        prompt = f"""[INST] Tu es un expert en archivistique française. Vérifie cette entité extraite d'une description de lot d'enchères.

Texte de l'entité: "{entity_text}"
Type détecté: {entity_type}
Contexte: "...{context}..."

L'entité est-elle correctement classifiée? Réponds UNIQUEMENT en JSON:
{{"verified": true/false, "corrected_type": "PERSON|PLACE|ORG|ARTIFACT|EVENT|DATE|null", "confidence": 0.0-1.0, "reason": "explication courte"}}
[/INST]"""

        response = self.generate(prompt, max_tokens=100, temperature=0.1)
        if response:
            import json
            try:
                # Extract JSON from response
                start = response.find("{")
                end = response.rfind("}") + 1
                if start >= 0 and end > start:
                    parsed = json.loads(response[start:end])
                    result["verified"] = parsed.get("verified", True)
                    result["corrected_type"] = parsed.get("corrected_type")
                    result["confidence"] = parsed.get("confidence", 0.85)
            except (json.JSONDecodeError, KeyError):
                pass

        return result
