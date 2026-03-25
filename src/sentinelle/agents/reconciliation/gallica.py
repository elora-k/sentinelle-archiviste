"""Gallica SRU client for querying BnF digital library."""

import asyncio
import json
from typing import Dict, List, Optional

import httpx
import structlog
import xmltodict

from sentinelle.core.state import ReconciliationMatch

logger = structlog.get_logger(__name__)


class GallicaClient:
    """
    Client for Gallica SRU (Search/Retrieve via URL) API.

    Searches the Bibliothèque nationale de France digital library for
    documents matching archival records.
    """

    SRU_BASE_URL = "https://gallica.bnf.fr/SRU"
    TIMEOUT = 15
    MAX_RECORDS_DEFAULT = 10

    def __init__(self, timeout: int = TIMEOUT, max_records: int = MAX_RECORDS_DEFAULT):
        """
        Initialize Gallica client.

        Args:
            timeout: HTTP request timeout in seconds
            max_records: Maximum records to return per query
        """
        self.timeout = timeout
        self.max_records = max_records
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

    async def search(
        self,
        query: str,
        record_schema: str = "info:srw/schema/1/dcxml-v1.1",
    ) -> List[Dict]:
        """
        Search Gallica using SRU protocol.

        Args:
            query: SRU query string (CQL syntax)
            record_schema: Dublin Core XML schema

        Returns:
            List of search result records
        """
        try:
            session = await self._ensure_session()

            # Build SRU request
            params = {
                "version": "1.2",
                "operation": "searchRetrieve",
                "query": query,
                "recordSchema": record_schema,
                "maximumRecords": str(self.max_records),
                "startRecord": "1",
            }

            logger.info("Searching Gallica", query=query)
            response = await session.get(self.SRU_BASE_URL, params=params)
            response.raise_for_status()

            # Parse XML response
            data = xmltodict.parse(response.text)
            records = self._extract_records(data)

            logger.info("Gallica search results", count=len(records))
            return records

        except httpx.HTTPError as e:
            logger.error("HTTP error querying Gallica", error=str(e))
            return []
        except Exception as e:
            logger.error("Error parsing Gallica response", error=str(e))
            return []

    async def search_by_title(
        self, title: str, creator: Optional[str] = None
    ) -> List[Dict]:
        """
        Search Gallica by title and optional creator.

        Args:
            title: Document title to search
            creator: Optional author/creator name

        Returns:
            List of matching records
        """
        # Build CQL query
        query_parts = [f'dc.title any "{title}"']
        if creator:
            query_parts.append(f'dc.creator any "{creator}"')

        query = " and ".join(query_parts)
        return await self.search(query)

    async def search_by_creator(self, creator: str) -> List[Dict]:
        """
        Search Gallica by creator/author.

        Args:
            creator: Creator/author name

        Returns:
            List of matching records
        """
        query = f'dc.creator any "{creator}"'
        return await self.search(query)

    async def search_by_date(
        self, start_year: int, end_year: int
    ) -> List[Dict]:
        """
        Search Gallica by date range.

        Args:
            start_year: Start year for date range
            end_year: End year for date range

        Returns:
            List of matching records
        """
        query = f'dc.date >= "{start_year}" and dc.date <= "{end_year}"'
        return await self.search(query)

    def _extract_records(self, response_data: Dict) -> List[Dict]:
        """
        Extract records from XML response.

        Args:
            response_data: Parsed XML response

        Returns:
            List of record dictionaries
        """
        records = []

        try:
            sru_response = response_data.get("searchRetrieveResponse", {})
            record_list = sru_response.get("records", {})

            if isinstance(record_list, dict):
                record_items = record_list.get("record", [])
            else:
                record_items = []

            # Handle single record or list
            if isinstance(record_items, dict):
                record_items = [record_items]

            for record in record_items:
                extracted = self._extract_record_data(record)
                if extracted:
                    records.append(extracted)

        except Exception as e:
            logger.warning("Error extracting records from Gallica response", error=str(e))

        return records

    def _extract_record_data(self, record: Dict) -> Optional[Dict]:
        """
        Extract metadata from a single SRU record.

        Args:
            record: Individual record dictionary

        Returns:
            Extracted metadata dictionary
        """
        try:
            record_data = record.get("recordData", {})
            dc = record_data.get("dc", {})

            # Extract Dublin Core metadata
            extracted = {
                "identifier": dc.get("identifier", ""),
                "title": dc.get("title", ""),
                "creator": dc.get("creator", ""),
                "date": dc.get("date", ""),
                "description": dc.get("description", ""),
                "subject": dc.get("subject", ""),
            }

            # Extract ARK identifier if present
            identifier = extracted.get("identifier", "")
            ark_match = identifier
            if "ark:" in identifier:
                # ARK is often in format: ark:/12345/bcblahblah
                ark_match = identifier[identifier.find("ark:") :]

            extracted["ark_id"] = ark_match
            extracted["source"] = "Gallica"

            return extracted

        except Exception as e:
            logger.warning("Error extracting record data", error=str(e))
            return None

    async def get_document(self, ark_id: str) -> Optional[Dict]:
        """
        Get full document metadata by ARK identifier.

        Args:
            ark_id: Archival Resource Key identifier

        Returns:
            Document metadata or None if not found
        """
        query = f'(ark={ark_id})'
        results = await self.search(query, )

        if results:
            return results[0]
        return None


