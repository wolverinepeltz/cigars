"""
WooCommerce stores: Cigar Country, NH Cigars, Oaks Cigar, Cigars Daily,
Thor's Cigar Vault, Fox Cigar, Cigar Outlet, Oxford Cigar Company, Federal
Cigar.

WooCommerce sites publish their catalog through the public Store API (the
same feed the site's own cart and product blocks use):

    /wp-json/wc/store/v1/products?type=simple&per_page=100&page=N
    /wp-json/wc/store/v1/products?type=variation&per_page=100&page=N

Each entry carries exact prices in cents:
    prices.price          what the store charges now
    prices.regular_price  the price it's marked down from
    is_in_stock           in stock or not
Nothing is parsed out of page text, so theme changes can't break it.

Simple products are one item each. Products that come in several sizes
(single, 5-pack, box) are "variable": each size is a separate "variation"
with its own price and stock, read from the variation listing, and its
link opens the product page with that size picked. The variable products
themselves are read only for their categories, so accessories can be left
out.

A store that shows no "was" price can name its deal categories instead
(deal_categories): everything filed under them, or under their
subcategories, counts as a deal at --max-price or less. The category tree
comes from /wp-json/wc/store/v1/products/categories.
"""

import html
import re
import time

from .core import discount, fetch

API = "/wp-json/wc/store/v1/products"
PAGE_SIZE = 100  # the Store API's maximum

# Category slugs (or words in them) that are never cigars.
SKIP_CATEGORY_WORDS = {
    "accessories", "accessory", "humidor", "humidors", "lighter", "lighters",
    "cutter", "cutters", "ashtray", "ashtrays", "apparel", "nicotine",
    "pouches", "pipe", "pipes", "gift-card", "gift-cards", "merchandise",
}
NON_CIGAR_NAME_RE = re.compile(
    r"\b(humidors?|lighters?|cutters?|ashtrays?|travel case|cigar case|"
    r"nicotine|pouches|gift card|boveda|hygrometer|pipe tobacco|t-shirt)\b",
    re.I)
# "Pack Size: Box of 25" -> "Box of 25"; "Flavor: Mint, Strength: 4mg" -> as is.
LABEL_RE = re.compile(r"^[^:,]{1,30}:\s*")


def clean(text):
    """Decode HTML entities (&#8243; -> ″) and squeeze spaces."""
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def cents(prices, key):
    """Store API prices are strings in the currency's minor unit ("4795")."""
    raw = (prices or {}).get(key)
    if raw in (None, ""):
        return None
    try:
        return int(raw) / 10 ** int(prices.get("currency_minor_unit", 2))
    except (TypeError, ValueError):
        return None


def size_label(variation_text, strip_labels=False):
    """
    The variation's option, without the attribute name in front. With two
    or more options ("Shape/Size: Toro, Pack: 5 Pack") the names are kept,
    unless strip_labels is set and every part has one ("Toro, 5 Pack").
    """
    text = clean(variation_text)
    if text.count(":") == 1:
        return LABEL_RE.sub("", text)
    if strip_labels and text.count(":") > 1:
        parts = [part.strip() for part in text.split(", ")]
        if all(LABEL_RE.match(part) for part in parts):
            return ", ".join(LABEL_RE.sub("", part) for part in parts)
    return text


def attribute_terms(product, names):
    """
    Values of the named attributes ("Size" -> "6 x 52"), in the order asked
    for. Attributes that pick a variation are left out: on a parent they
    list every size, and the variation's own label already has the one.
    """
    wanted = [n.lower() for n in names]
    found = {}
    for attr in product.get("attributes") or []:
        name = clean(attr.get("name")).lower()
        if name not in wanted or attr.get("has_variations"):
            continue
        terms = [clean(t.get("name")) for t in attr.get("terms") or []]
        terms = [t for t in terms if t and t.lower() not in ("varies", "n/a")]
        if len(terms) == 1:
            found[name] = terms[0]
    return [found[n] for n in wanted if n in found]


