#!/usr/bin/env python3
"""Render reports/15_cb_jq_ideas.html (ideas mined from 聚宽精选)."""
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
BLUE, RED, GREEN, ORANGE, GREY = "#2c6fb8", "#c0392b", "#1e8449", "#d68910", "#95a5a6"


def img(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()


def pct(x):
    return "%.1f%%" % (x * 100)


def main():
    J = json.load(open(os.path.join(OUTDIR, "jq_ideas.json")))
    S = json.load(open(os.path.join(OUTDIR, "maturity_sweep.json")))
    F = json.load(open(os.path.join(OUTDIR, "maturity_final.json")))
    L = json.load(open(os.path.join(OUTDIR, "lab_results.json")))
    lab_dates = pd.to_datetime(L["nav_dates"], format="%Y%m%d")
    bench = pd.Series(L["bench_nav"], index=lab_dates)
    base, mat = F["base"], F["mat1y"]

    nav_base = pd.Series(base["nav"], index=lab_dates)
    nav_mat = pd.Series(mat["nav"], index=lab_dates)
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.plot(nav_mat.index, nav_mat.values, lw=1.8, color=RED, label="价格≤140 + 到期>1年")
    ax.plot(nav_base.index, nav_base.values, lw=1.4, color=BLUE, label="价格≤140（上一轮推荐）")
    ax.plot(bench.index, bench.values, lw=1.1, ls="--", color=GREY, label="中证转债指数")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%.1fx" % v))
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_title("到期期限过滤前后的净值（2018-01=1）", fontsize=12)
    fig.tight_layout()
    eq_png = img(fig)

    idea_rows = "".join(
        "<tr%s><td>%s</td><td>%s</td><td>%.1f%%</td><td>%.1f%%</td><td>%.2f</td><td>%.1f%%</td></tr>"
        % (' class="hl"' if r["name"].startswith("到期") else "", r["name"], r["note"],
           r["cagr"] * 100, r["mdd"] * 100, r["sharpe"], r["lag1"] * 100)
        for r in sorted(J["results"], key=lambda r: -r["cagr"]))

    sweep_rows = ""
    for r in S["rows"]:
        if r.get("maxd"):
            label = "365天 < 到期 ≤ %d 天" % r["maxd"]
        else:
            label = ("到期 > %d 天" % r["mind"]) if r["mind"] else "不设到期过滤"
        sweep_rows += ("<tr%s><td>价格≤%.0f，%s</td><td>%.1f%%</td><td>%.1f%%</td><td>%.2f</td><td>%.1f%%</td></tr>"
                       % (' class="hl"' if (r.get("mind") == 270 and r["maxp"] == 140 and not r.get("maxd")) else "",
                          r["maxp"], label, r["cagr"] * 100, r["mdd"] * 100, r["sharpe"], r["lag1"] * 100))

    def frow(name, d):
        return ("<tr%s><td>%s</td><td>%.1f%%</td><td>%.1f%%</td><td>%.2f</td><td>%.1f%%</td><td>%.1f%%</td>"
                "<td>%.1f%%</td><td>%.1f%%</td><td>%.1f%%</td><td>%.1f%%</td></tr>"
                % (' class="hl"' if name.startswith("推荐") else "", name,
                   d["cagr"] * 100, d["mdd"] * 100, d["sharpe"], d["lag1"] * 100, d["cost3"] * 100,
                   d["y2018"] * 100, d["y1921"] * 100, d["y2224"] * 100, d["y2526"] * 100))

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>聚宽精选：可转债策略挖掘</title><style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;background:#f4f6f8;color:#22303c;margin:0}}
.wrap{{max-width:1160px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:25px;margin:0 0 6px}} h2{{font-size:18px;margin:32px 0 10px;border-left:4px solid {BLUE};padding-left:10px}}
.sub{{color:#5d6d7e;font-size:13px}}
.card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:16px}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;font-weight:600}} td:first-child,th:first-child{{text-align:left}}
td:nth-child(2),th:nth-child(2){{text-align:left}}
tr.hl{{background:#fff7e6}} img{{max-width:100%}}
ul{{line-height:1.8;font-size:13.5px}} p{{font-size:13.5px;line-height:1.75}}
code{{background:#eef3f8;padding:1px 5px;border-radius:4px;font-size:12px}}
.foot{{color:#93a1ad;font-size:11.5px;margin-top:36px;border-top:1px solid #dfe6ec;padding-top:12px}}
</style></head><body><div class="wrap">
<h1>聚宽精选里的可转债策略：挖掘与验证</h1>
<div class="sub">{J['window'][0]}～{J['window'][1]} · 周频、单边 0.1% · 以「价格≤140 + 动量≥-10%」为新基准</div>

<h2>1. 聚宽精选里到底有什么</h2>
<div class="card"><p>688 篇文章里，真正讲可转债的只有 3 篇：</p>
<ul>
<li><b>2023 #94 可转债回测</b>：日频双低、前 10 只、开盘价成交。核心与本研究包一致，新增点是“每日调仓、开盘执行”。</li>
<li><b>2024 #86 可转债双低策略</b>：双低 + 集思录评级/到期赎回价，依赖爬虫；评级过滤我们上一轮测过（15.9%，反而降收益）。</li>
<li><b>2024 #82 可转债知识总结</b>：信息量最大 —— 六因子选券（成长/估值/动量/修正溢价率/成交量/高位转折）、<b>“上月价格从未到 130”的未爆炒过滤</b>、<b>债性/股性动态权重</b>、<b>溢价率布林带止盈</b>、到期>1 年、排除房地产、月频 20 只。</li>
</ul>
<p>其中依赖正股财务（SUE、PB/PE）、行业、修正转股价、日频开盘成交的部分本地没有数据，无法验证；能验证的 11 个思路如下。</p></div>

<h2>2. 从 82 篇提炼的策略，实测结果</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>策略变体</th><th>说明</th><th>年化</th><th>最大回撤</th><th>Sharpe</th><th>lag1</th></tr></thead>
<tbody>{idea_rows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">新基准为 27.7% / -17.8% / 1.47。仅“到期>1年”跑赢。</p></div>

<h2>3. 唯一有效的改进：剔除临近到期的券</h2>
<div class="card"><p>逻辑：转债临近到期时，价格向“到期赎回价”收敛、弹性变差，还容易碰上强赎/回售博弈，双低估值的有效性下降。82 篇要求剩余期限 &gt; 1 年，实测确实有效，而且<b>对执行时点更不敏感</b>（lag1 从 17.5% 提升到 21.5%）。</p>
<table><thead><tr><th>配置</th><th>年化</th><th>最大回撤</th><th>Sharpe</th><th>lag1</th></tr></thead><tbody>{sweep_rows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">270 天与 365 天效果接近；再收紧到 2 年收益下降；加上限（只看 3-5 年）没有额外好处。</p></div>

<h2>4. 更新后的推荐配置</h2>
<div class="card"><p><b>双低得分不变 + 价格≤140 + 剩余期限&gt;1年 + 4周动量≥-10% + N=10 + 周频。</b>
相对上一轮：年化 27.7% → 28.2%，回撤 -17.8% → -16.1%，lag1 17.5% → 21.5%。</p>
<table><thead><tr><th>配置</th><th>年化</th><th>回撤</th><th>Sharpe</th><th>lag1</th><th>成本0.3%</th><th>2018</th><th>2019-21</th><th>2022-24</th><th>2025-26</th></tr></thead>
<tbody>{frow('推荐：≤140 + 到期>1年', mat)}{frow('上一轮：≤140', base)}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">改善集中在 2025-26（22.7% → 26.7%），2018/2019-21 不变，2022-24 略低 0.4 个百分点；成本升到 0.3% 仍有 21.3%。</p></div>

<h2>5. 净值对比</h2>
<div class="card"><img src="data:image/png;base64,{eq_png}"></div>

<h2>6. 哪些想法没生效（以及为什么）</h2>
<div class="card"><ul>
<li><b>未爆炒过滤（4 周最高 &lt;130）</b>：年化 22.1%，砍掉了大量正在上涨的券。它降低的是“追高”风险，但也砍掉了双低策略主要的收益来源。</li>
<li><b>溢价率布林带止盈</b>：23.6%，周频调仓下 z-score 噪声大，卖飞多于避险。</li>
<li><b>债性/股性动态权重</b>：26.4%，比固定权重略差，说明“市场状态切换”在周频上判断太晚。</li>
<li><b>多因子排名合成</b>：15.4%，在缺少财务因子（成长/估值）的情况下，量能、偏度这些因子贡献为负。</li>
<li><b>月频 20 只</b>：16.7%，调仓太慢、持仓太散，双低的短期均值回复吃不到。</li>
</ul>
<p>结论：82 篇的多因子体系价值在“正股基本面因子”，这些本地没有数据；能搬过来的规则里，只有“到期期限”是稳定有效的。</p></div>

<h2>7. 无法验证的部分</h2>
<div class="card"><ul>
<li>正股成长因子 SUE、PB/PE 过滤 —— 需要 jqdata 财务数据。</li>
<li>排除房地产行业 —— 需要申万行业映射。</li>
<li>修正溢价率（转股价调整历史）、下修/回售博弈 —— `cb_basic` 只有最新转股价，没有调整序列。</li>
<li>日频开盘价成交（94 篇）—— 周度缓存不够，需要用 `data/em_daily` 的日频数据另做一套回测。</li>
</ul>
<p>如果要继续，我建议下一步就做“日频 + 次日开盘成交”的版本，这是唯一能进一步验证执行假设的方向。</p></div>

<div class="foot">脚本：<code>code/run_jq_ideas.py</code> → <code>data_summary/jq_ideas.json</code>；到期期限扫描与终检 → <code>maturity_sweep.json</code> / <code>maturity_final.json</code>；渲染 <code>code/report_jq.py</code>。</div>
</div></body></html>"""
    path = os.path.join(REPORTS, "15_cb_jq_ideas.html")
    open(path, "w", encoding="utf-8").write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
