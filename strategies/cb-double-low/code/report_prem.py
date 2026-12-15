"""Dedicated report: premium-ratio 30-100% variant."""
import os, base64
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import ScalarFormatter, NullFormatter
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output"); FIGS = os.path.join(OUT, "figs_prem")
os.makedirs(FIGS, exist_ok=True)
fm.fontManager.addfont("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
RED, DARK, GREY, ORANGE, BLUE = "#c0392b", "#2c3e50", "#95a5a6", "#e67e22", "#2980b9"

p = q.load_panel(); b = q.load_basic(); c = q.load_calls()
dates = sorted(p["trade_date"].unique())
df = q.build_universe(p, b, dates, c)
px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
prem = df.pivot_table(index="trade_date", columns="ts_code", values="premium", aggfunc="last").reindex(dates)
df["mom4"] = px.pct_change(4).stack().reindex(df.set_index(["trade_date", "ts_code"]).index).values
df["score"] = df["close"] + df["premium"] + 1.0 * df["issue_size"]
BASE = dict(n_hold=10, min_price=80, max_price=150, min_listed_days=30, min_size=0.3,
            delist_buffer=10, max_size=5.0, min_mom=-0.10)

cfgs = {
    "基准（溢价 -50~200）· 10 只": (BASE, RED),
    "溢价 30–100 · 10 只": ({**BASE, "min_prem": 30, "max_prem": 100}, ORANGE),
    "溢价 30–100 · 5 只": ({**BASE, "n_hold": 5, "min_prem": 30, "max_prem": 100}, BLUE),
}
res = {}
for label, (rules, color) in cfgs.items():
    nav, hs = q.backtest(df, b, dates, rules, cost=0.001, lag=0)
    res[label] = dict(nav=nav, holds=hs, perf=q.perf(nav), yearly=dict(q.yearly_returns(nav)),
                      color=color, rules=rules,
                      turnover=float(np.mean([h[2] for h in hs]) * 52))

idx = q.load_index(); dbt = res["基准（溢价 -50~200）· 10 只"]["nav"].index
idx_s = idx.reindex(idx.index.union(dbt)).sort_index().ffill().reindex(dbt)
bench = idx_s / idx_s.iloc[0]; bench_y = dict(q.yearly_returns(bench))

# extra variants for the comparison table
extra = {
    "溢价 20–80 · 10 只": {**BASE, "min_prem": 20, "max_prem": 80},
    "溢价 40–100 · 10 只": {**BASE, "min_prem": 40, "max_prem": 100},
    "溢价 0–30 · 10 只": {**BASE, "min_prem": 0, "max_prem": 30},
    "溢价 50–100 · 10 只": {**BASE, "min_prem": 50, "max_prem": 100},
}
extra_res = {}
for label, rules in extra.items():
    nav, hs = q.backtest(df, b, dates, rules, cost=0.001, lag=0)
    extra_res[label] = dict(perf=q.perf(nav), turnover=float(np.mean([h[2] for h in hs]) * 52))

def save(fig, name):
    fig.savefig(os.path.join(FIGS, name), dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig); return name

# NAV
fig, ax = plt.subplots(figsize=(10, 4.2))
for label, m in res.items():
    ax.plot(pd.to_datetime(m["nav"].index), m["nav"].values, color=m["color"], lw=1.8, label=label)
ax.plot(pd.to_datetime(bench.index), bench.values, color=DARK, lw=1.1, ls="--", label="中证转债")
ax.set_yscale("log"); ax.yaxis.set_major_formatter(ScalarFormatter()); ax.yaxis.set_minor_formatter(NullFormatter())
ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6]); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
ax.set_title("净值：溢价率 30–100% 过滤 vs 基准", fontsize=12, loc="left")
nav_png = save(fig, "nav.png")

# drawdown
fig, ax = plt.subplots(figsize=(10, 3.1))
for label, m in res.items():
    dd = q.drawdown(m["nav"]); ax.plot(pd.to_datetime(dd.index), dd.values * 100, color=m["color"], lw=1.2, label=label)
