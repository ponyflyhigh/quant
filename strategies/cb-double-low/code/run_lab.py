#!/usr/bin/env python3
"""Run the CB strategy lab and dump results to data_summary/lab_results.json."""
import os, sys, json, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")
os.makedirs(OUTDIR, exist_ok=True)


def pct_rank(s):
    return s.rank(pct=True)


CACHE = os.path.join(OUTDIR, "lab_panel.pkl")


def main():
    t0 = time.time()
    if os.path.exists(CACHE):
        import pickle
        with open(CACHE, "rb") as f:
            df = pickle.load(f)
        basic = q.load_basic()
    else:
        meta = lab.load_meta()
        panel = lab.build_panel(meta)
        basic = q.load_basic()
        calls = q.load_calls()
        df = q.build_universe(panel, basic, None, calls).sort_values(["trade_date", "ts_code"])
        df["remain_size"] = df["remain_size"].where(df["remain_size"] > 0, df["issue_size"])
        df["ytm"] = lab.add_ytm(df, meta)
    print("panel ready %.1fs rows=%d" % (time.time() - t0, len(df)))
    print("ytm coverage %.1f%%" % (df["ytm"].notna().mean() * 100))

    dates = sorted(df["trade_date"].unique())
    idx = q.load_index()
    idx_df = pd.read_csv(os.path.join(q.DATA, "idx_000832.csv"), dtype={"trade_date": str})
    rsrs = lab.rsrs_signal(idx_df)
    idx_dates = idx.index.tolist()
    ma20 = idx.rolling(20).mean()

    def rsrs_on(date):
        sub = rsrs[rsrs.index <= date]
        return bool(sub["rsrs_on"].iloc[-1]) if len(sub) else True

    def ma_on(date):
        sub = idx[idx.index <= date]
        if len(sub) < 20:
            return True
        return bool(sub.iloc[-1] > ma20.loc[sub.index[-1]])

    def strat_rules(**kw):
        r = dict(lab.BASE_RULES)
        r.update(kw)
        return r

    # ---------------- strategy definitions ----------------
    S = []

    def add(name, score, mask=None, timing=None, every=1, note="", **rules_kw):
        S.append(dict(name=name, score=score, mask=mask, timing=timing,
                      every=every, note=note, rules=strat_rules(**rules_kw)))

    dl = lambda d: d["close"] + d["premium"] + d["issue_size"]
    no_size = lambda d: d["close"] + d["premium"]

    add("双低基准 10只", dl, note="price+premium+issue_size，与原研究基准一致")
    add("双低·无规模项", no_size, note="去掉发行规模项")
    add("双低·规模权重0.5", lambda d: d["close"] + d["premium"] + 0.5 * d["issue_size"], note="")
    add("双低·规模权重2", lambda d: d["close"] + d["premium"] + 2.0 * d["issue_size"], note="")
    add("三低(价+溢价+剩余规模)", lambda d: d["close"] + d["premium"] + d["remain_size"], note="用剩余规模替代发行规模")
    add("纯低价", lambda d: d["close"], note="只按价格排序")
    add("纯低溢价", lambda d: d["premium"], note="只按转股溢价率排序")
    add("纯小规模", lambda d: d["issue_size"], note="只按发行规模排序")
    add("纯小剩余规模", lambda d: d["remain_size"], note="只按剩余规模排序")
    add("高YTM(债性)", lambda d: -d["ytm"], mask=lambda d: d["ytm"].notna() & (d["ytm"] > -0.3), note="到期收益率越高越好")
    add("低价+高YTM复合", lambda d: pct_rank(d["close"]) + pct_rank(-d["ytm"]),
        mask=lambda d: d["ytm"].notna(), note="价格与YTM等权排名")
    add("双低+正股动量>0", dl, mask=lambda d: d["stk_mom4"].fillna(-1) > 0, note="正股4周动量为正才买")
    add("双低+正股动量倾斜", lambda d: dl(d) + 20 * (1 - pct_rank(d["stk_mom4"].fillna(d["stk_mom4"].median()))),
        note="双低得分 + 正股动量排名加成(最多20)")
    add("双低+低波动", dl, mask=lambda d: d["vol8"] <= d["vol8"].median(), note="只买8周波动低于中位数")
    add("双低+评级≥AA-", dl, mask=lambda d: d["rating"].fillna(0) >= 3.5, note="评级过滤")
    add("双低+流动性前50%", dl, mask=lambda d: d["amt4"] >= d["amt4"].median(), note="只买4周成交额中位数以上")
    add("双低+价格≥100", dl, note="", min_price=100)
    add("双低+价格80-130", dl, note="", max_price=130)
    add("双低+溢价≤30%", dl, note="低溢价变体", max_prem=30)
    add("双低 5只", dl, note="集中持仓", n_hold=5)
    add("双低 20只", dl, note="分散持仓", n_hold=20)
    add("双低 双周调仓", dl, note="降低换手", every=2)
    add("双低+RSRS择时", dl, timing=rsrs_on, note="中证转债指数RSRS>0.7才持有")
    add("双低+指数MA20择时", dl, timing=ma_on, note="指数在20日均线上才持有")
    add("折价策略(溢价<0)", lambda d: d["premium"], mask=lambda d: d["premium"] < 0, note="只买折价券")
    add("双低+转债动量>0", dl, mask=lambda d: d["mom4"].fillna(-1) > 0, note="转债自身4周动量为正")

    # ---------------- run ----------------
    results = []
    navs = {}
    for st in S:
        sel = lab.make_selector(st["score"], st["rules"], st["mask"], st["timing"])
        try:
            nav0 = lab.run(df, basic, dates, sel, cost=0.001, lag=0, every=st["every"])
            perf0 = q.perf(nav0)
            yr = q.yearly_returns(nav0)
            nav1 = lab.run(df, basic, dates, sel, cost=0.001, lag=1, every=st["every"])
            perf1 = q.perf(nav1)
        except Exception as e:
            print("FAILED", st["name"], e)
            continue
        results.append(dict(name=st["name"], note=st["note"],
                            cagr=perf0["cagr"], mdd=perf0["mdd"], sharpe=perf0["sharpe"],
                            calmar=perf0["calmar"], win=perf0["win"], vol=perf0["vol"],
                            total=perf0["total"],
                            cagr_lag1=perf1["cagr"], mdd_lag1=perf1["mdd"],
                            sharpe_lag1=perf1["sharpe"],
                            yearly={str(k): float(v) for k, v in yr.items()}))
        navs[st["name"]] = [float(x) for x in nav0.values]
        print("%-22s CAGR %6.2f%%  MDD %6.2f%%  Sharpe %5.2f  (lag1 %5.2f%%)"
              % (st["name"], perf0["cagr"] * 100, perf0["mdd"] * 100, perf0["sharpe"], perf1["cagr"] * 100))

    # benchmark: CB index
    bnav = idx.reindex(dates).ffill()
    bnav = bnav / bnav.iloc[0]
    bperf = q.perf(bnav)

    out = dict(window=[dates[0], dates[-1]], n_dates=len(dates),
               bench_nav=[float(x) for x in bnav.values],
               benchmark=dict(name="中证转债指数 000832", cagr=bperf["cagr"], mdd=bperf["mdd"],
                              sharpe=bperf["sharpe"],
                              yearly={str(k): float(v) for k, v in q.yearly_returns(bnav).items()}),
               results=results, navs=navs, nav_dates=[d for d in dates])
    with open(os.path.join(OUTDIR, "lab_results.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved", os.path.join(OUTDIR, "lab_results.json"), "%.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
