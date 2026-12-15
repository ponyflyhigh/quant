#!/usr/bin/env python3
"""Further optimization probes for the 5-name CB strategy."""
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
    by = {d: g.reset_index(drop=True) for d, g in df.groupby("trade_date")}
    px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    rets = px.pct_change().shift(-1)
    R, COL = rets.values, {c: j for j, c in enumerate(rets.columns)}

    def snap(d):
        s = by[d].copy()
        m = (s["days_to_mat"] > 365) & (~s["stk_name"].astype(str).str.contains("ST", na=False))
        s = s[m].copy()
        s["score"] = s["close"] + s["premium"] + s["issue_size"]
        return s

    def run(n=5, weighting="equal", buffer=0, min_amt=None, max_price=140, min_listed=30,
            skip=0, cost=0.001, lag=0, every=1):
        nav = {dates[lag]: 1.0}
        net = 1.0
        w, prev_ret = {}, {}
        turns = []
        held_rank = {}
        for i in range(lag, len(dates) - 1):
            d = dates[i - lag]
            drift = {}
            if w:
                denom = sum(v * (1 + prev_ret.get(k, 0)) for k, v in w.items()) or 1.0
                drift = {k: v * (1 + prev_ret.get(k, 0)) / denom for k, v in w.items()}
            s = snap(d)
            rules = dict(lab.BASE_RULES)
            rules.update(max_price=max_price, min_mom=-0.10, min_listed_days=min_listed)
            m = q.eligible(s, rules)
            s = s[m]
            if min_amt is not None:
                s = s[s["amount"] >= min_amt]
            s = s.sort_values("score")
            if i % every != 0:
                wt = drift
                turn = 0.0
                turns.append(turn)
                r = {k: (0.0 if (R[i][COL[k]] != R[i][COL[k]]) else float(R[i][COL[k]])) for k in wt}
                net *= 1 + sum(wt[k] * r[k] for k in wt)
                nav[dates[i + 1]] = net
                w, prev_ret = wt, r
                continue
            codes = list(s["ts_code"])
            rank = {c: j for j, c in enumerate(codes)}
            pick = codes[skip:skip + n]
            if buffer and w:
                keep = [c for c in w if c in rank and rank[c] < n + buffer]
                if keep:
                    rest = [c for c in pick if c not in keep][:max(0, n - len(keep))]
                    pick = keep[:n] + rest
            if not pick:
                pick = codes[:n]
            if weighting == "equal":
                wt = {c: 1.0 / len(pick) for c in pick}
            elif weighting == "rank":
                ws = {c: 1.0 / (j + 1) for j, c in enumerate(pick)}
                tot = sum(ws.values())
                wt = {c: v / tot for c, v in ws.items()}
            elif weighting == "inv_vol":
                vol = dict(zip(s["ts_code"], s["vol8"]))
                def _v(c):
                    x = vol.get(c, np.nan)
                    return x if (x is not None and np.isfinite(x) and x > 0.005) else 0.02
                ws = {c: 1.0 / _v(c) for c in pick}
                tot = sum(ws.values())
                wt = {c: v / tot for c, v in ws.items()}
            elif weighting == "liq":
                amt = dict(zip(s["ts_code"], s["amt4"]))
                def _a(c):
                    x = amt.get(c, 1.0)
                    return x if (x is not None and np.isfinite(x) and x > 0) else 1.0
                ws = {c: _a(c) for c in pick}
                tot = sum(ws.values())
                wt = {c: v / tot for c, v in ws.items()}
            else:
                wt = {c: 1.0 / len(pick) for c in pick}
            turn = sum(abs(wt.get(k, 0) - w.get(k, 0)) for k in set(wt) | set(w))
            turns.append(turn)
            r = {k: (0.0 if (R[i][COL[k]] != R[i][COL[k]]) else float(R[i][COL[k]])) for k in wt}
            net *= 1 + sum(wt[k] * r[k] for k in wt) - turn * cost
            nav[dates[i + 1]] = net
            w, prev_ret = wt, r
        return pd.Series(nav).sort_index(), float(np.mean(turns))

    def rec(name, **kw):
        nav, turn = run(**kw)
        p = q.perf(nav)
        lag1 = q.perf(run(lag=1, **kw)[0])["cagr"]
        return dict(name=name, cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"],
                    calmar=p["calmar"], lag1=lag1, turnover=turn,
                    yearly={str(k): float(v) for k, v in q.yearly_returns(nav).items()},
                    nav=[float(x) for x in nav.values])

    tests = [
        rec("基准：等权 5 只"),
        rec("得分加权（越便宜权重越高）", weighting="rank"),
        rec("逆波动率加权", weighting="inv_vol"),
        rec("成交额加权", weighting="liq"),
        rec("持仓缓冲（前 8 名内保留）", buffer=3),
        rec("成交额≥100 万（周五）", min_amt=1000),
        rec("成交额≥200 万（周五）", min_amt=2000),
        rec("双周调仓", every=2),
        rec("6 只", n=6),
        rec("7 只", n=7),
        rec("8 只", n=8),
        rec("6 只 + 缓冲", n=6, buffer=3),
        rec("7 只 + 缓冲", n=7, buffer=3),
        rec("成本 0.2%", cost=0.002),
        rec("成本 0.3%", cost=0.003),
        rec("跳过最便宜 1 只", skip=1),
        rec("价格上限 135", max_price=135),
        rec("上市≥60 天", min_listed=60),
    ]
    for r in tests:
        print("%-28s CAGR %6.2f%% MDD %6.2f%% Sharpe %5.2f lag1 %6.2f%% 换手 %.2f"
              % (r["name"], r["cagr"] * 100, r["mdd"] * 100, r["sharpe"], r["lag1"] * 100, r["turnover"]), flush=True)
    json.dump(dict(window=[dates[0], dates[-1]], results=tests),
              open(os.path.join(OUTDIR, "opt5.json"), "w"), ensure_ascii=False, indent=1)
    print("saved opt5.json")


if __name__ == "__main__":
    main()
