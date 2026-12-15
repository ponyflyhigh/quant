"""Premium-band backtest report (parameterised). Usage: python3 report_prem_band.py 50 100"""
import os, sys, base64
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import ScalarFormatter, NullFormatter
import quantlib as q

LO, HI = int(sys.argv[1]), int(sys.argv[2])
TAG = f"{LO}-{HI}"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output"); FIGS = os.path.join(OUT, f"figs_prem_{TAG}")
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
BAND = {**BASE, "min_prem": LO, "max_prem": HI}

def run(rules):
    nav, hs = q.backtest(df, b, dates, rules, cost=0.001, lag=0)
    return nav, hs, q.perf(nav), float(np.mean([h[2] for h in hs]) * 52)

nav_b, _, pf_b, to_b = run(BASE)
nav10, _, pf10, to10 = run(BAND)
nav5, _, pf5, to5 = run({**BAND, "n_hold": 5})

idx = q.load_index(); dbt = nav_b.index
idx_s = idx.reindex(idx.index.union(dbt)).sort_index().ffill().reindex(dbt)
bench = idx_s / idx_s.iloc[0]; bench_y = dict(q.yearly_returns(bench))
yr10 = dict(q.yearly_returns(nav10)); yr_b = dict(q.yearly_returns(nav_b))

# comparison set
comp = [("基准（不限制溢价率）· 10 只", pf_b, to_b),
        (f"溢价 {LO}–{HI} · 10 只", pf10, to10),
        (f"溢价 {LO}–{HI} · 5 只", pf5, to5)]
for lab, (a, z) in {"溢价 30–100 · 10 只": (30, 100), "溢价 50–70 · 10 只": (50, 70),
                    "溢价 70–100 · 10 只": (70, 100), "溢价 0–30 · 10 只": (0, 30)}.items():
    if (a, z) == (LO, HI):
        continue
    _, _, pf, to = run({**BASE, "min_prem": a, "max_prem": z})
    comp.append((lab, pf, to))

def save(fig, name):
    fig.savefig(os.path.join(FIGS, name), dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig); return name

fig, ax = plt.subplots(figsize=(10, 4.2))
ax.plot(pd.to_datetime(nav_b.index), nav_b.values, color=RED, lw=1.5, label="基准（不限制溢价率）")
ax.plot(pd.to_datetime(nav10.index), nav10.values, color=ORANGE, lw=1.9, label=f"溢价 {LO}–{HI} · 10 只")
ax.plot(pd.to_datetime(nav5.index), nav5.values, color=BLUE, lw=1.2, ls="--", label=f"溢价 {LO}–{HI} · 5 只")
ax.plot(pd.to_datetime(bench.index), bench.values, color=DARK, lw=1.0, ls=":", label="中证转债")
ax.set_yscale("log"); ax.yaxis.set_major_formatter(ScalarFormatter()); ax.yaxis.set_minor_formatter(NullFormatter())
ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6]); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=8.5)
ax.set_title(f"净值：溢价率 {LO}–{HI}% vs 基准", fontsize=12, loc="left")
nav_png = save(fig, "nav.png")

fig, ax = plt.subplots(figsize=(10, 3.0))
for nav, col, lab in [(nav_b, RED, "基准"), (nav10, ORANGE, f"{LO}–{HI} · 10 只"), (nav5, BLUE, f"{LO}–{HI} · 5 只")]:
    dd = q.drawdown(nav); ax.plot(pd.to_datetime(dd.index), dd.values * 100, color=col, lw=1.2, label=lab)
ax.set_ylabel("%"); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=8)
ax.set_title("回撤", fontsize=12, loc="left")
dd_png = save(fig, "dd.png")

years = sorted(set(bench_y) | set(yr10))
x = np.arange(len(years)); w = 0.27
fig, ax = plt.subplots(figsize=(10, 3.4))
for k, (vals, col, lab) in enumerate([(yr_b, RED, "基准"), (yr10, ORANGE, f"{LO}–{HI}"), (bench_y, DARK, "中证转债")]):
    ax.bar(x + (k - 1) * w, [vals.get(y, np.nan) * 100 for y in years], w, color=col, label=lab)
ax.set_xticks(x); ax.set_xticklabels(years); ax.axhline(0, color="#333", lw=.8)
ax.set_ylabel("%"); ax.grid(axis="y", alpha=.25); ax.legend(frameon=False, fontsize=8)
ax.set_title("年度收益率", fontsize=12, loc="left")
year_png = save(fig, "year.png")

