"""TrOCR model loading and initialization for HTR."""

import asyncio
from typing import Optional

import structlog
from transformers import AutoProcessor, TrOCRProcessor, VisionEncoderDecoderModel

logger = structlog.get_logger(__name__)


class TrOCRModelLoader:
    """Load and cache TrOCR models for handwritten text recognition."""

    # Model cache to avoid reloading
    _model_cache = {}
    _processor_cache = {}

    @classmethod
    async def load_model(
        cls, model_name: str = "Riksarkivet/trocr-base-handwritten-hist-swe-2"
    ) -> VisionEncoderDecoderModel:
        """
        Load TrOCR model from HuggingFace.

        Uses caching to avoid reloading the same model multiple times.

        Args:
            model_name: HuggingFace model identifier

        Returns:
            Loaded VisionEncoderDecoderModel
        """
        if model_name in cls._model_cache:
            logger.debug("Using cached TrOCR model", model=model_name)
            return cls._model_cache[model_name]

        logger.info("Loading TrOCR model from HuggingFace", model=model_name)
        try:
            model = await asyncio.to_thread(
                VisionEncoderDecoderModel.from_pretrained, model_name
            )
            cls._model_cache[model_name] = model
            logger.info("TrOCR model loaded successfully", model=model_name)
            return model
        except Exception as e:
            logger.error("Failed to load TrOCR model", model=model_name, error=str(e))
            raise

    @classmethod
    async def load_processor(
        cls, model_name: str = "Riksarkivet/trocr-base-handwritten-hist-swe-2"
    ) -> TrOCRProcessor:
        """
        Load TrOCR processor from HuggingFace.

        Uses caching to avoid reloading the same processor multiple times.

        Args:
            model_name: HuggingFace model identifier (encoder part)

        Returns:
            Loaded TrOCRProcessor
        """
        if model_name in cls._processor_cache:
            logger.debug("Using cached TrOCR processor", model=model_name)
            return cls._processor_cache[model_name]

        logger.info("Loading TrOCR processor from HuggingFace", model=model_name)
        try:
            processor = await asyncio.to_thread(AutoProcessor.from_pretrained, model_name)
            cls._processor_cache[model_name] = processor
            logger.info("TrOCR processor loaded successfully", model=model_name)
            return processor
        except Exception as e:
            logger.error(
                "Failed to load TrOCR processor", model=model_name, error=str(e)
            )
            raise

    @classmethod
    async def load_pipeline(
        cls, model_name: str = "Riksarkivet/trocr-base-handwritten-hist-swe-2"
    ) -> tuple:
        """
        Load complete TrOCR model and processor pipeline.

        Args:
            model_name: HuggingFace model identifier

        Returns:
            Tuple of (model, processor)
        """
        model = await cls.load_model(model_name)
        processor = await cls.load_processor(model_name)
        return model, processor

    @classmethod
    def clear_cache(cls) -> None:
        """Clear model and processor cache."""
        cls._model_cache.clear()
        cls._processor_cache.clear()
        logger.info("TrOCR cache cleared")


class LlavaModelLoader:
    """Load and cache Llava model for document image analysis (optional)."""

    _model_cache = {}
    _processor_cache = {}

    @classmethod
    async def load_model(
        cls, model_name: str = "llava-hf/llava-1.5-7b"
    ) -> Optional[object]:
        """
        Load Llava model for image analysis.

        Args:
            model_name: HuggingFace model identifier

        Returns:
            Loaded model or None if unavailable
        """
        if model_name in cls._model_cache:
            logger.debug("Using cached Llava model", model=model_name)
            return cls._model_cache[model_name]

        logger.info("Loading Llava model from HuggingFace", model=model_name)
        try:
            from transformers import AutoModelForCausalLM

            model = await asyncio.to_thread(
                AutoModelForCausalLM.from_pretrained,
                model_name,
                device_map="auto",
            )
            cls._model_cache[model_name] = model
            logger.info("Llava model loaded successfully", model=model_name)
            return model
        except ImportError:
            logger.warning("Llava model loading not available")
            return None
        except Exception as e:
            logger.error("Failed to load Llava model", model=model_name, error=str(e))
            return None

    @classmethod
    def clear_cache(cls) -> None:
        """Clear model cache."""
        cls._model_cache.clear()
        cls._processor_cache.clear()
        logger.info("Llava cache cleared")
