"""Standalone parsing functions for auction lot data."""

import re
from typing import Optional

from bs4 import BeautifulSoup

from sentinelle.core.constants import MOIS_FR_INV
from sentinelle.core.models import AuctionLot


def parse_estimation(price_text: str) -> tuple[Optional[float], Optional[float]]:
    """Parse French-formatted estimation string.

    Handles: "6 000 - 8 000 EUR", "300 EUR", "Aucune", ""
    French uses narrow no-break space (\\u202f) as thousands separator.
    """
    if not price_text or price_text.lower() in {"aucune", "sur demande", "nc"}:
        return None, None

    # Normalize: remove spaces, narrow-spaces, euros, non-breaking spaces
    normalized = re.sub(r"[\s\u202f\u00a0\u2009]", "", price_text)
    normalized = normalized.replace("\u20ac", "").replace("EUR", "").strip()

    # Range: "6000-8000"
    range_match = re.match(r"^([\d,.]+)[-\u2013]([\d,.]+)$", normalized)
    if range_match:
        def to_float(s: str) -> Optional[float]:
            s = s.replace(",", ".").replace(".", "")
            return float(s) if s.isdigit() else None
        return to_float(range_match.group(1)), to_float(range_match.group(2))

    # Single value: "300"
    single_match = re.match(r"^([\d,.]+)$", normalized)
    if single_match:
        s = single_match.group(1).replace(",", "").replace(".", "")
        val = float(s) if s.isdigit() else None
        return val, val

    return None, None


def parse_drouot_date(date_text: str) -> Optional[str]:
    """Parse Drouot date text to ISO format.

    Handles: "live27 mars | 15:30", "online Jusqu'au 29 mars | 19:05"
    """
    from datetime import date as _date

    # Extract day + month name
    m = re.search(
        r"(\d{1,2})\s+(janvier|f\u00e9vrier|mars|avril|mai|juin|juillet|ao\u00fbt|"
        r"septembre|octobre|novembre|d\u00e9cembre)",
        date_text,
        re.IGNORECASE,
    )
    if not m:
        return None
    day = int(m.group(1))
    month = MOIS_FR_INV.get(m.group(2).lower())
    if not month:
        return None
    year = _date.today().year
    # If the month is in the past, assume next year
    today = _date.today()
    if month < today.month or (month == today.month and day < today.day):
        year += 1
    return f"{year}-{month:02d}-{day:02d}"


def parse_html(html: str, site: str, base_url: str) -> list[AuctionLot]:
    """Parse auction page HTML with BeautifulSoup."""
    soup = BeautifulSoup(html, "html.parser")
    lots = []

    # Try common auction lot CSS patterns
    containers = (
        soup.select(".lot-item") or soup.select("[class*='lot']") or
        soup.select("article") or soup.select(".search-result")
    )

    for i, el in enumerate(containers[:20]):
        try:
            title_el = el.select_one("h2, h3, [class*='title'], a")
            title = title_el.get_text(strip=True) if title_el else ""
            if not title or len(title) < 5:
                continue

            desc_el = el.select_one("[class*='desc'], p")
            desc = desc_el.get_text(strip=True) if desc_el else title

            # Price
            price_el = el.select_one("[class*='price'], [class*='estim']")
            est_min, est_max = None, None
            if price_el:
                nums = [
                    float(n)
                    for n in re.findall(
                        r'[\d,]+', price_el.get_text().replace(',', '')
                    )
                    if n.replace(',', '').isdigit()
                ]
                if len(nums) >= 2:
                    est_min, est_max = nums[0], nums[1]
                elif nums:
                    est_min = nums[0]

            # Link
            link_el = el.select_one("a[href]")
            link = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                link = href if href.startswith("http") else f"{base_url}{href}"

            lots.append(AuctionLot(
                lot_id=f"{site[:2].upper()}-{i+1:04d}",
                title=title[:300],
                description=desc[:1000],
                estimation_min=est_min,
                estimation_max=est_max,
                source_url=link,
                source_site=site,
            ))
        except Exception:
            continue

    return lots


async def fetch(client, url: str) -> Optional[str]:
    """Fetch a URL with error handling."""
    import logging
    import httpx

    logger = logging.getLogger(__name__)
    try:
        r = await client.get(url)
        r.raise_for_status()
        return r.text
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP {e.response.status_code} for {url}")
    except Exception as e:
        logger.error(f"Fetch failed for {url}: {e}")
    return None