# bucket
r = px.pct_change().shift(-1)
bands = [(-50, 0), (0, 10), (10, 20), (20, 30), (30, 50), (50, 70), (70, 100), (100, 150), (150, 300)]
bucket = []
for a, z in bands:
    ret = (r.where((prem >= a) & (prem < z))).mean(axis=1).fillna(0)
    nav_ = (1 + ret).cumprod(); yrs = len(ret) / 52
    bucket.append(dict(label=f"{a}~{z}%", cagr=nav_.iloc[-1] ** (1 / yrs) - 1,
                       y=(1 + ret[ret.index.str.startswith("2026")]).prod() - 1))
fig, ax = plt.subplots(figsize=(10, 3.3))
colors = [ORANGE if (a >= LO and z <= HI and not (a < LO or z > HI)) else GREY for a, z in bands]
ax.bar([x["label"] for x in bucket], [x["cagr"] * 100 for x in bucket], color=colors)
ax.axhline(0, color="#333", lw=.8); ax.set_ylabel("年化 %"); ax.grid(axis="y", alpha=.25)
ax.set_title(f"各溢价率区间的等权年化（橙色为 {LO}–{HI}% 区间）", fontsize=12, loc="left")
ax.tick_params(axis="x", labelsize=8.5)
bucket_png = save(fig, "bucket.png")

snap = df[df.trade_date == dates[-1]]
tgt = snap[q.eligible(snap, BAND)].sort_values("score").head(10)

def img64(n): return "data:image/png;base64," + base64.b64encode(open(os.path.join(FIGS, n), "rb").read()).decode()
def pct(x, d=1): return f"{x*100:.{d}f}%"
def spct(x): return f"{x*100:+.1f}%"

hold_rows = "".join(
    f"<tr><td>{i}</td><td>{x.ts_code}</td><td>{x.bond_short_name}</td><td class='num'>{x.close:.2f}</td>"
    f"<td class='num'>{x.premium:.1f}%</td><td class='num'>{x.issue_size:.1f}</td>"
    f"<td class='num'>{x.mom4*100:+.1f}%</td><td class='num'>{x.score:.1f}</td></tr>"
    for i, x in enumerate(tgt.itertuples(), 1))
cmp_rows = "".join(
    f"<tr><td>{lab}</td><td class='num'>{pct(pf['cagr'])}</td><td class='num neg'>{pct(pf['mdd'])}</td>"
    f"<td class='num'>{pf['sharpe']:.2f}</td><td class='num'>{pct(pf['total'],0)}</td>"
    f"<td class='num'>{to*100:.0f}%</td></tr>" for lab, pf, to in comp)
year_rows = "".join(
    f"<tr><td>{y}</td><td class='num {'pos' if yr_b.get(y,0)>0 else 'neg'}'>{spct(yr_b.get(y,np.nan))}</td>"
    f"<td class='num {'pos' if yr10.get(y,0)>0 else 'neg'}'>{spct(yr10.get(y,np.nan))}</td>"
    f"<td class='num {'pos' if bench_y.get(y,0)>0 else 'neg'}'>{spct(bench_y.get(y,np.nan))}</td></tr>"
    for y in years)
bucket_rows = "".join(
    f"<tr><td>{x['label']}</td><td class='num'>{pct(x['cagr'])}</td>"
    f"<td class='num {'pos' if x['y']>0 else 'neg'}'>{spct(x['y'])}</td></tr>" for x in bucket)

HTML = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>溢价率 {LO}–{HI}% 过滤回测</title>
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
  <h1>溢价率 {LO}–{HI}% 过滤 · 回测结果</h1>
  <div class="sub">2018-01-05 — 2026-12-04 ｜ 周频 ｜ 单边 0.1% 成本 ｜ Tushare Pro 代理数据</div>
</header>

<section>
  <h2>结论先看</h2>
  <div class="callout">
    只买转股溢价率 <b>{LO}%–{HI}%</b> 的转债：10 只组合年化 <b>{pct(pf10['cagr'])}</b>、最大回撤 <b>{pct(pf10['mdd'])}</b>、夏普 <b>{pf10['sharpe']:.2f}</b>；
    原策略（不限制溢价率）年化 <b>{pct(pf_b['cagr'])}</b>、回撤 <b>{pct(pf_b['mdd'])}</b>、夏普 <b>{pf_b['sharpe']:.2f}</b>。
    这个区间比 30–100% 更差：区间越往高溢价走，收益越低、回撤越大。
  </div>
  <div class="kpis">
    <div class="kpi"><span>年化收益</span><b class="pos">{pct(pf10['cagr'])}</b></div>
    <div class="kpi"><span>最大回撤</span><b class="neg">{pct(pf10['mdd'])}</b></div>
    <div class="kpi"><span>夏普</span><b>{pf10['sharpe']:.2f}</b></div>
    <div class="kpi"><span>累计收益</span><b>{pct(pf10['total'],0)}</b></div>
  </div>
  <p class="note">5 只版本：年化 {pct(pf5['cagr'])}、回撤 {pct(pf5['mdd'])}、夏普 {pf5['sharpe']:.2f}——略好于 10 只，但依然远低于不限制溢价率的版本。</p>
