#!/usr/bin/env python3
"""Compare Tushare weekly cache vs akshare-style data (Eastmoney premium + Sina prices)."""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")


def prep_tushare(b):
    wk = pd.read_pickle(os.path.join(OUTDIR, "lab_panel.pkl")).copy()
    wk["maturity_date"] = wk["ts_code"].map(b["maturity_date"])
    wk["stk_name"] = wk["ts_code"].map(b["stk_short_name"])
    wk["days_to_mat"] = (pd.to_datetime(wk["maturity_date"], format="%Y%m%d", errors="coerce")
                         - pd.to_datetime(wk["trade_date"], format="%Y%m%d", errors="coerce")).dt.days
    return wk


def prep_akshare(b, calls):
    em = pd.read_pickle(os.path.join(OUTDIR, "daily_em.pkl"))
    em["dow"] = pd.to_datetime(em["date"], format="%Y%m%d").dt.dayofweek
    fri = sorted(em[em["dow"] == 4]["date"].unique())
    sub = em[em["date"].isin(fri)].copy().sort_values(["ts_code", "date"])
    sub["trade_date"] = sub["date"]
    sub["mom4"] = sub.groupby("ts_code")["close"].pct_change(4)
    sub["maturity_date"] = sub["ts_code"].map(b["maturity_date"])
    sub["stk_name"] = sub["ts_code"].map(b["stk_short_name"])
    sub["issue_size"] = sub["ts_code"].map(b["issue_size"])
    sub["list_date"] = sub["ts_code"].map(b["list_date"])
    sub["delist_date"] = sub["ts_code"].map(b["delist_date"])
    d = pd.to_datetime(sub["trade_date"], format="%Y%m%d")
    sub["listed_days"] = (d - pd.to_datetime(sub["list_date"], format="%Y%m%d", errors="coerce")).dt.days
    sub["days_to_mat"] = (pd.to_datetime(sub["maturity_date"], format="%Y%m%d", errors="coerce") - d).dt.days
    sub["delist_dt"] = pd.to_datetime(sub["delist_date"], format="%Y%m%d", errors="coerce")
    sub["trade_dt"] = d
    c = calls[calls["is_call"].isin(["公告实施强赎", "公告到期赎回"])].copy()
    c["ann_dt"] = pd.to_datetime(c["ann_date"], format="%Y%m%d", errors="coerce")
    sub["redeem_dt"] = sub["ts_code"].map(c.groupby("ts_code")["ann_dt"].min())
    sub["cb_value"] = sub["close"] / (1 + sub["premium"] / 100)
    sub["amount"] = 0.0
    return sub


def main():
    b = q.load_basic().set_index("ts_code")
    calls = q.load_calls()
    ts = prep_tushare(b)
    ak = prep_akshare(b, calls)
    rules = dict(lab.BASE_RULES)
    rules.update(max_price=140, min_mom=-0.10, n_hold=5)

    def mask(s):
        return (s["days_to_mat"] > 365) & (~s["stk_name"].astype(str).str.contains("ST", na=False))

    score = lambda d: d["close"] + d["premium"] + d["issue_size"]
    out = {}
    picks = {}
    for name, panel in [("tushare", ts), ("akshare", ak)]:
        dates = sorted(panel["trade_date"].unique())
        sel = lab.make_selector(score, rules, mask)
        nav = lab.run(panel, None, dates, sel, cost=0.001, lag=0)
        p = q.perf(nav)
        yrs = {str(k): float(v) for k, v in q.yearly_returns(nav).items()}
        # per-date picks
        pk = {}
        for d, g in panel.groupby("trade_date"):
            s = g[mask(g)]
            s = s[q.eligible(s, rules)]
            s = s.assign(score=score(s)).sort_values("score")
            pk[d] = list(s["ts_code"].head(5))
        picks[name] = pk
        out[name] = dict(cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"], calmar=p["calmar"],
                         yearly=yrs, n_weeks=len(nav))
        print(f"{name:<8} CAGR {p['cagr']*100:6.2f}%  MDD {p['mdd']*100:6.2f}%  Sharpe {p['sharpe']:.2f}")
        print("   yearly", {k: round(v * 100, 1) for k, v in yrs.items()})

    # overlap of holdings per week (recent years)
    common_dates = sorted(set(picks["tushare"]) & set(picks["akshare"]))
    overlap = {}
    for year in ["2021", "2022", "2023", "2024", "2025", "2026"]:
        ds = [d for d in common_dates if d.startswith(year)]
        if not ds:
            continue
        fr = [len(set(picks["tushare"][d]) & set(picks["akshare"][d])) / 5.0 for d in ds]
        overlap[year] = dict(weeks=len(ds), avg_overlap=float(np.mean(fr)), exact=float(np.mean([x == 1 for x in fr])))
        print(f"{year}: weeks {len(ds)} avg overlap {np.mean(fr)*100:.1f}% full-match {np.mean([x==1 for x in fr])*100:.0f}%")

    # recent-period perf
    for name, panel in [("tushare", ts), ("akshare", ak)]:
        dates = sorted([d for d in panel["trade_date"].unique() if d >= "20230101"])
        sel = lab.make_selector(score, rules, mask)
        nav = lab.run(panel[panel["trade_date"] >= "20230101"], None, dates, sel, cost=0.001, lag=0)
        p = q.perf(nav)
        out[name]["recent_2023_2026"] = dict(cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"])
        print(f"{name:<8} 2023-2026 CAGR {p['cagr']*100:6.2f}% MDD {p['mdd']*100:6.2f}% Sharpe {p['sharpe']:.2f}")

    out["overlap"] = overlap
    json.dump(out, open(os.path.join(OUTDIR, "source_compare.json"), "w"), ensure_ascii=False, indent=1)
    print("saved source_compare.json")


if __name__ == "__main__":
    main()
