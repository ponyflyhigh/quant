#!/usr/bin/env python3
"""Round 2: combo strategies built on the round-1 winners, merged into lab_results.json."""
import os, sys, json, time, pickle
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")
CACHE = os.path.join(OUTDIR, "lab_panel.pkl")


def prepare():
    if os.path.exists(CACHE):
        with open(CACHE, "rb") as f:
            return pickle.load(f)
    t0 = time.time()
    meta = lab.load_meta()
    panel = lab.build_panel(meta)
    basic = q.load_basic()
    calls = q.load_calls()
    df = q.build_universe(panel, basic, None, calls).sort_values(["trade_date", "ts_code"])
    df["remain_size"] = df["remain_size"].where(df["remain_size"] > 0, df["issue_size"])
    df["ytm"] = lab.add_ytm(df, meta)
    with open(CACHE, "wb") as f:
        pickle.dump(df, f)
    print("prepared %.1fs" % (time.time() - t0))
    return df


def pct_rank(s):
    return s.rank(pct=True)


def main():
    df = prepare()
    basic = q.load_basic()
    dates = sorted(df["trade_date"].unique())

    def strat_rules(**kw):
        r = dict(lab.BASE_RULES)
        r.update(kw)
        return r

    three_low = lambda d: d["close"] + d["premium"] + d["remain_size"]
    premium = lambda d: d["premium"]
    dl_tilt = lambda d: d["close"] + d["premium"] + d["issue_size"] + 20 * (1 - pct_rank(d["stk_mom4"].fillna(d["stk_mom4"].median())))

    S = []
    def add(name, score, mask=None, timing=None, every=1, note="", **kw):
        S.append(dict(name=name, score=score, mask=mask, timing=timing,
                      every=every, note=note, rules=strat_rules(**kw)))

    add("三低+价格80-130", three_low, note="三低得分 + 价格上限130", max_price=130)
    add("三低 5只", three_low, note="三低集中持仓", n_hold=5)
    add("三低 双周调仓", three_low, note="三低+双周", every=2)
    add("三低+溢价≤30%", three_low, note="三低+低溢价", max_prem=30)
    add("双低80-130+正股动量倾斜", dl_tilt, note="价格上限130 + 正股动量排名", max_price=130)
    add("低溢价+价格80-130", premium, note="纯低溢价+价格上限", max_price=130)
    add("低溢价+低波动", premium, mask=lambda d: d["vol8"] <= d["vol8"].median(), note="低溢价+低波")
    add("双低80-130+溢价≤30%", lambda d: d["close"] + d["premium"] + d["issue_size"],
        note="价格上限130 + 溢价上限30", max_price=130, max_prem=30)

    with open(os.path.join(OUTDIR, "lab_results.json")) as f:
        out = json.load(f)
    have = {r["name"] for r in out["results"]}

    for st in S:
        sel = lab.make_selector(st["score"], st["rules"], st["mask"], st["timing"])
        nav0 = lab.run(df, basic, dates, sel, cost=0.001, lag=0, every=st["every"])
        p0 = q.perf(nav0)
        nav1 = lab.run(df, basic, dates, sel, cost=0.001, lag=1, every=st["every"])
        p1 = q.perf(nav1)
        rec = dict(name=st["name"], note=st["note"], cagr=p0["cagr"], mdd=p0["mdd"],
                   sharpe=p0["sharpe"], calmar=p0["calmar"], win=p0["win"], vol=p0["vol"],
                   total=p0["total"], cagr_lag1=p1["cagr"], mdd_lag1=p1["mdd"],
                   sharpe_lag1=p1["sharpe"],
                   yearly={str(k): float(v) for k, v in q.yearly_returns(nav0).items()})
        if st["name"] in have:
            out["results"] = [r for r in out["results"] if r["name"] != st["name"]]
        out["results"].append(rec)
        out["navs"][st["name"]] = [float(x) for x in nav0.values]
        print("%-22s CAGR %6.2f%% MDD %6.2f%% Sharpe %5.2f lag1 %5.2f%%"
              % (st["name"], p0["cagr"] * 100, p0["mdd"] * 100, p0["sharpe"], p1["cagr"] * 100))

    with open(os.path.join(OUTDIR, "lab_results.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("merged", len(out["results"]), "strategies")


if __name__ == "__main__":
    main()
