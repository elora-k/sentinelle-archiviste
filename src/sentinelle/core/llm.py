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
                temp=temperature,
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
            # Fallback: manual Qwen ChatML prompt construction
            parts = []
            for msg in messages:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                parts.append(f"<|im_start|>{role}\n{content}<|im_end|>")
            parts.append("<|im_start|>assistant\n")
            prompt = "\n".join(parts)
            return self.generate(prompt, max_tokens=max_tokens)

