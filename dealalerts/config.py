"""
stores.yml: which stores exist, how each is read, and when each runs.

    load()                  the parsed file, with defaults filled in
    build_store(key, cfg)   the store object core.run() takes
    slots(cfg)              today's run time for every enabled store
    due(cfg, log)           stores whose time has come and haven't run today

Store settings
    name, platform          required
    enabled                 false to stop scheduled runs (manual runs still work)
    runner                  "cloud" (GitHub's servers) or "home" (the home PC)
    timeout                 minutes before the run is stopped
    run_at                  "HH:MM" to pin the time; otherwise it's spaced
    min_discount, max_price, alt_min_discount, alt_min_price, alt_max_price,
    delay                   the deal rules and the pause between requests
    args                    extra command-line options for every run
    env                     environment variables for the run; {tool_cache}
                            becomes the runner's tool folder
    history_file            defaults to history/<key>_sent_history.json
Everything else in a store's entry goes to its platform (collections,
core_categories, deal_categories, ...); see the class in dealalerts/.

Platforms
    shopify, bigcommerce, woocommerce   read entirely from settings
    custom     page reading lives in dealalerts/sites/ (module: smokeinn),
               which defines STORE; rules, timing and options come from here
    workflow   has its own script and workflow file (workflow: hilands);
               only its timing comes from here
"""

import importlib
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "stores.yml"
RUN_LOG = ROOT / "history" / "run_log.json"

# Settings the runner uses itself; the rest are passed to the platform class.
RULE_KEYS = ("min_discount", "max_price", "alt_min_discount", "alt_min_price",
             "alt_max_price", "delay")
COMMON_KEYS = set(RULE_KEYS) | {
    "name", "platform", "enabled", "runner", "timeout", "run_at", "args",
    "env", "history_file", "module", "workflow", "base_url"}
SET_KEYS = {"skip_types", "skip_categories", "skip_names"}   # written as lists in YAML
MAX_TRIES = 2   # a failed run is tried once more


def load(path=CONFIG_FILE):
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    defaults = cfg.get("defaults") or {}
    for key, store in cfg["stores"].items():
        for k, v in defaults.items():
            store.setdefault(k, v)
        store.setdefault("enabled", True)
        store.setdefault("runner", "cloud")
        store.setdefault("timeout", 30)
        store.setdefault("history_file", f"history/{key}_sent_history.json")
        if store["runner"] not in ("cloud", "home"):
            raise SystemExit(f"{key}: runner must be cloud or home")
    return cfg


def store_config(cfg, key):
    try:
        return cfg["stores"][key]
    except KeyError:
        raise SystemExit(f"No store '{key}' in {CONFIG_FILE.name}. Stores: "
                         + ", ".join(cfg["stores"]))


def apply_env(store_cfg):
    """Set the store's environment variables before anything reads them."""
    tool_cache = os.environ.get("RUNNER_TOOL_CACHE") or str(ROOT / ".tool-cache")
    for name, value in (store_cfg.get("env") or {}).items():
        os.environ[name] = str(value).replace("{tool_cache}", tool_cache)


def build_store(key, store_cfg):
    """The object core.run() takes, built from one stores.yml entry."""
    platform = store_cfg["platform"]
    history = ROOT / store_cfg["history_file"]
    rules = {k: store_cfg[k] for k in RULE_KEYS if store_cfg.get(k) is not None}

    if platform == "workflow":
        raise SystemExit(f"{store_cfg['name']} has its own script and workflow "
                         f"({store_cfg.get('workflow')}); stores.yml only sets "
                         "when it runs.")
    if platform == "custom":
        store = importlib.import_module(
            f"dealalerts.sites.{store_cfg['module']}").STORE
        store.name = store_cfg["name"]
        store.history_file = history
        store.defaults = {**getattr(store, "defaults", {}), **rules}
        return store

    options = {k: (set(v) if k in SET_KEYS else v)
               for k, v in store_cfg.items() if k not in COMMON_KEYS}
    if platform == "shopify":
        from .shopify import ShopifyStore as cls
    elif platform == "bigcommerce":
        from .bigcommerce import BigCommerceStore as cls
    elif platform == "woocommerce":
        from .woocommerce import WooCommerceStore as cls
    else:
        raise SystemExit(f"{key}: unknown platform '{platform}'")
    try:
        return cls(name=store_cfg["name"], base_url=store_cfg["base_url"],
                   history_file=history, defaults=rules, **options)
    except TypeError as e:
        raise SystemExit(f"{key}: {e} (check its settings in {CONFIG_FILE.name})")


