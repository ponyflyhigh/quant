#!/usr/bin/env python3
"""Test execution timing variants (signal day / execution day) on daily EM data."""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")


def main():
    daily = pd.read_pickle(os.path.join(OUTDIR, "daily_em.pkl"))
    b = q.load_basic().set_index("ts_code")
    calls = q.load_calls()

    daily = daily.sort_values(["ts_code", "date"])
    daily["mom20"] = daily.groupby("ts_code")["close"].pct_change(20)
    daily["cb_value"] = daily["close"] / (1 + daily["premium"] / 100)
    daily["issue_size"] = daily["ts_code"].map(b["issue_size"])
    daily["list_date"] = daily["ts_code"].map(b["list_date"])
    daily["delist_date"] = daily["ts_code"].map(b["delist_date"])
    daily["maturity_date"] = daily["ts_code"].map(b["maturity_date"])
    daily["stk_name"] = daily["ts_code"].map(b["stk_short_name"])
    d = pd.to_datetime(daily["date"], format="%Y%m%d", errors="coerce")
    daily["listed_days"] = (d - pd.to_datetime(daily["list_date"], format="%Y%m%d", errors="coerce")).dt.days
    daily["days_to_mat"] = (pd.to_datetime(daily["maturity_date"], format="%Y%m%d", errors="coerce") - d).dt.days
    daily["delist_dt"] = pd.to_datetime(daily["delist_date"], format="%Y%m%d", errors="coerce")
    c = calls[calls["is_call"].isin(["公告实施强赎", "公告到期赎回"])].copy()
    c["ann_dt"] = pd.to_datetime(c["ann_date"], format="%Y%m%d", errors="coerce")
    first = c.groupby("ts_code")["ann_dt"].min()
    daily["redeem_dt"] = daily["ts_code"].map(first)
    daily["trade_dt"] = d

    by_date = {dt: g for dt, g in daily.groupby("date")}
    px = daily.pivot_table(index="date", columns="ts_code", values="close", aggfunc="last")
    dates = sorted(px.index)
    dow = pd.to_datetime(dates, format="%Y%m%d").dayofweek
    weeks = {}
    for i, dt in enumerate(dates):
        iso = pd.to_datetime(dt, format="%Y%m%d").isocalendar()
        weeks.setdefault((iso.year, iso.week), []).append(i)
    fridays = [v[-1] for v in weeks.values() if len(v) >= 3]
    fridays = sorted(set(fridays))

    rules = dict(min_price=80, max_price=140, min_prem=-50, max_prem=200,
                 min_listed_days=30, min_size=0.3, max_size=5.0,
                 delist_buffer=10, min_mom=-0.10, n_hold=5)

    def pick(s_idx):
        s = by_date[dates[s_idx]].copy()
        s = s[s["days_to_mat"] > 365]
        s = s[~s["stk_name"].astype(str).str.contains("ST", na=False)]
        m = q.eligible(s, rules)
        s = s[m].copy()
        s["score"] = s["close"] + s["premium"] + s["issue_size"]
        return list(s.sort_values("score").ts_code.head(5))

    def backtest(sig_offset, exec_offset, cost=0.001):
        """sig_offset: 0=Friday close, -1=Thursday close; exec_offset: 0/1/2/3 days."""
        nav, w, curves = [], {}, {}
        ex_dates = []
        for f in fridays:
            s = f + sig_offset
            e = f + exec_offset
            if s < 0 or e >= len(dates):
                continue
            ex_dates.append(dates[e])
        nav_val, net = 1.0, 1.0
        results = []
        prev_w, prev_exec = {}, None
        for f in fridays:
            s = f + sig_offset
            e = f + exec_offset
            if s < 0 or e >= len(dates):
                continue
            codes = pick(s)
            if not codes:
                continue
            w_t = {c: 1.0 / len(codes) for c in codes}
            if prev_exec is not None and prev_w:
                e0 = prev_exec
                r = {}
                for c in prev_w:
                    if c in px.columns and not pd.isna(px.loc[dates[e0], c]) and not pd.isna(px.loc[dates[e], c]):
                        r[c] = px.loc[dates[e], c] / px.loc[dates[e0], c] - 1
                    else:
                        r[c] = 0.0
                denom = sum(prev_w[c] * (1 + r.get(c, 0)) for c in prev_w) or 1.0
                drift = {c: prev_w[c] * (1 + r.get(c, 0)) / denom for c in prev_w}
                turn = sum(abs(w_t.get(c, 0) - drift.get(c, 0)) for c in set(w_t) | set(drift))
                net *= (1 + sum(drift[c] * r.get(c, 0) for c in drift) - turn * cost)
            results.append((dates[e], net, turn if prev_exec else 0.0))
            prev_w, prev_exec = w_t, e
        if len(results) < 3:
            return None
        idx = [r[0] for r in results]
        nav = pd.Series([r[1] for r in results], index=idx)
        nav = nav / nav.iloc[0]
        turns = [r[2] for r in results]
        p = q.perf(nav)
        return dict(cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"], calmar=p["calmar"],
                    turnover=float(np.mean(turns)), n=len(nav), nav=[float(x) for x in nav.values],
                    dates=idx)

    variants = [
        ("周五收盘信号 → 周五收盘成交（当前）", 0, 0),
        ("周四收盘信号 → 周五收盘成交", -1, 0),
        ("周五收盘信号 → 下周一收盘成交", 0, 1),
        ("周五收盘信号 → 下周二收盘成交", 0, 2),
        ("周五收盘信号 → 下周三收盘成交", 0, 3),
    ]
    out = []
    for name, so, eo in variants:
        r = backtest(so, eo)
        if r is None:
            print(name, "insufficient")
            continue
        out.append(dict(name=name, **{k: r[k] for k in ("cagr", "mdd", "sharpe", "calmar", "turnover", "n")}))
        print("%-30s CAGR %6.2f%% MDD %6.2f%% Sharpe %.2f 换手 %.2f"
              % (name, r["cagr"] * 100, r["mdd"] * 100, r["sharpe"], r["turnover"]), flush=True)
    json.dump(dict(window=(dates[0], dates[-1]), results=out),
              open(os.path.join(OUTDIR, "exec_timing.json"), "w"), ensure_ascii=False, indent=1)
    print("saved exec_timing.json")


if __name__ == "__main__":
    main()