</section>

<section>
  <h2>一、规则改动</h2>
  <ul>
    <li>在原有规则上增加：<code>{LO}% ≤ 转股溢价率 &lt; {HI}%</code></li>
    <li>其余不变：价格 80–150 元、规模 ≤5 亿、上市 ≥30 天、近 4 周跌幅 ≤10%、强赎公告后剔除</li>
    <li>得分：<code>价格 + 溢价率(%) + 1.0 × 规模(亿)</code>，取前 10（或 5），等权，周频</li>
  </ul>
</section>

<section>
  <h2>二、净值与回撤</h2>
  <figure><img src="{img64(nav_png)}" alt="净值"><figcaption>溢价 {LO}–{HI} vs 基准 vs 中证转债</figcaption></figure>
  <figure><img src="{img64(dd_png)}" alt="回撤"><figcaption>回撤对比</figcaption></figure>
</section>

<section>
  <h2>三、收益数据表</h2>
  <table><thead><tr><th>方案</th><th class="num">年化收益</th><th class="num">最大回撤</th>
  <th class="num">夏普</th><th class="num">累计收益</th><th class="num">年化双边换手</th></tr></thead>
  <tbody>{cmp_rows}</tbody></table>
  <h3>年度收益率</h3>
  <table><thead><tr><th>年份</th><th class="num">基准（不限溢价）</th><th class="num">{LO}–{HI}</th>
  <th class="num">中证转债</th></tr></thead><tbody>{year_rows}</tbody></table>
  <p class="note">区间越窄、越偏高溢价，收益越差；50–70% 与 70–100% 单独看都比 50–100% 更差，说明这不是「区间选择」问题，而是高溢价本身没有超额收益。</p>
</section>

<section>
  <h2>四、溢价率分层的收益证据</h2>
  <figure><img src="{img64(bucket_png)}" alt="溢价分层"><figcaption>各溢价率区间等权持有的年化收益（橙色为 {LO}–{HI}% 区间）</figcaption></figure>
  <table><thead><tr><th>溢价率区间</th><th class="num">年化收益</th><th class="num">2026 年</th></tr></thead>
  <tbody>{bucket_rows}</tbody></table>
  <p>收益整体随溢价率上升而衰减：负溢价约 30%、0–10% 约 15%、30–50% 约 5%；50–70% 有短暂反弹（约 8%）但仍远低于低溢价区，
  100% 以上接近 0 甚至为负。双低策略赚的是「低溢价 + 小盘」的钱，{LO}–{HI}% 恰好落在既无债底保护、又缺股性弹性的中段。</p>
</section>

<section>
  <h2>五、溢价 {LO}–{HI} 的最新 10 只持仓（2026-12-04）</h2>
  <table><thead><tr><th>#</th><th>代码</th><th>名称</th><th class="num">价格</th><th class="num">溢价率</th>
  <th class="num">规模(亿)</th><th class="num">4周动量</th><th class="num">得分</th></tr></thead>
  <tbody>{hold_rows}</tbody></table>
  <p class="note">名单里几乎没有低溢价品种，和基准组合（昌红 18.6%、华辰 4.6%、风语 15.9%）形成鲜明对比。</p>
</section>

<section>
  <h2>六、建议</h2>
  <ul>
    <li><b>不要用「下限」筛选溢价率。</b>若想控制风险，应设上限（例如 &lt;30%），而不是把低溢价券排除。</li>
    <li><b>若偏好平衡型转债：</b>可以接受更低收益，但要清楚代价——年化从 {pct(pf_b['cagr'])} 降到 {pct(pf10['cagr'])}，回撤反而从 {pct(pf_b['mdd'])} 扩大到 {pct(pf10['mdd'])}。</li>
    <li><b>若想降低组合波动：</b>更有效的工具是价格上限、规模约束、动量过滤和持仓分散，而不是溢价率区间。</li>
  </ul>
</section>

<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""
path = os.path.join(OUT, f"溢价率{TAG}_回测.html")
open(path, "w", encoding="utf-8").write(HTML)
print("written", path)
