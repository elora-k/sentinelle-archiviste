"""Interencheres scraper — Playwright-based to bypass Cloudflare WAF.

Uses headless Chromium with stealth-like settings to render JS challenges.
Falls back gracefully if Playwright is not installed.
"""

import asyncio
import logging
import re
from datetime import date as _date
from typing import Optional

from bs4 import BeautifulSoup, Tag

from sentinelle.agents.collecteur.parsing import parse_html
from sentinelle.core.constants import MOIS_FR_INV
from sentinelle.core.models import AuctionLot

logger = logging.getLogger(__name__)

# Stealth browser configuration
_STEALTH_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_VIEWPORT = {"width": 1440, "height": 900}


def _parse_interencheres_date(text: str) -> Optional[str]:
    """Parse French date text from Interencheres cards to ISO format.

    Handles patterns like:
      "Mercredi 02 avril 2026"
      "02 avril 2026"
      "02 avr. 2026"
      "02/04/2026"
    """
    # Pattern 1: "DD month_name YYYY" (with optional day-of-week prefix)
    m = re.search(
        r"(\d{1,2})\s+"
        r"(janvier|f\u00e9vrier|mars|avril|mai|juin|juillet|ao\u00fbt|"
        r"septembre|octobre|novembre|d\u00e9cembre)"
        r"(?:\s+(\d{4}))?",
        text,
        re.IGNORECASE,
    )
    if m:
        day = int(m.group(1))
        month = MOIS_FR_INV.get(m.group(2).lower())
        if month:
            year = int(m.group(3)) if m.group(3) else _date.today().year
            return f"{year}-{month:02d}-{day:02d}"

    # Pattern 2: DD/MM/YYYY
    m2 = re.search(r"(\d{2})/(\d{2})/(\d{4})", text)
    if m2:
        return f"{m2.group(3)}-{m2.group(2)}-{m2.group(1)}"

    return None


def _parse_interencheres_html(html: str, base_url: str) -> list[AuctionLot]:
    """Parse Interencheres sale listing pages.

    The listing pages at /ventes-aux-encheres/{category} show sale cards.
    Each card typically contains:
      - Sale/auction house title
      - Date of sale
      - Location (city)
      - Link to the sale detail page

    The parser tries several selector strategies in order, since the exact
    DOM structure may evolve. It logs what it found for debugging.
    """
    soup = BeautifulSoup(html, "html.parser")
    lots: list[AuctionLot] = []
    seen_urls: set[str] = set()

    # Strategy 1: Known Interencheres card selectors (most specific first)
    card_selectors = [
        "div.sale-card",
        "div.vente-card",
        "a.sale-card",
        "a.vente-card",
        "[data-testid*='sale']",
        "[class*='SaleCard']",
        "[class*='sale-card']",
        "[class*='vente-card']",
        "div.card[class*='sale']",
        "article.sale",
    ]

    cards: list[Tag] = []
    matched_selector = None
    for selector in card_selectors:
        found = soup.select(selector)
        if found:
            cards = found
            matched_selector = selector
            break

    # Strategy 2: Broader heuristic — look for repeated link-bearing containers
    # that point to /vente/ or /salle/ paths
    if not cards:
        for container_tag in ["div", "article", "li", "a"]:
            candidates = soup.find_all(container_tag)
            sale_cards = []
            for el in candidates:
                links = el.find_all("a", href=True) if container_tag != "a" else [el]
                for link in links:
                    href = link.get("href", "")
                    if re.search(r"/vente/|/salle/|/catalogue/", href):
                        sale_cards.append(el)
                        break
            if len(sale_cards) >= 3:
                cards = sale_cards
                matched_selector = f"<{container_tag}> with /vente/ links"
                break

    if cards:
        logger.info(
            "Interencheres parser: found %d cards via selector '%s'",
            len(cards),
            matched_selector,
        )
    else:
        logger.debug("Interencheres parser: no cards found with specific selectors")

    for i, card in enumerate(cards[:30]):
        try:
            lot = _extract_lot_from_card(card, i, base_url, seen_urls)
            if lot:
                lots.append(lot)
        except Exception as exc:
            logger.debug("Interencheres card %d parse error: %s", i, exc)
            continue

    return lots


def _extract_lot_from_card(
    card: Tag, index: int, base_url: str, seen_urls: set[str]
) -> Optional[AuctionLot]:
    """Extract an AuctionLot from a single sale card element."""
    # Title: try heading elements first, then any prominent text
    title_el = card.select_one(
        "h2, h3, h4, [class*='title'], [class*='Title'], [class*='name']"
    )
    title = title_el.get_text(strip=True) if title_el else ""

    # If no heading, try the first link text or the card's direct text
    if not title:
        link_el = card.select_one("a[href]")
        if link_el:
            title = link_el.get_text(strip=True)
    if not title or len(title) < 5:
        return None

    # Link
    link_el = card.select_one("a[href]")
    if card.name == "a" and card.get("href"):
        link_el = card
    source_url = ""
    if link_el and link_el.get("href"):
        href = link_el["href"]
        if href.startswith("http"):
            source_url = href
        elif href.startswith("/"):
            source_url = f"{base_url.rstrip('/')}{href}"
        else:
            source_url = f"{base_url.rstrip('/')}/{href}"

    # Deduplicate by URL
    if source_url and source_url in seen_urls:
        return None
    if source_url:
        seen_urls.add(source_url)

    # Date
    auction_date = None
    date_el = card.select_one("[class*='date'], [class*='Date'], time")
    if date_el:
        date_text = date_el.get("datetime", "") or date_el.get_text(strip=True)
        auction_date = _parse_interencheres_date(date_text)
    if not auction_date:
        # Try scanning all text in the card for a date
        card_text = card.get_text(" ", strip=True)
        auction_date = _parse_interencheres_date(card_text)

    # Location
    location = None
    loc_el = card.select_one(
        "[class*='location'], [class*='Location'], [class*='city'], [class*='lieu']"
    )
    if loc_el:
        location = loc_el.get_text(strip=True)

    # Description: combine all visible text excluding title
    desc_el = card.select_one(
        "[class*='desc'], [class*='Desc'], [class*='detail'], p"
    )
    description = desc_el.get_text(strip=True) if desc_el else ""
    if not description:
        description = title

    lot_id = f"IE-{index + 1:04d}"

    return AuctionLot(
        lot_id=lot_id,
        title=title[:300],
        description=description[:1000],
        location=location,
        auction_date=auction_date,
        source_url=source_url,
        source_site="interencheres",
    )


