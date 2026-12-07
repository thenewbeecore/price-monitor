#!/usr/bin/env python3
"""
Fuel prices from the KARAI public API  ->  out/fuel.json   (+ out/ev.json for EV tariffs)

The ONLY fuel source is  GET https://karai.bg/api/fuel-prices  (free, no key). Their terms
(karai.bg/danni) allow it if you credit "KARAI" with a link to karai.bg. Use the API only, never
scrape their pages, call it once a day, and ask them in writing before any commercial use.
Dieselor is never used. Nothing from Fuelo is used.

Usage:  python fuel.py karai   # one request to KARAI -> data/fuel/<date>.json, then build out/fuel.json
        python fuel.py build   # rebuild out/fuel.json from the saved daily snapshots
        python fuel.py dump    # save the raw KARAI response to data/karai_raw.json and print its start
        python fuel.py ev      # check ev_prices.json and copy it to out/ev.json
"""
import argparse
import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
SNAPS = ROOT / "data" / "fuel"          # one JSON per day: YYYY-MM-DD.json
OUT = ROOT / "out"
EV_SOURCE = ROOT / "ev_prices.json"
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# key, unit, name_bg, name_en   (the four fuels KARAI publishes)
FUELS = [
    ("gasoline", "L", "А95", "A95"),
    ("diesel", "L", "Дизел", "Diesel"),
    ("lpg", "L", "Автогаз", "LPG"),
    ("methane", "kg", "Метан", "Methane"),
]

# icon key (file name in res://icons/forcars/fuel) -> label shown in the app
BRANDS = {
    "eko": "Eko",
    "lukoil": "Lukoil",
    "omv": "OMV",
    "rompetrol": "Rompetrol",
    "shell": "Shell",
    "petrol": "Petrol",
    "kruiz": "Круиз",
    "ecopetrol": "Еко Петрол",
}

# ----------------------------------------------------------- KARAI source ---
KARAI_URL = "https://karai.bg/api/fuel-prices"
FUEL_KEYS = {
    "gasoline": ("a95", "gasoline", "benzin"),
    "diesel": ("diesel", "dizel"),
    "lpg": ("lpg", "autogas", "avtogaz"),
    "methane": ("methane", "metan", "cng"),
}
ALIASES = {
    "eko": "eko", "eko gr": "eko", "еко": "eko",
    "lukoil": "lukoil", "лукойл": "lukoil",
    "omv": "omv", "омв": "omv",
    "rompetrol": "rompetrol", "ромпетрол": "rompetrol",
    "shell": "shell", "шел": "shell",
    "petrol": "petrol", "петрол": "petrol",
    "kruiz": "kruiz", "cruise": "kruiz", "круиз": "kruiz",
    "ecopetrol": "ecopetrol", "eco petrol": "ecopetrol", "еко петрол": "ecopetrol",
}


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
    elif isinstance(v, str):
        try:
            x = float(v.replace(",", ".").strip())
        except ValueError:
            return None
    elif isinstance(v, dict):
        for k in ("price", "p", "value", "avg", "average", "mean"):
            if k in v:
                return _num(v[k])
        return None
    else:
        return None
    return x if 0.3 <= x <= 6.0 else None


def _norm(x) -> str:
    return " ".join(str(x).lower().replace("-", " ").replace("_", " ").split())


def _prices_from(d) -> dict:
    out = {}
    if not isinstance(d, dict):
        return out
    for sub in (d, d.get("prices"), d.get("fuels"), d.get("price")):
        if not isinstance(sub, dict):
            continue
        for fuel, keys in FUEL_KEYS.items():
            if fuel in out:
                continue
            for k in keys:
                if k in sub:
                    v = _num(sub[k])
                    if v is not None:
                        out[fuel] = v
                        break
    return out


def _range(rng, fuel):
    if not isinstance(rng, dict):
        return None, None
    for k in FUEL_KEYS[fuel]:
        r = rng.get(k)
        if isinstance(r, dict):
            return _num(r.get("min")), _num(r.get("max"))
        if isinstance(r, (list, tuple)) and len(r) == 2:
            return _num(r[0]), _num(r[1])
    return None, None


