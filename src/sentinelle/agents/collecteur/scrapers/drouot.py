"""Drouot scraper."""

import asyncio
import logging
import re

import httpx
from bs4 import BeautifulSoup

from sentinelle.agents.collecteur.dedup import deduplicate_lots
from sentinelle.agents.collecteur.parsing import (
    fetch,
    parse_drouot_date,
    parse_estimation,
)
from sentinelle.core.models import AuctionLot

logger = logging.getLogger(__name__)


def _extract_location(div, href: str) -> str | None:
    """Extract auction location from a Drouot lot container.

    Tries multiple strategies in order of reliability:
    1. Dedicated location/address/salle elements in the DOM
    2. Text near the date containing "Salle" or city patterns
    3. URL path segments that encode location info
    """
    # Strategy 1: look for elements with location-related classes
    loc_selectors = [
        lambda: div.find(
            attrs={"class": lambda c: c and any(
                kw in c for kw in ("location", "lieu", "salle", "address", "city", "ville")
            )}
        ),
        lambda: div.find("span", string=re.compile(
            r"(?:Salle|Paris|Lyon|Marseille|Bordeaux|Toulouse|Drouot)",
            re.IGNORECASE,
        )),
    ]
    for selector in loc_selectors:
        el = selector()
        if el:
            text = el.get_text(strip=True)
            if text and len(text) >= 3:
                return text

    # Strategy 2: scan sibling/nearby elements of the date div for location hints
    # Drouot often puts auction house name + city near the date
    location_pattern = re.compile(
        r"(Salle\s+\d+\s*[-\u2013]?\s*\w+|"
        r"Drouot[\s\-]*(?:Richelieu|Montaigne|Estimations)?|"
        r"H[ôo]tel\s+(?:des\s+)?[Vv]entes?\b[^,]*|"
        r"(?:Paris|Lyon|Marseille|Bordeaux|Toulouse|Strasbourg|Lille|"
        r"Nantes|Nice|Montpellier|Dijon|Rennes|Angers|Tours|Blois|"
        r"Beaune|Cannes|Monaco|Versailles|Fontainebleau|Chartres|"
        r"Rouen|Caen|Brest|Metz|Nancy|Reims|Grenoble|"
        r"Saint-[A-ZÉÈa-zéè\-]+|"
        r"Le\s+[A-ZÉÈ][a-zéè]+)"
        r"(?:\s*[-,]\s*[A-ZÉÈa-zéè\s\-]+)?)",
        re.IGNORECASE,
    )

    # Check all text-gray-400 divs (date area often has location info nearby)
    for gray_div in div.find_all(
        "div",
        class_=lambda c: c and "text-gray-400" in c,
    ):
        text = gray_div.get_text(strip=True)
        m = location_pattern.search(text)
        if m:
            return m.group(0).strip()

    # Check spans and small elements in the lot container
    for el in div.find_all(["span", "small", "p", "div"]):
        text = el.get_text(strip=True)
        if len(text) > 200 or len(text) < 3:
            continue
        m = location_pattern.search(text)
        if m and m.group(0).lower() not in ("paris",):
            # Only accept bare city names from dedicated small elements
            # to avoid false positives from lot descriptions
            if el.name in ("span", "small") or len(text) < 60:
                return m.group(0).strip()

    # Strategy 3: parse the lot URL for location hints
    # URLs like /fr/lots/salle-1-paris/... or /en/lots/.../paris/...
    if href:
        url_loc_match = re.search(
            r"/(?:salle[\-_]?\d*[\-_]?)?(paris|lyon|marseille|bordeaux|"
            r"toulouse|strasbourg|lille|nantes|nice|montpellier|"
            r"dijon|rennes|monaco|versailles|fontainebleau|chartres|"
            r"rouen|cannes)/",
            href,
            re.IGNORECASE,
        )
        if url_loc_match:
            city = url_loc_match.group(1).capitalize()
            # Reconstruct "Salle N - City" if salle number is in URL
            salle_match = re.search(r"salle[\-_]?(\d+)", href, re.IGNORECASE)
            if salle_match:
                return f"Salle {salle_match.group(1)} - {city}"
            return city

    # Default for drouot.com lots: the vast majority are at Drouot-Paris
    # Only set this if we found no other signal — it's a reasonable default
    # since Drouot is primarily a Parisian auction house
    return "Paris, Hôtel Drouot"


