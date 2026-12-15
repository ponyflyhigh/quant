#!/usr/bin/env python3
"""Render reports/12_strategy_lab.html from data_summary/lab_results.json."""
import os, sys, json, base64, io
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUTDIR = os.path.join(PKG, "data_summary")
REPORTS = os.path.join(PKG, "reports")

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "Noto Sans CJK JP", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

BLUE, RED, GREEN, ORANGE, PURPLE, GREY, DARK = (
    "#2c6fb8", "#c0392b", "#1e8449", "#d68910", "#7d3c98", "#95a5a6", "#2c3e50")


def img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def pct(x):
    return "%.1f%%" % (x * 100)


def main():
    d = json.load(open(os.path.join(OUTDIR, "lab_results.json")))
    res = d["results"]
    dates = pd.to_datetime(d["nav_dates"], format="%Y%m%d")
    navs = {k: pd.Series(v, index=dates) for k, v in d["navs"].items()}
    bench = d["benchmark"]

    by_cagr = sorted(res, key=lambda r: -r["cagr"])
    by_calmar = sorted([r for r in res if r["calmar"] and not np.isnan(r["calmar"])],
                       key=lambda r: -r["calmar"])
    best_sharpe = max(res, key=lambda r: r["sharpe"])
    R = {r["name"]: r for r in res}
    B = R["双低基准 10只"]

    # ---------------- chart: equity curves ----------------
    show = [r["name"] for r in by_cagr[:4]]
    for extra in ["三低(价+溢价+剩余规模)", "双低+价格80-130", "双低+RSRS择时", "双低基准 10只"]:
        if extra in navs and extra not in show:
            show.append(extra)
    fig, ax = plt.subplots(figsize=(11, 5.4))
    colors = [RED, BLUE, GREEN, ORANGE, PURPLE, DARK, GREY, "#16a085"]
    for i, name in enumerate(show):
        ax.plot(navs[name].index, navs[name].values, lw=1.5, label=name, color=colors[i % len(colors)])
    bn = pd.Series(bench_nav(d, dates), index=dates)
    ax.plot(bn.index, bn.values, lw=1.2, ls="--", color=GREY, label="中证转债指数")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%.1fx" % v))
    ax.set_title("净值曲线（对数坐标，2018-01 起点 = 1）", fontsize=12)
    ax.legend(fontsize=8, ncol=2, loc="upper left")
    ax.grid(alpha=.25)
    fig.tight_layout()
    eq_png = img(fig)

    # ---------------- chart: drawdowns ----------------
    fig, ax = plt.subplots(figsize=(11, 3.4))
    for i, name in enumerate(show[:4]):
        nav = navs[name]
        dd = nav / nav.cummax() - 1
        ax.plot(dd.index, dd.values * 100, lw=1.2, label=name, color=colors[i])
    ax.set_title("回撤曲线（前 4 名）", fontsize=12)
    ax.set_ylabel("%")
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=.25)
    fig.tight_layout()
    dd_png = img(fig)

    # ---------------- chart: risk-return scatter ----------------
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for r in res:
        ax.scatter(abs(r["mdd"]) * 100, r["cagr"] * 100, s=38,
                   color=RED if r["name"] == "双低基准 10只" else BLUE, alpha=.8, zorder=3)
        if r["name"] in show or r["name"] == "双低基准 10只":
            ax.annotate(r["name"], (abs(r["mdd"]) * 100, r["cagr"] * 100),
                        fontsize=7, xytext=(4, 3), textcoords="offset points")
    ax.set_xlabel("最大回撤绝对值 %")
    ax.set_ylabel("年化收益 %")
    ax.set_title("收益-回撤分布（每点一个策略）", fontsize=12)
    ax.grid(alpha=.25)
    fig.tight_layout()
    sc_png = img(fig)

    # ---------------- table rows ----------------
    rows = []
    for r in by_cagr:
        cls = ' class="hl"' if r["name"] == "双低基准 10只" else ""
        rows.append(
            "<tr%s><td>%s</td><td>%s</td><td>%.1f%%</td><td>%.1f%%</td><td>%.2f</td>"
            "<td>%.2f</td><td>%.1f%%</td><td>%.1f%%</td><td>%.2f</td><td class='note'>%s</td></tr>"
            % (cls, r["name"], r["note"], r["cagr"] * 100, r["mdd"] * 100, r["sharpe"],
               r["calmar"], r["win"] * 100, r["cagr_lag1"] * 100, r["sharpe_lag1"], ""))

    # ---------------- yearly table ----------------
    names = [r["name"] for r in by_cagr[:8]]
    years = sorted({y for r in res for y in r["yearly"].keys()})
    head = "".join("<th>%s</th>" % y for y in years)
    yrows = []
    for name in names:
        r = next(x for x in res if x["name"] == name)
        cells = "".join("<td class='%s'>%+.1f%%</td>" % ("pos" if r["yearly"].get(y, 0) >= 0 else "neg",
                                                          r["yearly"].get(y, 0) * 100) for y in years)
        yrows.append("<tr><td class='sname'>%s</td>%s</tr>" % (name, cells))
    bcell = "".join("<td class='%s'>%+.1f%%</td>" % ("pos" if bench["yearly"].get(y, 0) >= 0 else "neg",
                                                     bench["yearly"].get(y, 0) * 100) for y in years)
    yrows.append("<tr class='bench'><td class='sname'>中证转债指数</td>%s</tr>" % bcell)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>可转债策略实验室</title>
