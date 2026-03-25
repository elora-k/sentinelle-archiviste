"""Data schemas for Collecteur Agent (web scraping results)."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ScrapedLot(BaseModel):
    """A single auction lot extracted from web scraping."""

    lot_id: str = Field(..., description="Unique lot identifier from auction site")
    title: str = Field(..., description="Lot title")
    description: str = Field(..., description="Detailed lot description")
    estimation_min: Optional[float] = Field(
        None, description="Minimum estimated value in euros"
    )
    estimation_max: Optional[float] = Field(
        None, description="Maximum estimated value in euros"
    )
    location: Optional[str] = Field(None, description="Auction location")
    date: Optional[str] = Field(
        None, description="Auction date in YYYY-MM-DD format"
    )
    image_urls: List[str] = Field(
        default_factory=list, description="URLs to lot images (high resolution)"
    )
    source_url: str = Field(..., description="URL where lot was scraped")
    source_site: str = Field(..., description="Source site: 'interencheres' or 'drouot'")

    class Config:
        json_schema_extra = {
            "example": {
                "lot_id": "INT-2026-0123",
                "title": "Correspondance autographe de Victor Hugo",
                "description": "10 lettres manuscrites avec enveloppes d'époque, 1845-1848",
                "estimation_min": 5000,
                "estimation_max": 8000,
                "location": "Paris, Drouot Richelme",
                "date": "2026-04-15",
                "image_urls": [
                    "https://example.com/lot_0123_01.jpg",
                    "https://example.com/lot_0123_02.jpg",
                ],
                "source_url": "https://www.interencheres.com/lot/0123",
                "source_site": "interencheres",
            }
        }


class ScrapingSession(BaseModel):
    """Metadata about a scraping session."""

    session_id: str = Field(..., description="Unique session identifier")
    source_site: str = Field(..., description="Which site was scraped")
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    lots_collected: int = Field(default=0, description="Number of lots successfully scraped")
    errors: List[str] = Field(
        default_factory=list, description="Errors encountered during scraping"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "sess_2026_001",
                "source_site": "interencheres",
                "started_at": "2026-03-25T10:00:00",
                "completed_at": "2026-03-25T10:45:00",
                "lots_collected": 45,
                "errors": [],
            }
        }


class ScrapedDocument(BaseModel):
    """Complete output from Collecteur Agent - a document ready for HTR."""

    document_id: str = Field(..., description="Unique document identifier")
    lot_id: str = Field(..., description="Original lot ID from auction site")
    title: str = Field(..., description="Document title")
    description: str = Field(..., description="Full document description")
    raw_html: str = Field(..., description="Raw HTML of auction page (for audit)")
    image_urls: List[str] = Field(
        default_factory=list,
        description="High-resolution image URLs for HTR processing",
    )
    metadata: dict = Field(
        default_factory=dict,
        description="Additional metadata (location, date, estimation, etc.)",
    )
    source_url: str = Field(..., description="Original source URL")
    source_site: str = Field(..., description="Source site identifier")
    scraped_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_schema_extra = {
            "example": {
                "document_id": "doc_INT_0123_001",
                "lot_id": "INT-2026-0123",
                "title": "Correspondance autographe de Victor Hugo",
                "description": "10 lettres manuscrites avec enveloppes d'époque, 1845-1848",
                "raw_html": "<html>...</html>",
                "image_urls": [
                    "https://example.com/lot_0123_01.jpg",
                    "https://example.com/lot_0123_02.jpg",
                ],
                "metadata": {
                    "location": "Paris, Drouot Richelme",
                    "date": "2026-04-15",
                    "estimation_min": 5000,
                    "estimation_max": 8000,
                },
                "source_url": "https://www.interencheres.com/lot/0123",
                "source_site": "interencheres",
                "scraped_at": "2026-03-25T10:15:00",
            }
        }
