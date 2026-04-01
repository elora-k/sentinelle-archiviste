"""Realistic sample data for demo mode."""

from sentinelle.core.models import AuctionLot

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
        title="Registre paroissial manuscrit — Commune de Brissac (Maine-et-Loire), 1683-1742",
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
        title="Sceaux et matrices sigillaires médiévaux — lot de 7 pièces, XIIe-XIVe siècle",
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
