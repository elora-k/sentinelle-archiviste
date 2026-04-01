"""Deduplication utilities for auction lots."""

from sentinelle.core.models import AuctionLot


def deduplicate_lots(lots: list[AuctionLot]) -> list[AuctionLot]:
    """Remove duplicate lots by lot_id, preserving insertion order."""
    seen: set[str] = set()
    unique: list[AuctionLot] = []
    for lot in lots:
        if lot.lot_id not in seen:
            seen.add(lot.lot_id)
            unique.append(lot)
    return unique
