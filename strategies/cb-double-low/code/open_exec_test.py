#!/usr/bin/env python3
"""Realistic execution test: Friday close signal -> Monday open execution."""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")


def main():
    wk = pd.read_pickle(os.path.join(OUTDIR, "lab_panel.pkl"))
    b = q.load_basic().set_index("ts_code")
    wk["maturity_date"] = wk["ts_code"].map(b["maturity_date"])
    wk["stk_name"] = wk["ts_code"].map(b["stk_short_name"])
    wk["days_to_mat"] = (pd.to_datetime(wk["maturity_date"], format="%Y%m%d", errors="coerce")
                         - pd.to_datetime(wk["trade_date"], format="%Y%m%d", errors="coerce")).dt.days
    rules = dict(lab.BASE_RULES)
    rules.update(max_price=140, min_mom=-0.10, n_hold=5)

    def mask(s):
        return (s.days_to_mat > 365) & (~s.stk_name.astype(str).str.contains("ST", na=False))

    picks = {}
    for d, g in wk.groupby("trade_date"):
        s = g[mask(g)]
        s = s[q.eligible(s, rules)]
        s = s.assign(score=s.close + s.premium + s.issue_size).sort_values("score")
        picks[d] = list(s.ts_code.head(5))

    cal = pd.read_csv(os.path.join(os.path.dirname(HERE), "data", "trade_cal.csv"),
                      dtype={"cal_date": str})
    cal = sorted(cal[cal["is_open"] == 1]["cal_date"])
    pos = {d: i for i, d in enumerate(cal)}
    exec_date = {}
    for d in picks:
        if d in pos and pos[d] + 1 < len(cal):
            exec_date[d] = cal[pos[d] + 1]

    opens = json.load(open(os.path.join(OUTDIR, "monday_open.json")))
    fri = sorted(picks)
    nav, net, prev_e, prevw = {}, 1.0, None, {}
    turns = []
    for f in fri:
        e = exec_date.get(f)
        if e is None or e not in opens:
            continue
        codes = picks[f]
        if not codes:
            continue
        wt = {c: 1.0 / len(codes) for c in codes}
        if prev_e is not None and prevw:
            o0, o1 = opens[prev_e], opens[e]
            r = {}
            for c in prevw:
                a, bb = o0.get(c), o1.get(c)
                r[c] = 0.0 if (not a or not bb or a <= 0) else bb / a - 1
            den = sum(prevw[c] * (1 + r[c]) for c in prevw) or 1.0
            drift = {c: prevw[c] * (1 + r[c]) / den for c in prevw}
            turn = sum(abs(wt.get(c, 0) - drift.get(c, 0)) for c in set(wt) | set(drift))
            turns.append(turn)
            net *= (1 + sum(prevw[c] * r[c] for c in prevw) - turn * 0.001)
        nav[e] = net
        prev_e, prevw = e, wt
    ser = pd.Series(nav).sort_index()
    ser = ser / ser.iloc[0]
    p = q.perf(ser)
    print("周五信号 → 周一开盘成交: CAGR %.2f%%  MDD %.2f%%  Sharpe %.2f  换手 %.2f  周数 %d"
          % (p["cagr"] * 100, p["mdd"] * 100, p["sharpe"], np.mean(turns), len(ser)))
    json.dump(dict(cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"], turnover=float(np.mean(turns)),
                   n=len(ser), yearly={str(k): float(v) for k, v in q.yearly_returns(ser).items()}),
              open(os.path.join(OUTDIR, "open_exec.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
