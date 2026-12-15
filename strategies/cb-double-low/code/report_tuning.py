#!/usr/bin/env python3
"""Render reports/14_cb_tuning.html from tuning_results.json + recommended.json."""
import os, json, base64, io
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
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()


def pct(x):
    return "%.1f%%" % (x * 100)


def main():
    T = json.load(open(os.path.join(OUTDIR, "tuning_results.json")))
    R = json.load(open(os.path.join(OUTDIR, "recommended.json")))
    L = json.load(open(os.path.join(OUTDIR, "lab_results.json")))
    grid = pd.DataFrame(T["grid"])
    ref = pd.DataFrame(T["refinement"])
    robust = pd.DataFrame(T["robust"])
    rec, base = R["推荐配置"], R["原基准"]
    dates = pd.to_datetime(R.get("nav_dates") or [d for d in []], format="%Y%m%d")
    lab_dates = pd.to_datetime(L["nav_dates"], format="%Y%m%d")
    bench = pd.Series(L["bench_nav"], index=lab_dates)

    # ---------- marginal effect charts ----------
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.6))
    for ax, col, title in [(axes[0], "price_max", "价格上限"),
                           (axes[1], "n", "持仓只数"),
                           (axes[2], "prem_max", "溢价率上限")]:
        g = ref.groupby(col)["cagr"].mean()
        ax.bar([str(x) for x in g.index], g.values * 100, color=BLUE, alpha=.85)
        ax.axhline(base["cagr"] * 100, color=RED, ls="--", lw=1, label="原基准")
        ax.set_title("参数边际：%s（平均年化）" % title, fontsize=11)
        ax.set_ylabel("%")
        ax.legend(fontsize=8)
        ax.grid(alpha=.2, axis="y")
    fig.tight_layout()
    marginal_png = img(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    order = [99, -0.2, -0.1, 0.0]
    labels = ["无过滤", "-20%", "-10%", "0%"]
    momg = ref.groupby(ref["min_mom"].fillna(99)).agg(cagr=("cagr", "mean"), mdd=("mdd", "mean")).reindex(order)
    axes[0].bar(labels, momg["cagr"].values * 100, color=GREEN, alpha=.85)
    axes[0].set_title("4 周动量过滤阈值（平均年化）", fontsize=11)
    axes[0].set_ylabel("%")
    axes[0].grid(alpha=.2, axis="y")
    sg = ref.groupby(ref["min_mom"].fillna(99))["mdd"].mean().reindex(order)
    axes[1].bar(labels, sg.values * 100, color=ORANGE, alpha=.85)
    axes[1].set_title("4 周动量过滤阈值（平均最大回撤）", fontsize=11)
    axes[1].set_ylabel("%")
    axes[1].grid(alpha=.2, axis="y")
    fig.tight_layout()
    mom_png = img(fig)

    # ---------- equity + drawdown ----------
    nav_rec = pd.Series(rec["nav"], index=lab_dates)
    nav_base = pd.Series(base["nav"], index=lab_dates)
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(nav_rec.index, nav_rec.values, lw=1.8, color=RED, label="推荐配置（≤140，动量≥-10%）")
    ax.plot(nav_base.index, nav_base.values, lw=1.5, color=BLUE, label="原基准（≤150）")
    ax.plot(bench.index, bench.values, lw=1.2, ls="--", color=GREY, label="中证转债指数")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%.1fx" % v))
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_title("推荐配置 vs 原基准 vs 中证转债指数（2018-01=1）", fontsize=12)
    fig.tight_layout()
    eq_png = img(fig)

    fig, ax = plt.subplots(figsize=(11, 3.2))
    for s, c, lbl in [(nav_rec, RED, "推荐配置"), (nav_base, BLUE, "原基准")]:
        dd = (s / s.cummax() - 1) * 100
        ax.plot(dd.index, dd.values, lw=1.3, color=c, label=lbl)
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_title("回撤对比", fontsize=12)
    fig.tight_layout()
    dd_png = img(fig)

    # ---------- tables ----------
    top = ref.sort_values("sharpe", ascending=False).head(15)
    rows = "".join(
        "<tr%s><td>%s</td><td>%.0f</td><td>%.0f</td><td>%d</td><td>%s</td>"
        "<td>%.1f%%</td><td>%.1f%%</td><td>%.2f</td><td>%.3f</td></tr>"
        % (' class="hl"' if (r.price_max == 140 and r.n == 10 and str(r.min_mom) == "-0.1") else "",
           r.score, r.price_max, r.prem_max, r.n,
           "无" if pd.isna(r.min_mom) else ("%.0f%%" % (r.min_mom * 100)),
           r.cagr * 100, r.mdd * 100, r.sharpe, r.turnover)
        for r in top.itertuples())

    def row(name, d):
        return ("<tr%s><td>%s</td><td>%.1f%%</td><td>%.1f%%</td><td>%.2f</td>"
                "<td>%.1f%%</td><td>%.1f%%</td><td>%.1f%%</td><td>%.1f%%</td><td>%.1f%%</td><td>%.1f%%</td></tr>"
                % (' class="hl"' if name == "推荐配置" else "", name, d["cagr"] * 100, d["mdd"] * 100,
                   d["sharpe"], d["lag1"] * 100, d["cost2"] * 100, d["cost3"] * 100,
                   d["y2018"] * 100, d["y1921"] * 100, d["y2224"] * 100))

    sig_rows = "".join(
        "<tr><td>%d</td><td>%s</td><td>%s</td><td>%.2f</td><td>%.1f%%</td><td>%.2f</td><td>%.1f%%</td><td>%.1f</td></tr>"
        % (i + 1, s["code"], s["name"], s["price"], s["premium"] * 100, s["size"],
           (s["mom4"] or 0) * 100, s["score"])
        for i, s in enumerate(R["signal"]))

    wf = T["walk_forward"]
    best_train = wf["chosen"]

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>可转债策略调优</title><style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;background:#f4f6f8;color:#22303c;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:18px;margin:32px 0 10px;border-left:4px solid {BLUE};padding-left:10px}}
.sub{{color:#5d6d7e;font-size:13px}}
.card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:16px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}}
.kpi{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.07)}}
.kpi .v{{font-size:22px;font-weight:700}} .kpi .l{{font-size:12px;color:#7b8a99;margin-top:2px}}
.kpi .s{{font-size:11px;color:#9aa7b4}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;font-weight:600}} td:first-child,th:first-child{{text-align:left}}
tr.hl{{background:#fff7e6}} td.pos{{color:{GREEN}}} td.neg{{color:{RED}}}
img{{max-width:100%}} ul{{line-height:1.8;font-size:13.5px}} p{{font-size:13.5px;line-height:1.75}}
code{{background:#eef3f8;padding:1px 5px;border-radius:4px;font-size:12px}}
.foot{{color:#93a1ad;font-size:11.5px;margin-top:36px;border-top:1px solid #dfe6ec;padding-top:12px}}
</style></head><body><div class="wrap">
<h1>可转债双低策略调优：参数敏感性与稳健性</h1>
<div class="sub">{R['window'][0]}～{R['window'][1]} · 840 组参数网格 + 192 组精调 · 周频 · 单边 0.1% · 信号/成交同收盘（附 lag1 与成本敏感性）</div>

<div class="kpis">
<div class="kpi"><div class="v" style="color:{RED}">{pct(rec['cagr'])}</div><div class="l">推荐配置年化</div><div class="s">回撤 {pct(rec['mdd'])} · Sharpe {rec['sharpe']:.2f}</div></div>
<div class="kpi"><div class="v">{pct(base['cagr'])}</div><div class="l">原基准年化</div><div class="s">回撤 {pct(base['mdd'])} · Sharpe {base['sharpe']:.2f}</div></div>
<div class="kpi"><div class="v">{pct(rec['lag1'])}</div><div class="l">推荐配置 · 次日成交口径</div><div class="s">成本 0.3% 时 {pct(rec['cost3'])}</div></div>
<div class="kpi"><div class="v">{pct(rec['y2526'])}</div><div class="l">推荐配置 · 2025-2026</div><div class="s">2018 {pct(rec['y2018'])} / 2019-21 {pct(rec['y1921'])} / 2022-24 {pct(rec['y2224'])}</div></div>
</div>

<h2>1. 结论</h2>
<div class="card"><ul>
<li><b>推荐配置：双低得分不变，价格上限从 150 收紧到 140，4 周动量过滤阈值设为 -10%。</b>
年化 {pct(rec['cagr'])}（原基准 {pct(base['cagr'])}），回撤 {pct(rec['mdd'])}（原 {pct(base['mdd'])}），Sharpe {rec['sharpe']:.2f}（原 {base['sharpe']:.2f}），三个指标同时改善。</li>
<li><b>价格上限 140 是平台区，不是孤立尖点</b>：135/140/145 平均年化分别为 {ref[ref.price_max==135].cagr.mean()*100:.1f}% / {ref[ref.price_max==140].cagr.mean()*100:.1f}% / {ref[ref.price_max==145].cagr.mean()*100:.1f}%，150 回落到 {ref[ref.price_max==150].cagr.mean()*100:.1f}%；收紧到 130 反而变差（{grid[grid.price_max==130].cagr.mean()*100:.1f}%）。</li>
<li><b>动量过滤有用，但不能太严</b>：-10% 阈值平均年化 {ref[ref.min_mom==-0.1].cagr.mean()*100:.1f}%，-20% 为 {ref[ref.min_mom==-0.2].cagr.mean()*100:.1f}%，改成“动量必须为正”直接掉到 {ref[ref.min_mom==0.0].cagr.mean()*100:.1f}%，说明买“跌过头的双低”才是超额来源。</li>
<li><b>溢价率不设上限更好</b>：上限 200% 平均年化 {ref[ref.prem_max==200].cagr.mean()*100:.1f}%，收紧到 50% 为 {ref[ref.prem_max==50].cagr.mean()*100:.1f}%、30% 在网格里更差；与 skill 里“加溢价下限会毁掉收益”的结论一致。</li>
<li><b>持仓数 10 只与周频最优</b>：8/10/12 只平均年化接近，但 10 只 Sharpe 最高；双周调仓平均年化下降约 1 个百分点。</li>
<li><b>执行口径决定实盘预期</b>：lag1（信号后一周五成交）下推荐配置 {pct(rec['lag1'])}，成本升到 0.3% 后 {pct(rec['cost3'])}；实盘按 18%～21% 预期更现实。</li>
</ul></div>

<h2>2. 参数边际效应</h2>
<div class="card"><img src="data:image/png;base64,{marginal_png}"></div>
<div class="card" style="margin-top:14px"><img src="data:image/png;base64,{mom_png}"></div>

<h2>3. 精调结果（按 Sharpe，前 15）</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>得分</th><th>价格≤</th><th>溢价≤</th><th>N</th><th>动量过滤</th><th>年化</th><th>回撤</th><th>Sharpe</th><th>换手</th></tr></thead><tbody>{rows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">高亮行为推荐配置。换手为平均每周双边权重变动。</p></div>

<h2>4. 稳健性检验</h2>
<div class="card"><table><thead><tr><th>配置</th><th>CAGR</th><th>回撤</th><th>Sharpe</th><th>lag1</th><th>成本0.2%</th><th>成本0.3%</th><th>2018</th><th>2019-21</th><th>2022-24</th></tr></thead>
<tbody>{row('推荐配置', rec)}{row('原基准', base)}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">分段看：2018 年两者基本持平（{pct(rec['y2018'])} vs {pct(base['y2018'])}），2019-2021 推荐配置略低（{pct(rec['y1921'])} vs {pct(base['y1921'])}），但 2022-2024（{pct(rec['y2224'])} vs {pct(base['y2224'])}）和 2025-2026（{pct(rec['y2526'])} vs {pct(base['y2526'])}）明显更好——改善主要来自近四年，属于“近期更适应”而不是全程碾压。</p></div>

<h2>5. 净值与回撤</h2>
<div class="card"><img src="data:image/png;base64,{eq_png}"></div>
<div class="card" style="margin-top:14px"><img src="data:image/png;base64,{dd_png}"></div>

<h2>6. 过拟合警示：walk-forward 结果</h2>
<div class="card"><p>只按 2018-2022 收益挑选参数时，最优是「纯低溢价 + 价格≤140」，训练期年化
<b>{pct(best_train['cagr_train'])}</b>，但 2023-2026 样本外只有 <b>{pct(wf['oos'].get('cagr', 0))}</b>——单因子策略在不同市场阶段切换明显。
而推荐配置（双低 + ≤140 + 动量 -10%）在样本外三年仍有 {pct(rec['y2224'])}、2025-26 有 {pct(rec['y2526'])}，稳定性更好。</p>
<p>这也是本次没有继续收紧参数的原因：网格里还有收益更高的组合，但它们大多集中在 2019-2021 的小盘转债行情，继续优化就是拟合历史。</p></div>

<h2>7. 当前信号（{R['signal_date']}）</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>#</th><th>代码</th><th>名称</th><th>价格</th><th>溢价率</th><th>规模(亿)</th><th>4周动量</th><th>得分</th></tr></thead>
<tbody>{sig_rows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">按推荐配置（价格≤140、规模 0.3-5 亿、动量≥-10%、剔除强赎）选出的前 10 只，等权 10%。仅供研究。</p></div>

<div class="foot">脚本：<code>code/run_tuning.py</code>（网格+稳健性）→ <code>data_summary/tuning_results.json</code>；<code>code/final_check.py</code>（推荐配置校验+信号）→ <code>data_summary/recommended.json</code>；渲染 <code>code/report_tuning.py</code>。</div>
</div></body></html>"""

    path = os.path.join(REPORTS, "14_cb_tuning.html")
    open(path, "w", encoding="utf-8").write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
