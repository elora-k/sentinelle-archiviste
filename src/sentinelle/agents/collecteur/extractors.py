"""LLM-powered web scrapers using ScrapeGraphAI for auction sites."""

import asyncio
import json
import re
import time
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

import httpx
import structlog
from pydantic import ValidationError

from sentinelle.agents.collecteur.schemas import ScrapedLot
from sentinelle.core.mlx_client import MLXClient

logger = structlog.get_logger(__name__)


class BaseAuctionExtractor:
    """Base class for auction site extractors using LLM-powered scraping."""

    def __init__(
        self,
        llm_client: MLXClient,
        base_url: str,
        rate_limit: float = 1.0,
        timeout: int = 30,
    ):
        """
        Initialize extractor.

        Args:
            llm_client: MLXClient for LLM inference
            base_url: Base URL of auction site
            rate_limit: Minimum seconds between requests (1.0 = 1 req/s)
            timeout: HTTP request timeout in seconds
        """
        self.llm = llm_client
        self.base_url = base_url
        self.rate_limit = rate_limit
        self.timeout = timeout
        self.last_request_time = 0.0
        self.session: Optional[httpx.AsyncClient] = None

    async def _ensure_session(self) -> httpx.AsyncClient:
        """Create or reuse HTTP session."""
        if self.session is None:
            self.session = httpx.AsyncClient(timeout=self.timeout)
        return self.session

    async def _close_session(self) -> None:
        """Close HTTP session."""
        if self.session is not None:
            await self.session.aclose()
            self.session = None

    async def _rate_limited_fetch(self, url: str) -> str:
        """Fetch URL with rate limiting."""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.rate_limit:
            await asyncio.sleep(self.rate_limit - elapsed)

        session = await self._ensure_session()
        try:
            response = await session.get(url)
            response.raise_for_status()
            self.last_request_time = time.time()
            return response.text
        except httpx.HTTPError as e:
            logger.error("HTTP error fetching URL", url=url, error=str(e))
            raise

    async def _parse_with_llm(
        self, html_content: str, extraction_prompt: str
    ) -> List[ScrapedLot]:
        """
        Use LLM to parse HTML and extract structured data.

        Args:
            html_content: Raw HTML from webpage
            extraction_prompt: LLM prompt instructing extraction

        Returns:
            List of ScrapedLot objects
        """
        # Truncate HTML if too long to fit in context
        max_html_length = 6000
        if len(html_content) > max_html_length:
            html_content = html_content[:max_html_length] + "..."

        prompt = f"""{extraction_prompt}

HTML Content:
{html_content}

Remember: Return ONLY valid JSON, no markdown formatting."""

        logger.info("Parsing HTML with LLM", html_length=len(html_content))

        try:
            result = await asyncio.to_thread(
                self.llm.generate, prompt, max_tokens=2048, temperature=0.3
            )

            # Clean response (remove markdown code blocks if present)
            if result.startswith("```"):
                result = re.sub(r"^```(?:json)?\n", "", result)
                result = re.sub(r"\n```$", "", result)

            # Parse JSON
            data = json.loads(result)

            # Validate and convert to ScrapedLot objects
            lots = []
            if isinstance(data, dict) and "lots" in data:
                lots_list = data["lots"]
            elif isinstance(data, list):
                lots_list = data
            else:
                logger.warning("Unexpected JSON structure from LLM", data=data)
                return []

            for lot_data in lots_list:
                try:
                    lot = ScrapedLot(**lot_data)
                    lots.append(lot)
                except ValidationError as e:
                    logger.warning("Validation error for lot", error=str(e))
                    continue

            logger.info("Extracted lots from HTML", count=len(lots))
            return lots

        except json.JSONDecodeError as e:
            logger.error("Failed to parse LLM JSON response", error=str(e))
            return []
        except Exception as e:
            logger.error("Error parsing with LLM", error=str(e))
            return []

    async def extract(
        self, url: str, extraction_prompt: str
    ) -> List[ScrapedLot]:
        """
        Extract lots from a single URL.

        Args:
            url: URL to scrape
            extraction_prompt: LLM prompt for extraction

        Returns:
            List of ScrapedLot objects
        """
        try:
            html_content = await self._rate_limited_fetch(url)
            lots = await self._parse_with_llm(html_content, extraction_prompt)

            # Add source info
            for lot in lots:
                lot.source_url = url
                lot.source_site = self._get_site_name()

            return lots
        except Exception as e:
            logger.error("Error extracting lots", url=url, error=str(e))
            return []

    def _get_site_name(self) -> str:
        """Get site name from base URL."""
        domain = urlparse(self.base_url).netloc.lower()
        if "interencheres" in domain:
            return "interencheres"
        elif "drouot" in domain:
            return "drouot"
        else:
            return "unknown"


