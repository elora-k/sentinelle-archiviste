"""FranceArchives reconciliation (limited public API)."""

import asyncio
from typing import Dict, List, Optional

import httpx
import structlog

from sentinelle.core.state import ReconciliationMatch

logger = structlog.get_logger(__name__)


class FranceArchivesClient:
    """
    Client for FranceArchives (Archives portail).

    Note: FranceArchives doesn't have a public SRU API. This implementation
    supports searching via their web interface or importing EAD/XML exports.
    """

    PORTAL_URL = "https://francearchives.gouv.fr"
    TIMEOUT = 15

    def __init__(self, timeout: int = TIMEOUT):
        """
        Initialize FranceArchives client.

        Args:
            timeout: HTTP request timeout in seconds
        """
        self.timeout = timeout
        self.session: Optional[httpx.AsyncClient] = None

    async def _ensure_session(self) -> httpx.AsyncClient:
        """Create or reuse HTTP session."""
        if self.session is None:
            self.session = httpx.AsyncClient(timeout=self.timeout)
        return self.session

    async def close(self) -> None:
        """Close HTTP session."""
        if self.session is not None:
            await self.session.aclose()
            self.session = None

    async def search(self, query: str) -> List[Dict]:
        """
        Search FranceArchives via web interface.

        Note: This is a simplified web scraping approach.

        Args:
            query: Search query string

        Returns:
            List of search result dictionaries
        """
        try:
            session = await self._ensure_session()

            # Build search URL
            search_url = f"{self.portal_url}/fr/search"
            params = {"q": query}

            logger.info("Searching FranceArchives", query=query)
            response = await session.get(search_url, params=params)
            response.raise_for_status()

            # Parse HTML results (simplified)
            results = await self._parse_search_results(response.text)

            logger.info("FranceArchives search results", count=len(results))
            return results

        except httpx.HTTPError as e:
            logger.error("HTTP error querying FranceArchives", error=str(e))
            return []
        except Exception as e:
            logger.error("Error parsing FranceArchives response", error=str(e))
            return []

    async def _parse_search_results(self, html: str) -> List[Dict]:
        """
        Parse search results from HTML.

        Simplified implementation - in production would use BeautifulSoup.

        Args:
            html: HTML response

        Returns:
            List of result dictionaries
        """
        results = []

        # Placeholder: would parse HTML with BeautifulSoup
        # For now, return empty list

        return results

    async def load_ead_export(self, ead_path: str) -> List[Dict]:
        """
        Load records from local EAD/XML export.

        Args:
            ead_path: Path to EAD XML file

        Returns:
            List of record dictionaries
        """
        try:
            import xml.etree.ElementTree as ET

            tree = ET.parse(ead_path)
            root = tree.getroot()

            # Define namespace
            ns = {"ead": "urn:isbn:1-931666-22-9"}

            records = []

            # Extract archdesc (finding aid)
            for archdesc in root.findall(".//ead:archdesc", ns):
                record = self._extract_ead_record(archdesc, ns)
                if record:
                    records.append(record)

            logger.info("Loaded EAD records", count=len(records), file=ead_path)
            return records

        except Exception as e:
            logger.error("Error loading EAD file", path=ead_path, error=str(e))
            return []

    def _extract_ead_record(self, archdesc_elem, ns: Dict) -> Optional[Dict]:
        """
        Extract metadata from EAD archdesc element.

        Args:
            archdesc_elem: XML element
            ns: Namespace dictionary

        Returns:
            Record dictionary or None
        """
        try:
            # Extract title
            did = archdesc_elem.find(".//ead:did", ns)
            if did is None:
                return None

            title_elem = did.find("ead:unittitle", ns)
            title = title_elem.text if title_elem is not None else ""

            # Extract creators
            creator_elem = did.find(".//ead:origination", ns)
            creator = creator_elem.text if creator_elem is not None else ""

            # Extract date
            unitdate_elem = did.find("ead:unitdate", ns)
            date = unitdate_elem.text if unitdate_elem is not None else ""

            # Extract extent
            extent_elem = did.find("ead:physdesc/ead:extent", ns)
            extent = extent_elem.text if extent_elem is not None else ""

            record = {
                "title": title,
                "creator": creator,
                "date": date,
                "extent": extent,
                "source": "FranceArchives",
            }

            return record

        except Exception as e:
            logger.warning("Error extracting EAD record", error=str(e))
            return None


class FranceArchivesReconciler:
    """High-level reconciliation using FranceArchives."""

    def __init__(self, client: Optional[FranceArchivesClient] = None):
        """
        Initialize reconciler.

        Args:
            client: FranceArchivesClient instance
        """
        self.client = client or FranceArchivesClient()

    async def reconcile_document(
        self,
        title: str,
        creators: Optional[List[str]] = None,
        min_confidence: float = 0.5,
    ) -> List[ReconciliationMatch]:
        """
        Reconcile a document with FranceArchives holdings.

        Args:
            title: Document title
            creators: List of creator names
            min_confidence: Minimum match confidence

        Returns:
            List of ReconciliationMatch objects
        """
        matches = []

        # Build search query
        query_parts = [title]
        if creators:
            query_parts.extend(creators)
        query = " ".join(query_parts)

        # Search
        results = await self.client.search(query)

        for result in results:
            confidence = self._calculate_confidence(title, creators or [], result)

            if confidence >= min_confidence:
                match = ReconciliationMatch(
                    source_title=title,
                    archive_name="FranceArchives",
                    archive_title=result.get("title", ""),
                    archive_creators=result.get("creator", ""),
                    archive_date=result.get("date", ""),
                    match_score=confidence,
                    source_url=f"{self.client.PORTAL_URL}/fr/search?q={query}",
                )
                matches.append(match)

        logger.info(
            "FranceArchives reconciliation complete",
            title=title,
            matches=len(matches),
        )

        return matches

    def _calculate_confidence(
        self, source_title: str, source_creators: List[str], archive_record: Dict
    ) -> float:
        """Calculate confidence score."""
        confidence = 0.5

        # Title keyword overlap
        source_words = set(source_title.lower().split())
        archive_title = archive_record.get("title", "").lower()
        archive_words = set(archive_title.split())

        if source_words:
            overlap = len(source_words & archive_words) / len(source_words)
            confidence += overlap * 0.3

        # Creator match
        archive_creator = archive_record.get("creator", "").lower()
        for creator in source_creators:
            if creator.lower() in archive_creator:
                confidence += 0.2
                break

        return min(1.0, confidence)

    async def close(self) -> None:
        """Close client session."""
        await self.client.close()

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
