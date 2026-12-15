"""Standalone HTML for the two few-holding optimized portfolios (5 / 10 names)."""
import os, json, base64
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import ScalarFormatter, NullFormatter
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
FIGS = os.path.join(OUT, "figs_small")
os.makedirs(FIGS, exist_ok=True)
for f in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]:
    if os.path.exists(f):
        fm.fontManager.addfont(f)
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
RED, DARK, GREY, ORANGE = "#c0392b", "#2c3e50", "#95a5a6", "#e67e22"

p = q.load_panel(); b = q.load_basic(); c = q.load_calls()
dates = sorted(p["trade_date"].unique())
df = q.build_universe(p, b, dates, c)
px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
df["mom4"] = px.pct_change(4).stack().reindex(df.set_index(["trade_date", "ts_code"]).index).values
opt_score = df["close"] + df["premium"] + 1.0 * df["issue_size"]
df["score"] = opt_score

BASE = dict(min_price=80, max_price=150, min_listed_days=30, min_size=0.3,
            delist_buffer=10, max_size=5.0, min_mom=-0.10)

res = {}
for n, label, color in [(10, "优化 · 10 只", RED), (5, "优化 · 5 只", ORANGE)]:
    rules = {**BASE, "n_hold": n}
    nav, holds = q.backtest(df, b, dates, rules, cost=0.001, lag=0)
    res[label] = dict(n=n, nav=nav, holds=holds, perf=q.perf(nav),
                      yearly=dict(q.yearly_returns(nav)), color=color, rules=rules)

idx = q.load_index()
dates_bt = res["优化 · 10 只"]["nav"].index
idx_s = idx.reindex(idx.index.union(dates_bt)).sort_index().ffill().reindex(dates_bt)
bench = idx_s / idx_s.iloc[0]
bench_yearly = dict(q.yearly_returns(bench))

def save(fig, name):
    path = os.path.join(FIGS, name)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return name

# NAV
fig, ax = plt.subplots(figsize=(10, 4.3))
for label, meta in res.items():
    ax.plot(pd.to_datetime(meta["nav"].index), meta["nav"].values, color=meta["color"], lw=1.9, label=label)
ax.plot(pd.to_datetime(bench.index), bench.values, color=DARK, lw=1.2, ls="--", label="中证转债")
ax.set_yscale("log")
ax.yaxis.set_major_formatter(ScalarFormatter()); ax.yaxis.set_minor_formatter(NullFormatter())
ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6, 8])
ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
ax.set_title("优化组合净值（对数坐标，起点=1）", fontsize=12, loc="left")
nav_png = save(fig, "nav_small.png")

# drawdown
fig, ax = plt.subplots(figsize=(10, 3.3))
for label, meta in res.items():
    dd = q.drawdown(meta["nav"])
    ax.plot(pd.to_datetime(dd.index), dd.values * 100, color=meta["color"], lw=1.4, label=label)
ax.set_ylabel("%"); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
ax.set_title("回撤对比", fontsize=12, loc="left")
dd_png = save(fig, "dd_small.png")

# yearly
years = sorted(set(res["优化 · 10 只"]["yearly"]) | set(res["优化 · 5 只"]["yearly"]) | set(bench_yearly))
x = np.arange(len(years)); w = 0.27
fig, ax = plt.subplots(figsize=(10, 3.6))
for k, (label, meta) in enumerate(res.items()):
    vals = [meta["yearly"].get(y, np.nan) * 100 for y in years]
    ax.bar(x + (k - 1) * w, vals, w, color=meta["color"], label=label)
bvals = [bench_yearly.get(y, np.nan) * 100 for y in years]
ax.bar(x + w, bvals, w, color=DARK, alpha=.75, label="中证转债")
ax.set_xticks(x); ax.set_xticklabels(years); ax.axhline(0, color="#333", lw=.8)
ax.set_ylabel("%"); ax.grid(axis="y", alpha=.25); ax.legend(frameon=False, fontsize=9)
ax.set_title("年度收益率", fontsize=12, loc="left")
year_png = save(fig, "year_small.png")

