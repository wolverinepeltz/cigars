#!/usr/bin/env python3
"""
oxfordcigar_deal_alert.py - email new deals from oxfordcigarcompany.com.

WooCommerce store; all the logic lives in dealalerts/woocommerce.py. This
file only holds Oxford Cigar Company's settings. Sale prices here are
mostly about 10% under the store's regular price ("was"), so at the usual
30% this alert is quiet until a real markdown shows up. Pipes, pipe
tobacco, coffee, swag and accessories are left out.
Each size is its own item.

    python oxfordcigar_deal_alert.py --dry-run
    python oxfordcigar_deal_alert.py --dry-run --max-pages 1      # quick test
    python oxfordcigar_deal_alert.py --dry-run --min-discount 10  # see its sale items
"""

from pathlib import Path

from dealalerts.core import run
from dealalerts.woocommerce import WooCommerceStore

STORE = WooCommerceStore(
    name="Oxford Cigar Company",
    base_url="https://oxfordcigarcompany.com",
    history_file=Path(__file__).parent / "oxfordcigar_sent_history.json",
    defaults={"min_discount": 30, "max_price": 150},
    skip_categories={"swag", "coffee", "mugs", "hats", "shirts", "membership",
                     "memberships", "humidification", "gift", "torches",
                     "cases", "boveda"},
)

if __name__ == "__main__":
    run(STORE)