# --------------------------------------------------------------------------
# Schedule
# --------------------------------------------------------------------------

def _minutes(hhmm):
    h, m = str(hhmm).split(":")
    return int(h) * 60 + int(m)


def slots(cfg):
    """
    {key: minutes after midnight} for every enabled store. Stores without
    run_at share the start-to-end window evenly, in the order listed, so
    the order in stores.yml is the schedule.
    """
    sched = cfg["schedule"]
    start, end = _minutes(sched["start"]), _minutes(sched["end"])
    enabled = [k for k, s in cfg["stores"].items() if s["enabled"]]
    spaced = [k for k in enabled if not cfg["stores"][k].get("run_at")]
    gap = (end - start) / max(len(spaced), 1)
    times = {k: start + i * gap for i, k in enumerate(spaced)}
    for k in enabled:
        if cfg["stores"][k].get("run_at"):
            times[k] = _minutes(cfg["stores"][k]["run_at"])
    return dict(sorted(times.items(), key=lambda kv: kv[1]))


def now_local(cfg):
    return datetime.now(ZoneInfo(cfg["schedule"]["timezone"]))


def read_log(path=RUN_LOG):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_log(log, path=RUN_LOG):
    Path(path).write_text(json.dumps(log, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")


def due(cfg, log, now=None):
    """
    Stores to start now, earliest slot first: the slot has passed and the
    store hasn't run today (or failed once and is owed a second try). At
    most max_per_wakeup cloud stores and one home store, so a backlog
    drains over a few wake-ups instead of all at once.
    """
    now = now or now_local(cfg)
    today, minute = now.strftime("%Y-%m-%d"), now.hour * 60 + now.minute
    cap = {"cloud": cfg["schedule"].get("max_per_wakeup", 2), "home": 1}
    picked = []
    for key, slot in slots(cfg).items():
        if slot > minute:
            continue
        entry = log.get(key) or {}
        if entry.get("date") == today and not (
                entry.get("failed") and entry.get("tries", 1) < MAX_TRIES):
            continue
        runner = cfg["stores"][key]["runner"]
        if cap[runner] > 0:
            cap[runner] -= 1
            picked.append(key)
    return picked


def claim(log, keys, now):
    """Record that these stores were started today."""
    today = now.strftime("%Y-%m-%d")
    for key in keys:
        entry = log.get(key) or {}
        tries = entry.get("tries", 0) + 1 if entry.get("date") == today else 1
        log[key] = {"date": today, "tries": tries, "failed": False,
                    "started": now.strftime("%H:%M")}
    return log


def describe(cfg, now=None):
    """The schedule as text, for --list and the workflow log."""
    now = now or now_local(cfg)
    log, today = read_log(), now.strftime("%Y-%m-%d")
    times = slots(cfg)
    lines = [f"Schedule for {today} ({cfg['schedule']['timezone']}), "
             f"{len(times)} stores:"]
    prev = None
    for key, slot in times.items():
        s = cfg["stores"][key]
        t = (datetime(2000, 1, 1) + timedelta(minutes=round(slot))).strftime("%H:%M")
        entry = log.get(key) or {}
        state = ""
        if entry.get("date") == today:
            state = "failed" if entry.get("failed") else f"started {entry.get('started', '')}"
        close = "  <- within 15 min of the store above" if (
            prev is not None and slot - prev < 15) else ""
        lines.append(f"  {t}  {s['name']:<22} {s['platform']:<12} {s['runner']:<6}"
                     f"{state}{close}")
        prev = slot
    off = [s["name"] for s in cfg["stores"].values() if not s["enabled"]]
    if off:
        lines.append("  off: " + ", ".join(off))
    return "\n".join(lines)
