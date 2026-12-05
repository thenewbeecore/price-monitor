#!/usr/bin/env python3
"""
Fuel prices from the official Fuelo API  ->  out/fuel.json (+ out/ev.json)

IMPORTANT (licence): Fuelo's API terms (developers.fuelo.net/terms) say the Free plan is
for development/testing and that public apps may need Fuelo's WRITTEN approval. Do not
publish the output (public GitHub repo, public app) before you have that approval.

Setup:  register at developers.fuelo.net, create a key, then
        Windows:  set FUELO_API_KEY=fk_live_...        (never put the key in a public repo)
Usage:  python fuel.py fetch     # today's brand averages -> data/fuel/<date>.json (~55 requests, ~12 min)
        python fuel.py build     # all snapshots -> out/fuel.json
        python fuel.py update    # fetch + build
        python fuel.py ev        # check ev_prices.json and copy it to out/ev.json
The free plan allows 100 requests/day and 5 per minute; the script waits between requests.
Dieselor is deliberately not in BRANDS and is refused if it ever appears.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://api.fuelo.net"
ROOT = Path(__file__).parent
SNAPS = ROOT / "data" / "fuel"
OUT = ROOT / "out"
EV_SOURCE = ROOT / "ev_prices.json"

# key, unit, name_bg, name_en   (the six columns of the Fuelo price table)
FUELS = [
    ("gasoline", "L", "А95", "A95"),
    ("diesel", "L", "Дизел", "Diesel"),
    ("lpg", "L", "Автогаз", "LPG"),
    ("methane", "kg", "Метан", "Methane"),
    ("dieselplus", "L", "Дизел+", "Diesel+"),
    ("gasoline98plus", "L", "А98+", "A98+"),
]

# icon key (file name in res://icons/forcars/fuel) -> (Fuelo brand id, label)
BRANDS = {
    "eko": (1, "Eko"),
    "lukoil": (2, "Lukoil"),
    "omv": (3, "OMV"),
    "rompetrol": (4, "Rompetrol"),
    "shell": (5, "Shell"),
    "petrol": (6, "Petrol"),
    "kruiz": (18, "Круиз"),
    "ecopetrol": (219, "Еко Петрол"),
}
EXCLUDE_WORDS = ("dieselor",)
GAP_SECONDS = 12.5          # 5 requests per minute on the Free plan
_last = [0.0]


# ----------------------------------------------------------------- API ---
def api_get(path: str, params: dict = None, key: str = ""):
    """GET with rate limiting. Returns parsed JSON, or None for 404 (no data)."""
    url = API + path + (("?" + urlencode(params)) if params else "")
    for attempt in range(4):
        wait = GAP_SECONDS - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        req = Request(url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json",
                                    "User-Agent": "price-monitor/1.0"})
        try:
            with urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            if e.code == 404:
                return None
            if e.code == 429:
                pause = min(int(e.headers.get("Retry-After", "30") or 30), 120)
                print(f"[fuel] 429 rate limit - waiting {pause}s ({body[:80]})")
                time.sleep(pause + 1)
                continue
            raise SystemExit(f"[fuel] API error {e.code} for {path}: {body[:200]}")
        except URLError as e:
            print(f"[fuel] network problem ({e}) - retrying")
            time.sleep(5)
    raise SystemExit(f"[fuel] giving up on {path}")


def fetch_today(key: str, api=api_get) -> Path:
    brands = api("/v2/brands", {"country": "bg"}, key)
    names = {b["id"]: b["name"] for b in (brands or {}).get("data", [])}
    for k, (bid, label) in BRANDS.items():
        nm = names.get(bid, "?")
        if any(w in nm.lower() for w in EXCLUDE_WORDS):
            raise SystemExit(f"[fuel] brand id {bid} ({nm}) is excluded - fix BRANDS")
        print(f"[fuel] {k}: id {bid} = {nm!r}")

    snap = {"fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "national": {}, "brands": {k: {} for k in BRANDS}}
    for fuel, unit, *_ in FUELS:
        d = api("/v2/prices/average", {"country": "bg", "fuel": fuel}, key)
        if d:
            x = d["data"]
            snap["national"][fuel] = {"date": x["date"], "p": x["price"], "min": x["min"], "max": x["max"]}
    for k, (bid, label) in BRANDS.items():
        for fuel, unit, *_ in FUELS:
            d = api(f"/v2/brands/{bid}/prices/average", {"fuel": fuel}, key)
            if d:
                x = d["data"]
                snap["brands"][k][fuel] = {"date": x["date"], "p": x["price"], "min": x["min"], "max": x["max"]}
    dates = [v["date"] for v in snap["national"].values()]
    for b in snap["brands"].values():
        dates += [v["date"] for v in b.values()]
    if not dates:
        raise SystemExit("[fuel] the API returned no prices")
    day = max(dates)
    SNAPS.mkdir(parents=True, exist_ok=True)
    path = SNAPS / f"{day}.json"
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(b) for b in snap["brands"].values())
    print(f"[fuel] {day}: {len(snap['national'])} national + {n} brand prices -> {path}")
    return path


# --------------------------------------------------------------- build ---
def _pct(series: list, lag: int):
    if len(series) < 2:
        return None
    last_d, last_p = series[-1]
    target = (dt.date.fromisoformat(last_d) - dt.timedelta(days=lag)).isoformat()
    older = [s for s in series if s[0] <= target]
    if not older or older[-1][1] <= 0:
        return None
    return round((last_p / older[-1][1] - 1) * 100, 2)


def _pack(series: list, latest_row: dict) -> dict:
    return {"p": latest_row["p"], "min": latest_row.get("min"), "max": latest_row.get("max"),
            "chg_1d": _pct(series, 1), "chg_7d": _pct(series, 7), "chg_30d": _pct(series, 30),
            "series": [{"d": d, "p": p} for d, p in series[-120:]]}


def build_fuel() -> Path:
    files = sorted(SNAPS.glob("*.json"))
    if not files:
        raise SystemExit("[fuel] no snapshots - run `fetch` first")
    snaps = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in files}
    days = sorted(snaps)
    latest = days[-1]
    cur = snaps[latest]
    out = {"updated": latest, "currency": "EUR", "source": "Fuelo.net", "demo": False,
           "fuels": [{"key": k, "unit": u, "name": bg, "name_en": en} for k, u, bg, en in FUELS],
           "national": {}, "brands": {}}
    for fuel, *_ in FUELS:
        series = [(d, snaps[d]["national"][fuel]["p"]) for d in days if fuel in snaps[d].get("national", {})]
        if fuel in cur["national"]:
            out["national"][fuel] = _pack(series, cur["national"][fuel])
    for k, (bid, label) in BRANDS.items():
        prices = {}
        for fuel, *_ in FUELS:
            series = [(d, snaps[d]["brands"][k][fuel]["p"]) for d in days
                      if fuel in snaps[d].get("brands", {}).get(k, {})]
            if fuel in cur["brands"].get(k, {}):
                prices[fuel] = _pack(series, cur["brands"][k][fuel])
        out["brands"][k] = {"label": label, "prices": prices}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "fuel.json"
    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[fuel] built {path} ({len(days)} day(s), latest {latest})")
    return path


# ------------------------------------------------------------------ EV ---
def build_ev() -> Path:
    data = json.loads(EV_SOURCE.read_text(encoding="utf-8"))
    nets = data.get("networks", {})
    if not nets:
        raise SystemExit("[ev] ev_prices.json has no networks")
    for k in ("tesla", "evpoint", "shell"):
        if k in nets:
            raise SystemExit(f"[ev] '{k}' must not be in ev_prices.json")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "ev.json"
    shutil.copyfile(EV_SOURCE, path)
    print(f"[ev] {len(nets)} networks, checked {data.get('updated')} -> {path}")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fetch", "build", "update", "ev"])
    a = ap.parse_args()
    if a.cmd in ("fetch", "update"):
        key = os.environ.get("FUELO_API_KEY", "").strip()
        if not key:
            sys.exit("Set the FUELO_API_KEY environment variable first (see the top of this file).")
        fetch_today(key)
    if a.cmd in ("build", "update"):
        build_fuel()
    if a.cmd == "ev":
        build_ev()


if __name__ == "__main__":
    main()
