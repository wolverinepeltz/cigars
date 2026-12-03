#!/usr/bin/env python3
"""
deal_alert.py - the one script every store runs through.

Stores, their settings and their run times are in stores.yml.

    python deal_alert.py nhcigars --dry-run        run one store, no email
    python deal_alert.py nhcigars --dry-run --max-pages 1
    python deal_alert.py cigarking --full-catalog  store options still work
    python deal_alert.py nhcigars --help           every option for a store
    python deal_alert.py --list                    today's schedule

Used by .github/workflows/deal_alerts.yml:

    python deal_alert.py --due --claim     which stores to start now
    python deal_alert.py --plan nhcigars   the same output for a manual run
    python deal_alert.py --failed nhcigars note a failed run for a retry
"""

import json
import sys

from dealalerts import config


def job(cfg, key):
    """What the workflow needs to know to run one store."""
    s = config.store_config(cfg, key)
    return {"key": key, "name": s["name"], "timeout": s["timeout"],
            "history": s["history_file"]}


def plan(cfg, keys):
    """
    Lines for $GITHUB_OUTPUT: stores for GitHub's servers, stores for the
    home PC, and stores that have their own workflow.
    """
    groups = {"cloud": [], "home": [], "workflows": []}
    for key in keys:
        s = config.store_config(cfg, key)
        if s["platform"] == "workflow":
            groups["workflows"].append(s["workflow"])
        else:
            groups[s["runner"]].append(job(cfg, key))
    for runner in ("cloud", "home"):
        print(f"{runner}={json.dumps({'include': groups[runner]})}")
        print(f"{runner}_count={len(groups[runner])}")
    print(f"workflows={json.dumps(groups['workflows'])}")
    print(f"claimed={' '.join(keys)}")


def main(argv):
    cfg = config.load()

    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        print("Stores: " + ", ".join(cfg["stores"]))
        return
    if argv[0] == "--list":
        print(config.describe(cfg))
        return
    if argv[0] == "--due":
        now = config.now_local(cfg)
        log = config.read_log()
        keys = config.due(cfg, log, now)
        if "--claim" in argv and keys:
            config.write_log(config.claim(log, keys, now))
        print(config.describe(cfg, now), file=sys.stderr)
        print(f"\nStarting now: {', '.join(keys) or 'nothing'}", file=sys.stderr)
        plan(cfg, keys)
        return
    if argv[0] == "--plan":
        plan(cfg, argv[1:])
        return
    if argv[0] == "--failed":
        log = config.read_log()
        for key in argv[1:]:
            config.store_config(cfg, key)
            entry = log.setdefault(key, {})
            entry["failed"] = True
        config.write_log(log)
        return

    key, rest = argv[0], argv[1:]
    store_cfg = config.store_config(cfg, key)
    config.apply_env(store_cfg)
    store = config.build_store(key, store_cfg)
    from dealalerts.core import run
    run(store, [str(a) for a in store_cfg.get("args") or []] + rest)


if __name__ == "__main__":
    main(sys.argv[1:])
