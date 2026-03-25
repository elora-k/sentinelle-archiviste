"""MLX client for local LLM inference on Apple Silicon

Provides interface for using quantized models (Mistral 7B, Qwen 2.5 7B) via MLX.
"""

import logging
from typing import Optional, List, Dict, Any

try:
    import mlx.core as mx
    from mlx_lm import load, generate
    HAS_MLX = True
except ImportError:
    HAS_MLX = False


logger = logging.getLogger(__name__)


class MLXClient:
    """
    MLX client for local LLM inference on Apple Silicon

    Supports quantized models for memory efficiency:
    - Mistral 7B Q4_K_M
    - Qwen 2.5 7B Q4_K_M
    - Llama 3.2 3B Q4_K_M

    Args:
        model_path: Path to MLX model directory
        quantization: Quantization format (default: "q4_k_m")
        max_tokens: Maximum tokens to generate (default: 2048)
        temperature: Sampling temperature (default: 0.7)
    """

    def __init__(
        self,
        model_path: str,
        quantization: str = "q4_k_m",
        max_tokens: int = 2048,
        temperature: float = 0.7,
    ):
        if not HAS_MLX:
            logger.warning("MLX not available. Install with: pip install mlx mlx-lm")
            self.model = None
            self.tokenizer = None
            return

        self.model_path = model_path
        self.quantization = quantization
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.logger = logging.getLogger(self.__class__.__name__)

        # Load model and tokenizer
        self.logger.info(f"Loading MLX model from {model_path}...")
        try:
            self.model, self.tokenizer = load(model_path)
            self.logger.info(
                f"Model loaded successfully. "
                f"Parameters: {self._count_parameters()}"
            )
        except Exception as e:
            self.logger.error(f"Failed to load MLX model: {e}")
            raise

    def _count_parameters(self) -> str:
        """Count total parameters in model"""
        if not self.model:
            return "unknown"
        try:
            total = sum(v.size for v in self.model.parameters().values())
            return f"{total / 1e9:.1f}B"
        except Exception:
            return "unknown"

    def generate(
        self,
        prompt: str,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        stop_tokens: Optional[List[str]] = None,
    ) -> str:
        """
        Generate text using MLX model

        Args:
            prompt: Input prompt
            max_tokens: Maximum tokens to generate (uses default if None)
            temperature: Sampling temperature (uses default if None)
            stop_tokens: Stop generation at these tokens

        Returns:
            Generated text
        """
        if not self.model:
            raise RuntimeError("MLX model not loaded. Check installation.")

        max_tokens = max_tokens or self.max_tokens
        temperature = temperature or self.temperature

        self.logger.debug(f"Generating with prompt length: {len(prompt)}")

        try:
            # Generate using mlx_lm
            response = generate(
                self.model,
                self.tokenizer,
                prompt=prompt,
                max_tokens=max_tokens,
                temp=temperature,
                verbose=False,
            )

            self.logger.debug(f"Generated {len(response)} characters")
            return response
        except Exception as e:
            self.logger.error(f"Generation failed: {e}")
            raise

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """
        Chat completion using conversation history

        Args:
            messages: List of {"role": "user" or "assistant", "content": "..."}
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Assistant's response
        """
        # Format messages into prompt (depends on model's chat template)
        prompt = self._format_chat_prompt(messages)

        return self.generate(
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=temperature,
        )

    def _format_chat_prompt(self, messages: List[Dict[str, str]]) -> str:
        """
        Format messages into model-specific chat template

        Mistral: <s>[INST] {user} [/INST] {assistant}</s>
        Qwen: <|im_start|>user\\n{user}<|im_end|>\\n<|im_start|>assistant\\n
        """
        # Simplified version - ideally use tokenizer's chat template
        prompt = ""
        for msg in messages:
            if msg["role"] == "user":
                prompt += f"[INST] {msg['content']} [/INST]\n"
            elif msg["role"] == "assistant":
                prompt += f"{msg['content']}\n"

        return prompt

    def embed(self, text: str):
        """
        Generate embeddings for text (if model supports it)

        Used for semantic similarity in reconciliation.
        Requires a separate embedding model.
        """
        raise NotImplementedError(
            "Embedding not yet implemented. "
            "Use sentence-transformers models for embeddings."
        )

    def is_available(self) -> bool:
        """Check if MLX is available and model is loaded"""
        return self.model is not None and HAS_MLX