def category_slugs(product):
    return [c.get("slug", "") for c in product.get("categories") or []]


def category_ids(product):
    return {c.get("id") for c in product.get("categories") or []}


def is_accessory(slugs, skip_words=SKIP_CATEGORY_WORDS):
    for slug in slugs:
        words = set(slug.lower().split("-"))
        if slug.lower() in skip_words or words & skip_words:
            return True
    return False


BRAND_SUFFIX_RE = re.compile(r"\s+cigars?(\s+co(mpany)?\.?)?$", re.I)


def brand_of(product, name=None):
    """
    The product's brand. Some stores file a product under its maker and its
    line ("Aging Room" and "Quattro Nicaragua", listed A to Z) or name the
    brand "AJ Fernandez Cigars"; the one the product name starts with is
    the maker. Failing that, the first brand listed.
    """
    brands = [clean(b.get("name")) for b in product.get("brands") or []]
    brands = [b for b in brands if b]
    if not brands:
        return None
    title = clean(name or product.get("name")).lower() + " "
    fits = []
    for b in brands:
        for form in (b, BRAND_SUFFIX_RE.sub("", b)):
            if form and title.startswith(form.lower() + " "):
                fits.append(form)
    return max(fits, key=len) if fits else brands[0]


def to_item(product, ref_label, brand=None, size=None, listed_deal=None):
    """One item from a simple product or a variation; None if unpriced."""
    prices = product.get("prices") or {}
    price = cents(prices, "price")
    if price is None or price <= 0:
        return None
    regular = cents(prices, "regular_price")
    ref = regular if regular and regular > price else None
    item = {
        "name": clean(product.get("name")),
        "brand": brand_of(product) or brand,
        "size": size_label(product.get("variation")) if size is None else size,
        "price": price,
        "ref": ref,
        "ref_label": ref_label,
        "discount_pct": discount(price, ref),
        "in_stock": bool(product.get("is_in_stock")) and product.get("is_purchasable", True),
        "url": product.get("permalink") or "",
        "product_id": product.get("id"),
    }
    if listed_deal:
        item["listed_deal"] = listed_deal
    return item


