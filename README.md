# cigars

Daily cigar deal alerts. Every store is an entry in `stores.yml`. One
script (`deal_alert.py`) reads a store, emails its deals and saves what it
sent in `history/<store>_sent_history.json`. One workflow
(`.github/workflows/deal_alerts.yml`) runs each store once a day.

    python deal_alert.py --list                today's run times
    python deal_alert.py nhcigars --dry-run    try a store without emailing

## Layout

| Where | What |
|---|---|
| `deal_alert.py` | The one script every store runs through |
| `stores.yml` | Every store's settings and the daily schedule window |
| `deal_blacklist.txt` | Deals never to email, from any store |
| `dealalerts/` | Shared code: config, fetching, rules, email, the three platform readers |
| `dealalerts/sites/` | Page reading for stores on a platform with no shared reader |
| `history/` | What each store last emailed, plus `run_log.json` (which stores ran today) |
| `hilands/` | Hiland's own crawler, its `config.yml`, package list and `data/` snapshots |
| `cigarplace/` | Cigar Place's own scraper |
| `archive/` | Retired code (Smoking Hub, an old probe) |
| `.github/workflows/` | `deal_alerts.yml` runs everything and starts the Hiland's and Cigar Place workflows |

## stores.yml

Each store's entry holds everything specific to it: name, platform, site
address, deal rules, what to scan, what to skip, where it runs and how long
it may take. `defaults` at the top applies to every store that doesn't set
its own. The settings are listed at the top of `dealalerts/config.py`.

    nhcigars:
      name: NH Cigars
      platform: woocommerce
      base_url: https://nhcigars.com

