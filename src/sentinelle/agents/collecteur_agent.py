"""Agent Collecteur — Scrapes auction sites for cultural heritage lots."""

import asyncio
import logging
import re
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from sentinelle.core.models import AuctionLot

logger = logging.getLogger(__name__)

# Realistic sample data for demo mode
DEMO_LOTS = [
    AuctionLot(
        lot_id="IE-2026-001",
        title="Tableau huile sur toile, école française XVIIIe — Paysage animé",
        description="Huile sur toile représentant un paysage de campagne animé de personnages. "
        "Cadre en bois doré d'époque Louis XV. Restaurations anciennes. "
        "Provenance: collection particulière, Bourgogne. Dimensions: 65 x 81 cm.",
        estimation_min=3000, estimation_max=5000,
        location="Dijon, Bourgogne", auction_date="2026-04-15",
        source_url="https://www.interencheres.com/lot/12345",
        source_site="interencheres",
    ),
    AuctionLot(
        lot_id="IE-2026-002",
        title="Pendule en bronze doré et marbre, époque Empire — signée Lepaute à Paris",
        description="Pendule en bronze doré ciselé et marbre blanc, mouvement signé Lepaute à Paris. "
        "Cadran émaillé à chiffres romains. Décor allégorique à l'Amour. Hauteur: 52 cm. "
        "Provenance: château de la Loire.",
        estimation_min=8000, estimation_max=12000,
        location="Tours, Val de Loire", auction_date="2026-04-20",
        source_url="https://www.interencheres.com/lot/12346",
        source_site="interencheres",
    ),
    AuctionLot(
        lot_id="DR-2026-003",
        title="Manuscrit autographe de Victor Hugo — Lettre à Juliette Drouet, 1845",
        description="Lettre autographe signée de Victor Hugo adressée à Juliette Drouet, "
        "datée du 12 mars 1845 à Paris. Deux pages in-8. Le poète évoque son travail "
        "sur Les Misérables et la vie politique sous Louis-Philippe. "
        "Provenance: collection Barthou, dispersée en 1935.",
        estimation_min=15000, estimation_max=25000,
        location="Paris, Drouot-Richelieu", auction_date="2026-05-10",
        source_url="https://www.drouot.com/lot/78901",
        source_site="drouot",
    ),
    AuctionLot(
        lot_id="IE-2026-004",
        title="Paire de fauteuils en bois doré, époque Louis XVI — estampillés Georges Jacob",
        description="Paire de fauteuils à dossier plat en bois sculpté et doré. Estampille de "
        "Georges Jacob. Garniture en tapisserie d'Aubusson à décor floral. "
        "Provenance: hôtel particulier, Faubourg Saint-Germain, Paris.",
        estimation_min=20000, estimation_max=30000,
        location="Paris, Hôtel Drouot", auction_date="2026-04-25",
        source_url="https://www.interencheres.com/lot/12347",
        source_site="interencheres",
    ),
    AuctionLot(
        lot_id="IE-2026-005",
        title="Chapiteau roman en pierre sculptée — XIIe siècle, Bourgogne",
        description="Chapiteau en pierre calcaire sculptée de feuilles d'acanthe et de motifs "
        "animaliers. Art roman, probablement Bourgogne, XIIe siècle. "
        "Provenance: ancienne abbaye cistercienne de Fontenay. H: 35 cm, L: 42 cm.",
        estimation_min=5000, estimation_max=8000,
        location="Beaune, Bourgogne", auction_date="2026-05-05",
        source_url="https://www.interencheres.com/lot/12348",
        source_site="interencheres",
    ),
    AuctionLot(
        lot_id="DR-2026-006",
        title="Plan aquarellé du Château de Chambord — attribué à Félix Duban, circa 1850",
        description="Plan aquarellé et encré du Château de Chambord, vue en élévation et coupe "
        "transversale. Attribué à l'atelier de Félix Duban, architecte restaurateur. "
        "Circa 1850. Dimensions: 48 x 65 cm. Rousseurs et pliures.",
        estimation_min=2000, estimation_max=4000,
        location="Blois, Val de Loire", auction_date="2026-05-12",
        source_url="https://www.drouot.com/lot/78902",
        source_site="drouot",
    ),
    AuctionLot(
        lot_id="IE-2026-007",
        title="Buste de femme en marbre blanc — atelier de Jean-Antoine Houdon, fin XVIIIe",
        description="Buste de femme en marbre blanc de Carrare, d'après Jean-Antoine Houdon. "
        "Représentation néoclassique, fin XVIIIe siècle. Socle en marbre veiné. "
        "H: 58 cm. Provenance: descendance de la famille Necker, Genève.",
        estimation_min=12000, estimation_max=18000,
        location="Lyon, Rhône-Alpes", auction_date="2026-05-08",
        source_url="https://www.interencheres.com/lot/12349",
        source_site="interencheres",
    ),
    AuctionLot(
        lot_id="IE-2026-008",
        title="Vue du Mont-Saint-Michel — photographie par Édouard Baldus, circa 1870",
        description="Épreuve albuminée montée sur carton, vue du Mont-Saint-Michel depuis la baie. "
        "Attribuée à Édouard Baldus, photographe des Monuments Historiques. "
        "Circa 1870. Format: 22 x 28 cm. Bon état.",
        estimation_min=1500, estimation_max=2500,
        location="Rennes, Bretagne", auction_date="2026-05-15",
        source_url="https://www.interencheres.com/lot/12350",
        source_site="interencheres",
    ),
    AuctionLot(
        lot_id="DR-2026-009",
        title="Registre paroissial manuscrit — Commune de Brissac (Maine-et-Loire), 1683–1742",
        description="Registre paroissial manuscrit relié en parchemin, couvrant les baptêmes, "
        "mariages et sépultures de la commune de Brissac (49). "
        "Provenance: fonds de la famille de Pontbriand, succession non réglée. "
        "60 feuillets, état fragile, quelques manques. Document inédit, non communiqué aux Archives.",
        estimation_min=800, estimation_max=1500,
        location="Angers, Maine-et-Loire", auction_date="2026-03-31",
        source_url="https://www.drouot.com/lot/78903",
        source_site="drouot",
    ),
    AuctionLot(
        lot_id="IE-2026-010",
        title="Sceaux et matrices sigillaires médiévaux — lot de 7 pièces, XIIe–XIVe siècle",
        description="Lot de sept matrices sigillaires en bronze et laiton, représentant des armoiries "
        "et des saints. Probablement issus de l'abbaye de Fontevraud (Maine-et-Loire). "
        "Classés Monuments Historiques par arrêté du 14 mars 1998. "
        "Provenance: ancienne collection normande, dispersée en vente privée.",
        estimation_min=4000, estimation_max=7000,
        location="Paris, Hôtel Drouot", auction_date="2026-04-08",
        source_url="https://www.interencheres.com/lot/12351",
        source_site="interencheres",
    ),
]


