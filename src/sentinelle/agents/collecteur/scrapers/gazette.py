"""Gazette Drouot scraper."""

import asyncio
import logging
import re

from bs4 import BeautifulSoup

import httpx

from sentinelle.agents.collecteur.dedup import deduplicate_lots
from sentinelle.agents.collecteur.parsing import fetch
from sentinelle.core.models import AuctionLot

logger = logging.getLogger(__name__)


def _parse_gazette_drouot_detail(
    html: str,
    sale_title: str,
    sale_url: str,
    base_url: str,
    max_lots: int,
) -> list[AuctionLot]:
    """Parse a Gazette Drouot sale detail page to extract individual lots.

    Lots appear as elements with a class containing 'lot', each showing
    'Lot n.X' followed by a description.
    """
    soup = BeautifulSoup(html, "html.parser")
    lots: list[AuctionLot] = []

    # Find all elements whose class contains 'lot'
    lot_elements = soup.select("[class*=lot]")

    for el in lot_elements[:max_lots]:
        try:
            text = el.get_text(separator=" ", strip=True)
            if not text or len(text) < 5:
                continue

            # Extract lot number from "Lot n.X" or "Lot n. X" patterns
            lot_match = re.search(r'Lot\s+n[°º]\s*(\d+)', text, re.IGNORECASE)
            if not lot_match:
                continue

            lot_num = lot_match.group(1)
            lot_id = f"GD-{lot_num}"

            # Description is the text after the lot number pattern
            desc_start = lot_match.end()
            description = text[desc_start:].strip().lstrip(":-\u2013 ").strip()
            if not description or len(description) < 5:
                description = text[:500]

            # Use the first line or first 200 chars as title
            title_text = description.split("\n")[0].strip()[:200]
            if not title_text or len(title_text) < 5:
                title_text = f"Lot n\u00b0{lot_num} \u2014 {sale_title[:100]}"

            # Try to extract estimation if present
            est_min, est_max = None, None
            est_match = re.search(
                r'(\d[\d\s.]*)\s*[-\u2013/\u00e0]\s*(\d[\d\s.]*)\s*(?:\u20ac|EUR)',
                description,
            )
            if est_match:
                min_str = est_match.group(1).replace(" ", "").replace(".", "")
                max_str = est_match.group(2).replace(" ", "").replace(".", "")
                if min_str.isdigit():
                    est_min = float(min_str)
                if max_str.isdigit():
                    est_max = float(max_str)

            # Try to find a link within the lot element
            link_el = el.select_one("a[href]")
            lot_url = sale_url
            if link_el and link_el.get("href"):
                href = link_el["href"]
                lot_url = href if href.startswith("http") else f"{base_url}{href}"

            lots.append(AuctionLot(
                lot_id=lot_id,
                title=title_text[:300],
                description=description[:1000],
                estimation_min=est_min,
                estimation_max=est_max,
                source_url=lot_url,
                source_site="gazette_drouot",
            ))
        except Exception:
            continue

    return lots


async def scrape_gazette_drouot(
    config: dict, headers: dict, timeout: int = 30
) -> list[AuctionLot]:
    """Scrape Gazette Drouot upcoming sales.

    Fetches the "ventes a venir" listing page, then for each sale fetches
    the detail page and extracts individual lots.
    """
    base_url = config.get("base_url", "https://www.gazette-drouot.com")
    max_sales = config.get("max_sales", 3)
    max_lots_per_sale = config.get("max_lots_per_sale", 50)
    lots: list[AuctionLot] = []

    async with httpx.AsyncClient(
        timeout=timeout, headers=headers, follow_redirects=True
    ) as client:
        # Step 1: Fetch the upcoming sales listing page
        listing_url = f"{base_url}/ventes-aux-encheres/a-venir"
        html = await fetch(client, listing_url)
        if not html:
            logger.warning("Gazette Drouot: failed to fetch listing page")
            return lots

        soup = BeautifulSoup(html, "html.parser")
        sale_elements = soup.select(".venteArticle")
        logger.info(f"Gazette Drouot: found {len(sale_elements)} sales on listing page")

        # Step 2: Collect sale detail links
        sale_links: list[tuple[str, str]] = []  # (sale_title, absolute_url)
        for el in sale_elements:
            link_el = el.select_one("a[href]")
            if not link_el:
                continue
            href = link_el.get("href", "")
            if not href or not href.startswith("/ventes-aux-encheres/"):
                continue
            sale_title = link_el.get_text(strip=True) or el.get_text(strip=True)
            sale_title = sale_title[:200]
            abs_url = f"{base_url}{href}" if not href.startswith("http") else href
            sale_links.append((sale_title, abs_url))

        if not sale_links:
            logger.warning("Gazette Drouot: no sale links found")
            return lots

        # Step 3: Fetch detail pages (limited to max_sales, 2s rate limiting)
        for sale_title, sale_url in sale_links[:max_sales]:
            await asyncio.sleep(2)  # Conservative rate limiting

            detail_html = await fetch(client, sale_url)
            if not detail_html:
                logger.warning(f"Gazette Drouot: failed to fetch detail {sale_url}")
                continue

            parsed = _parse_gazette_drouot_detail(
                detail_html, sale_title, sale_url, base_url, max_lots_per_sale
            )
            lots.extend(parsed)
            logger.info(
                f"Gazette Drouot sale '{sale_title[:60]}': {len(parsed)} lots"
            )

    unique = deduplicate_lots(lots)
    logger.info(f"Gazette Drouot: {len(unique)} lots total (deduplicated)")
    return unique
