"""Run the convertible-bond strategy family and persist results for the report."""
import os, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
FIGS = os.path.join(OUT, "figs")
os.makedirs(FIGS, exist_ok=True)
for f in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
          "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]:
    if os.path.exists(f):
        fm.fontManager.addfont(f)
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP", "Noto Sans CJK SC",
                                   "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

C_MAIN, C_BENCH, C_MKT, C_GREY = "#c0392b", "#2c3e50", "#7f8c8d", "#bdc3c7"

PRIMARY = dict(n_hold=15, min_price=80, max_price=150, min_listed_days=30,
               min_size=0.3, delist_buffer=10, max_size=5.0)
ALLMKT = dict(n_hold=15, min_price=80, max_price=150, min_listed_days=30,
              min_size=0.5, delist_buffer=10)

def savefig(fig, name):
    path = os.path.join(FIGS, name)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return name

def main():
    panel = q.load_panel()
    basic = q.load_basic()
    calls = q.load_calls()
    dates = sorted(panel["trade_date"].unique())
    df = q.build_universe(panel, basic, dates, calls)
    df["score"] = df["close"] + df["premium"]
    _px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    df["mom4"] = _px.pct_change(4).stack().reindex(
        df.set_index(["trade_date", "ts_code"]).index).values
    idx = q.load_index()

    # ---------- market statistics ----------
    rows = []
    for d, g in df.groupby("trade_date"):
        rows.append(dict(date=d, n=len(g), med_price=g["close"].median(),
                         med_prem=g["premium"].median(), size=g["issue_size"].sum(),
                         n_high=g["close"].ge(130).sum(), n_low=g["close"].le(100).sum()))
    mkt = pd.DataFrame(rows).sort_values("date")
    mkt["year"] = mkt["date"].str[:4]
    mkt.to_csv(os.path.join(OUT, "market_stats.csv"), index=False)

    def run(rules, cost=0.001, lag=0):
        return q.backtest(df, basic, dates, rules, cost=cost, lag=lag)

    configs = {
        "小盘双低": (PRIMARY, 0.001, 0),
        "全市场双低": (ALLMKT, 0.001, 0),
        "小盘低价": ({**PRIMARY, "price_score": True}, 0.001, 0),
        "小盘双低·20只": ({**PRIMARY, "n_hold": 20}, 0.001, 0),
        "小盘双低·≤3亿": ({**PRIMARY, "max_size": 3.0}, 0.001, 0),
    }
    res, navs, holds_map = {}, {}, {}
    for name, (rules, cost, lag) in configs.items():
        df["score"] = df["close"] if rules.get("price_score") else df["close"] + df["premium"]
        nav, holds = run(rules, cost, lag)
        navs[name], holds_map[name] = nav, holds
        p = q.perf(nav)
        res[name] = dict(
            perf={k: float(v) for k, v in p.items()},
            yearly={k: float(v) for k, v in q.yearly_returns(nav).items()},
            turnover=float(np.mean([h[2] for h in holds]) * 52))
    df["score"] = df["close"] + df["premium"]

    dates_bt = navs["小盘双低"].index
    idxs = idx.reindex(idx.index.union(dates_bt)).sort_index().ffill().reindex(dates_bt)
    bench = idxs / idxs.iloc[0]
    px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    ew_r = px.pct_change().shift(-1).mean(axis=1, skipna=True)
    ew = (1 + ew_r.reindex(dates_bt).fillna(0)).cumprod()
    ew = ew / ew.iloc[0]

    # ---------- figures ----------
    fig, (ax0, ax1) = plt.subplots(2, 1, figsize=(10, 5.4), sharex=True,
                                   gridspec_kw={"height_ratios": [1, 2.2]})
    ax0.bar(pd.to_datetime(mkt["date"]), mkt["n"], color="#dfe6e9", width=5)
    ax0.set_ylabel("存续数量（只）"); ax0.grid(alpha=.2, axis="y")
    ax0.set_title("可转债市场：存量数量、价格与估值", fontsize=12, loc="left")
    ax1.plot(pd.to_datetime(mkt["date"]), mkt["med_price"], color=C_MAIN, lw=1.6, label="中位价格（元）")
    ax1.set_ylabel("价格（元）"); ax1.grid(alpha=.2)
    ax1b = ax1.twinx()
    ax1b.plot(pd.to_datetime(mkt["date"]), mkt["med_prem"], color="#2980b9", lw=1.3, label="中位溢价率（%）")
    ax1b.set_ylabel("溢价率（%）")
    h1, l1 = ax1.get_legend_handles_labels(); h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=9, frameon=False)
    fig1 = savefig(fig, "market.png")

    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(pd.to_datetime(navs["小盘双低"].index), navs["小盘双低"].values, color=C_MAIN, lw=2.0, label="小盘双低")
    ax.plot(pd.to_datetime(bench.index), bench.values, color=C_BENCH, lw=1.5, label="中证转债指数")
    ax.plot(pd.to_datetime(ew.index), ew.values, color=C_MKT, lw=1.2, ls="--", label="全市场等权")
    ax.set_yscale("log")
    from matplotlib.ticker import ScalarFormatter, NullFormatter
    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6])
    ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
    ax.set_title("净值曲线（对数坐标，起点=1）", fontsize=12, loc="left")
    fig2 = savefig(fig, "nav.png")

    dd = q.drawdown(navs["小盘双低"]); bdd = q.drawdown(bench)
    fig, ax = plt.subplots(figsize=(10, 3.4))
    ax.fill_between(pd.to_datetime(dd.index), dd.values * 100, 0, color=C_MAIN, alpha=.35, label="小盘双低")
    ax.plot(pd.to_datetime(bdd.index), bdd.values * 100, color=C_BENCH, lw=1.1, label="中证转债")
    ax.set_ylabel("%"); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
    ax.set_title("回撤", fontsize=12, loc="left")
    fig3 = savefig(fig, "dd.png")

    yrs = sorted(set(res["小盘双低"]["yearly"]) & set(q.yearly_returns(bench).index))
    sv = [res["小盘双低"]["yearly"].get(y, np.nan) * 100 for y in yrs]
    bv = [q.yearly_returns(bench).get(y, np.nan) * 100 for y in yrs]
    x = np.arange(len(yrs)); w = .38
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.bar(x - w/2, sv, w, color=C_MAIN, label="小盘双低")
    ax.bar(x + w/2, bv, w, color=C_BENCH, alpha=.85, label="中证转债")
    ax.set_xticks(x); ax.set_xticklabels(yrs); ax.axhline(0, color="#333", lw=.8)
    ax.set_ylabel("%"); ax.grid(axis="y", alpha=.25); ax.legend(frameon=False, fontsize=9)
    ax.set_title("年度收益率对比", fontsize=12, loc="left")
    fig4 = savefig(fig, "yearly.png")

    r = navs["小盘双低"].pct_change()
    roll = (1 + r).rolling(52).apply(np.prod, raw=True) - 1
    rb = (1 + bench.pct_change()).rolling(52).apply(np.prod, raw=True) - 1
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.plot(pd.to_datetime(roll.index), roll.values * 100, color=C_MAIN, lw=1.5, label="小盘双低")
    ax.plot(pd.to_datetime(rb.index), rb.values * 100, color=C_BENCH, lw=1.0, label="中证转债")
    ax.axhline(0, color="#333", lw=.7); ax.set_ylabel("%"); ax.grid(alpha=.25)
    ax.legend(frameon=False, fontsize=9); ax.set_title("滚动一年收益率", fontsize=12, loc="left")
    fig5 = savefig(fig, "rolling.png")

    # ---------- portfolio characteristics ----------
    by_date_idx = {d: g.set_index("ts_code") for d, g in df.groupby("trade_date")}
    chars = []
    for d, codes, to, c in holds_map["小盘双低"]:
        g = by_date_idx.get(d)
        if not codes or g is None:
            continue
        sub = g.loc[[x for x in codes if x in g.index]]
        chars.append(dict(date=d, price=float(sub["close"].mean()),
                          prem=float(sub["premium"].mean()), size=float(sub["issue_size"].mean()),
                          n=len(sub), turnover=to))
    chars = pd.DataFrame(chars).sort_values("date")
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 5.2), sharex=True)
    ax1.plot(pd.to_datetime(chars["date"]), chars["price"], color=C_MAIN, lw=1.6, label="组合平均价格")
    m = mkt.set_index("date").reindex(chars["date"])
    ax1.plot(pd.to_datetime(chars["date"]), m["med_price"].values, color=C_GREY, lw=1.1, label="市场中位价格")
    ax1.set_ylabel("元"); ax1.grid(alpha=.22); ax1.legend(frameon=False, fontsize=9, ncol=2)
    ax2.plot(pd.to_datetime(chars["date"]), chars["prem"], color="#2980b9", lw=1.6, label="组合平均溢价率")
    ax2.plot(pd.to_datetime(chars["date"]), m["med_prem"].values, color=C_GREY, lw=1.1, label="市场中位溢价率")
    ax2.set_ylabel("%"); ax2.grid(alpha=.22); ax2.legend(frameon=False, fontsize=9, ncol=2)
    ax1.set_title("组合持仓特征：低溢价 + 小规模", fontsize=12, loc="left")
    fig6 = savefig(fig, "chars.png")

    # ---------- sensitivity ----------
    grid = []
    for size in [3, 5, 8, 10, None]:
        for n in [10, 15, 20]:
            rules = {**PRIMARY, "max_size": size, "n_hold": n}
            nav, _ = run(rules)
            p = q.perf(nav)
            grid.append(dict(size=size if size else 0, n=n, cagr=p["cagr"], mdd=p["mdd"],
                             sharpe=p["sharpe"], total=p["total"]))
    cap = []
    for c in [110, 120, 130, 150, 180]:
        nav, _ = run({**PRIMARY, "max_price": c})
        p = q.perf(nav)
        cap.append(dict(cap=c, cagr=p["cagr"], mdd=p["mdd"], sharpe=p["sharpe"]))
    exe = []
    for lag in [0, 1]:
        for c in [0.0, 0.001, 0.002, 0.003]:
            nav, _ = run(PRIMARY, cost=c, lag=lag)
            p = q.perf(nav)
            exe.append(dict(lag=lag, cost=c, cagr=p["cagr"], total=p["total"], mdd=p["mdd"]))

    # ---------- optimization test (few holdings) ----------
    opt_score = df["close"] + df["premium"] + 1.0 * df["issue_size"]
    opt_rows, opt_navs = [], {}
    opt_cfgs = [
        ("基准 · 10 只", {**PRIMARY, "n_hold": 10}, False),
        ("优化 · 10 只", {**PRIMARY, "n_hold": 10, "min_mom": -0.10}, True),
        ("基准 · 5 只", {**PRIMARY, "n_hold": 5}, False),
        ("优化 · 5 只", {**PRIMARY, "n_hold": 5, "min_mom": -0.10}, True),
    ]
    for label, rules, use_opt in opt_cfgs:
        df["score"] = opt_score if use_opt else df["close"] + df["premium"]
        nav, hs = run(rules)
        opt_navs[label] = nav
        pf = q.perf(nav)
        opt_rows.append(dict(label=label, n=rules["n_hold"], cagr=float(pf["cagr"]),
                             mdd=float(pf["mdd"]), sharpe=float(pf["sharpe"]),
                             total=float(pf["total"]),
                             turnover=float(np.mean([h[2] for h in hs]) * 52)))
    df["score"] = df["close"] + df["premium"]

    # what did NOT work
    failed_cfgs = [
        ("双周调仓", {**PRIMARY, "n_hold": 10, "rebalance_every": 2}, False),
        ("换手缓冲 5 分", {**PRIMARY, "n_hold": 10, "buffer": 5}, False),
        ("动量 > 0（追涨）", {**PRIMARY, "n_hold": 10, "min_mom": 0.0}, False),
        ("价格下限 100 元", {**PRIMARY, "n_hold": 10, "min_price": 100}, False),
        ("溢价权重 0.5（更重价格）", {**PRIMARY, "n_hold": 10}, "prem05"),
    ]
    failed_rows = []
    for label, rules, mode in failed_cfgs:
        df["score"] = (df["close"] + 0.5 * df["premium"]) if mode == "prem05" else (df["close"] + df["premium"])
        nav, hs = run(rules)
        pf = q.perf(nav)
        failed_rows.append(dict(label=label, cagr=float(pf["cagr"]), mdd=float(pf["mdd"]),
                                sharpe=float(pf["sharpe"])))
    df["score"] = df["close"] + df["premium"]
    # execution sensitivity for the optimized 10-name portfolio
    df["score"] = opt_score
    _nav1, _ = run({**PRIMARY, "n_hold": 10, "min_mom": -0.10}, lag=1)
    _pf1 = q.perf(_nav1)
    opt_lag = dict(cagr=float(_pf1["cagr"]), mdd=float(_pf1["mdd"]))
    df["score"] = df["close"] + df["premium"]

    fig, ax = plt.subplots(figsize=(10, 4.3))
    for (label, _, _), col, ls in zip(opt_cfgs, ["#95a5a6", "#c0392b", "#bdc3c7", "#e67e22"],
                                      ["--", "-", "--", "-"]):
        s_ = opt_navs[label]
        ax.plot(pd.to_datetime(s_.index), s_.values, color=col, lw=1.8 if "优化" in label else 1.2,
                ls=ls, label=label)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(ScalarFormatter()); ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6])
    ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
    ax.set_title("少量持仓优化：动量过滤 + 小规模倾斜", fontsize=12, loc="left")
    fig8 = savefig(fig, "opt_few.png")

    # ---------- rank offset test ----------
    rank_cfgs = [("前 5 只", 0, 5), ("第 6–10 只", 5, 5), ("前 10 只", 0, 10),
                 ("第 6–15 只", 5, 10), ("前 15 只（现策略）", 0, 15)]
    rank_res, rank_navs = [], {}
    for label, skip, n in rank_cfgs:
        rules = {**PRIMARY, "n_hold": n, "skip": skip}
        nav, hs = run(rules)
        rank_navs[label] = nav
        pf = q.perf(nav)
        rank_res.append(dict(label=label, skip=skip, n=n, cagr=float(pf["cagr"]),
                             mdd=float(pf["mdd"]), sharpe=float(pf["sharpe"]),
                             total=float(pf["total"]),
                             turnover=float(np.mean([h[2] for h in hs]) * 52),
                             hold=float(np.mean([len(h[1]) for h in hs]))))

    fig, ax = plt.subplots(figsize=(10, 4.4))
    colors = ["#c0392b", "#e67e22", "#2c3e50", "#2980b9", "#95a5a6"]
    styles = ["-", "-", "-", "-", "--"]
    for (label, _, _), col, ls in zip(rank_cfgs, colors, styles):
        s_ = rank_navs[label]
        ax.plot(pd.to_datetime(s_.index), s_.values, color=col, lw=1.8 if "现策略" not in label else 1.4,
                ls=ls, label=label)
    ax.set_yscale("log")
    from matplotlib.ticker import ScalarFormatter, NullFormatter
    ax.yaxis.set_major_formatter(ScalarFormatter()); ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6])
    ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9, ncol=2)
    ax.set_title("持仓数量与排名偏移：跳过最便宜的 5 只并没有更好", fontsize=12, loc="left")
    fig7 = savefig(fig, "rank_test.png")

    # ---------- latest holdings ----------
    last_date = dates[-1]
    snap = df[df.trade_date == last_date].copy()
    snap = snap[q.eligible(snap, PRIMARY)].sort_values("score").head(15)
    latest = [dict(code=r_.ts_code, name=r_.bond_short_name, price=float(r_.close),
                   premium=float(r_.premium), score=float(r_.score), size=float(r_.issue_size),
                   value=float(r_.cb_value), pct=float(r_.pct_chg)) for r_ in snap.itertuples()]

    # ---------- contribution ----------
    rets_all = px.pct_change().shift(-1)
    contrib = {}
    for d, codes, to, c in holds_map["小盘双低"]:
        if not codes:
            continue
        w = 1 / len(codes)
        for code in codes:
            v = rets_all.loc[d, code] if code in rets_all.columns else np.nan
            if pd.notna(v):
                contrib[code] = contrib.get(code, 0.0) + w * float(v)
    names = basic.set_index("ts_code")["bond_short_name"].to_dict()
    contrib = sorted(contrib.items(), key=lambda kv: -kv[1])
    contrib_top = [dict(code=c, name=names.get(c, c), contrib=float(v)) for c, v in contrib[:10]]
    contrib_bot = [dict(code=c, name=names.get(c, c), contrib=float(v)) for c, v in contrib[-5:]]

    # ---------- drawdown episode ----------
    _nav = navs["小盘双低"]; _dd = _nav / _nav.cummax() - 1
    _trough = _dd.idxmin(); _peak = _nav.loc[:_trough].idxmax()
    dd_period = dict(peak=str(_peak), trough=str(_trough), depth=float(_dd.min()))

    yearly_tbl = []
    for y in sorted(set(mkt["year"])):
        my = mkt[mkt.year == y]
        yearly_tbl.append(dict(year=y, n=float(my["n"].mean()),
                               med_price=float(my["med_price"].mean()),
                               med_prem=float(my["med_prem"].mean()),
                               med_size=float(my["size"].mean())))

    out = dict(
        generated=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
        start=dates[0], end=dates[-1], nav_start=dates_bt[0], n_dates=len(dates),
        n_bonds=int(df.ts_code.nunique()),
        strategies=res,
        bench=dict(perf={k: float(v) for k, v in q.perf(bench).items()},
                   yearly={k: float(v) for k, v in q.yearly_returns(bench).items()}),
        ew=dict(perf={k: float(v) for k, v in q.perf(ew).items()},
                yearly={k: float(v) for k, v in q.yearly_returns(ew).items()}),
        nav={k: {d: float(v) for d, v in s.items()} for k, s in navs.items()},
        bench_nav={d: float(v) for d, v in bench.items()},
        ew_nav={d: float(v) for d, v in ew.items()},
        market=yearly_tbl, latest=latest, contrib=contrib_top, contrib_bot=contrib_bot,
        sensitivity=dict(grid=grid, cap=cap, exe=exe),
        rank_test=rank_res,
        opt_test=opt_rows,
        failed_test=failed_rows,
        opt_lag=opt_lag,
        opt_nav={k: {d: float(v) for d, v in s_.items()} for k, s_ in opt_navs.items()},
        rank_nav={k: {d: float(v) for d, v in s_.items()} for k, s_ in rank_navs.items()},
        dd_period=dd_period,
        chars={k: [float(x) for x in chars[k]] for k in ["price", "prem"]},
        chars_dates=list(chars["date"]),
        avg_size=float(chars["size"].mean()),
        avg_hold=float(chars["n"].mean()),
        avg_premium=float(df["premium"].median()),
        last_market=dict(date=mkt["date"].iloc[-1], n=int(mkt["n"].iloc[-1]),
                         med_price=float(mkt["med_price"].iloc[-1]),
                         med_prem=float(mkt["med_prem"].iloc[-1])),
        figs=[fig1, fig2, fig3, fig4, fig5, fig6],
    )
    with open(os.path.join(OUT, "results.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False)
    print(json.dumps({k: {kk: round(vv, 4) for kk, vv in v["perf"].items()} for k, v in res.items()},
                     indent=2, ensure_ascii=False))
    print("bench", {k: round(float(v), 4) for k, v in q.perf(bench).items()})
    print("ew", {k: round(float(v), 4) for k, v in q.perf(ew).items()})
    print("latest", pd.DataFrame(latest).to_string())

if __name__ == "__main__":
    main()