async def scrape_interencheres(
    config: dict, headers: dict, timeout: int = 30
) -> list[AuctionLot]:
    """Scrape Interencheres auction listings using Playwright headless browser.

    Uses Chromium with stealth-like settings to bypass Cloudflare WAF.
    Gracefully degrades to empty list if Playwright is not installed.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.warning(
            "playwright not installed — Interencheres scraper disabled. "
            "Install with: pip install playwright && python -m playwright install chromium"
        )
        return []

    base_url = config.get("base_url", "https://www.interencheres.com")
    categories = config.get("categories", ["art-objets"])
    lots: list[AuctionLot] = []

    pw = None
    browser = None
    try:
        pw = await async_playwright().start()
        try:
            browser = await pw.chromium.launch(headless=True)
        except Exception as exc:
            logger.warning(
                "Playwright browser launch failed (browsers not installed?): %s. "
                "Run: python -m playwright install chromium",
                exc,
            )
            return []

        context = await browser.new_context(
            viewport=_VIEWPORT,
            user_agent=_STEALTH_UA,
            locale="fr-FR",
            timezone_id="Europe/Paris",
            java_script_enabled=True,
            extra_http_headers={
                "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.5",
                "Accept": (
                    "text/html,application/xhtml+xml,application/xml;"
                    "q=0.9,image/webp,*/*;q=0.8"
                ),
            },
        )

        try:
            for cat in categories[:3]:
                url = f"{base_url}/ventes-aux-encheres/{cat}"
                try:
                    page = await context.new_page()
                    try:
                        parsed = await _scrape_category_page(
                            page, url, base_url, cat, timeout
                        )
                        lots.extend(parsed)
                    finally:
                        await page.close()
                except Exception as exc:
                    logger.warning("Interencheres %s failed: %s", cat, exc)

                # Rate limiting between categories
                await asyncio.sleep(1.5)
        finally:
            await context.close()
    except Exception as exc:
        logger.error("Interencheres scraper unexpected error: %s", exc)
    finally:
        if browser:
            await browser.close()
        if pw:
            await pw.stop()

    logger.info("Interencheres total: %d lots scraped", len(lots))
    return lots


async def _scrape_category_page(
    page, url: str, base_url: str, category: str, timeout: int
) -> list[AuctionLot]:
    """Navigate to a category page, wait for CF challenge, extract lots."""
    timeout_ms = timeout * 1000

    logger.info("Interencheres: loading %s", url)

    # Navigate and wait for the page to be fully loaded (network idle)
    response = await page.goto(url, wait_until="networkidle", timeout=timeout_ms)

    if response and response.status >= 400:
        logger.warning(
            "Interencheres %s returned HTTP %d", category, response.status
        )
        return []

    # Wait for Cloudflare challenge to resolve — look for real content
    # Cloudflare typically shows a challenge page first, then redirects
    # We wait for either the body to contain sale content or for a known element
    content_selectors = [
        "[class*='sale']",
        "[class*='vente']",
        "[class*='card']",
        "article",
        "main",
        "#content",
        "#app",
    ]

    content_ready = False
    for selector in content_selectors:
        try:
            await page.wait_for_selector(selector, timeout=5000)
            content_ready = True
            logger.debug("Interencheres: content ready via selector '%s'", selector)
            break
        except Exception:
            continue

    if not content_ready:
        # Last resort: just wait a bit more for any JS to finish
        logger.debug("Interencheres: no content selector matched, waiting 3s fallback")
        await page.wait_for_timeout(3000)

    html = await page.content()

    # Check if we're stuck on a Cloudflare challenge page
    if _is_cloudflare_challenge(html):
        logger.warning(
            "Interencheres %s: still on Cloudflare challenge page after wait",
            category,
        )
        # One more attempt: wait longer for the challenge to resolve
        await page.wait_for_timeout(5000)
        html = await page.content()
        if _is_cloudflare_challenge(html):
            logger.warning(
                "Interencheres %s: Cloudflare challenge not resolved — skipping",
                category,
            )
            return []

    # Parse with our dedicated parser
    lots = _parse_interencheres_html(html, base_url)

    if lots:
        logger.info("Interencheres %s: %d lots (dedicated parser)", category, len(lots))
    else:
        # Fall back to generic parser
        lots = parse_html(html, "interencheres", base_url)
        if lots:
            logger.info(
                "Interencheres %s: %d lots (generic parser fallback)",
                category,
                len(lots),
            )
        else:
            logger.warning("Interencheres %s: no lots found in page", category)

    return lots


def _is_cloudflare_challenge(html: str) -> bool:
    """Detect if the HTML is a Cloudflare challenge/waiting page."""
    cf_indicators = [
        "Just a moment...",
        "Checking your browser",
        "cf-browser-verification",
        "challenge-platform",
        "_cf_chl_opt",
        "Attention Required! | Cloudflare",
        "ray ID",
    ]
    html_lower = html.lower()
    return any(indicator.lower() in html_lower for indicator in cf_indicators)