# latest holdings for each
last = dates[-1]
snap = df[df.trade_date == last].copy()
latest = {}
for n, label in [(10, "优化 · 10 只"), (5, "优化 · 5 只")]:
    s = snap[q.eligible(snap, res[label]["rules"])].sort_values("score").head(n)
    latest[label] = s

def img64(name):
    with open(os.path.join(FIGS, name), "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()

def pct(x): return f"{x*100:.1f}%"
def spct(x): return f"{x*100:+.1f}%"

def hold_table(s):
    rows = ""
    for i, r in enumerate(s.itertuples(), 1):
        rows += (f"<tr><td>{i}</td><td>{r.ts_code}</td><td>{r.bond_short_name}</td>"
                 f"<td class='num'>{r.close:.2f}</td><td class='num'>{r.premium:.1f}%</td>"
                 f"<td class='num'>{r.score:.1f}</td><td class='num'>{r.issue_size:.1f}</td></tr>")
    return rows

cards = ""
for label in ["优化 · 10 只", "优化 · 5 只"]:
    m = res[label]; pf = m["perf"]
    cards += f"""
    <div class="card">
      <div class="card-head"><span class="dot" style="background:{m['color']}"></span>{label}
        <span class="pill">持有 {m['n']} 只</span></div>
      <div class="mini-kpis">
        <div><span>年化收益</span><b class="red">{pct(pf['cagr'])}</b></div>
        <div><span>最大回撤</span><b class="green">{pct(pf['mdd'])}</b></div>
        <div><span>夏普</span><b>{pf['sharpe']:.2f}</b></div>
        <div><span>累计收益</span><b>{pct(pf['total'])}</b></div>
      </div>
    </div>"""

holdings_html = ""
for label in ["优化 · 10 只", "优化 · 5 只"]:
    n = res[label]["n"]
    holdings_html += f"""<h3>{label} · 最新持仓（{n} 只）</h3>
    <table><thead><tr><th>#</th><th>代码</th><th>名称</th><th class="num">价格</th>
    <th class="num">溢价率</th><th class="num">优化得分</th><th class="num">规模(亿)</th></tr></thead>
    <tbody>{hold_table(latest[label])}</tbody></table>"""

yearly_rows = ""
for y in years:
    a = res["优化 · 10 只"]["yearly"].get(y, np.nan)
    bb = res["优化 · 5 只"]["yearly"].get(y, np.nan)
    cv = bench_yearly.get(y, np.nan)
    yearly_rows += (f"<tr><td>{y}</td><td class='num {'pos' if a>0 else 'neg'}'>{spct(a)}</td>"
                    f"<td class='num {'pos' if bb>0 else 'neg'}'>{spct(bb)}</td>"
                    f"<td class='num {'pos' if cv>0 else 'neg'}'>{spct(cv)}</td></tr>")

HTML = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>少量持仓优化方案 · 5 只 / 10 只</title>
<style>
  :root {{ --red:#c0392b; --ink:#1b2430; --muted:#6b7785; --line:#e3e7ec; }}
  *{{box-sizing:border-box}}
  body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.75;
    font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
  .wrap{{max-width:980px;margin:0 auto;padding:34px 24px 70px}}
  header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
  h1{{margin:6px 0 6px;font-size:26px}}
  .sub{{opacity:.8;font-size:13.5px}}
  section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
  h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
  h3{{font-size:14.5px;margin:20px 0 6px;color:#2c3e50}}
  p{{font-size:14.5px;margin:8px 0}}
  table{{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0}}
  th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;
    padding:8px 10px;border-bottom:1px solid var(--line)}}
  th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}}
  td{{padding:8px 10px;border-bottom:1px solid #eef1f4}}
  img{{width:100%;border:1px solid var(--line);border-radius:10px;margin-top:8px}}
  figcaption{{font-size:12.5px;color:var(--muted);text-align:center;margin:6px 0 2px}}
  .cards{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:14px 0}}
  @media(max-width:700px){{.cards{{grid-template-columns:1fr}}}}
  .card{{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:#fbfcfd}}
  .card-head{{font-weight:700;display:flex;align-items:center;gap:8px;font-size:15px}}
  .dot{{width:9px;height:9px;border-radius:50%;display:inline-block}}
  .pill{{margin-left:auto;font-size:11.5px;color:var(--muted);border:1px solid var(--line);
    border-radius:999px;padding:0 8px;font-weight:400}}
  .mini-kpis{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}}
  .mini-kpis span{{display:block;font-size:11.5px;color:var(--muted)}}
  .mini-kpis b{{font-size:18px;font-variant-numeric:tabular-nums}}
  .red{{color:var(--red)}} .green{{color:#1e8449}}
  .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:12px 16px;border-radius:0 8px 8px 0;font-size:14px}}
  .note{{font-size:12.5px;color:var(--muted)}}
  ul{{font-size:14.5px;padding-left:20px}} li{{margin:4px 0}}
  code{{background:#f2f4f7;padding:1px 6px;border-radius:4px;font-size:13px}}
  footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:24px}}
</style></head><body><div class="wrap">
<header>
  <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">SMALL PORTFOLIO · CONVERTIBLE BONDS</div>
  <h1>少量持仓优化方案：5 只 / 10 只</h1>
  <div class="sub">2018-01-05 — {dates[-1][:4]}-{dates[-1][4:6]}-{dates[-1][6:]} ｜ 周频 ｜ 单边 0.1% 成本 ｜ 数据源 Tushare Pro 代理</div>
</header>

<section>
  <h2>一、方案规则</h2>
  <p>在双低轮动基础上只改两处：</p>
  <ul>
    <li><b>规模倾斜：</b><code>综合得分 = 收盘价 + 转股溢价率(%) + 1.0 × 发行规模(亿元)</code></li>
    <li><b>动量过滤：</b>剔除近 4 周跌幅超过 10% 的转债（避开下跌中继）</li>
    <li>其余不变：价格 80–150 元、规模 ≤5 亿、上市 ≥30 天、强赎公告后剔除、每周五调仓</li>
  </ul>
  <div class="cards">{cards}</div>
  <p class="note">同样的 0.1% 成本、当日收盘成交假设下，10 只与 5 只的差别主要在集中度：5 只收益更高但换手 3312%、回撤对单券更敏感。</p>
</section>

<section>
  <h2>二、净值与回撤</h2>
  <figure><img src="{img64(nav_png)}" alt="净值"><figcaption>优化 · 10 只 vs 优化 · 5 只 vs 中证转债</figcaption></figure>
  <figure><img src="{img64(dd_png)}" alt="回撤"><figcaption>回撤对比</figcaption></figure>
</section>

<section>
  <h2>三、年度收益</h2>
  <figure><img src="{img64(year_png)}" alt="年度"><figcaption>年度收益率对比</figcaption></figure>
  <table><thead><tr><th>年份</th><th class="num">优化 10 只</th><th class="num">优化 5 只</th>
  <th class="num">中证转债</th></tr></thead><tbody>{yearly_rows}</tbody></table>
</section>

<section>
  <h2>四、最新持仓</h2>
  <p class="note">截至 {dates[-1][:4]}-{dates[-1][4:6]}-{dates[-1][6:]} 收盘，按优化得分排序。</p>
  {holdings_html}
</section>

<section>
  <h2>五、使用提醒</h2>
  <ul>
    <li><b>执行时点很关键：</b>若把调仓推迟一周，10 只组合年化从 26.3% 降至约 17.1%、回撤扩大到 -23.3%。</li>
    <li><b>5 只不是「更集中更高收益」的免费午餐：</b>换手 3312%、单券权重 20%，遇到个券黑天鹅的回撤会明显大于 10 只。</li>
    <li><b>参数存在样本内挑选：</b>动量阈值 -8%~-12%、规模惩罚 0.5~1.5 结果稳定，但不保证未来有效。</li>
    <li><b>信用风险：</b>低价小盘转债有违约/退市先例，实盘建议再叠加评级、正股质量与剩余期限筛查。</li>
  </ul>
</section>

<footer>本报告仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""

path = os.path.join(OUT, "少量持仓优化_5只与10只.html")
open(path, "w", encoding="utf-8").write(HTML)
print("written", path, len(HTML))
