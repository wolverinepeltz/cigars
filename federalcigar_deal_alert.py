#!/usr/bin/env python3
"""
federalcigar_deal_alert.py - email new deals from federalcigar.com.

WooCommerce store; all the logic lives in dealalerts/woocommerce.py. This
file only holds Federal Cigar's settings.

Federal Cigar shows no "was" or MSRP price, so (like Cigar Circus) a deal
is anything filed under its Deals category, or one of the brand
subcategories beneath it, at or under --max-price. It's emailed when it
first shows up, when its price drops, and when it comes back. The rest of
the catalog is read too, in case the store starts using sale prices.
Each shape and pack (single, 5 pack, box) is its own item.

    python federalcigar_deal_alert.py --dry-run
    python federalcigar_deal_alert.py --dry-run --max-pages 1      # quick test
"""

from pathlib import Path

from dealalerts.core import run
from dealalerts.woocommerce import WooCommerceStore

STORE = WooCommerceStore(
    name="Federal Cigar",
    base_url="https://federalcigar.com",
    history_file=Path(__file__).parent / "federalcigar_sent_history.json",
    defaults={"min_discount": 30, "max_price": 150},
    skip_categories={"events", "beer", "wine", "membership"},
    strip_labels=True,
    deal_categories=["deals"],
    deal_label="on the deals page",
)

if __name__ == "__main__":
    run(STORE)
