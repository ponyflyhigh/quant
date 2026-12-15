#!/usr/bin/env python3
"""Holding history + overlap analysis for the 5-name CB portfolio.

Selections: double-low score, price<=140, size 0.3-5, listed>=30d,
4w momentum>=-10%, maturity>365d, ST underlying excluded, N=5, weekly.
"""
import os, sys, json, pickle
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")
CACHE = os.path.join(OUTDIR, "lab_panel.pkl")


def main():
    df = pd.read_pickle(CACHE)
    b = q.load_basic().set_index("ts_code")
    df["maturity_date"] = df["ts_code"].map(b["maturity_date"])
    df["stk_name"] = df["ts_code"].map(b["stk_short_name"])
    df["days_to_mat"] = (pd.to_datetime(df["maturity_date"], format="%Y%m%d", errors="coerce")
                         - pd.to_datetime(df["trade_date"], format="%Y%m%d", errors="coerce")).dt.days
    rules = dict(lab.BASE_RULES)
    rules.update(max_price=140, min_mom=-0.10, n_hold=5)
    dates = sorted(df["trade_date"].unique())

    name_map = b["bond_short_name"].to_dict()
    by = {d: g for d, g in df.groupby("trade_date")}
    picks = {}
    for d in dates:
        snap = by[d]
        m = q.eligible(snap, rules) & (snap["days_to_mat"] > 365) & (
            ~snap["stk_name"].astype(str).str.contains("ST", na=False))
        s = snap[m].assign(score=snap["close"] + snap["premium"] + snap["issue_size"])
        picks[d] = list(s.sort_values("score").ts_code.head(5))

    # ---- per-year unique / held weeks ----
    years = {}
    for d in dates:
        y = d[:4]
        years.setdefault(y, []).append(d)

    def year_block(y):
        ds = years[y]
        counts = {}
        for d in ds:
            for c in picks[d]:
                counts[c] = counts.get(c, 0) + 1
        top = sorted(counts.items(), key=lambda kv: -kv[1])[:12]
        return dict(weeks=len(ds), unique=len(counts),
                    top=[[c, name_map.get(c, c), n] for c, n in top],
                    end=[c for c in picks[ds[-1]]],
                    start=[c for c in picks[ds[0]]])

    blocks = {y: year_block(y) for y in years}

    # ---- overlap matrix between years (unique sets) ----
    sets = {y: {c for d in years[y] for c in picks[d]} for y in years}
    ylist = sorted(years)
    matrix = {}
    for a in ylist:
        for bb in ylist:
            inter = sets[a] & sets[bb]
            union = sets[a] | sets[bb]
            matrix[f"{a}|{bb}"] = dict(inter=len(inter), jaccard=len(inter) / len(union) if union else 0.0)

    # ---- bond-level stats ----
    stats = {}
    for d in dates:
        for rank, c in enumerate(picks[d], 1):
            st = stats.setdefault(c, dict(code=c, name=name_map.get(c, c), weeks=0,
                                          first=d, last=d, years=set(), by_year={}))
            st["weeks"] += 1
            st["last"] = d
            st["years"].add(d[:4])
            st["by_year"][d[:4]] = st["by_year"].get(d[:4], 0) + 1
    bonds = []
    for c, st in stats.items():
        st["years"] = sorted(st["years"])
        st["n_years"] = len(st["years"])
        bonds.append(st)
    bonds.sort(key=lambda x: (-x["weeks"], x["code"]))

    # ---- switches per year ----
    switch = {}
    for i, d in enumerate(dates):
        y = d[:4]
        if i == 0:
            continue
        prev, cur = set(picks[dates[i - 1]]), set(picks[d])
        switch.setdefault(y, []).append(len(cur - prev))
    switch = {y: dict(avg=float(np.mean(v)), total=len(v)) for y, v in switch.items()}

    # ---- recent rebalances (last 60 weeks) ----
    recent = []
    for d in dates[-60:]:
        recent.append(dict(date=d, codes=[[c, name_map.get(c, c)] for c in picks[d]]))

    out = dict(window=[dates[0], dates[-1]],
               rules=dict(price_max=140, size="0.3-5亿", maturity=">1年",
                          momentum=">=-10%", st="剔除", n=5),
               years=blocks, overlap=matrix, bonds=bonds, switches=switch,
               recent=recent, names={c: name_map.get(c, c) for c in stats})
    with open(os.path.join(OUTDIR, "holdings_history.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved holdings_history.json; years:", {y: (v["unique"], v["weeks"]) for y, v in blocks.items()})


if __name__ == "__main__":
    main()