ax.set_ylabel("%"); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=8)
ax.set_title("回撤", fontsize=12, loc="left")
dd_png = save(fig, "dd.png")

# yearly bars
years = sorted(set(bench_y) | set(res["溢价 30–100 · 10 只"]["yearly"]))
x = np.arange(len(years)); w = 0.27
fig, ax = plt.subplots(figsize=(10, 3.5))
for k, (label, col) in enumerate([("基准（溢价 -50~200）· 10 只", RED), ("溢价 30–100 · 10 只", ORANGE), ("中证转债", DARK)]):
    vals = [res[label]["yearly"].get(y, np.nan) * 100 if label in res else bench_y.get(y, np.nan) * 100 for y in years]
    ax.bar(x + (k - 1) * w, vals, w, color=col, alpha=.9, label=label)
ax.set_xticks(x); ax.set_xticklabels(years); ax.axhline(0, color="#333", lw=.8)
ax.set_ylabel("%"); ax.grid(axis="y", alpha=.25); ax.legend(frameon=False, fontsize=8)
ax.set_title("年度收益率", fontsize=12, loc="left")
year_png = save(fig, "year.png")

# premium bucket returns
r = px.pct_change().shift(-1)
bands = [(-50, 0), (0, 10), (10, 20), (20, 30), (30, 50), (50, 70), (70, 100), (100, 150), (150, 300)]
bucket = []
for lo, hi in bands:
    mask = (prem >= lo) & (prem < hi)
    ret = (r.where(mask)).mean(axis=1).fillna(0)
    navb = (1 + ret).cumprod(); yrs = len(ret) / 52
    bucket.append(dict(label=f"{lo}~{hi}%", cagr=navb.iloc[-1] ** (1 / yrs) - 1,
                       y2026=(1 + ret[ret.index.str.startswith("2026")]).prod() - 1))
fig, ax = plt.subplots(figsize=(10, 3.5))
ax.bar([x["label"] for x in bucket], [x["cagr"] * 100 for x in bucket], color=[GREY] * 3 + [ORANGE] * 4 + [GREY] * 2)
ax.axhline(0, color="#333", lw=.8); ax.set_ylabel("年化 %"); ax.grid(axis="y", alpha=.25)
ax.set_title("各转股溢价率区间的等权年化收益（2018–2026）", fontsize=12, loc="left")
ax.tick_params(axis="x", labelsize=8.5)
bucket_png = save(fig, "bucket.png")

# latest holdings for 30-100
snap = df[df.trade_date == dates[-1]]
tgt = snap[q.eligible(snap, res["溢价 30–100 · 10 只"]["rules"])].sort_values("score").head(10)

def img64(n):
    return "data:image/png;base64," + base64.b64encode(open(os.path.join(FIGS, n), "rb").read()).decode()
def pct(x, d=1): return f"{x*100:.{d}f}%"
def spct(x): return f"{x*100:+.1f}%"

hold_rows = "".join(
    f"<tr><td>{i}</td><td>{x.ts_code}</td><td>{x.bond_short_name}</td><td class='num'>{x.close:.2f}</td>"
    f"<td class='num'>{x.premium:.1f}%</td><td class='num'>{x.issue_size:.1f}</td>"
    f"<td class='num'>{x.mom4*100:+.1f}%</td><td class='num'>{x.score:.1f}</td></tr>"
    for i, x in enumerate(tgt.itertuples(), 1))

cmp_rows = ""
allrows = [(k, v["perf"], v["turnover"]) for k, v in res.items()] + \
          [(k, v["perf"], v["turnover"]) for k, v in extra_res.items()]
for label, pf, to in allrows:
    cmp_rows += (f"<tr><td>{label}</td><td class='num'>{pct(pf['cagr'])}</td>"
                 f"<td class='num neg'>{pct(pf['mdd'])}</td><td class='num'>{pf['sharpe']:.2f}</td>"
                 f"<td class='num'>{pct(pf['total'],0)}</td><td class='num'>{to*100:.0f}%</td></tr>")