def _parse_drouot_html(html: str) -> list[AuctionLot]:
    """Parse Drouot search results using div[id^=lot-] containers.

    Each lot has:
    - div[id="lot-{id}"] -- container
    - a[href] -- lot page link
    - h3 -- "N. - Title, description, dimensions"
    - div.text-gray-400.mt-4 -- sale date (e.g. "live27 mars | 15:30")
    - p.text-paragraph-price-xs -- estimation ("6 000 - 8 000 EUR" or "Aucune")
    """
    soup = BeautifulSoup(html, "html.parser")
    lots = []
    seen_ids: set[str] = set()

    lot_divs = soup.find_all("div", id=re.compile(r"^lot-\d+"))

    for div in lot_divs:
        try:
            raw_id = div.get("id", "").replace("lot-", "")
            lot_id = f"DR-{raw_id}"
            if lot_id in seen_ids:
                continue

            # Link
            link_el = div.find("a", href=True)
            href = link_el["href"] if link_el else ""
            url = (
                f"https://drouot.com{href}"
                if href and not href.startswith("http")
                else href
            )

            # Title + description from h3
            h3 = div.find("h3")
            h3_text = h3.get_text(strip=True) if h3 else ""
            if not h3_text or len(h3_text) < 5:
                continue

            # Strip lot number prefix "699 - " or "82 - " from display title
            lot_num_match = re.match(r"^(\d+)\s*[-\u2013]\s*", h3_text)
            title_full = h3_text[lot_num_match.end():].strip() if lot_num_match else h3_text

            # Split title (first sentence) vs description (rest)
            # The h3 often contains "Title, medium, condition, dimensions"
            # Use first comma-separated segment as title if long enough
            # Known limitation: comma-first split can break on proper names
            # containing commas (e.g., "Louis XVI, roi de France").
            # TODO: investigate smarter splitting that respects proper name boundaries.
            parts = title_full.split(",", 1)
            if len(parts) == 2 and len(parts[0]) >= 10:
                title = parts[0].strip()
                description = parts[1].strip()  # supplementary info only
            else:
                title = title_full[:200]
                description = ""  # no supplementary info extractable

            # Date
            auction_date = None
            date_el = div.find(
                "div",
                class_=lambda c: c and "text-gray-400" in c and "mt-4" in c,
            )
            if date_el:
                date_text = date_el.get_text(strip=True)
                auction_date = parse_drouot_date(date_text)

            # Estimation -- find <p> whose class list contains "text-paragraph-price"
            est_min, est_max = None, None
            for p in div.find_all("p"):
                cls = " ".join(p.get("class") or [])
                if "text-paragraph-price" in cls:
                    est_min, est_max = parse_estimation(p.get_text(strip=True))
                    break

            # Location
            location = _extract_location(div, href)

            lots.append(AuctionLot(
                lot_id=lot_id,
                title=title[:300],
                description=description[:1000],
                estimation_min=est_min,
                estimation_max=est_max,
                auction_date=auction_date,
                location=location,
                source_url=url,
                source_site="drouot",
            ))
            seen_ids.add(lot_id)

        except Exception:
            continue

    return lots


async def scrape_drouot(
    config: dict, headers: dict, timeout: int = 30
) -> list[AuctionLot]:
    """Scrape Drouot -- uses their SSR search page.

    Drouot redirects /recherche/lots?query=... to /en/s?query=... so we
    try the French URL first (/fr/recherche/lots), then fall back to the
    old path if needed.
    """
    keywords = config.get("keywords", [
        "tableau ancien", "manuscrit autographe", "mobilier patrimoine",
    ])
    lots: list[AuctionLot] = []

    async with httpx.AsyncClient(
        timeout=timeout, headers=headers, follow_redirects=True
    ) as client:
        for kw in keywords[:3]:
            encoded_kw = kw.replace(" ", "+")
            # Try French URL first, then legacy path
            urls = [
                f"https://drouot.com/fr/recherche/lots?query={encoded_kw}",
                f"https://drouot.com/recherche/lots?query={encoded_kw}",
            ]
            html = None
            for url in urls:
                try:
                    html = await fetch(client, url)
                    if html:
                        break
                except Exception:
                    continue
            try:
                if html:
                    parsed = _parse_drouot_html(html)
                    lots.extend(parsed)
                    logger.info(f"Drouot '{kw}': {len(parsed)} lots")
            except Exception as e:
                logger.warning(f"Drouot '{kw}' failed: {e}")
            await asyncio.sleep(1.5)

    return deduplicate_lots(lots)
