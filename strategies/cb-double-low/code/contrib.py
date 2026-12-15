#!/usr/bin/env python3
"""Return attribution for the 5-name CB portfolio -> data_summary/contrib.json."""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")


def main():
    df = pd.read_pickle(os.path.join(OUTDIR, "lab_panel.pkl"))
    b0 = q.load_basic().set_index("ts_code")
    df["maturity_date"] = df["ts_code"].map(b0["maturity_date"])
    df["stk_name"] = df["ts_code"].map(b0["stk_short_name"])
    df["days_to_mat"] = (pd.to_datetime(df["maturity_date"], format="%Y%m%d", errors="coerce")
                         - pd.to_datetime(df["trade_date"], format="%Y%m%d", errors="coerce")).dt.days
    dates = sorted(df["trade_date"].unique())
    by = {d: g for d, g in df.groupby("trade_date")}
    px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    rets = px.pct_change().shift(-1)
    R, COL = rets.values, {c: j for j, c in enumerate(rets.columns)}
    rules = dict(lab.BASE_RULES)
    rules.update(max_price=140, min_mom=-0.10, n_hold=5)
    dl = lambda d: d["close"] + d["premium"] + d["issue_size"]
    nm = lambda c: b0["bond_short_name"].get(c, c)

    picks = {}
    for d in dates:
        s = by[d]
        m = q.eligible(s, rules) & (s["days_to_mat"] > 365) & (
            ~s["stk_name"].astype(str).str.contains("ST", na=False))
        s2 = s[m]
        picks[d] = list(s2.assign(score=dl(s2)).sort_values("score").ts_code.head(5))

    contrib, weeks, by_year = {}, {}, {}
    kept, new = [], []
    for i in range(len(dates) - 1):
        d = dates[i]
        y = d[:4]
        codes = picks[d]
        prev = set(picks[dates[i - 1]]) if i > 0 else set()
        r = {c: (0.0 if pd.isna(R[i][COL[c]]) else float(R[i][COL[c]])) for c in codes}
        for c in codes:
            contrib[c] = contrib.get(c, 0.0) + 0.2 * r[c]
            weeks[c] = weeks.get(c, 0) + 1
            by_year.setdefault(c, {})
            by_year[c][y] = by_year[c].get(y, 0.0) + 0.2 * r[c]
        k = [c for c in codes if c in prev]
        n = [c for c in codes if c not in prev]
        if k:
            kept.append((y, float(np.mean([r[c] for c in k])), len(k)))
        if n:
            new.append((y, float(np.mean([r[c] for c in n])), len(n)))

    bonds = [dict(code=c, name=nm(c), weeks=w, contrib=contrib[c], years=len(by_year[c]),
                  avg=contrib[c] / w) for c, w in weeks.items()]
    bonds.sort(key=lambda x: -x["contrib"])
    ks = pd.DataFrame(kept, columns=["y", "r", "n"])
    ns = pd.DataFrame(new, columns=["y", "r", "n"])
    ystat = {}
    for y in sorted(set(ks.y)):
        k = ks[ks.y == y]
        n = ns[ns.y == y]
        ystat[y] = dict(kept_r=float((k.r * k.n).sum() / k.n.sum()) if k.n.sum() else None,
                        new_r=float((n.r * n.n).sum() / n.n.sum()) if n.n.sum() else None,
                        kept_n=int(k.n.sum()), new_n=int(n.n.sum()))
    json.dump(dict(window=[dates[0], dates[-1]], bonds=bonds, year=ystat),
              open(os.path.join(OUTDIR, "contrib.json"), "w"), ensure_ascii=False, indent=1)
    print("saved contrib.json", len(bonds), "bonds")


if __name__ == "__main__":
    main()
