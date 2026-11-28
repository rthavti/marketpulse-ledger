#!/usr/bin/env python3
"""MarketPulse ledger writer (protocol mp v1).

Usage:
  python3 tools/mp_ledger.py add <entry.json>     validate, store, rebuild index (prints stored path)
  python3 tools/mp_ledger.py find <date> [TYPE]   list stored entries for a trade date
  python3 tools/mp_ledger.py latest [TYPE]        print the newest entry (optionally of a type)
  python3 tools/mp_ledger.py evals [N]            print the last N EOD eval objects as JSON
  python3 tools/mp_ledger.py reindex              rebuild ledger/index.json from entries

The Rambo Android app and the scheduled agents read ledger/index.json and
ledger/entries/<trade_date>/<TYPE>-<HHMM>.json. Exit code 2 = validation failed.
"""
import json, os, re, sys, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRIES = os.path.join(ROOT, "ledger", "entries")
INDEX = os.path.join(ROOT, "ledger", "index.json")
TYPES = {"PREMARKET", "HOURLY", "EOD", "PREVIEW", "ALERT"}
IDX_KEYS = ["prev_close", "pred_open", "pred_close", "range_low", "range_high", "bias", "prob_up",
            "live", "live_ts_ist", "day_open", "day_high", "day_low", "actual_close", "status"]
TOP_KEYS = ["mp_version", "type", "trade_date", "run_ist", "indices", "drivers", "global", "flows",
            "agents", "messages", "guardrails", "confidence", "summary", "eval", "sources"]
UNWRAP = re.compile(r"https?://www\.google\.com/url\?q=([^&]+)")


def fail(msg):
    print("INVALID: " + msg, file=sys.stderr)
    sys.exit(2)


def unwrap(u):
    if not isinstance(u, str):
        return u
    m = UNWRAP.match(u)
    if m:
        from urllib.parse import unquote
        return unquote(m.group(1))
    return u


def validate(e):
    for k in TOP_KEYS:
        if k not in e:
            fail(f"missing top-level key '{k}'")
    if e["type"] not in TYPES:
        fail(f"type must be one of {sorted(TYPES)}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(e["trade_date"])):
        fail("trade_date must be YYYY-MM-DD")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", str(e["run_ist"])):
        fail("run_ist must be 'YYYY-MM-DD HH:MM'")
    for name in ("NIFTY", "BANKNIFTY", "SENSEX"):
        idx = e["indices"].get(name)
        if not isinstance(idx, dict):
            fail(f"indices.{name} missing")
        for k in IDX_KEYS:
            if k not in idx:
                fail(f"indices.{name}.{k} missing (use null when unknown)")
        for k in ("prev_close", "pred_open", "pred_close", "range_low", "range_high", "live",
                  "day_open", "day_high", "day_low", "actual_close"):
            v = idx[k]
            if v is not None and not isinstance(v, (int, float)):
                fail(f"indices.{name}.{k} must be a number or null")
        lo, pc, hi = idx["range_low"], idx["pred_close"], idx["range_high"]
        if None not in (lo, pc, hi) and not (lo < pc < hi):
            fail(f"G3: indices.{name} needs range_low < pred_close < range_high")
        p = idx["prob_up"]
        if p is not None and not (0 <= p <= 1):
            fail(f"indices.{name}.prob_up must be 0..1")
    c = e["confidence"]
    if not isinstance(c, (int, float)) or not (0 <= c <= 100):
        fail("confidence must be 0..100")
    if e["type"] == "EOD" and e["eval"] is not None:
        for k in ("per_index", "score", "grade", "lesson", "rolling"):
            if k not in e["eval"]:
                fail(f"eval.{k} missing")
    # normalise links that came back wrapped by Gmail
    for d in e.get("drivers") or []:
        d["source_url"] = unwrap(d.get("source_url"))
    for s in e.get("sources") or []:
        s["url"] = unwrap(s.get("url"))


def summary_row(e, path):
    n = e["indices"]["NIFTY"]
    return {
        "type": e["type"], "trade_date": e["trade_date"], "run_ist": e["run_ist"],
        "path": os.path.relpath(path, ROOT).replace(os.sep, "/"),
        "summary": e.get("summary"), "confidence": e.get("confidence"),
        "nifty_pred_close": n.get("pred_close"), "nifty_now": n.get("actual_close") if n.get("actual_close") is not None else n.get("live"),
        "grade": (e.get("eval") or {}).get("grade"), "score": (e.get("eval") or {}).get("score"),
    }


def all_entries():
    out = []
    for p in sorted(glob.glob(os.path.join(ENTRIES, "*", "*.json"))):
        with open(p) as f:
            out.append((p, json.load(f)))
    out.sort(key=lambda t: (t[1]["trade_date"], t[1]["run_ist"]))
    return out


def reindex():
    rows = [summary_row(e, p) for p, e in all_entries()]
    rows.reverse()
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    with open(INDEX, "w") as f:
        json.dump({"mp_version": "1", "count": len(rows), "entries": rows[:400]}, f, ensure_ascii=False, indent=1)


def add(path):
    with open(path) as f:
        try:
            e = json.load(f)
        except json.JSONDecodeError as ex:
            fail(f"not valid JSON: {ex}")
    validate(e)
    hhmm = e["run_ist"][-5:].replace(":", "")
    d = os.path.join(ENTRIES, e["trade_date"])
    os.makedirs(d, exist_ok=True)
    dest = os.path.join(d, f"{e['type']}-{hhmm}.json")
    with open(dest, "w") as f:
        json.dump(e, f, ensure_ascii=False, indent=1)
    reindex()
    print(os.path.relpath(dest, ROOT))


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "add":
        add(sys.argv[2])
    elif cmd == "reindex":
        reindex(); print("ok")
    elif cmd == "find":
        t = sys.argv[3] if len(sys.argv) > 3 else None
        for p, e in all_entries():
            if e["trade_date"] == sys.argv[2] and (t is None or e["type"] == t):
                print(os.path.relpath(p, ROOT))
    elif cmd == "latest":
        t = sys.argv[2] if len(sys.argv) > 2 else None
        es = [e for _, e in all_entries() if t is None or e["type"] == t]
        print(json.dumps(es[-1] if es else None, ensure_ascii=False))
    elif cmd == "evals":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
        ev = [dict(e["eval"], trade_date=e["trade_date"]) for _, e in all_entries() if e["type"] == "EOD" and e.get("eval")]
        print(json.dumps(ev[-n:], ensure_ascii=False))
    else:
        print(__doc__); sys.exit(1)


if __name__ == "__main__":
    main()
