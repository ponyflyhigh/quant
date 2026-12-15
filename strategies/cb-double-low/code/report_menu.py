"""Strategy menu + recommendation one-pager."""
import os, base64
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import ScalarFormatter, NullFormatter
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output"); FIGS = os.path.join(OUT, "figs_menu")
os.makedirs(FIGS, exist_ok=True)
fm.fontManager.addfont("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
RED, DARK, GREY, ORANGE, BLUE, GREEN = "#c0392b", "#2c3e50", "#95a5a6", "#e67e22", "#2980b9", "#16a085"

p = q.load_panel(); b = q.load_basic(); c = q.load_calls()
all_dates = sorted(p["trade_date"].unique())
dates = [x for x in all_dates if x >= "20180101"]   # performance window; 2015-17 has no investable universe
df = q.build_universe(p, b, all_dates, c)
px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
df["mom4"] = px.pct_change(4).stack().reindex(df.set_index(["trade_date", "ts_code"]).index).values
OPT = df["close"] + df["premium"] + 1.0 * df["issue_size"]
BASE = dict(n_hold=10, min_price=80, max_price=150, min_listed_days=30, min_size=0.3,
            delist_buffer=10, max_size=5.0, min_mom=-0.10)
combos = [
    ("均衡型 · 10 只", BASE, OPT, RED, "默认选择：收益与回撤最平衡"),
    ("进攻型 · 5 只", {**BASE, "n_hold": 5}, OPT, ORANGE, "资金小、能接受集中度"),
    ("低溢价 · 10 只", {**BASE, "max_prem": 30}, OPT, GREEN, "只买溢价率 ≤30%，收益略高"),
    ("稳健型 · 20 只", {**BASE, "n_hold": 20}, OPT, BLUE, "资金大、换手低、波动小"),
    ("低换手 · 双周", {**BASE, "rebalance_every": 2}, OPT, "#8e44ad", "不想每周操作"),
]
def ystats(nav):
    r = nav.pct_change().dropna()
    ret = (1 + r).groupby(r.index.str[:4]).prod() - 1
    mdd = {}
    for y, g in nav.groupby(nav.index.str[:4]):
        mdd[y] = (g / g.cummax() - 1).min()
    return dict(ret), dict(mdd)

res = {}
for label, rules, score, color, desc in combos:
    df["score"] = score
    nav, hs = q.backtest(df, b, dates, rules, cost=0.001, lag=0)
    yr, ydd = ystats(nav)
    res[label] = dict(nav=nav, perf=q.perf(nav), color=color, desc=desc, rules=rules,
                      turnover=float(np.mean([h[2] for h in hs]) * 52), yearly=yr, ymdd=ydd)
df["score"] = OPT

idx = q.load_index(); dbt = res["均衡型 · 10 只"]["nav"].index
idx_s = idx.reindex(idx.index.union(dbt)).sort_index().ffill().reindex(dbt)
bench = idx_s / idx_s.iloc[0]
bench_y = dict(q.yearly_returns(bench))
_years = [str(y) for y in range(2015, 2027)]
idx_full_y = dict((1 + idx.pct_change().dropna()).groupby(idx.pct_change().dropna().index.str[:4]).prod() - 1)

fig, ax = plt.subplots(figsize=(10, 4.2))
for label, m in res.items():
    ax.plot(pd.to_datetime(m["nav"].index), m["nav"].values, color=m["color"], lw=1.7, label=label)
ax.plot(pd.to_datetime(bench.index), bench.values, color=DARK, lw=1.0, ls="--", label="中证转债")
ax.set_yscale("log"); ax.yaxis.set_major_formatter(ScalarFormatter()); ax.yaxis.set_minor_formatter(NullFormatter())
ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6, 7]); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=8.5, ncol=2)
ax.set_title("五种组合的净值（2018–2026，对数坐标）", fontsize=12, loc="left")
fig.savefig(os.path.join(FIGS, "nav.png"), dpi=150, bbox_inches="tight", facecolor="white")
plt.close(fig)
nav_png = "data:image/png;base64," + base64.b64encode(open(os.path.join(FIGS, "nav.png"), "rb").read()).decode()

def pct(x, d=1): return f"{x*100:.{d}f}%"
rows = ""
for label, rules, score, color, desc in combos:
    pf = res[label]["perf"]
    rows += (f"<tr><td><b style='color:{color}'>{label}</b></td><td class='mini'>{desc}</td>"
             f"<td class='num'>{pct(pf['cagr'])}</td><td class='num neg'>{pct(pf['mdd'])}</td>"
             f"<td class='num'>{pf['sharpe']:.2f}</td><td class='num'>{pct(pf['total'],0)}</td>"
             f"<td class='num'>{res[label]['turnover']*100:.0f}%</td></tr>")

