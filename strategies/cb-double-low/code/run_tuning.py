#!/usr/bin/env python3
"""Parameter tuning + robustness lab for the convertible-bond strategies.

Stage 1  grid search (score / price cap / premium cap / size cap / N / rebalance)
Stage 2  robustness for the winners (cost, lag1, sub-periods, walk-forward)
Outputs data_summary/tuning_results.json
"""
import os, sys, json, time, pickle, itertools
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")
CACHE = os.path.join(OUTDIR, "lab_panel.pkl")
COST = 0.001


SCORES = {
    "双低(价+溢价+规模)": lambda d: d["close"] + d["premium"] + d["issue_size"],
    "双低无规模": lambda d: d["close"] + d["premium"],
    "双低规模0.5": lambda d: d["close"] + d["premium"] + 0.5 * d["issue_size"],
    "双低规模2": lambda d: d["close"] + d["premium"] + 2.0 * d["issue_size"],
    "三低(剩余规模)": lambda d: d["close"] + d["premium"] + d["remain_size"],
    "纯低溢价": lambda d: d["premium"],
}


def prep():
    if os.path.exists(CACHE):
        with open(CACHE, "rb") as f:
            return pickle.load(f)
    import run_lab2
    return run_lab2.prepare()


def build_caches(df, by_date):
    price_caps = [130.0, 135.0, 140.0, 145.0, 150.0]
    prem_caps = [30.0, 50.0, 200.0]
    size_caps = [3.0, 5.0]
    moms = [None, -0.2, -0.1, 0.0]
    masks = {}
    for pmax, premax, smax, mom in itertools.product(price_caps, prem_caps, size_caps, moms):
        rules = dict(lab.BASE_RULES)
        rules.update(max_price=pmax, max_prem=premax, max_size=smax, min_mom=mom)
        sig = (pmax, premax, smax, mom)
        masks[sig] = {d: q.eligible(snap, rules).values for d, snap in by_date.items()}
    scores = {name: {d: fn(snap).values for d, snap in by_date.items()}
              for name, fn in SCORES.items()}
    return masks, scores


def run_fast(dates, codes_by_date, rets_np, col_idx, masks, scores, n, every, cost=COST, lag=0):
    nav = {dates[lag]: 1.0}
    net = 1.0
    prev_w, prev_ret = {}, {}
    turns = []
    for i in range(lag, len(dates) - 1):
        d = dates[i - lag]
        drift = {}
        if prev_w:
            denom = sum(w * (1 + prev_ret.get(k, 0.0)) for k, w in prev_w.items()) or 1.0
            drift = {k: w * (1 + prev_ret.get(k, 0.0)) / denom for k, w in prev_w.items()}
        if i % every == 0:
            mask = masks.get(d)
            target = {}
            if mask is not None and mask.any():
                codes = codes_by_date[d]
                vals = np.where(mask, scores[d], np.inf)
                order = np.argsort(vals)[:n]
                pick = [codes[j] for j in order if np.isfinite(vals[j])]
                if pick:
                    target = {c: 1.0 / len(pick) for c in pick}
            if not target:
                target = drift
        else:
            target = drift
        keys = set(target) | set(drift)
        turn = sum(abs(target.get(k, 0.0) - drift.get(k, 0.0)) for k in keys)
        turns.append(turn)
        r = {}
        row = rets_np[i]
        for k in target:
            j = col_idx.get(k)
            v = row[j] if j is not None else np.nan
            r[k] = 0.0 if pd.isna(v) else float(v)
        net *= (1 + sum(target[k] * r[k] for k in target) - turn * cost)
        nav[dates[i + 1]] = net
        prev_w, prev_ret = target, r
    return pd.Series(nav).sort_index(), (float(np.mean(turns)) if turns else 0.0)


def sub_perf(nav, lo, hi):
    s = nav[(nav.index >= lo) & (nav.index <= hi)]
    if len(s) < 5:
        return {}
    s = s / s.iloc[0]
    return q.perf(s)


