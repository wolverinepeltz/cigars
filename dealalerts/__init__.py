"""
Shared building blocks for the cigar deal alerts.

    config.py       reads stores.yml: builds each store and works out the schedule
    core.py         fetching, deal rules, sent history, command line
    emailfmt.py     the email every store sends
    bigcommerce.py  stores on BigCommerce
    shopify.py      stores on Shopify
    woocommerce.py  stores on WooCommerce
    sites/          stores that need their own page reading (Smoke Inn,
                    Perfect Cigar Blend, Cigar Circus, Cigora)

Every store is an entry in stores.yml and runs through deal_alert.py; see
README.md.
"""