class Collecteur:
    """Scrape auction sites for cultural heritage lots."""

    def __init__(self, config: dict):
        self.config = config.get("collecteur", {})
        self.timeout = 30
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.1",
        }

    async def collect(self, demo: bool = True) -> list[AuctionLot]:
        """Collect lots from auction sites or demo data."""
        if demo:
            logger.info("Using demo data (8 lots)")
            return list(DEMO_LOTS)

        lots = []
        ie_config = self.config.get("interencheres", {})
        if ie_config.get("enabled", True):
            ie_lots = await self._scrape_interencheres(ie_config)
            lots.extend(ie_lots)

        dr_config = self.config.get("drouot", {})
        if dr_config.get("enabled", False):
            dr_lots = await self._scrape_drouot(dr_config)
            lots.extend(dr_lots)

        gd_config = self.config.get("gazette_drouot", {})
        if gd_config.get("enabled", False):
            gd_lots = await self._scrape_gazette_drouot(gd_config)
            lots.extend(gd_lots)

        logger.info(f"Collected {len(lots)} lots total")
        return lots

    async def _scrape_interencheres(self, config: dict) -> list[AuctionLot]:
        """Scrape Interenchères."""
        base_url = config.get("base_url", "https://www.interencheres.com")
        categories = config.get("categories", ["art-objets"])
        lots = []

        async with httpx.AsyncClient(
            timeout=self.timeout, headers=self.headers, follow_redirects=True
        ) as client:
            for cat in categories[:3]:
                url = f"{base_url}/ventes-aux-encheres/{cat}"
                try:
                    html = await self._fetch(client, url)
                    if html:
                        parsed = self._parse_html(html, "interencheres", base_url)
                        lots.extend(parsed)
                        logger.info(f"Interenchères {cat}: {len(parsed)} lots")
                except Exception as e:
                    logger.warning(f"Interenchères {cat} failed: {e}")

                await asyncio.sleep(1)  # Rate limiting

        return lots

    async def _scrape_drouot(self, config: dict) -> list[AuctionLot]:
        """Scrape Drouot — uses their SSR search page.

        Drouot redirects /recherche/lots?query=... to /en/s?query=... so we
        try the French URL first (/fr/recherche/lots), then fall back to the
        old path if needed.
        """
        keywords = config.get("keywords", [
            "tableau ancien", "manuscrit autographe", "mobilier patrimoine",
        ])
        lots = []

        async with httpx.AsyncClient(
            timeout=self.timeout, headers=self.headers, follow_redirects=True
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
                        html = await self._fetch(client, url)
                        if html:
                            break
                    except Exception:
                        continue
                try:
                    if html:
                        parsed = self._parse_drouot_html(html)
                        lots.extend(parsed)
                        logger.info(f"Drouot '{kw}': {len(parsed)} lots")
                except Exception as e:
                    logger.warning(f"Drouot '{kw}' failed: {e}")
                await asyncio.sleep(1.5)

        # Deduplicate by lot_id
        seen = set()
        unique = []
        for lot in lots:
            if lot.lot_id not in seen:
                seen.add(lot.lot_id)
                unique.append(lot)

        return unique

    async def _scrape_gazette_drouot(self, config: dict) -> list[AuctionLot]:
        """Scrape Gazette Drouot upcoming sales.

        Fetches the "ventes à venir" listing page, then for each sale fetches
        the detail page and extracts individual lots.
        """
        base_url = config.get("base_url", "https://www.gazette-drouot.com")
        max_sales = config.get("max_sales", 3)
        max_lots_per_sale = config.get("max_lots_per_sale", 50)
        lots: list[AuctionLot] = []

        async with httpx.AsyncClient(
            timeout=self.timeout, headers=self.headers, follow_redirects=True
        ) as client:
            # Step 1: Fetch the upcoming sales listing page
            listing_url = f"{base_url}/ventes-aux-encheres/a-venir"
            html = await self._fetch(client, listing_url)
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

                detail_html = await self._fetch(client, sale_url)
                if not detail_html:
                    logger.warning(f"Gazette Drouot: failed to fetch detail {sale_url}")
                    continue

                parsed = self._parse_gazette_drouot_detail(
                    detail_html, sale_title, sale_url, base_url, max_lots_per_sale
                )
                lots.extend(parsed)
                logger.info(
                    f"Gazette Drouot sale '{sale_title[:60]}': {len(parsed)} lots"
                )

        # Deduplicate by lot_id
        seen: set[str] = set()
        unique: list[AuctionLot] = []
        for lot in lots:
            if lot.lot_id not in seen:
                seen.add(lot.lot_id)
                unique.append(lot)

        logger.info(f"Gazette Drouot: {len(unique)} lots total (deduplicated)")
        return unique

    def _parse_gazette_drouot_detail(
        self,
        html: str,
        sale_title: str,
        sale_url: str,
        base_url: str,
        max_lots: int,
    ) -> list[AuctionLot]:
        """Parse a Gazette Drouot sale detail page to extract individual lots.

        Lots appear as elements with a class containing 'lot', each showing
        'Lot n°X' followed by a description.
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

                # Extract lot number from "Lot n°X" or "Lot nº X" patterns
                lot_match = re.search(r'Lot\s+n[°º]\s*(\d+)', text, re.IGNORECASE)
                if not lot_match:
                    continue

                lot_num = lot_match.group(1)
                lot_id = f"GD-{lot_num}"

                # Description is the text after the lot number pattern
                desc_start = lot_match.end()
                description = text[desc_start:].strip().lstrip(":-– ").strip()
                if not description or len(description) < 5:
                    description = text[:500]

                # Use the first line or first 200 chars as title
                title_text = description.split("\n")[0].strip()[:200]
                if not title_text or len(title_text) < 5:
                    title_text = f"Lot n°{lot_num} — {sale_title[:100]}"

                # Try to extract estimation if present
                est_min, est_max = None, None
                est_match = re.search(
                    r'(\d[\d\s.]*)\s*[-–/à]\s*(\d[\d\s.]*)\s*(?:€|EUR)',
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

    async def _fetch(self, client: httpx.AsyncClient, url: str) -> Optional[str]:
        """Fetch a URL with error handling."""
        try:
            r = await client.get(url)
            r.raise_for_status()
            return r.text
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP {e.response.status_code} for {url}")
        except Exception as e:
            logger.error(f"Fetch failed for {url}: {e}")
        return None

    # French month name → month number
    _MOIS_FR = {
        "janvier": 1, "février": 2, "mars": 3, "avril": 4,
        "mai": 5, "juin": 6, "juillet": 7, "août": 8,
        "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
    }

    def _parse_drouot_html(self, html: str) -> list[AuctionLot]:
        """Parse Drouot search results using div[id^=lot-] containers.

        Each lot has:
        - div[id="lot-{id}"] — container
        - a[href] — lot page link
        - h3 — "N° - Title, description, dimensions"
        - div.text-gray-400.mt-4 — sale date (e.g. "live27 mars | 15:30")
        - p.text-paragraph-price-xs — estimation ("6 000 - 8 000 €" or "Aucune")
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

                # Use Drouot's internal raw_id as unique lot_id (avoids lot-number collisions)
                lot_id = f"DR-{raw_id}"
                # Strip lot number prefix "699 - " or "82 - " from display title
                lot_num_match = re.match(r"^(\d+)\s*[-–]\s*", h3_text)
                title_full = h3_text[lot_num_match.end():].strip() if lot_num_match else h3_text

                # Split title (first sentence) vs description (rest)
                # The h3 often contains "Title, medium, condition, dimensions"
                # Use first comma-separated segment as title if long enough
                parts = title_full.split(",", 1)
                if len(parts) == 2 and len(parts[0]) >= 10:
                    title = parts[0].strip()
                    description = title_full  # keep full text as description
                else:
                    title = title_full[:200]
                    description = title_full

                # Date
                auction_date = None
                date_el = div.find(
                    "div",
                    class_=lambda c: c and "text-gray-400" in c and "mt-4" in c,
                )
                if date_el:
                    date_text = date_el.get_text(strip=True)
                    auction_date = self._parse_drouot_date(date_text)

                # Estimation — find <p> whose class list contains "text-paragraph-price"
                est_min, est_max = None, None
                for p in div.find_all("p"):
                    cls = " ".join(p.get("class") or [])
                    if "text-paragraph-price" in cls:
                        est_min, est_max = self._parse_estimation(
                            p.get_text(strip=True)
                        )
                        break

                lots.append(AuctionLot(
                    lot_id=lot_id,
                    title=title[:300],
                    description=description[:1000],
                    estimation_min=est_min,
                    estimation_max=est_max,
                    auction_date=auction_date,
                    source_url=url,
                    source_site="drouot",
                ))
                seen_ids.add(lot_id)

            except Exception:
                continue

        return lots

    def _parse_drouot_date(self, date_text: str) -> Optional[str]:
        """Parse Drouot date text to ISO format.

        Handles: "live27 mars | 15:30", "online Jusqu'au 29 mars | 19:05"
        """
        from datetime import date as _date
        # Extract day + month name
        m = re.search(
            r"(\d{1,2})\s+(janvier|février|mars|avril|mai|juin|juillet|août|"
            r"septembre|octobre|novembre|décembre)",
            date_text,
            re.IGNORECASE,
        )
        if not m:
            return None
        day = int(m.group(1))
        month = self._MOIS_FR.get(m.group(2).lower())
        if not month:
            return None
        year = _date.today().year
        # If the month is in the past, assume next year
        today = _date.today()
        if month < today.month or (month == today.month and day < today.day):
            year += 1
        return f"{year}-{month:02d}-{day:02d}"

    def _parse_estimation(self, price_text: str) -> tuple[Optional[float], Optional[float]]:
        """Parse French-formatted estimation string.

        Handles: "6 000 - 8 000 €", "300 €", "Aucune", ""
        French uses narrow no-break space (\\u202f) as thousands separator.
        """
        if not price_text or price_text.lower() in {"aucune", "sur demande", "nc"}:
            return None, None

        # Normalize: remove spaces, narrow-spaces, euros, non-breaking spaces
        normalized = re.sub(r"[\s\u202f\u00a0\u2009]", "", price_text)
        normalized = normalized.replace("€", "").replace("EUR", "").strip()

        # Range: "6000-8000"
        range_match = re.match(r"^([\d,.]+)[-–]([\d,.]+)$", normalized)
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

    def _parse_html(self, html: str, site: str, base_url: str) -> list[AuctionLot]:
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