class WooCommerceStore:
    """
    name          shown in logs and email
    base_url      e.g. "https://nhcigars.com"
    history_file  Path to history/<store>_sent_history.json
    defaults      default CLI values, e.g. {"min_discount": 30}
    ref_label     what to call regular_price in the email: "was" (the
                  store's own regular price) or "MSRP"
    skip_categories  extra words in category slugs that mean "not a cigar"
                  at this store, e.g. {"swag", "coffee"}
    skip_names    extra whole words in product names that mean the same,
                  e.g. {"hat", "mug"}, for swag filed under a cigar brand
    size_attributes  product attributes added to the size label, e.g.
                  ("Size", "Cigar Count") for a store that keeps the
                  dimensions and pack count there instead of in the name
    strip_labels  True to drop the option names from sizes with several
                  options ("Shape/Size: Toro, Pack: 5 Pack" -> "Toro, 5 Pack")
    deal_categories  category slugs where everything listed is a deal,
                  for stores with no "was" price; subcategories count too
    deal_label    what the email says for those ("on the deals page")
    """

    def __init__(self, name, base_url, history_file, defaults=None, ref_label="was",
                 skip_categories=(), skip_names=(), size_attributes=(),
                 strip_labels=False,
                 deal_categories=(), deal_label="on the deals page"):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.history_file = history_file
        self.defaults = defaults or {}
        self.ref_label = ref_label
        self.skip_words = SKIP_CATEGORY_WORDS | {w.lower() for w in skip_categories}
        self.skip_names = {w.lower() for w in skip_names}
        self.size_attributes = tuple(size_attributes)
        self.strip_labels = strip_labels
        self.deal_categories = {c.lower() for c in deal_categories}
        self.deal_label = deal_label

    def deal_category_ids(self, session, delay):
        """Ids of the deal categories and everything filed beneath them."""
        if not self.deal_categories:
            return set()
        cats, page = [], 1
        while True:
            print(f"Reading categories, page {page}")
            resp = fetch(f"{self.base_url}{API}/categories", session,
                         params={"per_page": PAGE_SIZE, "page": page},
                         accept="application/json")
            try:
                batch = resp.json() if resp is not None else None
            except ValueError:
                batch = None
            if not isinstance(batch, list) or not batch:
                break
            cats.extend(batch)
            if len(batch) < PAGE_SIZE:
                break
            page += 1
            time.sleep(delay)
        ids = {c.get("id") for c in cats
               if (c.get("slug") or "").lower() in self.deal_categories}
        if not ids:
            print(f"  deal categories not found: {', '.join(sorted(self.deal_categories))}")
        grew = True
        while grew:  # children, grandchildren, ...
            more = {c.get("id") for c in cats if c.get("parent") in ids} - ids
            grew = bool(more)
            ids |= more
        return ids

    def not_a_cigar(self, name, slugs):
        return bool(is_accessory(slugs, self.skip_words)
                    or NON_CIGAR_NAME_RE.search(name)
                    or self.skip_names & set(re.findall(r"[a-z']+", name.lower())))

    def size_of(self, product, parent=None):
        """The variation's label plus any size_attributes not already in it."""
        label = size_label(product.get("variation"), self.strip_labels)
        for extra in attribute_terms(parent or product, self.size_attributes):
            if extra.lower() not in label.lower():
                label = f"{label}, {extra}" if label else extra
        return label

    def listing(self, session, kind, max_pages, delay):
        """Every product of one type ("simple", "variable", "variation")."""
        page = 1
        while max_pages is None or page <= max_pages:
            url = f"{self.base_url}{API}"
            params = {"type": kind, "per_page": PAGE_SIZE, "page": page}
            print(f"Reading {kind} products, page {page}")
            resp = fetch(url, session, params=params, accept="application/json")
            if resp is None:
                return
            try:
                batch = resp.json()
            except ValueError:
                print("  response wasn't JSON (a bot-check page, maybe)")
                return
            if not isinstance(batch, list) or not batch:
                return
            yield from batch
            total_pages = resp.headers.get("x-wp-totalpages")
            if len(batch) < PAGE_SIZE or (total_pages and page >= int(total_pages)):
                return
            page += 1
            time.sleep(delay)

    def scan(self, session, args):
        items, skipped = [], 0
        deal_ids = self.deal_category_ids(session, args.delay)

        def listed(product):
            return self.deal_label if category_ids(product) & deal_ids else None

        for p in self.listing(session, "simple", args.max_pages, args.delay):
            if self.not_a_cigar(clean(p.get("name")), category_slugs(p)):
                skipped += 1
                continue
            item = to_item(p, self.ref_label, size=self.size_of(p),
                           listed_deal=listed(p))
            if item:
                items.append(item)
        time.sleep(args.delay)

        # Parents of the sizes: categories (to drop accessories) and brand.
        parents = {}
        for p in self.listing(session, "variable", args.max_pages, args.delay):
            parents[p.get("id")] = p
        time.sleep(args.delay)

        for v in self.listing(session, "variation", args.max_pages, args.delay):
            parent = parents.get(v.get("parent"), {})
            name = clean(v.get("name") or parent.get("name"))
            if self.not_a_cigar(name, category_slugs(parent)):
                skipped += 1
                continue
            item = to_item(v, self.ref_label, brand=brand_of(parent, name),
                           size=self.size_of(v, parent),
                           listed_deal=listed(parent))
            if item:
                items.append(item)

        if skipped:
            print(f"  skipped {skipped} accessory/non-cigar item(s)")
        return items, len(items)
