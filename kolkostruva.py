#!/usr/bin/env python3
"""
kolkostruva.bg open data  ->  small JSON files for the Godot price-monitor app.

Pipeline
    ingest : read one daily ZIP (63+ chain CSVs), reduce it to a compact
             "snapshot" (one row per category/chain/product) and store it in
             data/snapshots/YYYY-MM-DD.csv.gz
    build  : read all snapshots and write the JSON the app downloads
             (out/index.json + out/cat/<id>.json)

Usage
    python kolkostruva.py ingest --zip 2026-12-01.zip
    python kolkostruva.py ingest-dir --dir C:/path/to/zips   # many ZIPs at once
    python kolkostruva.py fetch --date 2026-12-01      # download + ingest
    python kolkostruva.py backfill --days 14           # last 14 days
    python kolkostruva.py update                       # newest day + build (cron)
    python kolkostruva.py build
"""
import argparse
import datetime as dt
import gzip
import io
import json
import re
import sys
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

from categories import CATEGORIES, FOOD_BASKET, GROUPS, group_of
from chains import CHAIN_MAP, MAX_CATEGORY

URL = "https://www.kolkostruva.bg/opendata_files/{d}.zip"
COLS = ["city", "store", "name", "code", "cat", "price", "promo"]
MIN_MATCHED = 5          # min. products present on both days to trust a % change
CURRENCY = "EUR"         # Bulgaria adopted the euro on 2026-01-01 - verify against the data

ROOT = Path(__file__).parent
DATA = ROOT / "data"
SNAPS = DATA / "snapshots"
CACHE = DATA / "cache"
OUT = ROOT / "out"


# --------------------------------------------------------------------------- #
# Reading the raw files
# --------------------------------------------------------------------------- #
def clean_chain(filename: str) -> str:
    """'Билла (Билла България ЕООД)_130007884.csv' -> 'Билла'."""
    stem = Path(filename).stem.rsplit("_", 1)[0]
    stem = re.sub(r"\s*\(.*\)\s*$", "", stem).strip()
    return stem or Path(filename).stem


def read_chain_csv(raw: bytes) -> pd.DataFrame:
    text = raw.decode("utf-8-sig", errors="replace")
    df = pd.read_csv(io.StringIO(text), dtype=str, skipinitialspace=True,
                     on_bad_lines="skip")
    if df.shape[1] < 7:
        return pd.DataFrame(columns=COLS)
    df = df.iloc[:, :7]
    df.columns = COLS
    return df


def to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", ".", regex=False).str.strip(),
                         errors="coerce")


def reduce_chain(filename: str, raw: bytes):
    """One chain file -> one row per (cat, code) with the average price over stores."""
    df = read_chain_csv(raw)
    if df.empty:
        return None
    df["cat"] = pd.to_numeric(df["cat"].astype(str).str.strip(), errors="coerce")
    df = df[df["cat"].isin(CATEGORIES.keys())].copy()      # drops '--', '.', junk codes
    df["price"] = to_num(df["price"])
    df["promo"] = to_num(df["promo"])
    df = df[df["price"] > 0]
    if df.empty:
        return None
    on_promo = df["promo"].notna() & (df["promo"] > 0) & (df["promo"] < df["price"])
    df["eff"] = df["price"].where(~on_promo, df["promo"])  # what you actually pay
    df["is_promo"] = on_promo.astype(float)
    df["cat"] = df["cat"].astype(int)
    df["code"] = df["code"].astype(str).str.strip()
    df["name"] = df["name"].astype(str).str.strip()
    g = df.groupby(["cat", "code"], as_index=False).agg(
        name=("name", "first"), price=("price", "mean"),
        eff=("eff", "mean"), promo_share=("is_promo", "mean"))
    g.insert(1, "chain", clean_chain(filename))
    return g