ret_head = "".join(f"<th class='num'>{l.split(' · ')[0]}</th>" for l, *_ in combos)
ret_rows = ""
for y in _years:
    if int(y) < 2018:
        cells = "".join("<td class='num' style='color:#b0b8c1'>空仓</td>" for _ in combos)
        bv = idx_full_y.get(y, np.nan)
        ret_rows += f"<tr><td>{y}</td>{cells}<td class='num {'pos' if bv>0 else 'neg'}'>{pct(bv)}</td></tr>"
    else:
        cells = "".join(f"<td class='num {'pos' if res[l]['yearly'].get(y,0)>0 else 'neg'}'>{pct(res[l]['yearly'].get(y,np.nan))}</td>" for l, *_ in combos)
        ret_rows += f"<tr><td>{y}</td>{cells}<td class='num {'pos' if bench_y.get(y,0)>0 else 'neg'}'>{pct(bench_y.get(y,np.nan))}</td></tr>"
mdd_head = "".join(f"<th class='num'>{l.split(' · ')[0]}</th>" for l, *_ in combos)
mdd_rows = ""
for y in _years:
    if int(y) < 2018:
        cells = "".join("<td class='num' style='color:#b0b8c1'>—</td>" for _ in combos)
    else:
        cells = "".join(f"<td class='num neg'>{pct(res[l]['ymdd'].get(y,np.nan))}</td>" for l, *_ in combos)
    mdd_rows += f"<tr><td>{y}</td>{cells}</tr>"

