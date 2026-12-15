#!/usr/bin/env python3
"""Validate the recommended CB configuration and dump nav + current signal.

Recommended: double-low, price 80-140, premium -50..200, size 0.3-5, N=10,
weekly, 4-week momentum >= -10%, cost 0.1%.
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

REC = dict(name="推荐配置", min_price=80, max_price=140, min_prem=-50, max_prem=200,
           min_listed_days=30, min_size=0.3, max_size=5.0, delist_buffer=10,
           min_mom=-0.10, n_hold=10)
BASE = dict(name="原基准", min_price=80, max_price=150, min_prem=-50, max_prem=200,
            min_listed_days=30, min_size=0.3, max_size=5.0, delist_buffer=10,
            min_mom=None, n_hold=10)

score_dl = lambda d: d["close"] + d["premium"] + d["issue_size"]


def main():
    with open(CACHE, "rb") as f:
        df = pickle.load(f)
    dates = sorted(df["trade_date"].unique())

    out = dict(window=[dates[0], dates[-1]])
    for cfg in (REC, BASE):
        rules = {k: v for k, v in cfg.items() if k != "name"}
        sel = lab.make_selector(score_dl, rules)
        nav = lab.run(df, None, dates, sel, cost=0.001, lag=0)
        nav1 = lab.run(df, None, dates, sel, cost=0.001, lag=1)
        nav2 = lab.run(df, None, dates, sel, cost=0.002, lag=0)
        nav3 = lab.run(df, None, dates, sel, cost=0.003, lag=0)
        p = q.perf(nav)
        def sp(nav, lo, hi):
            s = nav[(nav.index >= lo) & (nav.index <= hi)]
            return q.perf(s / s.iloc[0]) if len(s) > 5 else {}
        rec = dict(name=cfg["name"], rules={k: v for k, v in cfg.items() if k != "name"},
                   cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"], calmar=p["calmar"],
                   win=p["win"], vol=p["vol"],
                   lag1=q.perf(nav1)["cagr"], cost2=q.perf(nav2)["cagr"], cost3=q.perf(nav3)["cagr"],
                   y2018=sp(nav, "20180101", "20181231").get("cagr"),
                   y1921=sp(nav, "20190101", "20211231").get("cagr"),
                   y2224=sp(nav, "20220101", "20241231").get("cagr"),
                   y2526=sp(nav, "20250101", "20261231").get("cagr"),
                   yearly={str(k): float(v) for k, v in q.yearly_returns(nav).items()},
                   nav=[float(x) for x in nav.values])
        out[cfg["name"]] = rec
        print("%s: CAGR %.2f%% MDD %.2f%% Sharpe %.2f lag1 %.2f%% cost3 %.2f%%"
              % (cfg["name"], p["cagr"] * 100, p["mdd"] * 100, p["sharpe"],
                 rec["lag1"] * 100, rec["cost3"] * 100))

    # current signal under REC
    rules = {k: v for k, v in REC.items() if k != "name"}
    snap = df[df["trade_date"] == dates[-1]].copy()
    mask = q.eligible(snap, rules)
    snap = snap[mask].assign(score=score_dl(snap)).dropna(subset=["score"])
    snap = snap.sort_values("score").head(REC["n_hold"])
    out["signal_date"] = dates[-1]
    out["signal"] = [dict(code=r.ts_code, name=r.bond_short_name, price=float(r.close),
                          premium=float(r.premium), size=float(r.issue_size),
                          mom4=float(r.mom4) if pd.notna(r.mom4) else None,
                          score=float(r.score)) for r in snap.itertuples()]
    with open(os.path.join(OUTDIR, "recommended.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved recommended.json, signal", dates[-1], len(out["signal"]))


if __name__ == "__main__":
    main()