def ingest_zip(zip_path: Path, day: str):
    parts = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if not info.filename.lower().endswith(".csv"):
                continue
            r = reduce_chain(info.filename, z.read(info))
            if r is not None:
                parts.append(r)
    if not parts:
        raise SystemExit(f"{zip_path}: no usable CSV files")
    df = pd.concat(parts, ignore_index=True)
    # two legal entities can share a brand (e.g. ФАНТАСТИКО) -> merge
    df = df.groupby(["cat", "chain", "code"], as_index=False).agg(
        name=("name", "first"), price=("price", "mean"),
        eff=("eff", "mean"), promo_share=("promo_share", "mean"))

    SNAPS.mkdir(parents=True, exist_ok=True)
    snap = df[["cat", "chain", "code", "price", "eff", "promo_share"]].round(
        {"price": 3, "eff": 3, "promo_share": 2})
    snap.to_csv(SNAPS / f"{day}.csv.gz", index=False, compression="gzip")

    # product names are stored once, not in every daily snapshot
    names_path = DATA / "products.csv.gz"
    new = df[["chain", "code", "name"]]
    if names_path.exists():
        old = pd.read_csv(names_path, dtype=str)
        new = pd.concat([old, new]).drop_duplicates(["chain", "code"], keep="last")
    new.to_csv(names_path, index=False, compression="gzip")

    print(f"[ingest] {day}: {len(df):,} products, {df.chain.nunique()} chains, "
          f"{df.cat.nunique()} categories")


# --------------------------------------------------------------------------- #
# Downloading
# --------------------------------------------------------------------------- #
def fetch_day(day: str) -> bool:
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / f"{day}.zip"
    if not target.exists():
        req = Request(URL.format(d=day), headers={"User-Agent": "price-monitor/1.0"})
        try:
            with urlopen(req, timeout=120) as resp, open(target, "wb") as f:
                while chunk := resp.read(1 << 20):
                    f.write(chunk)
        except (HTTPError, URLError) as e:
            target.unlink(missing_ok=True)
            print(f"[fetch] {day}: not available ({e})")
            return False
    ingest_zip(target, day)
    target.unlink(missing_ok=True)      # the snapshot is all we need; save disk
    return True


# --------------------------------------------------------------------------- #
# Building the app JSON
# --------------------------------------------------------------------------- #
def load_snapshots() -> dict:
    snaps = {}
    for p in sorted(SNAPS.glob("*.csv.gz")):
        snaps[p.name.replace(".csv.gz", "")] = pd.read_csv(
            p, dtype={"code": str}, compression="gzip")
    return snaps


def lfl_change(a: pd.DataFrame, b: pd.DataFrame, cats=None):
    """Like-for-like % change between two snapshots, per category (median of
    the % change of the SAME product in the SAME chain). Also returns overall."""
    m = a.merge(b, on=["cat", "chain", "code"], suffixes=("0", "1"))
    m["pct"] = m["eff1"] / m["eff0"] - 1
    m = m[m["pct"].between(-0.9, 5)]                      # drop obvious data errors
    per_cat = {}
    for cat, g in m.groupby("cat"):
        if len(g) >= MIN_MATCHED:
            per_cat[int(cat)] = float(g["pct"].median())
    basket = m[m["cat"].isin(cats)] if cats else m
    overall = float(basket["pct"].median()) if len(basket) >= MIN_MATCHED else None
    return per_cat, overall


def closest_before(days: list, latest: str, lag: int):
    target = (dt.date.fromisoformat(latest) - dt.timedelta(days=lag)).isoformat()
    older = [d for d in days if d <= target]
    return older[-1] if older else None