def main():
    t0 = time.time()
    df = prep()
    dates = sorted(df["trade_date"].unique())
    by_date = {d: g.reset_index(drop=True) for d, g in df.groupby("trade_date")}
    px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    rets = px.pct_change().shift(-1)
    rets_np = rets.values
    col_idx = {c: j for j, c in enumerate(rets.columns)}
    codes_by_date = {d: g["ts_code"].values for d, g in by_date.items()}
    print("data ready %.1fs" % (time.time() - t0), flush=True)

    masks, scores = build_caches(df, by_date)
    print("caches ready %.1fs" % (time.time() - t0), flush=True)

    configs = []
    for sname in SCORES:
        for pmax, premax, smax, n, every in itertools.product(
                [130.0, 140.0, 150.0], [30.0, 50.0, 200.0], [3.0, 5.0], [5, 10, 15], [1, 2]):
            configs.append(dict(score=sname, price_max=pmax, prem_max=premax,
                                size_max=smax, n=n, every=every))

    rows = []
    for i, cfg in enumerate(configs):
        sig = (cfg["price_max"], cfg["prem_max"], cfg["size_max"], cfg.get("min_mom"))
        nav, turn = run_fast(dates, codes_by_date, rets_np, col_idx, masks[sig], scores[cfg["score"]],
                             cfg["n"], cfg["every"])
        p = q.perf(nav)
        rows.append(dict(**cfg, cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"],
                         calmar=p["calmar"], win=p["win"], turnover=turn,
                         yearly={str(k): float(v) for k, v in q.yearly_returns(nav).items()}))
        if i % 100 == 0:
            print("  %d/%d %.0fs" % (i, len(configs), time.time() - t0), flush=True)

    rows.sort(key=lambda r: -r["sharpe"])
    print("grid done %.1fs, configs=%d" % (time.time() - t0, len(rows)), flush=True)

    # ---------- stage 1b: refinement around the price-cap sweet spot ----------
    ref_cfgs = []
    for sname in ["双低(价+溢价+规模)", "三低(剩余规模)"]:
        for pmax, premax, n, mom in itertools.product(
                [135.0, 140.0, 145.0, 150.0], [50.0, 200.0], [8, 10, 12], [None, -0.2, -0.1, 0.0]):
            ref_cfgs.append(dict(score=sname, price_max=pmax, prem_max=premax,
                                 size_max=5.0, n=n, every=1, min_mom=mom))
    ref_rows = []
    for cfg in ref_cfgs:
        sig = (cfg["price_max"], cfg["prem_max"], cfg["size_max"], cfg["min_mom"])
        nav, turn = run_fast(dates, codes_by_date, rets_np, col_idx,
                             masks[sig], scores[cfg["score"]], cfg["n"], cfg["every"])
        p = q.perf(nav)
        ref_rows.append(dict(**cfg, cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"],
                             calmar=p["calmar"], win=p["win"], turnover=turn,
                             yearly={str(k): float(v) for k, v in q.yearly_returns(nav).items()}))
    ref_rows.sort(key=lambda r: -r["sharpe"])
    print("refinement done, configs=%d" % len(ref_rows), flush=True)
    rows_all = rows + ref_rows

    def cfg_nav(cfg, cost=COST, lag=0):
        sig = (cfg["price_max"], cfg["prem_max"], cfg["size_max"], cfg.get("min_mom"))
        return run_fast(dates, codes_by_date, rets_np, col_idx, masks[sig], scores[cfg["score"]],
                        cfg["n"], cfg["every"], cost=cost, lag=lag)[0]

    base = next(r for r in rows if r["score"] == "双低(价+溢价+规模)" and r["price_max"] == 150
                and r["prem_max"] == 200 and r["size_max"] == 5 and r["n"] == 10 and r["every"] == 1)

    top = (ref_rows + rows)[:12]
    robust = []
    for cfg in top + [base]:
        nav = cfg_nav(cfg)
        _, turn = run_fast(dates, codes_by_date, rets_np, col_idx,
                           masks[(cfg["price_max"], cfg["prem_max"], cfg["size_max"], cfg.get("min_mom"))],
                           scores[cfg["score"]], cfg["n"], cfg["every"])
        robust.append(dict(
            score=cfg["score"], price_max=cfg["price_max"], prem_max=cfg["prem_max"],
            size_max=cfg["size_max"], n=cfg["n"], every=cfg["every"],
            cagr=cfg["cagr"], mdd=cfg["mdd"], sharpe=cfg["sharpe"], turnover=turn,
            lag1=q.perf(cfg_nav(cfg, lag=1))["cagr"],
            cost2=q.perf(cfg_nav(cfg, cost=0.002))["cagr"],
            cost3=q.perf(cfg_nav(cfg, cost=0.003))["cagr"],
            s1=sub_perf(nav, "20180101", "20201231").get("cagr"),
            s2=sub_perf(nav, "20210101", "20231231").get("cagr"),
            s3=sub_perf(nav, "20240101", "20261231").get("cagr")))

    # walk-forward: annualised 2018-2022 from yearly bucket, then OOS 2023-2026
    for r in rows_all:
        y = r["yearly"]
        growth = np.prod([1 + y.get(str(yy), 0) for yy in range(2018, 2023)])
        r["cagr_train"] = float(growth ** (1 / 5) - 1)
    best_train = max(rows_all, key=lambda r: r["cagr_train"])
    oos = sub_perf(cfg_nav(best_train), "20230101", "20261231")

    out = dict(window=[dates[0], dates[-1]], cost=COST, n_configs=len(rows_all),
               grid=rows, refinement=ref_rows, top=top, baseline=base, robust=robust,
               walk_forward=dict(chosen=best_train, oos=oos))
    with open(os.path.join(OUTDIR, "tuning_results.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved tuning_results.json %.1fs" % (time.time() - t0))
    for r in rows_all[:10]:
        print("%-14s p<=%3.0f prem<=%3.0f n=%2d mom=%s | CAGR %6.2f%% MDD %6.2f%% Sharpe %.2f lag1 %5.1f%%"
              % (r["score"], r["price_max"], r["prem_max"], r["n"], r.get("min_mom"),
                 r["cagr"] * 100, r["mdd"] * 100, r["sharpe"], r.get("cagr_lag1", float("nan")) * 100))
    print("baseline:", round(base["cagr"] * 100, 2),
          "| train-best:", best_train["score"], round(best_train["cagr_train"] * 100, 1),
          "| OOS(2023-26):", round(oos.get("cagr", 0) * 100, 1))


if __name__ == "__main__":
    main()
