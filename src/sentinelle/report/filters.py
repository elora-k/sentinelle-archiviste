"""Custom Jinja2 filters for report templates."""

from sentinelle.core.constants import URGENCY_STYLES
from sentinelle.core.formatting import currency_fr, date_fr, esc


def urgency_badge_html(lot) -> str:
    """Return an HTML span badge for a lot's urgency level."""
    if lot.urgency_level is None or lot.days_until_sale is None:
        return "\u2014"
    style = URGENCY_STYLES.get(lot.urgency_level)
    if not style:
        return "\u2014"
    days = lot.days_until_sale
    text = f"{days}j" if days >= 0 else f"{abs(days)}j"
    return (
        f'<span style="background:{style["color"]};color:#fff;padding:2px 7px;'
        f'border-radius:4px;font-size:0.82em;white-space:nowrap;">'
        f'{style["icon"]} {text}</span>'
    )


# All filters to register on the Jinja2 environment
TEMPLATE_FILTERS = {
    "date_fr": date_fr,
    "esc": esc,
    "currency_fr": currency_fr,
    "urgency_badge_html": urgency_badge_html,
}