def r(x, nd=2):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def build_chains(snaps: dict, days: list, latest: str, names: pd.DataFrame, nat_level: dict) -> list:
    """One file per store icon: out/chain/<key>.json with that chain's own prices."""
    (OUT / "chain").mkdir(parents=True, exist_ok=True)
    written = []
    for key, (label, members) in CHAIN_MAP.items():
        filt = {}
        for d in days:
            s = snaps[d]
            sub = s[s["chain"].isin(members) & (s["cat"] <= MAX_CATEGORY)]
            if len(sub):
                filt[d] = sub
        if latest not in filt:
            print(f"[chain] {key}: not in the latest data - skipped")
            continue
        cdays = sorted(filt)

        level = {}
        for d, s in filt.items():
            st = s.groupby("cat")["eff"].agg(["median", "count"])
            level[d] = {int(c): (r(row["median"]), int(row["count"])) for c, row in st.iterrows()}

        idx = {c: {cdays[0]: 100.0} for c in CATEGORIES if c <= MAX_CATEGORY}
        idx_all = {cdays[0]: 100.0}
        for prev, cur in zip(cdays, cdays[1:]):
            per_cat, overall = lfl_change(filt[prev], filt[cur], FOOD_BASKET)
            for c in idx:
                idx[c][cur] = idx[c][prev] * (1 + per_cat.get(c, 0.0))
            idx_all[cur] = idx_all[prev] * (1 + (overall or 0.0))

        changes = {}
        for lag in (1, 7, 30):
            base = closest_before(cdays, latest, lag)
            changes[lag] = lfl_change(filt[base], filt[latest], FOOD_BASKET) if base else ({}, None)

        last = filt[latest].merge(names, on=["chain", "code"], how="left")
        cats_out = []
        for cid in sorted(level[latest]):
            bg, en = CATEGORIES[cid]
            p, n = level[latest][cid]
            series = [dict(d=d, p=level[d][cid][0], idx=r(idx[cid][d], 3))
                      for d in cdays if cid in level[d]][-120:]
            cur = last[last["cat"] == cid]
            plausible = cur[cur["eff"] >= 0.6 * p]
            cheapest = plausible.sort_values("eff").head(5)
            ch = {f"chg_{lag}d": r(changes[lag][0][cid] * 100) if cid in changes[lag][0] else None
                  for lag in (1, 7, 30)}
            cats_out.append(dict(
                id=cid, name=bg, name_en=en, group=group_of(cid)[0], p=p, n=n,
                nat=nat_level.get(cid, {}).get("p"), **ch,
                spark=[x["p"] for x in series[-30:]], series=series,
                cheapest=[dict(name=x.name, p=r(x.eff), regular=r(x.price),
                               promo=bool(x.promo_share > 0.5)) for x in cheapest.itertuples()]))
        out = dict(
            key=key, label=label, members=members, updated=latest, currency=CURRENCY,
            basket=dict(index=[dict(d=d, idx=r(idx_all[d], 3)) for d in cdays],
                        **{f"chg_{lag}d": r(changes[lag][1] * 100) if changes[lag][1] is not None else None
                           for lag in (1, 7, 30)}),
            categories=cats_out)
        (OUT / "chain" / f"{key}.json").write_text(
            json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        written.append(key)
    print(f"[chain] wrote {len(written)} chain files")
    return written


def build():
    snaps = load_snapshots()
    if not snaps:
        raise SystemExit("no snapshots - run ingest/fetch first")
    days = sorted(snaps)
    latest = days[-1]
    names = pd.read_csv(DATA / "products.csv.gz", dtype=str)

    # --- per day / per category level statistics -------------------------------
    level = {}   # day -> {cat: dict}
    for d, s in snaps.items():
        stats = s.groupby("cat")["eff"].agg(
            median="median", p25=lambda x: x.quantile(.25),
            p75=lambda x: x.quantile(.75), n="count")
        chains = s.groupby("cat")["chain"].nunique()
        level[d] = {int(c): dict(p=r(row["median"]), lo=r(row.p25), hi=r(row.p75),
                                 n=int(row.n), n_chains=int(chains[c]))
                    for c, row in stats.iterrows()}

    # --- chained like-for-like index (starts at 100 on the first day) -----------
    idx = {c: {days[0]: 100.0} for c in CATEGORIES}
    idx_all = {days[0]: 100.0}
    for prev, cur in zip(days, days[1:]):
        per_cat, overall = lfl_change(snaps[prev], snaps[cur], FOOD_BASKET)
        for c in CATEGORIES:
            idx[c][cur] = idx[c][prev] * (1 + per_cat.get(c, 0.0))
        idx_all[cur] = idx_all[prev] * (1 + (overall or 0.0))

    # --- changes vs 1 / 7 / 30 days ago (like-for-like) --------------------------
    changes = {}   # lag -> (per_cat, overall)
    for lag in (1, 7, 30):
        base = closest_before(days, latest, lag)
        changes[lag] = lfl_change(snaps[base], snaps[latest], FOOD_BASKET) if base else ({}, None)

    # --- write per-category files -------------------------------------------------
    (OUT / "cat").mkdir(parents=True, exist_ok=True)
    last = snaps[latest].merge(names, on=["chain", "code"], how="left")
    index_cats = []
    for cid, (bg, en) in CATEGORIES.items():
        if cid not in level[latest]:
            continue
        series = [dict(d=d, p=level[d][cid]["p"], idx=r(idx[cid][d], 3))
                  for d in days if cid in level[d]]
        cur = last[last["cat"] == cid]
        by_chain = (cur.groupby("chain")["eff"].agg(["median", "count"])
                    .query("count >= 1").sort_values("median"))
        solid = by_chain[by_chain["count"] >= 3]          # 1-2 products = noisy median
        if len(solid) >= 3:
            by_chain = solid
        chain_rows = [dict(chain=c, p=r(row["median"]), n=int(row["count"]))
                      for c, row in by_chain.iterrows()]
        # ignore items far below the category median (wrong size / misclassified)
        plausible = cur[cur["eff"] >= 0.6 * level[latest][cid]["p"]]
        cheapest = plausible.sort_values("eff").head(10)[
            ["chain", "name", "eff", "price", "promo_share"]]
        gkey, gbg, gen = group_of(cid)
        ch = {f"chg_{lag}d": r(changes[lag][0][cid] * 100) if cid in changes[lag][0] else None
              for lag in (1, 7, 30)}
        detail = dict(
            id=cid, name=bg, name_en=en, group=gkey, currency=CURRENCY,
            updated=latest, **level[latest][cid], **ch, series=series,
            chains=chain_rows,
            cheapest=[dict(chain=x.chain, name=x.name, p=r(x.eff), regular=r(x.price),
                           promo=bool(x.promo_share > 0.5)) for x in cheapest.itertuples()])
        (OUT / "cat" / f"{cid}.json").write_text(
            json.dumps(detail, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        index_cats.append(dict(
            id=cid, name=bg, name_en=en, group=gkey, p=level[latest][cid]["p"],
            n=level[latest][cid]["n"], n_chains=level[latest][cid]["n_chains"],
            **ch, spark=[s["p"] for s in series[-30:]]))

    def move_size(c):
        v = c["chg_7d"] if c["chg_7d"] is not None else c["chg_1d"]
        return abs(v) if v is not None else -1

    food = [c for c in index_cats if c["id"] in FOOD_BASKET]
    movers = [c for c in sorted(food, key=move_size, reverse=True) if move_size(c) >= 0][:10]
    chain_keys = build_chains(snaps, days, latest, names, level[latest])
    index = dict(
        updated=latest, currency=CURRENCY, days=days, chain_keys=chain_keys,
        chains=int(snaps[latest]["chain"].nunique()),
        products=int(len(snaps[latest])),
        basket=dict(index=[dict(d=d, idx=r(idx_all[d], 3)) for d in days],
                    **{f"chg_{lag}d": r(changes[lag][1] * 100 if changes[lag][1] is not None else None)
                       for lag in (1, 7, 30)}),
        groups=[dict(key=k, name=bg, name_en=en) for _, _, k, bg, en in GROUPS],
        movers=[m["id"] for m in movers],
        categories=index_cats)
    (OUT / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[build] {len(days)} day(s), latest {latest}: {len(index_cats)} categories "
          f"-> {OUT}")


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("ingest"); s.add_argument("--zip", required=True); s.add_argument("--date")
    s = sub.add_parser("ingest-dir", help="ingest every YYYY-MM-DD.zip in a folder, then build")
    s.add_argument("--dir", required=True)
    s = sub.add_parser("fetch"); s.add_argument("--date", required=True)
    s = sub.add_parser("backfill"); s.add_argument("--days", type=int, default=14)
    sub.add_parser("update")
    sub.add_parser("build")
    a = ap.parse_args()

    if a.cmd == "ingest":
        day = a.date or (re.search(r"\d{4}-\d{2}-\d{2}", a.zip) or [None])[0]
        if not day:
            sys.exit("Cannot guess the date from the file name; pass --date YYYY-MM-DD")
        ingest_zip(Path(a.zip), day)
    elif a.cmd == "ingest-dir":
        zips = sorted(Path(a.dir).glob("*.zip"))
        if not zips:
            sys.exit(f"No .zip files found in {a.dir}")
        for z in zips:
            m = re.search(r"\d{4}-\d{2}-\d{2}", z.name)
            if not m:
                print(f"[skip] {z.name}: no date (YYYY-MM-DD) in the file name")
                continue
            ingest_zip(z, m.group(0))
        build()
    elif a.cmd == "fetch":
        fetch_day(a.date)
    elif a.cmd == "backfill":
        today = dt.date.today()
        for i in range(a.days, -1, -1):
            d = (today - dt.timedelta(days=i)).isoformat()
            if not (SNAPS / f"{d}.csv.gz").exists():
                fetch_day(d)
        build()
    elif a.cmd == "update":
        today = dt.date.today()
        for i in (0, 1, 2):         # the newest archive is usually yesterday's
            d = (today - dt.timedelta(days=i)).isoformat()
            if (SNAPS / f"{d}.csv.gz").exists() or fetch_day(d):
                break
        build()
    elif a.cmd == "build":
        build()


if __name__ == "__main__":
    main()
