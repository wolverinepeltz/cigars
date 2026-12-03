#!/usr/bin/env python3
"""
cigaroutlet_deal_alert.py - email new deals from cigaroutlet.com.

WooCommerce store; all the logic lives in dealalerts/woocommerce.py. This
file only holds Cigar Outlet's settings. The whole store is priced at about
half of MSRP, so nearly everything in stock at or under --max-price
qualifies; the first run emails all of it, later runs only what's new,
cheaper or back. Most products are one box size, kept as a single
variation ("Cigar Count: 10ct Box"); the dimensions come from the product's
"Size" attribute. Products are filed under both maker and line ("Aging
Room", "Quattro Nicaragua"); the one the name starts with is the brand.

    python cigaroutlet_deal_alert.py --dry-run
    python cigaroutlet_deal_alert.py --dry-run --max-pages 1      # quick test
"""

from pathlib import Path

from dealalerts.core import run
from dealalerts.woocommerce import WooCommerceStore

STORE = WooCommerceStore(
    name="Cigar Outlet",
    base_url="https://cigaroutlet.com",
    history_file=Path(__file__).parent / "cigaroutlet_sent_history.json",
    defaults={"min_discount": 30, "max_price": 150},
    ref_label="MSRP",
    size_attributes=("Cigar Count", "Quantity", "Size"),
)

if __name__ == "__main__":
    run(STORE)