class InterencheresExtractor(BaseAuctionExtractor):
    """Extractor for Interencheres auction site."""

    def __init__(
        self,
        llm_client: MLXClient,
        rate_limit: float = 1.0,
        timeout: int = 30,
    ):
        """Initialize Interencheres extractor."""
        super().__init__(
            llm_client=llm_client,
            base_url="https://www.interencheres.com",
            rate_limit=rate_limit,
            timeout=timeout,
        )

    async def search_category(
        self,
        category: str = "livres-manuscrits",
        page: int = 1,
        extraction_prompt: str = None,
    ) -> List[ScrapedLot]:
        """
        Search Interencheres by category.

        Args:
            category: Category path (default: books/manuscripts)
            page: Page number for pagination
            extraction_prompt: Custom extraction prompt

        Returns:
            List of ScrapedLot objects
        """
        search_url = f"{self.base_url}/ventes-aux-encheres/{category}"
        if page > 1:
            search_url += f"?page={page}"

        if extraction_prompt is None:
            extraction_prompt = self._default_extraction_prompt()

        return await self.extract(search_url, extraction_prompt)

    async def search_keyword(
        self, keyword: str, extraction_prompt: str = None
    ) -> List[ScrapedLot]:
        """
        Search Interencheres by keyword.

        Args:
            keyword: Search keyword
            extraction_prompt: Custom extraction prompt

        Returns:
            List of ScrapedLot objects
        """
        search_url = f"{self.base_url}/ventes-aux-encheres?q={keyword}"

        if extraction_prompt is None:
            extraction_prompt = self._default_extraction_prompt()

        return await self.extract(search_url, extraction_prompt)

    def _default_extraction_prompt(self) -> str:
        """Default extraction prompt for Interencheres."""
        return """Extract structured information from this Interencheres auction lot page.

Return ONLY valid JSON with this exact structure (no markdown):
{
  "lots": [
    {
      "lot_id": "unique lot identifier string",
      "title": "lot title",
      "description": "detailed description, may be multiline",
      "estimation_min": "number or null (euros)",
      "estimation_max": "number or null (euros)",
      "location": "auction location or null",
      "date": "auction date YYYY-MM-DD or null",
      "image_urls": ["array of high-res image URLs"]
    }
  ]
}

If field is unavailable, use null (not empty string). Extract ALL visible lots."""


class DrouotExtractor(BaseAuctionExtractor):
    """Extractor for Drouot auction site."""

    def __init__(
        self,
        llm_client: MLXClient,
        rate_limit: float = 1.0,
        timeout: int = 30,
    ):
        """Initialize Drouot extractor."""
        super().__init__(
            llm_client=llm_client,
            base_url="https://www.drouot.com",
            rate_limit=rate_limit,
            timeout=timeout,
        )

    async def search_estimates(
        self,
        category: str = "livres-manuscrits",
        page: int = 1,
        extraction_prompt: str = None,
    ) -> List[ScrapedLot]:
        """
        Search Drouot estimations by category.

        Args:
            category: Category identifier
            page: Page number for pagination
            extraction_prompt: Custom extraction prompt

        Returns:
            List of ScrapedLot objects
        """
        search_url = f"{self.base_url}/Estimations?category={category}"
        if page > 1:
            search_url += f"&page={page}"

        if extraction_prompt is None:
            extraction_prompt = self._default_extraction_prompt()

        return await self.extract(search_url, extraction_prompt)

    async def search_keyword(
        self, keyword: str, extraction_prompt: str = None
    ) -> List[ScrapedLot]:
        """
        Search Drouot by keyword.

        Args:
            keyword: Search keyword
            extraction_prompt: Custom extraction prompt

        Returns:
            List of ScrapedLot objects
        """
        search_url = f"{self.base_url}/search?q={keyword}"

        if extraction_prompt is None:
            extraction_prompt = self._default_extraction_prompt()

        return await self.extract(search_url, extraction_prompt)

    def _default_extraction_prompt(self) -> str:
        """Default extraction prompt for Drouot."""
        return """Extract structured information from this Drouot auction estimation page.

Return ONLY valid JSON with this exact structure (no markdown):
{
  "lots": [
    {
      "lot_id": "unique lot identifier string",
      "title": "lot title",
      "description": "detailed description, may be multiline",
      "estimation_min": "number or null (euros)",
      "estimation_max": "number or null (euros)",
      "location": "auction location or null",
      "date": "auction date YYYY-MM-DD or null",
      "image_urls": ["array of high-res image URLs"]
    }
  ]
}

If field is unavailable, use null (not empty string). Extract ALL visible lots."""