def parse_karai(data: dict) -> dict:
    """Tolerant parser for the documented fields: averages, ranges, providers."""
    day = None
    for k in ("date", "updated", "updatedAt", "updated_at", "asOf", "as_of", "observed_at"):
        v = str(data.get(k, ""))[:10]
        if len(v) == 10 and v[4] == "-" and v[7] == "-":
            day = v
            break
    if day is None:
        day = (dt.datetime.utcnow() + dt.timedelta(hours=2)).date().isoformat()

    items = []
    provs = data.get("providers", [])
    if isinstance(provs, dict):
        for k, v in provs.items():
            items.append(([k, v.get("name") if isinstance(v, dict) else None], v))
    elif isinstance(provs, list):
        for v in provs:
            if isinstance(v, dict):
                items.append(([v.get(x) for x in ("slug", "id", "key", "name", "brand", "provider", "label", "title")], v))
    brands = {}
    for names, v in items:
        norm = [_norm(n) for n in names if n]
        if any("dieselor" in n for n in norm):
            continue                                    # Dieselor is never used
        key = next((ALIASES[n] for n in norm if n in ALIASES), None)
        pr = _prices_from(v)
        if key and pr and key not in brands:
            brands[key] = pr
    if len(brands) < 3:
        raise SystemExit(f"[karai] only {len(brands)} known brands found - run `python fuel.py dump` and "
                         "send me the start of data/fuel/karai_raw.json")

    avg = _prices_from(data.get("averages"))
    rng = data.get("ranges")
    national = {}
    for fuel in FUEL_KEYS:
        p = avg.get(fuel)
        if p is None:
            vals = [b[fuel] for b in brands.values() if fuel in b]
            if not vals:
                continue
            p = round(sum(vals) / len(vals), 2)         # fallback: simple brand average
        lo, hi = _range(rng, fuel)
        national[fuel] = {"date": day, "p": p, "min": lo if lo is not None else p, "max": hi if hi is not None else p}
    snap = {"source": "karai", "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "national": national, "brands": {k: {} for k in BRANDS}}
    for key, pr in brands.items():
        if key in snap["brands"]:
            snap["brands"][key] = {f: {"date": day, "p": p, "min": p, "max": p} for f, p in pr.items()}
    return snap



def karai_fetch_raw() -> dict:
    req = Request(KARAI_URL, headers={"Accept": "application/json", "User-Agent": "price-monitor/1.0"})
    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, ValueError) as e:
        raise SystemExit(f"[karai] could not read {KARAI_URL}: {e}")


def fetch_karai(raw: dict = None) -> Path:
    data = raw if raw is not None else karai_fetch_raw()
    snap = parse_karai(data)
    day = max(v["date"] for v in snap["national"].values())
    SNAPS.mkdir(parents=True, exist_ok=True)
    path = SNAPS / f"{day}.json"
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(b) for b in snap["brands"].values())
    print(f"[karai] {day}: {len(snap['national'])} national + {n} brand prices from "
          f"{sum(1 for b in snap['brands'].values() if b)} brands -> {path}")
    return path


def dump_karai() -> None:
    data = karai_fetch_raw()
    path = ROOT / "data" / "karai_raw.json"       # NOT in data/fuel (that folder is only daily snapshots)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path.read_text(encoding="utf-8")[:1800])
    print(f"... saved to {path}")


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


def load_snapshots() -> dict:
    """Only files named YYYY-MM-DD.json that really contain a snapshot are used."""
    snaps = {}
    for f in sorted(SNAPS.glob("*.json")):
        if not DAY_RE.match(f.stem):
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            print(f"[fuel] skipping unreadable {f.name}")
            continue
        if isinstance(d, dict) and "national" in d and "brands" in d:
            snaps[f.stem] = d
        else:
            print(f"[fuel] skipping {f.name}: not a snapshot")
    return snaps


def build_fuel() -> Path:
    snaps = load_snapshots()
    if not snaps:
        raise SystemExit("[fuel] no snapshots - run `python fuel.py karai` first")
    days = sorted(snaps)
    latest = days[-1]
    cur = snaps[latest]
    present = set(cur["national"])
    for b in cur["brands"].values():
        present |= set(b)
    out = {"updated": latest, "currency": "EUR", "demo": False,
           "source": "KARAI Fuel Index", "source_url": "https://karai.bg/fuel-prices",
           "fuels": [{"key": k, "unit": u, "name": bg, "name_en": en} for k, u, bg, en in FUELS if k in present],
           "national": {}, "brands": {}}
    for fuel, *_ in FUELS:
        series = [(d, snaps[d]["national"][fuel]["p"]) for d in days if fuel in snaps[d]["national"]]
        if fuel in cur["national"]:
            out["national"][fuel] = _pack(series, cur["national"][fuel])
    for k, label in BRANDS.items():
        prices = {}
        for fuel, *_ in FUELS:
            series = [(d, snaps[d]["brands"][k][fuel]["p"]) for d in days
                      if fuel in snaps[d]["brands"].get(k, {})]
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
    ap.add_argument("cmd", choices=["karai", "build", "dump", "ev"])
    a = ap.parse_args()
    if a.cmd == "karai":
        fetch_karai()
        build_fuel()
    elif a.cmd == "build":
        build_fuel()
    elif a.cmd == "dump":
        dump_karai()
    elif a.cmd == "ev":
        build_ev()


if __name__ == "__main__":
    main()