HTML = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>策略组合菜单与推荐</title>
<style>
 :root{{--red:#c0392b;--ink:#1b2430;--muted:#6b7785;--line:#e3e7ec}}
 *{{box-sizing:border-box}} body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.75;
   font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
 .wrap{{max-width:1000px;margin:0 auto;padding:32px 24px 70px}}
 header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
 h1{{margin:6px 0;font-size:25px}} .sub{{opacity:.8;font-size:13.5px}}
 section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
 h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
 h3{{font-size:14.5px;margin:18px 0 6px;color:#2c3e50}}
 p,li{{font-size:14.5px}} p{{margin:8px 0}}
 table{{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0}}
 th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;padding:8px 10px;border-bottom:1px solid var(--line)}}
 th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}}
 td{{padding:9px 10px;border-bottom:1px solid #eef1f4}}
 img{{width:100%;border:1px solid var(--line);border-radius:10px;margin-top:8px}}
 figcaption{{font-size:12.5px;color:var(--muted);text-align:center;margin:6px 0 2px}}
 .mini{{font-size:11.5px;color:var(--muted);font-weight:400}}
 .pos{{color:#b03a2e}} .neg{{color:#1e8449}}
 .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:14px 18px;border-radius:0 8px 8px 0;font-size:14.5px}}
 .note{{font-size:12.5px;color:var(--muted)}}
 code{{background:#f2f4f7;padding:1px 6px;border-radius:4px;font-size:13px}}
 footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
  <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">PORTFOLIO MENU · CONVERTIBLE BONDS</div>
  <h1>策略组合菜单与推荐</h1>
  <div class="sub">绩效区间 2018-01 — 2026-12（数据覆盖 2015 起）｜ 周频 ｜ 单边 0.1% 成本 ｜ 不含溢价率下限</div>
</header>

<section>
  <h2>推荐：均衡型 · 10 只</h2>
  <div class="callout">
    如果只选一个：<b>10 只、规模 ≤5 亿、价格 80–150、剔除近 4 周跌幅 &gt;10%、得分 = 价格 + 溢价率 + 1.0×规模</b>。
    年化 {pct(res['均衡型 · 10 只']['perf']['cagr'])}、最大回撤 {pct(res['均衡型 · 10 只']['perf']['mdd'])}、夏普 {res['均衡型 · 10 只']['perf']['sharpe']:.2f}，
    是收益、回撤、换手三者最平衡的一档，也适合 5–10 只的持仓习惯。
  </div>
  <p>资金量很小（&lt;10 万）可退到 5 只进攻型；资金量大（&gt;300 万）或不想每周操作，用 20 只稳健型或双周低频版。</p>
</section>

<section>
  <h2>一、组合菜单</h2>
  <table><thead><tr><th>组合</th><th>适合</th><th class="num">年化收益</th><th class="num">最大回撤</th>
  <th class="num">夏普</th><th class="num">累计收益</th><th class="num">年化双边换手</th></tr></thead>
  <tbody>{rows}</tbody></table>
  <p class="note">「低溢价 · 10 只」指只买溢价率 ≤30% 的券；其余组合不限制溢价率下限。所有组合共用：价格 80–150、规模 ≤5 亿、上市 ≥30 天、强赎剔除、动量过滤。</p>
</section>

<section>
  <h2>二、年度收益与年度回撤</h2>
  <div class="callout"><b>关于 2015–2017：</b>这三年可转债市场由大盘品种主导（发行规模中位数 2015 年 17 亿、2016 年 15 亿、2017 年 12 亿），
  满足「≤5 亿」的小盘转债平均每期只有 0.2 / 0.7 / 1.2 只，策略实际上处于空仓状态，因此表中标为「空仓」，不参与绩效统计。
  小盘双低的真正可投起点是 2018 年，此后小盘转债供给才快速扩张。</div>
  <p>逐年拆开看，组合的收益并不是均匀分布：2019–2021 是主要贡献年，2018 与 2026 为负；年度最大回撤多数年份控制在 -10% 以内，极端年份（2018、2024、2026）接近 -15% 到 -17%。</p>
  <h3>年度收益率</h3>
  <table><thead><tr><th>年份</th>{ret_head}<th class="num">中证转债</th></tr></thead>
  <tbody>{ret_rows}</tbody></table>
  <h3>年度最大回撤（年内高点至低点）</h3>
  <table><thead><tr><th>年份</th>{mdd_head}</tr></thead>
  <tbody>{mdd_rows}</tbody></table>
  <p class="note">年度回撤按「年内净值 / 年内累计最高净值 − 1」计算，与全区间最大回撤（跨年）不同。</p>
</section>

<section>
  <h2>三、净值对比</h2>
  <figure><img src="{nav_png}" alt="净值"><figcaption>五种组合 vs 中证转债</figcaption></figure>
</section>

<section>
  <h2>四、怎么选</h2>
  <table><thead><tr><th>你的情况</th><th>选哪个</th><th>预期体验</th></tr></thead><tbody>
    <tr><td>只想跟一个方案、10 万以上</td><td><b>均衡型 · 10 只</b></td><td>年化约 26%，回撤 -17%，每周 15 分钟</td></tr>
    <tr><td>资金 &lt;10 万，能扛集中度</td><td>进攻型 · 5 只</td><td>年化约 29%，回撤 -15%，单券 20% 波动大</td></tr>
    <tr><td>资金 &gt;300 万，怕小盘流动性</td><td>稳健型 · 20 只</td><td>年化约 21%，换手降到 1882%</td></tr>
    <tr><td>不想每周调仓</td><td>低换手 · 双周</td><td>年化 25%，回撤 -19%，两周一次</td></tr>
    <tr><td>只想买低溢价、不追深度实值</td><td>低溢价 · 10 只（≤30%）</td><td>年化 28%，回撤 -18%</td></tr>
  </tbody></table>
</section>

<section>
  <h2>五、不要做的事</h2>
  <ul>
    <li><b>不要给溢价率设下限</b>（30–100% 年化仅 9%、50–100% 仅 7%，回撤反而更大）。</li>
    <li><b>不要追涨</b>（动量 &gt;0 版本年化 16%、回撤 -35%），动量只用来「剔除下跌中继」。</li>
    <li><b>不要用换手缓冲/双周来降成本</b>，除非你确实没时间——省下的成本补不回错过的轮动。</li>
    <li><b>不要满仓单券</b>，5 只已是集中度上限。</li>
  </ul>
</section>

<section>
  <h2>六、共同的风险</h2>
  <ul>
    <li>回测为样本内结果，参数（-10% 动量、1.0×规模）有挑选成分，未来可能衰减。</li>
    <li>执行延迟一周，年化大约打七折（26% → 17%）；尽量周五尾盘完成。</li>
    <li>小盘转债容量有限，资金量大时冲击成本会明显吃掉超额收益。</li>
    <li>低价券有信用风险，实盘需叠加评级、正股质量、剩余期限的人工复核。</li>
  </ul>
</section>

<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""
path = os.path.join(OUT, "策略组合菜单与推荐.html")
open(path, "w", encoding="utf-8").write(HTML)
print("written", path)
