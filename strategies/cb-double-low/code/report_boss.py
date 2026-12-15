#!/usr/bin/env python3
"""Render reports/20_cb_report.html: boss-facing report with rules + backtest tables (no audit)."""
import os, sys, json, base64, io
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUTDIR = os.path.join(PKG, "data_summary")
REPORTS = os.path.join(PKG, "reports")


plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "Noto Sans CJK JP", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
BLUE, RED, GREY = "#2c6fb8", "#c0392b", "#95a5a6"


def img(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()


def pct(x):
    return "%.1f%%" % (x * 100)


def main():
    N = json.load(open(os.path.join(OUTDIR, "n_sweep.json")))
    L = json.load(open(os.path.join(OUTDIR, "lab_results.json")))
    NDATES = pd.to_datetime(L["nav_dates"], format="%Y%m%d")
    D5 = json.load(open(os.path.join(OUTDIR, "def5_sweep.json")))
    DG = json.load(open(os.path.join(OUTDIR, "dd_grid5.json")))
    FQ = json.load(open(os.path.join(OUTDIR, "freq_sweep.json")))
    R = {r["n"]: r for r in N["results"]}
    n5 = R[5]
    n5nav = pd.Series(n5["nav"], index=NDATES)
    _r = n5nav.pct_change().dropna()
    n5["vol"] = float(_r.std() * np.sqrt(52))
    n5["win"] = float((_r > 0).mean())

    # current holdings
    df = pd.read_pickle(os.path.join(OUTDIR, "lab_panel.pkl"))
    b = q.load_basic().set_index("ts_code")
    df["maturity_date"] = df["ts_code"].map(b["maturity_date"])
    df["stk_name"] = df["ts_code"].map(b["stk_short_name"])
    df["days_to_mat"] = (pd.to_datetime(df["maturity_date"], format="%Y%m%d", errors="coerce")
                         - pd.to_datetime(df["trade_date"], format="%Y%m%d", errors="coerce")).dt.days
    d = sorted(df["trade_date"].unique())[-1]
    snap = df[df["trade_date"] == d].copy()
    rules = dict(lab.BASE_RULES)
    rules.update(max_price=140, min_mom=-0.10, n_hold=5)
    m = q.eligible(snap, rules) & (snap["days_to_mat"] > 365) & (
        ~snap["stk_name"].astype(str).str.contains("ST", na=False))
    hold = snap[m].assign(score=snap[m]["close"] + snap[m]["premium"] + snap[m]["issue_size"]).sort_values("score").head(5)

    hrows = "".join(
        "<tr><td>%d</td><td>%s</td><td>%s</td><td>%.2f</td><td>%.1f%%</td><td>%.2f</td><td>%.1f%%</td><td>%.1f</td><td>20%%</td></tr>"
        % (i, r.ts_code, r.bond_short_name, r.close, r.premium, r.issue_size, r.mom4 * 100, r.score)
        for i, r in enumerate(hold.itertuples(), 1))

    # yearly table
    fs = lambda x: ("%+.1f%%" % (x * 100))
    ytab = ""
    for y in sorted(n5["yearly"].keys()):
        ret = n5["yearly"][y]
        # yearly mdd from nav
        nav = pd.Series(n5["nav"], index=NDATES)
        sub = nav[nav.index.year == int(y)]
        mdd = float((sub / sub.cummax() - 1).min()) if len(sub) > 1 else np.nan
        r = sub.pct_change().dropna()
        vol = float(r.std() * np.sqrt(52)) if len(r) > 2 else np.nan
        sharpe = (ret - 0.02) / vol if vol and vol > 0 else np.nan
        ytab += ("<tr><td>%s</td><td class='%s'>%s</td><td class='neg'>%.1f%%</td><td>%.1f%%</td><td>%.2f</td></tr>"
                 % (y, "pos" if ret >= 0 else "neg", fs(ret), mdd * 100, vol * 100, sharpe))

    # N comparison
    comp = "".join(
        "<tr%s><td>%d 只</td><td>%.2f%%</td><td>%.2f%%</td><td>%.2f</td><td>%.2f%%</td><td>%.2f%%</td></tr>"
        % (' class="hl"' if r["n"] == 5 else "", r["n"], r["cagr"] * 100, r["mdd"] * 100, r["sharpe"],
           r["lag1"] * 100, r["cost3"] * 100) for r in N["results"])

    # defense comparison
    dr = {r["name"]: r for r in D5["results"]}
    grid = {(round(r["thr"], 2), r["factor"]): r for r in DG["results"]}
    show_def = [("每周调仓（基准）", dr["5只 周频（基准）"]), ("每月调仓", dr["5只 月频"]),
                ("回撤8%降至半仓", dr["5只 + 回撤8%半仓"]), ("回撤10%降至半仓", dr["5只 + 回撤10%半仓"]),
                ("回撤10%降至七成", grid[(0.10, 0.7)]), ("回撤14%降至七成", grid[(0.14, 0.7)])]
    dtab = "".join("<tr%s><td>%s</td><td>%.2f%%</td><td>%.2f%%</td><td>%.2f</td><td>%.2f</td></tr>"
                   % (' class="hl"' if "基准" in nm else "", nm, r["cagr"] * 100, r["mdd"] * 100,
                      r["sharpe"], r["calmar"]) for nm, r in show_def)

    # drawdown episodes
    nav5 = pd.Series(n5["nav"], index=NDATES)
    peak = nav5.cummax()
    ddv = (nav5 / peak - 1).values
    idx = nav5.index
    eps, i = [], 0
    while i < len(ddv):
        if ddv[i] >= -1e-9:
            i += 1
            continue
        s = max(i - 1, 0)
        t = i
        while i < len(ddv) and ddv[i] < 0:
            if ddv[i] < ddv[t]:
                t = i
            i += 1
        e = min(i - 1, len(ddv) - 1)
        if ddv[t] < -0.005:
            eps.append((idx[s], idx[t], idx[e], ddv[t], e - s, t - s))
    eps.sort(key=lambda x: x[3])
    ddtab = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td class='neg'>%.1f%%</td><td>%d 周</td><td>%d 周</td></tr>"
                    % (a.strftime("%Y-%m-%d"), b2.strftime("%Y-%m-%d"), c.strftime("%Y-%m-%d"),
                       dpt * 100, dur, rec) for a, b2, c, dpt, dur, rec in eps[:5])

    # ---------- charts ----------
    n10 = R[10]
    nav10 = pd.Series(n10["nav"], index=NDATES)
    bench = pd.Series(L["bench_nav"], index=NDATES)

    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.plot(n5nav.index, n5nav.values, lw=1.9, color=RED, label="5 只组合")
    ax.plot(nav10.index, nav10.values, lw=1.4, color=BLUE, label="10 只组合（对照）")
    ax.plot(bench.index, bench.values, lw=1.2, ls="--", color=GREY, label="中证转债指数")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%.1fx" % v))
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_title("净值曲线（2018-01 = 1，对数坐标）", fontsize=12)
    fig.tight_layout()
    eq_png = img(fig)

    fig, ax = plt.subplots(figsize=(11, 3.2))
    for s2, c, lb in [(n5nav, RED, "5 只组合"), (nav10, BLUE, "10 只组合")]:
        dd = (s2 / s2.cummax() - 1) * 100
        ax.plot(dd.index, dd.values, lw=1.3, color=c, label=lb)
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_ylabel("%")
    ax.set_title("回撤曲线（水下曲线）", fontsize=12)
    fig.tight_layout()
    dd_png = img(fig)

    years = sorted(n5["yearly"].keys())
    r5 = [n5["yearly"][y] * 100 for y in years]
    r10 = [n10["yearly"][y] * 100 for y in years]
    x = np.arange(len(years))
    fig, ax = plt.subplots(figsize=(11, 3.6))
    ax.bar(x - 0.2, r5, 0.4, color=RED, label="5 只组合")
    ax.bar(x + 0.2, r10, 0.4, color=BLUE, alpha=.8, label="10 只组合")
    ax.axhline(0, color="#555", lw=.8)
    ax.set_xticks(x)
    ax.set_xticklabels(years)
    ax.set_ylabel("%")
    ax.legend(fontsize=9)
    ax.grid(alpha=.2, axis="y")
    ax.set_title("年度收益对比", fontsize=12)
    fig.tight_layout()
    bar_png = img(fig)

    fq_tab = "".join(
        "<tr%s><td>%s</td><td>%.2f%%</td><td>%.2f%%</td><td>%.2f</td><td>%.2f%%</td><td>%.2f%%</td></tr>"
        % (' class="hl"' if r["every"] == 1 else "", r["label"], r["cagr"] * 100, r["mdd"] * 100,
           r["sharpe"], r["lag1"] * 100, r["cost3"] * 100) for r in FQ["results"])

    fy = {r["label"]: r["yearly"] for r in FQ["results"]}
    fyrs = sorted(fy["每周"].keys())
    fq_year = "".join(
        "<tr><td>%s</td><td class='%s'>%+.1f%%</td><td class='%s'>%+.1f%%</td><td class='%s'>%+.1f%%</td></tr>"
        % (y, "pos" if fy["每周"][y] >= 0 else "neg", fy["每周"][y] * 100,
           "pos" if fy["双周"][y] >= 0 else "neg", fy["双周"][y] * 100,
           "pos" if fy["每月"][y] >= 0 else "neg", fy["每月"][y] * 100) for y in fyrs)

    # ---------- monthly table ----------
    mnav = n5nav.resample("ME").last()
    mret = mnav.pct_change()
    mret.iloc[0] = mnav.iloc[0] / n5nav.iloc[0] - 1
    mdf = pd.DataFrame({"y": mret.index.year, "m": mret.index.month, "r": mret.values})
    piv = mdf.pivot(index="y", columns="m", values="r")
    months = list(range(1, 13))

    def cell(v):
        if pd.isna(v):
            return "<td class='na'>—</td>"
        a = min(abs(v) / 0.10, 1.0) * 0.55
        col = "rgba(30,132,73,%.2f)" % a if v >= 0 else "rgba(192,57,43,%.2f)" % a
        return "<td style='background:%s'>%+.1f%%</td>" % (col, v * 100)

    mt = ""
    for y in piv.index:
        mt += "<tr><td class='sname'>%d</td>" % y
        for m in months:
            v = piv.loc[y, m] if m in piv.columns else np.nan
            mt += cell(v)
        yr = n5["yearly"].get(str(y))
        mt += "<td class='%s'><b>%+.1f%%</b></td></tr>" % ("pos" if (yr or 0) >= 0 else "neg", (yr or 0) * 100)
    mhead = "".join("<th>%d月</th>" % m for m in months)
    npos = float((mret > 0).mean())
    mmean = float(mret.mean())
    mmed = float(mret.median())

    # ---------- underlying stock info ----------
    STOCK = {
        "113695.SH": ("603097.SH", "江苏华辰", "电力设备", "输配电设备：节能变压器、箱变、智能成套设备"),
        "123189.SZ": ("300967.SZ", "晓鸣股份", "农林牧渔", "蛋鸡制种与商品代雏鸡，农业养殖"),
        "123199.SZ": ("300452.SZ", "山河药辅", "医药生物", "药用辅料，制剂辅料研发生产"),
        "113686.SH": ("603289.SH", "泰瑞机器", "机械设备", "注塑机/模压成型设备，汽车零部件客户"),
        "127059.SZ": ("002753.SZ", "永东股份", "基础化工", "炭黑及橡胶助剂"),
    }
    stk_rows = ""
    for i, r in enumerate(hold.itertuples(), 1):
        sc, sname, ind, biz = STOCK.get(r.ts_code, ("", "", "", ""))
        cp = float(b.loc[r.ts_code, "conv_price"]) if r.ts_code in b.index else np.nan
        sp = r.cb_value * cp / 100 if pd.notna(r.cb_value) and pd.notna(cp) else np.nan
        stk_rows += ("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                     "<td>%.2f</td><td class='%s'>%+.1f%%</td><td>%.1f%%</td></tr>"
                     % (i, r.ts_code, r.bond_short_name, sc, sname, ind,
                        sp, "pos" if r.stk_mom4 >= 0 else "neg", r.stk_mom4 * 100, r.premium))

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>可转债双低策略：规则与回测数据</title><style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;background:#f4f6f8;color:#22303c;margin:0}}
.wrap{{max-width:1150px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:25px;margin:0 0 6px}} h2{{font-size:18px;margin:32px 0 10px;border-left:4px solid #c0392b;padding-left:10px}}
h3{{font-size:14.5px;margin:16px 0 8px}}
.sub{{color:#5d6d7e;font-size:13px}}
.card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:16px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}}
.kpi{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.07)}}
.kpi .v{{font-size:22px;font-weight:700}} .kpi .l{{font-size:12px;color:#7b8a99;margin-top:2px}}
.kpi .s{{font-size:11px;color:#9aa7b4}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;font-weight:600}} td:first-child,th:first-child{{text-align:left}}
td.pos{{color:#1e8449}} td.na{{color:#b0b8c0}} td.neg{{color:#c0392b}} tr.hl{{background:#fff7e6}}
pre{{background:#f7f9fb;padding:12px;border-radius:6px;font-size:12.5px;line-height:1.7;overflow:auto}}
ul{{line-height:1.8;font-size:13.5px}} p{{font-size:13.5px;line-height:1.75}}
.foot{{color:#93a1ad;font-size:11.5px;margin-top:36px;border-top:1px solid #dfe6ec;padding-top:12px}}
</style></head><body><div class="wrap">
<h1>可转债双低策略：规则与回测数据</h1>
<div class="sub">{N['window'][0]}～{N['window'][1]} · 周频调仓 · 单边成本 0.1% · 5 只等权 · 数据为研究包内置缓存</div>

<div class="kpis">
<div class="kpi"><div class="v" style="color:#c0392b">{n5['cagr']*100:.1f}%</div><div class="l">年化收益</div><div class="s">9 年总收益 {(n5['nav'][-1]-1)*100:.0f}%</div></div>
<div class="kpi"><div class="v">{n5['mdd']*100:.1f}%</div><div class="l">最大回撤</div><div class="s">Calmar {n5['calmar']:.2f}</div></div>
<div class="kpi"><div class="v">{n5['sharpe']:.2f}</div><div class="l">Sharpe</div><div class="s">周胜率 {n5['win']*100:.1f}%</div></div>
<div class="kpi"><div class="v">{n5['lag1']*100:.1f}%</div><div class="l">lag1 年化（次日成交）</div><div class="s">成本 0.3% 时 {n5['cost3']*100:.1f}%</div></div>
</div>

<h2>1. 策略概述</h2>
<div class="card"><p>每个周五收盘，把全市场可转债按「双低得分」从低到高排序，剔除不合格标的，买入最便宜的 5 只，等权持有，下周继续。</p>
<p><b>双低得分 = 收盘价(元) + 转股溢价率(%) + 1.0 × 发行规模(亿元)</b>，得分越低越便宜。</p></div>

<h2>2. 选债标准</h2>
<div class="card"><table><thead><tr><th>项目</th><th>规则</th><th>说明</th></tr></thead><tbody>
<tr><td>品种</td><td>沪深可转债</td><td>剔除可交换债 EB（132xxx）</td></tr>
<tr><td>上市时间</td><td>≥ 30 天</td><td>避开上市初期数据失真</td></tr>
<tr><td>价格</td><td>80 ～ 140 元</td><td>原基准 150，调优后收紧</td></tr>
<tr><td>转股溢价率</td><td>-50% ～ 200%</td><td>不收紧上限</td></tr>
<tr><td>发行规模</td><td>0.3 ～ 5.0 亿元</td><td>小盘转债是超额来源</td></tr>
<tr><td>剩余期限</td><td>&gt; 1 年</td><td>剔除临近到期/强赎博弈</td></tr>
<tr><td>4 周动量</td><td>≥ -10%</td><td>避免接飞刀</td></tr>
<tr><td>正股</td><td>剔除 ST / *ST</td><td>风控要求</td></tr>
<tr><td>强赎</td><td>公告实施强赎/到期赎回剔除</td><td>按公告日剔除</td></tr>
<tr><td>退市</td><td>距退市 &gt; 10 个交易日</td><td>避免持有到摘牌</td></tr>
</tbody></table></div>

<h2>3. 调仓标准</h2>
<div class="card"><table><thead><tr><th>环节</th><th>规则</th></tr></thead><tbody>
<tr><td>调仓频率</td><td>每周一次，周五收盘（节假日顺延前一交易日）</td></tr>
<tr><td>持仓数量</td><td>5 只，等权各 20%</td></tr>
<tr><td>换仓方式</td><td>掉出前 5 卖出、新进前 5 买入、仍在名单不动</td></tr>
<tr><td>止损止盈</td><td>不设（实测会降低收益）</td></tr>
<tr><td>费用</td><td>单边 0.1%，按换手双边计</td></tr>
<tr><td>成交假设</td><td>回测按信号日收盘价；实盘延迟参考 lag1 口径 {n5['lag1']*100:.1f}%</td></tr>
</tbody></table></div>

<h2>4. 回测绩效总表</h2>
<div class="card"><table><thead><tr><th>指标</th><th>5 只组合</th></tr></thead><tbody>
<tr><td>年化收益</td><td class="pos">{n5['cagr']*100:.2f}%</td></tr>
<tr><td>累计收益</td><td class="pos">{(n5['nav'][-1]-1)*100:.0f}%</td></tr>
<tr><td>最大回撤</td><td class="neg">{n5['mdd']*100:.2f}%</td></tr>
<tr><td>年化波动率</td><td>{n5['vol']*100:.1f}%</td></tr>
<tr><td>Sharpe（rf=2%）</td><td>{n5['sharpe']:.2f}</td></tr>
<tr><td>Calmar</td><td>{n5['calmar']:.2f}</td></tr>
<tr><td>周胜率</td><td>{n5['win']*100:.1f}%</td></tr>
</tbody></table></div>

<h2>5. 年度收益与年度回撤</h2>
<div class="card"><table><thead><tr><th>年份</th><th>年度收益</th><th>年内最大回撤</th><th>波动率</th><th>Sharpe</th></tr></thead><tbody>{ytab}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">年内回撤为该自然年内净值相对年内高点的最大跌幅，不跨年。</p></div>

<h2>6. 月度收益明细</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>年份</th>{mhead}<th>全年</th></tr></thead>
<tbody>{mt}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">共 {len(mret)} 个月：正收益月份 {npos*100:.1f}%，平均月收益 {mmean*100:+.2f}%，中位数 {mmed*100:+.2f}%。2026 年 12 月为不完整月份（数据截至 12-04）。</p></div>

<h2>7. 净值与回撤图</h2>
<div class="card"><img src="data:image/png;base64,{eq_png}">
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">净值曲线：5 只组合 9 年约 9 倍；同期 10 只组合约 7 倍，中证转债指数约 1.5 倍。</p></div>
<div class="card" style="margin-top:14px"><img src="data:image/png;base64,{dd_png}">
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">回撤曲线：两次最深回撤为 -18.3%（2023-02～2024-10，79 周）与 -17.5%（2026-03 起，尚未完全修复）。</p></div>
<div class="card" style="margin-top:14px"><img src="data:image/png;base64,{bar_png}">
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">年度收益对比：5 只在 2020、2025 明显跑赢 10 只，2019、2021 略低。</p></div>

<h2>8. 不同持仓只数对比</h2>
<div class="card"><table><thead><tr><th>持仓只数</th><th>年化</th><th>最大回撤</th><th>Sharpe</th><th>lag1 年化</th><th>成本 0.3%</th></tr></thead><tbody>{comp}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">5 只年化最高，8 只 Sharpe 最高、对执行延迟更不敏感。</p></div>

<h2>9. 调仓频率与回撤控制对比</h2>
<h3>9.1 每周 / 双周 / 每月调仓</h3>
<div class="card"><table><thead><tr><th>调仓频率</th><th>年化</th><th>最大回撤</th><th>Sharpe</th><th>lag1 年化</th><th>成本 0.3%</th></tr></thead><tbody>{fq_tab}</tbody></table></div>
<div class="card" style="margin-top:14px"><table><thead><tr><th>年份</th><th>每周</th><th>双周</th><th>每月</th></tr></thead><tbody>{fq_year}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">每周调仓显著优于双周/月频：双低是“按当期价格排序”的策略，拖一周以上，便宜的券已经被别人买走或价格已经修复。</p></div>

<h3 style="margin-top:22px">9.2 组合回撤控制</h3>
<div class="card"><table><thead><tr><th>方案</th><th>年化</th><th>最大回撤</th><th>Sharpe</th><th>Calmar</th></tr></thead><tbody>{dtab}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">回撤控制可把 -18% 压到 -15%～-17%，但会牺牲 2.7～6 个百分点年化；月频调仓与回撤控制叠加效果更差。</p></div>

<h2>10. 历史最大回撤区间</h2>
<div class="card"><table><thead><tr><th>高点</th><th>谷底</th><th>修复</th><th>幅度</th><th>总时长</th><th>下跌时长</th></tr></thead><tbody>{ddtab}</tbody></table></div>

<h2>11. 当前持仓（信号日 {d}）</h2>
<div class="card"><table><thead><tr><th>#</th><th>代码</th><th>转债</th><th>价格</th><th>溢价率</th><th>规模(亿)</th><th>4周动量</th><th>得分</th><th>权重</th></tr></thead>
<tbody>{hrows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">等权 20%，实际下单前按当天价格和强赎状态复核。仅供研究，不构成投资建议。</p></div>

<h2>12. 当前持仓的正股情况与行业</h2>
<div class="card"><table><thead><tr><th>#</th><th>转债代码</th><th>转债</th><th>正股代码</th><th>正股</th><th>行业</th><th>正股价格*</th><th>正股4周涨跌</th><th>转债溢价率</th></tr></thead>
<tbody>{stk_rows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">* 正股价格由转股价值反推：转股价值 × 转股价 ÷ 100，仅供参考，实际以行情软件为准。行业按申万一级分类整理。正股 4 周涨跌由转股价值变化近似（假设期间转股价未调整）。</p>
<p style="color:#7b8a97;font-size:12px;margin:6px 0 0">正股主营：江苏华辰（输配电设备）、晓鸣股份（蛋鸡制种）、山河药辅（药用辅料）、泰瑞机器（注塑机）、永东股份（炭黑/橡胶助剂）。</p></div>

<h2>13. 风险提示</h2>
<div class="card"><ul>
<li>5 只集中持仓，单只权重 20%，年度波动大：2025 年 +76%、2023 年仅 +3%。</li>
<li>执行延迟影响显著：lag1 口径年化 {n5['lag1']*100:.1f}%，需按周五收盘附近成交。</li>
<li>策略无止损止盈，靠每周排序换仓退出；极端行情下可能连续回撤。</li>
<li>历史回测不代表未来收益；小盘转债流动性和强赎风险需实盘跟踪。</li>
</ul></div>

<div class="foot">脚本：<code>code/report_boss.py</code>；数据：<code>data_summary/n_sweep.json</code>、<code>def5_sweep.json</code>、<code>dd_grid5.json</code>。仅供研究，不构成投资建议。</div>
</div></body></html>"""
    path = os.path.join(REPORTS, "20_cb_report.html")
    open(path, "w", encoding="utf-8").write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