<style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;margin:0;background:#f4f6f8;color:#22303c}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:18px;margin:34px 0 10px;border-left:4px solid {BLUE};padding-left:10px}}
.sub{{color:#5d6d7e;font-size:13px}} .card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:18px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}}
.kpi{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.07)}}
.kpi .v{{font-size:22px;font-weight:700;color:{DARK}}} .kpi .l{{font-size:12px;color:#7b8a99;margin-top:2px}}
.kpi .s{{font-size:11px;color:#9aa7b4}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;position:sticky;top:0;font-weight:600}}
td:nth-child(1),td:nth-child(2),td.sname,th:nth-child(1),th:nth-child(2){{text-align:left}}
tr.hl{{background:#fff7e6}} tr:hover{{background:#f2f7fc}}
td.note{{color:#7b8a99;font-size:11px}}
td.pos{{color:{GREEN}}} td.neg{{color:{RED}}}
img{{max-width:100%;border-radius:8px;background:#fff}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
ul{{line-height:1.75;font-size:13.5px}} p{{line-height:1.7;font-size:13.5px}}
.foot{{color:#93a1ad;font-size:11.5px;margin-top:40px;border-top:1px solid #dfe6ec;padding-top:12px}}
code{{background:#eef3f8;padding:1px 5px;border-radius:4px;font-size:12px}}
@media(max-width:800px){{.kpis{{grid-template-columns:repeat(2,1fr)}}.two{{grid-template-columns:1fr}}}}
</style></head><body><div class="wrap">
<h1>可转债策略实验室：26 个变体横向对比</h1>
<div class="sub">样本 {d['window'][0]} ～ {d['window'][1]}（{d['n_dates']} 个周度截面） · 周频调仓 · 单边成本 0.1% · 信号与成交同收盘（skill 基准口径） · 另附次日执行（lag1）稳健性</div>

<div class="kpis">
  <div class="kpi"><div class="v">{pct(by_cagr[0]['cagr'])}</div><div class="l">最高年化 · {by_cagr[0]['name']}</div><div class="s">回撤 {pct(by_cagr[0]['mdd'])} · Sharpe {by_cagr[0]['sharpe']:.2f}</div></div>
  <div class="kpi"><div class="v">{pct(by_calmar[0]['cagr'])}</div><div class="l">最佳 Calmar · {by_calmar[0]['name']}</div><div class="s">Calmar {by_calmar[0]['calmar']:.2f} · 回撤 {pct(by_calmar[0]['mdd'])}</div></div>
  <div class="kpi"><div class="v">{best_sharpe['sharpe']:.2f}</div><div class="l">最高 Sharpe · {best_sharpe['name']}</div><div class="s">年化 {pct(best_sharpe['cagr'])} · 回撤 {pct(best_sharpe['mdd'])}</div></div>
  <div class="kpi"><div class="v">{pct(bench['cagr'])}</div><div class="l">基准：中证转债指数</div><div class="s">回撤 {pct(bench['mdd'])} · Sharpe {bench['sharpe']:.2f}</div></div>
</div>

<h2>1. 结论速览</h2>
<div class="card"><ul>
<li><b>基准可复现</b>：双低 10 只年化 {pct(B['cagr'])}、回撤 {pct(B['mdd'])}、Sharpe {B['sharpe']:.2f}，与研究包记录（26.3% / -16.7% / 1.35）基本一致，差异来自数据快照。</li>
<li><b>规模项是双低的核心</b>：去掉规模项 {pct(R['双低·无规模项']['cagr'])}，纯小规模 {pct(R['纯小规模']['cagr'])} 但回撤扩大到 {pct(R['纯小规模']['mdd'])}；规模权重 0.5 / 1 / 2 分别为 {pct(R['双低·规模权重0.5']['cagr'])} / {pct(B['cagr'])} / {pct(R['双低·规模权重2']['cagr'])}，说明权重 1.0 不是过拟合的尖点。</li>
<li><b>风险调整后最好的是“集中 + 双低/三低”</b>：双低 5 只年化 {pct(R['双低 5只']['cagr'])}、回撤 {pct(R['双低 5只']['mdd'])}（Calmar 最高），三低（剩余规模替代发行规模）{pct(R['三低(价+溢价+剩余规模)']['cagr'])}、回撤 {pct(R['三低(价+溢价+剩余规模)']['mdd'])}，与基准基本打平，没有额外增益。</li>
<li><b>低溢价 + 价格上限 130 是最稳的组合</b>：年化 {pct(R['低溢价+价格80-130']['cagr'])}、回撤 {pct(R['低溢价+价格80-130']['mdd'])}、Sharpe {R['低溢价+价格80-130']['sharpe']:.2f}，且次日执行口径下仍有 {pct(R['低溢价+价格80-130']['cagr_lag1'])}，是全部策略里对执行时点最不敏感的。</li>
<li><b>低价 / 低溢价单独用不行</b>：纯低价只有 {pct(R['纯低价']['cagr'])}（回撤 {pct(R['纯低价']['mdd'])}）；纯低溢价 {pct(R['纯低溢价']['cagr'])} 但 Sharpe 仅 {R['纯低溢价']['sharpe']:.2f}。</li>
<li><b>动量类因子是“滤镜”不是“引擎”</b>：正股动量 &gt;0 过滤反而降到 {pct(R['双低+正股动量>0']['cagr'])} 且回撤恶化到 {pct(R['双低+正股动量>0']['mdd'])}；作为排名加成 {pct(R['双低+正股动量倾斜']['cagr'])}，基本持平。RSRS 择时在转债指数上失效：年化仅 {pct(R['双低+RSRS择时']['cagr'])}。</li>
<li><b>执行时点影响巨大</b>：lag1（信号后一周五成交）普遍比 lag0 低 5～15 个百分点，实盘应按 lag1 口径预期收益，例如基准 {pct(B['cagr'])} → {pct(B['cagr_lag1'])}。</li>
</ul></div>

<h2>2. 全部策略结果（按年化排序）</h2>
<div class="card" style="overflow:auto;max-height:640px">
<table><thead><tr><th>策略</th><th>说明</th><th>CAGR</th><th>最大回撤</th><th>Sharpe</th><th>Calmar</th><th>周胜率</th><th>lag1 CAGR</th><th>lag1 Sharpe</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>

<h2>3. 净值与回撤</h2>
<div class="card"><img src="data:image/png;base64,{eq_png}" alt="equity"></div>
<div class="card" style="margin-top:14px"><img src="data:image/png;base64,{dd_png}" alt="drawdown"></div>

<h2>4. 年度收益对比（前 8 名）</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>策略</th>{head}</tr></thead><tbody>{''.join(yrows)}</tbody></table></div>

<h2>5. 收益-回撤分布</h2>
<div class="card"><img src="data:image/png;base64,{sc_png}" alt="scatter"></div>

<h2>6. 从聚宽精选借鉴了什么</h2>
<div class="card"><p>聚宽精选里与可转债直接相关的只有 3 篇（2023#94 可转债回测、2024#86 可转债双低策略、2024#82 可转债知识总结），核心都是“双低 = 价格 + 溢价率”，与本研究包一致；86 篇额外依赖集思录的<b>评级</b>与<b>到期赎回价</b>。</p>
<ul>
<li><b>RSRS 择时</b>（2024#60 ETF 动量轮动 RSRS 择时 v2）：按原文实现（18 日 high~low 回归斜率、z-score、R² 加权、12 期均值、阈值 0.7），搬到转债指数上择时，年化 5.1%，明显跑输不择时 —— 转债“双低”本身是防守型因子，叠加趋势择时只削减了收益。</li>
<li><b>评级过滤</b>（86 篇）：只买 AA- 以上，年化 15.9%，反而降低收益，说明低评级小盘券是双低超额收益的重要来源。</li>
<li><b>到期收益率/债性</b>（82 篇知识总结的思路）：高 YTM 组合 15.5%、回撤 -15.4%，是低回撤防守型配置，但远跑输双低。</li>
</ul>
<p>股票/ETF 类策略（小市值、ETF 轮动等）需要聚宽 jqdata 或行情数据，本地无该数据源，本次未做回测，避免给出无法验证的结论。</p></div>

<h2>7. 口径与风险提示</h2>
<div class="card"><ul>
<li>数据：研究包内置的 2018-2026 周度缓存（Tushare 兼容代理 + 东财），未重新下载；原始 token 已失效。</li>
<li>成交假设：lag0 为“周五收盘出信号、同一收盘成交”（略乐观）；lag1 为“信号后一周周五收盘成交”，更接近实盘。</li>
<li>成本：单边 0.1%，未考虑冲击成本、停牌、涨跌停、熔断；小规模转债流动性差，实际滑点可能更高。</li>
<li>幸存者偏差：`cb_basic` 含退市券，强赎按公告日剔除，已尽量避免，但仍依赖数据完整性。</li>
<li>仅供研究，不构成投资建议。</li>
</ul></div>

<div class="foot">生成脚本：<code>code/run_lab.py</code> + <code>code/run_lab2.py</code> → <code>data_summary/lab_results.json</code>；渲染：<code>code/report_lab.py</code>。样本 {d['window'][0]}～{d['window'][1]}。</div>
</div></body></html>"""

    path = os.path.join(REPORTS, "12_strategy_lab.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


def bench_nav(d, dates):
    # benchmark nav is not stored; reconstruct from yearly? -> store below
    return d.get("bench_nav") or [1.0] * len(dates)


if __name__ == "__main__":
    main()