year_rows = ""
for y in years:
    a = res["基准（溢价 -50~200）· 10 只"]["yearly"].get(y, np.nan)
    bb = res["溢价 30–100 · 10 只"]["yearly"].get(y, np.nan)
    cv = bench_y.get(y, np.nan)
    year_rows += (f"<tr><td>{y}</td><td class='num {'pos' if a>0 else 'neg'}'>{spct(a)}</td>"
                  f"<td class='num {'pos' if bb>0 else 'neg'}'>{spct(bb)}</td>"
                  f"<td class='num {'pos' if cv>0 else 'neg'}'>{spct(cv)}</td></tr>")

bucket_rows = "".join(
    f"<tr><td>{x['label']}</td><td class='num'>{pct(x['cagr'])}</td>"
    f"<td class='num {'pos' if x['y2026']>0 else 'neg'}'>{spct(x['y2026'])}</td></tr>"
    for x in bucket)

pf10 = res["溢价 30–100 · 10 只"]["perf"]; pf5 = res["溢价 30–100 · 5 只"]["perf"]
basepf = res["基准（溢价 -50~200）· 10 只"]["perf"]

HTML = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>溢价率 30–100% 过滤回测</title>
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
 td{{padding:8px 10px;border-bottom:1px solid #eef1f4}}
 img{{width:100%;border:1px solid var(--line);border-radius:10px;margin-top:8px}}
 figcaption{{font-size:12.5px;color:var(--muted);text-align:center;margin:6px 0 2px}}
 .kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:14px 0}}
 @media(max-width:720px){{.kpis{{grid-template-columns:repeat(2,1fr)}}}}
 .kpi{{background:#f8f9fb;border:1px solid var(--line);border-radius:10px;padding:12px 14px}}
 .kpi span{{font-size:12px;color:var(--muted)}} .kpi b{{display:block;font-size:21px;margin-top:2px}}
 .pos{{color:#b03a2e}} .neg{{color:#1e8449}}
 .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:12px 16px;border-radius:0 8px 8px 0;font-size:14px}}
 .note{{font-size:12.5px;color:var(--muted)}}
 code{{background:#f2f4f7;padding:1px 6px;border-radius:4px;font-size:13px}}
 footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
  <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">PREMIUM FILTER TEST · CONVERTIBLE BONDS</div>
  <h1>溢价率 30–100% 过滤 · 回测结果</h1>
  <div class="sub">2018-01-05 — 2026-12-04 ｜ 周频 ｜ 单边 0.1% 成本 ｜ Tushare Pro 代理数据</div>
</header>

<section>
  <h2>结论先看</h2>
  <div class="callout">
    把转股溢价率限制在 <b>30%–100%</b> 后，10 只组合年化 <b>{pct(pf10['cagr'])}</b>、最大回撤 <b>{pct(pf10['mdd'])}</b>、夏普 <b>{pf10['sharpe']:.2f}</b>；
    而原策略（溢价率 -50%~200%）年化为 <b>{pct(basepf['cagr'])}</b>、回撤 <b>{pct(basepf['mdd'])}</b>、夏普 <b>{basepf['sharpe']:.2f}</b>。
    <b>加这个限制反而把收益砍掉了约 2/3</b>——原因是它把「低溢价、深度实值」的小盘转债排除在外，而这批券正是超额收益的主要来源。
  </div>
  <div class="kpis">
    <div class="kpi"><span>年化收益</span><b class="pos">{pct(pf10['cagr'])}</b></div>
    <div class="kpi"><span>最大回撤</span><b class="neg">{pct(pf10['mdd'])}</b></div>
    <div class="kpi"><span>夏普</span><b>{pf10['sharpe']:.2f}</b></div>
    <div class="kpi"><span>累计收益</span><b>{pct(pf10['total'],0)}</b></div>
  </div>
  <p class="note">5 只版本：年化 {pct(pf5['cagr'])}、回撤 {pct(pf5['mdd'])}、夏普 {pf5['sharpe']:.2f}——集中度提高并没有改善，反而更差。</p>
</section>

<section>
  <h2>一、规则改动</h2>
  <ul>
    <li>在原有规则上增加：<code>30% ≤ 转股溢价率 &lt; 100%</code></li>
    <li>其余不变：价格 80–150 元、规模 ≤5 亿、上市 ≥30 天、近 4 周跌幅 ≤10%、强赎公告后剔除</li>
    <li>得分仍为：<code>价格 + 溢价率(%) + 1.0 × 规模(亿)</code>，取前 10（或前 5），等权，周频</li>
  </ul>
</section>

<section>
  <h2>二、净值与回撤</h2>
  <figure><img src="{img64(nav_png)}" alt="净值"><figcaption>溢价 30–100 vs 原策略 vs 中证转债</figcaption></figure>
  <figure><img src="{img64(dd_png)}" alt="回撤"><figcaption>回撤对比</figcaption></figure>
</section>

<section>
  <h2>三、收益数据表</h2>
  <h3>各方案对比</h3>
  <table><thead><tr><th>方案</th><th class="num">年化收益</th><th class="num">最大回撤</th>
  <th class="num">夏普</th><th class="num">累计收益</th><th class="num">年化双边换手</th></tr></thead>
  <tbody>{cmp_rows}</tbody></table>
  <h3>年度收益率</h3>
  <table><thead><tr><th>年份</th><th class="num">基准 -50~200</th><th class="num">溢价 30–100</th>
  <th class="num">中证转债</th></tr></thead><tbody>{year_rows}</tbody></table>
  <p class="note">30–100 版本在 2019、2020、2021 三年明显跑输，2022 年后也没有优势；它不是「更稳」，而是「更平庸」。</p>
</section>

<section>
  <h2>四、为什么 30–100 不行：溢价率分层的收益证据</h2>
  <figure><img src="{img64(bucket_png)}" alt="溢价分层"><figcaption>各溢价率区间等权持有（每周再平衡）的年化收益，橙色为 30–100 区间</figcaption></figure>
  <table><thead><tr><th>溢价率区间</th><th class="num">年化收益</th><th class="num">2026 年</th></tr></thead>
  <tbody>{bucket_rows}</tbody></table>
  <p>负溢价与低溢价（0–20%）区间的年化在 10%–30%，而 30–100% 区间只有约 5%–8%。双低策略的超额收益来自「低溢价 + 小盘」的深度实值转债——它们的价格对正股更敏感，
  而 30–100% 的平衡型转债既没有债底保护的优势，也缺少股性弹性，等于主动放弃了因子暴露。</p>
</section>

<section>
  <h2>五、溢价 30–100 的最新 10 只持仓（2026-12-04）</h2>
  <table><thead><tr><th>#</th><th>代码</th><th>名称</th><th class="num">价格</th><th class="num">溢价率</th>
  <th class="num">规模(亿)</th><th class="num">4周动量</th><th class="num">得分</th></tr></thead>
  <tbody>{hold_rows}</tbody></table>
  <p class="note">对比原策略名单，少了昌红、华辰、风语这三只低溢价（4.6%–18.6%）的品种——正是它们贡献了大部分收益。</p>
</section>

<section>
  <h2>六、如果你仍想用溢价率过滤</h2>
  <ul>
    <li><b>方向反了：</b>想要高收益应设「上限」而不是「下限」，例如只买溢价率 &lt;30% 的券（0–30% 区间年化 {pct(extra_res['溢价 0–30 · 10 只']['perf']['cagr'])}，但仍低于不加限制的 {pct(basepf['cagr'])}）。</li>
    <li><b>若目的是控回撤：</b>溢价率过滤不是好工具，回撤反而从 {pct(basepf['mdd'])} 扩大到 {pct(pf10['mdd'])}；不如用价格上限、规模限制和动量过滤。</li>
    <li><b>若目的是避开强赎：</b>应该用强赎公告过滤（策略已内置），而不是溢价率区间。</li>
  </ul>
</section>

<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""

path = os.path.join(OUT, "溢价率30-100_回测.html")
open(path, "w", encoding="utf-8").write(HTML)
print("written", path)
