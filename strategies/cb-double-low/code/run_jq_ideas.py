#!/usr/bin/env python3
"""Test strategy ideas mined from 聚宽精选 (94 回测 / 86 双低 / 82 知识总结).

New ideas vs the package baseline:
  - "未爆炒" filter: price never reached 130 in the last 4 / 12 weeks
  - 债性/股性 dynamic weights on price & premium
  - premium z-score "Bollinger" veto
  - maturity > 1 year, listed > 1 week
  - 正股中期动量 (26 weeks)
  - multi-factor rank composite (price / premium / stock momentum / volume / skew)
  - monthly rebalance with 20 names
Outputs data_summary/jq_ideas.json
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
COST = 0.001


def pct_rank(s):
    return s.rank(pct=True)


def build(df):
    df = df.sort_values(["ts_code", "trade_date"]).copy()
    g = df.groupby("ts_code")
    df["max4"] = g["close"].rolling(4).max().reset_index(level=0, drop=True)
    df["max12"] = g["close"].rolling(12).max().reset_index(level=0, drop=True)
    df["stk_mom26"] = g["cb_value"].pct_change(26)
    df["prem_z"] = g["premium"].transform(lambda s: (s - s.rolling(8, min_periods=5).mean()) / s.rolling(8, min_periods=5).std())
    df["amt_ratio"] = df["amount"] / df["amt4"]
    df["skew12"] = g["ret1"].rolling(12).skew().reset_index(level=0, drop=True)
    md = pd.to_datetime(df["maturity_date"], format="%Y%m%d", errors="coerce")
    td = pd.to_datetime(df["trade_date"], format="%Y%m%d", errors="coerce")
    df["days_to_mat"] = (md - td).dt.days
    return df


def main():
    with open(CACHE, "rb") as f:
        df = pickle.load(f)
    if "maturity_date" not in df.columns:
        b0 = q.load_basic().set_index("ts_code")
        df["maturity_date"] = df["ts_code"].map(b0["maturity_date"])
    df = build(df)
    dates = sorted(df["trade_date"].unique())
    basic = None

    rules_base = dict(lab.BASE_RULES)
    rules_base.update(max_price=140, min_mom=-0.10)

    dl = lambda d: d["close"] + d["premium"] + d["issue_size"]
    dl_q = lambda d: d["close"] * 0.5 + d["premium"] * 0.5 + d["issue_size"]

    # regime: CB index 4-week momentum > 0 -> stock preference (premium weight up)
    idx = q.load_index()
    idx4 = idx.pct_change(4)
    regime = {}
    for d in dates:
        s = idx4[idx4.index <= d]
        regime[d] = bool(s.iloc[-1] > 0) if len(s) else False

    df["regime"] = df["trade_date"].map(regime)

    def dyn_score(d):
        # stock regime: weight premium more; bond regime: weight price more
        if bool(d["regime"].iloc[0]):
            return d["close"] * 0.4 + d["premium"] * 1.6 + d["issue_size"]
        return d["close"] * 1.6 + d["premium"] * 0.4 + d["issue_size"]

    def multi_score(d):
        return (2.0 * pct_rank(d["close"]) + 2.0 * pct_rank(d["premium"])
                + 1.0 * (1 - pct_rank(d["stk_mom26"]))
                + 0.5 * (1 - pct_rank(d["amt_ratio"]))
                + 0.5 * pct_rank(d["skew12"]))

    S = []
    def add(name, score, mask=None, note="", **kw):
        r = dict(rules_base)
        r.update(kw)
        S.append(dict(name=name, score=score, mask=mask, note=note, rules=r))

    add("对照：推荐配置", dl, note="价格≤140、动量≥-10%（上一轮结论）")
    add("未爆炒：4周最高<130", dl, mask=lambda d: d["max4"] < 130, note="过去4周收盘从未到130")
    add("未爆炒：12周最高<140", dl, mask=lambda d: d["max12"] < 140, note="过去12周收盘从未到140")
    add("未爆炒+溢价布林带", dl,
        mask=lambda d: (d["max4"] < 130) & (d["prem_z"] < 1.5), note="未爆炒且溢价率z<1.5")
    add("到期>1年", dl, mask=lambda d: d["days_to_mat"] > 365, note="剔除临近到期")
    add("正股26周动量倾斜", lambda d: dl(d) + 20 * (1 - pct_rank(d["stk_mom26"].fillna(d["stk_mom26"].median()))),
        note="双低+正股中期动量")
    add("动态债性/股性权重", dl_q, note="指数4周动量>0时偏股性，否则偏债性")
    add("多因子合成(价/溢价/正股动量/量能/偏度)", multi_score, note="5因子排名加权")
    add("多因子+未爆炒", multi_score, mask=lambda d: d["max4"] < 130, note="多因子叠加未爆炒过滤")
    add("月频+20只", dl, note="月度调仓、分散", n_hold=20)
    add("月频+20只+未爆炒", dl, mask=lambda d: d["max4"] < 130, note="月度+20只+未爆炒", n_hold=20)

    results, navs = [], {}
    for st in S:
        sel = lab.make_selector(st["score"], st["rules"], st["mask"])
        every = 4 if "月频" in st["name"] else 1
        nav = lab.run(df, basic, dates, sel, cost=COST, lag=0, every=every)
        p = q.perf(nav)
        nav1 = lab.run(df, basic, dates, sel, cost=COST, lag=1, every=every)
        p1 = q.perf(nav1)
        results.append(dict(name=st["name"], note=st["note"], cagr=p["cagr"], mdd=p["mdd"],
                            sharpe=p["sharpe"], calmar=p["calmar"], win=p["win"],
                            lag1=p1["cagr"],
                            yearly={str(k): float(v) for k, v in q.yearly_returns(nav).items()}))
        navs[st["name"]] = [float(x) for x in nav.values]
        print("%-34s CAGR %6.2f%% MDD %6.2f%% Sharpe %5.2f lag1 %5.2f%%"
              % (st["name"], p["cagr"] * 100, p["mdd"] * 100, p["sharpe"], p1["cagr"] * 100), flush=True)

    out = dict(window=[dates[0], dates[-1]], results=results, navs=navs, nav_dates=dates)
    with open(os.path.join(OUTDIR, "jq_ideas.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved jq_ideas.json")


if __name__ == "__main__":
    main()