| `platform` | Meaning |
|---|---|
| `shopify`, `bigcommerce`, `woocommerce` | Read entirely from settings by the shared module |
| `custom` | Page reading lives in `dealalerts/sites/<module>.py`; rules and timing still come from `stores.yml` |
| `workflow` | Has its own script and workflow file (Hiland's, Cigar Place); only its run time comes from `stores.yml` |

## When each store runs

`schedule` in `stores.yml` gives a window (7 AM to 7 PM Denver time).
Enabled stores are spaced evenly across it in the order they are listed, so
the order in the file is the schedule: with 23 stores, one about every 31
minutes. Add, remove or reorder stores and the times adjust. A store can
pin its time with `run_at: "HH:MM"`; `--list` flags one that lands within
15 minutes of another. Times are Denver time and don't shift in summer.

GitHub only reads run times from a workflow file, so `deal_alerts.yml`
wakes every 15 minutes and asks `deal_alert.py --due` which stores'
times have passed without a run today. It records them in
`history/run_log.json`
and runs them. Most wake-ups find nothing and end in seconds. A store
therefore starts up to 15 minutes after its time (more when GitHub is slow).

- If wake-ups are missed, the overdue stores catch up at most two per
  wake-up (`max_per_wakeup`), plus one on the home PC.
- A run that fails is tried once more at the next wake-up.
- `enabled: false` takes a store off the schedule. It can still be run by hand.
- To run a store by hand: Actions tab > Deal alerts > Run workflow, and type
  its key (`nhcigars`). Options such as `--dry-run` go in the second box.

## When a deal is emailed

For the stores on the shared code, a qualifying deal is emailed when it is:

| Tag in the email | Meaning |
|---|---|
| `NEW` | never emailed before |
| `↓ $8.68` | cheaper than the last email said, by that much |
| `↑ from 30%` | same price, but at least 1 point more off (MSRP/was went up) |
| `back` | it stopped qualifying (sold out, price rose, left the deals page) and now qualifies again |

Discounts shrinking or prices rising are never emailed (Hiland's is the
exception: it reports any discount change, tagged `↓ from X%` when it fell).

## The email

Every store sends the same HTML email (with a plain-text copy), built in
`dealalerts/emailfmt.py`:

- Subject: `Cigar King: 4 deals (2 new, 1 back, 1 price drop, 30-50% off)`
- Discount bands (80%+, 70-79%, ... 30-39%), then "On clearance"
- Within a band: brands A to Z, then each cigar line A to Z with its % range,
  then its vitolas, cheapest first. A cigar sits in the band of its best
  vitola, so all its sizes stay together.
- Each vitola is two lines, and the row is the link:
  `[tag] size, pack count, rating` and
  `price, was/MSRP price, % off, price per cigar`
- Prices over $125 are red. Where a store gives only "save X%", the list
  price is worked out and shown as "about $X list".

Brand, cigar line and vitola are read from the product name
(`parse_name()`); a store that knows the brand passes it as `brand`.
Details a store doesn't have (rating, pack count) are simply left out.

Each history entry looks like `{"price": 89.95, "discount": 40.0, "active": true}`.
If a run reads less than half as many items as the last one (a page failed
or the site blocked part of the run), nothing is marked inactive, so a bad
run can't cause a wave of false "back" emails. Older history files load as
they are and are upgraded on the next save.

## Blacklist

`deal_blacklist.txt` lists deals never to email, from any store: one word
or phrase per line (a brand, a cigar line, a kind of product like
`sampler`, or a product link). A deal is skipped when its name, brand or
size contains the entry as whole words; capitals and accents don't
matter. Each run's log shows what it skipped.

## Shared components (`dealalerts/`)

| File | What it does |
|---|---|
| `config.py` | Reads `stores.yml`: builds each store and works out the schedule |
| `core.py` | Fetching with retries, deal rules, sent history, command-line options |
| `emailfmt.py` | The email every store sends (layout above) |
| `blacklist.py` | Reads `deal_blacklist.txt` and skips matching deals |
| `browser.py` | Last-resort fetching through real Chrome, for sites behind Cloudflare's "Just a moment..." check |
| `bigcommerce.py` | Reads product tiles from BigCommerce stores and finds their deal pages |
| `shopify.py` | Reads the product feed from Shopify stores |
| `woocommerce.py` | Reads the Store API feed from WooCommerce stores; can treat a store's deal categories as deals |

| Store | Key in `stores.yml` | Platform | Page reading |
|---|---|---|---|
| Cigar King | `cigarking` | BigCommerce | shared |
| Cigars N Cigars | `cigarsncigars` | BigCommerce | shared |
| Corona Cigar | `coronacigar` | BigCommerce | shared |
| GT Cigars | `gtcigars` | Shopify | shared |
| Cigars Boston | `cigarsboston` | Shopify | shared (brand from product tags) |
| TC Cigar | `tccigar` | Shopify | shared |
| Cigar Federation | `cigarfederation` | Shopify | shared |
| Cigars Direct | `cigarsdirect` | Shopify | shared |
| iHeartCigars | `iheartcigars` | Shopify | shared |
| Mr. Bundles | `mrbundles` | Shopify | shared (brand from product tags) |
| Cigar Country | `cigarcountry` | WooCommerce | shared |
| NH Cigars | `nhcigars` | WooCommerce | shared |
| Oaks Cigar | `oakscigar` | WooCommerce | shared |
| Cigars Daily | `cigarsdaily` | WooCommerce | shared |
| Thor's Cigar Vault | `thorscigarvault` | WooCommerce | shared |
| Fox Cigar | `foxcigar` | WooCommerce | shared |
| Cigar Outlet | `cigaroutlet` | WooCommerce | shared (MSRP; size and pack from product attributes) |
| Oxford Cigar Company | `oxfordcigar` | WooCommerce | shared |
| Federal Cigar | `federalcigar` | WooCommerce | shared (Deals category, no "was" price) |
| Smoke Inn | `smokeinn` | Miva | `dealalerts/sites/smokeinn.py` |
| Perfect Cigar Blend | `pcb` | WooCommerce | `dealalerts/sites/pcb.py` |
| Cigora (disabled) | `cigora` | Salesforce Commerce | `dealalerts/sites/cigora.py` |
| Cigar Circus | `cigarcircus` | Odoo | `dealalerts/sites/cigarcircus.py` |

All of these use `core.py` for fetching, rules, history and options.
Stores on a platform with no shared module keep their page reading in a
module under `dealalerts/sites/` and plug into `core.run()` with a small
store class.

Cigar Circus shows no "was" or MSRP price, so anything in its clearance
categories at or under `--max-price` is emailed (marked `on clearance`),
along with price drops. Items elsewhere in its catalog are only emailed
if they show a struck-through price that meets the discount rules.

Federal Cigar shows no "was" or MSRP price either, so anything filed under
its Deals category (or a brand subcategory beneath it) at or under
`--max-price` is emailed, marked `on the deals page`, along with price
drops. That is the `deal_categories` setting in `dealalerts/woocommerce.py`.

Federal Cigar is set up but **off** (`enabled: false`): its site turns
automated requests away, with a bot check (HTTP 202) from GitHub's servers
and dropped connections from the home PC.

Cigar Outlet prices its whole store at about half of MSRP, so nearly
everything in stock at or under `--max-price` qualifies. Most of Oxford
Cigar Company's sale prices are about 10% off; a dozen or so items reach
`--min-discount`.

2 Guys Cigars (2guyscigars.com) has no alert: it shows a single price per
item, with no MSRP or sale price to measure a discount against.

The home-PC stores are listed far apart in `stores.yml` so they don't queue
behind each other.

Still on their own scripts, because they work differently (they send the
same email through `emailfmt.py`). Hiland's and Cigar Place are listed in
`stores.yml` for their run time only:

- `hilands/` (Hiland's): `hilands_crawl.py`, its settings in
  `hilands/config.yml`, its package list, and CSV reports in
  `hilands/data/` (not emailed). Pack-size filter; emails on any discount
  change.
- `cigarplace/` (Cigar Place): `cigarplace_scraper.py` drives a real
  browser (Playwright) and can check star ratings.
- `archive/smokinghub/scraper.py` (Smoking Hub): reads a deals blog with
  coupon codes, not a store's prices. **Archived**: it isn't in
  `stores.yml` and has no workflow. Its state files and its own domain
  blacklist sit beside it. `archive/probe.py` is a one-off Cigar Place
  page probe.

## When a site blocks GitHub

`fetch()` escalates on HTTP 403: a plain request, then Chrome's connection
fingerprint (`curl_cffi`), then a real Chrome browser (`playwright`). The
first that works is used for the rest of the run. The log's 403 line names
the blocker (e.g. `server=cloudflare cf-mitigated=challenge`). On GitHub's
servers the real-browser step needs `playwright` installed and the script
run under `xvfb-run`, which the cloud job doesn't do. A site that needs it
goes on the home PC instead (`runner: home`).

Cigora, Perfect Cigar Blend and Hiland's block GitHub's servers outright
(Cloudflare challenges even a real browser there), so they run on the home
runner. (Cigora is currently disabled: `enabled: false` in `stores.yml`.)

Perfect Cigar Blend still challenged that browser, so its `env` in
`stores.yml` sets `DEALALERTS_STEALTH=1` (drive Chrome with Patchright, which hides the
signs of automation) and `DEALALERTS_PROFILE` (keep Chrome's profile, and
Cloudflare's clearance cookie, between runs in the runner's tool folder,
`pcb-chrome-profile`). See `dealalerts/browser.py`. Any other store can
use the same two settings in its own `env`.

## Home runner

Stores with `runner: home` in `stores.yml` (Perfect Cigar Blend, Smoke Inn,
Hiland's, and Cigora when enabled) run on a Windows PC at
home, through a GitHub self-hosted runner labelled `home-cigars`. The
"home" job in `deal_alerts.yml` and Hiland's workflow say
`runs-on: [self-hosted, Windows, home-cigars]`; nothing else runs there.

One-time setup on the PC:

1. Install [Git for Windows](https://git-scm.com/download/win) (default
   options) if `git --version` in PowerShell doesn't print a version.
   Google Chrome should be installed too (it usually is); without it the
   workflow downloads Playwright's Chromium instead.
2. On GitHub: repo **Settings > Actions > Runners > New self-hosted runner**,
   choose **Windows** and **x64**.
3. Open **PowerShell as Administrator** and run the **Download** commands
   from that page (they make `C:\actions-runner`).
4. Run the **Configure** command from that page (`./config.cmd --url ...
   --token ...`) and answer:
   - runner group: press Enter
   - runner name: press Enter, or type `home-pc`
   - additional labels: type `home-cigars`
   - work folder: press Enter
   - run as a service: `Y`
   - service account: press Enter (`NT AUTHORITY\NETWORK SERVICE`)
5. Back on the Runners page the runner should show **Idle**.
6. Actions tab: run **Deal alerts** once by hand with the store key `pcb`
   and `--dry-run`, and check the log.

The PC must be on and awake when the runs are due (they wait otherwise).
Never add a `pull_request` trigger to a workflow that runs on this runner:
this repo is public, and that would let strangers' code run on the PC.

Troubleshooting:
- Run stuck on "Waiting for a runner": the runner service isn't running
  (Windows Services > "GitHub Actions Runner").
- "Set up Python" fails: an existing Python 3.12 install can block the
  installer; remove it in Apps & Features or change `python-version`.
- Remove the runner: `C:\actions-runner\config.cmd remove --token ...`
  (token from the runner's page on GitHub).

## Adding a store

1. Find the platform. View the page source: `bigcommerce.stencil` or
   `cdn11.bigcommerce.com` means BigCommerce; `cdn.shopify.com` or
   `/collections/.../products/` URLs mean Shopify.
   `wp-content` with `/product/` URLs usually means WooCommerce.
2. Copy the `stores.yml` entry of a store on the same platform and change
   its key, name, site address, and deal pages (BigCommerce) or collections
   (Shopify). Where you put it in the list decides its time of day.
3. Try it: `python deal_alert.py <key> --dry-run`, or from the Actions tab
   (Deal alerts > Run workflow, with the key and `--dry-run`).

No script or workflow is needed. If the site turns out to block GitHub's
servers, add `runner: home`.

A store on a platform with no shared module needs a module in
`dealalerts/sites/` defining `STORE`, an object with a
`scan(session, args)` method that returns its items; see
`dealalerts/sites/pcb.py` for a short example. Its entry then says
`platform: custom` and `module: <name>`. Everything else is shared. If a
second store on that platform comes along, move the page reading into a
module next to `bigcommerce.py`.

## Options every store takes

After the store key, e.g. `python deal_alert.py cigarking --dry-run`:

    --min-discount 30 --max-price 150     main rule
    --alt-min-discount 25 --alt-min-price 100 --alt-max-price 150
                                          optional second rule
    --dry-run                             find deals, don't email or save
    --max-pages 1                         quick test