class GallicaReconciler:
    """High-level reconciliation using Gallica client."""

    def __init__(self, client: Optional[GallicaClient] = None):
        """
        Initialize reconciler.

        Args:
            client: GallicaClient instance (creates new if None)
        """
        self.client = client or GallicaClient()

    async def reconcile_document(
        self,
        title: str,
        creators: Optional[List[str]] = None,
        date_range: Optional[tuple] = None,
        min_confidence: float = 0.5,
    ) -> List[ReconciliationMatch]:
        """
        Reconcile a document with Gallica holdings.

        Args:
            title: Document title
            creators: List of creator names
            date_range: Tuple of (start_year, end_year)
            min_confidence: Minimum match confidence (0.0-1.0)

        Returns:
            List of ReconciliationMatch objects
        """
        matches = []

        # Search by title first
        title_results = await self.client.search_by_title(title)

        for result in title_results:
            confidence = self._calculate_confidence(
                title, creators or [], result
            )

            if confidence >= min_confidence:
                match = ReconciliationMatch(
                    source_title=title,
                    archive_name="Gallica",
                    archive_title=result.get("title", ""),
                    archive_creators=result.get("creator", ""),
                    archive_date=result.get("date", ""),
                    match_score=confidence,
                    ark_id=result.get("ark_id", ""),
                    source_url=f"https://gallica.bnf.fr/ark:{result.get('ark_id', '')}",
                )
                matches.append(match)

        # Refine by creators if available
        if creators:
            for creator in creators:
                creator_results = await self.client.search_by_creator(creator)
                for result in creator_results:
                    # Check if already found
                    if any(m.ark_id == result.get("ark_id") for m in matches):
                        continue

                    confidence = self._calculate_confidence(
                        title, [creator], result
                    )
                    if confidence >= min_confidence:
                        match = ReconciliationMatch(
                            source_title=title,
                            archive_name="Gallica",
                            archive_title=result.get("title", ""),
                            archive_creators=result.get("creator", ""),
                            archive_date=result.get("date", ""),
                            match_score=confidence,
                            ark_id=result.get("ark_id", ""),
                            source_url=f"https://gallica.bnf.fr/ark:{result.get('ark_id', '')}",
                        )
                        matches.append(match)

        logger.info(
            "Gallica reconciliation complete",
            title=title,
            matches=len(matches),
        )

        return matches

    def _calculate_confidence(
        self, source_title: str, source_creators: List[str], archive_record: Dict
    ) -> float:
        """
        Calculate confidence score for match.

        Simple heuristic: keyword overlap and creator match.

        Args:
            source_title: Source document title
            source_creators: Source creators
            archive_record: Archive record metadata

        Returns:
            Confidence score 0.0-1.0
        """
        confidence = 0.5  # Base score

        archive_title = archive_record.get("title", "").lower()
        source_title_lower = source_title.lower()

        # Title keyword overlap
        source_words = set(source_title_lower.split())
        archive_words = set(archive_title.split())
        overlap = len(source_words & archive_words) / len(source_words) if source_words else 0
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
