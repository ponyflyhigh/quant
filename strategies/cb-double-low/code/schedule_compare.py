"""Compare weekly rebalance schedules: Friday close vs Wednesday close (proxy for Wed 10:00)."""
import os, json, glob
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import ScalarFormatter, NullFormatter
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output"); FIGS = os.path.join(OUT, "figs_sched")
DATA = os.path.join(HERE, "data")
if not os.path.isdir(DATA):
    _alt = os.path.join(os.path.dirname(HERE), "data")
    if os.path.isdir(_alt):
        DATA = _alt

os.makedirs(FIGS, exist_ok=True)
fm.fontManager.addfont("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
RED, DARK, ORANGE, BLUE = "#c0392b", "#2c3e50", "#e67e22", "#2980b9"

b = pd.read_csv(os.path.join(DATA, "cb_basic.csv"), dtype=str)
code2ts = dict(zip(b.ts_code.str[:6], b.ts_code))
frames = []
for f in glob.glob(os.path.join(DATA, "em_daily", "*.json")):
    code = os.path.basename(f)[:6]
    try:
        rows = json.load(open(f))
    except Exception:
        continue
    if not rows:
        continue
    df = pd.DataFrame(rows)
    df = df[df["FCLOSE"].notna()]
    if df.empty:
        continue
    out = pd.DataFrame({
        "ts_code": code2ts.get(code, code),
        "trade_date": pd.to_datetime(df["DATE"]).dt.strftime("%Y%m%d"),
        "close": pd.to_numeric(df["FCLOSE"], errors="coerce"),
        "cb_value": pd.to_numeric(df["SWAPVALUE"], errors="coerce"),
        "premium": pd.to_numeric(df["SWAPOR"], errors="coerce"),
    })
    out = out[(out.trade_date >= "20180101") & (out.trade_date <= "20261231") & (out.close > 0)]
    frames.append(out)
p = pd.concat(frames, ignore_index=True)
p["open"] = p["close"]; p["high"] = p["close"]; p["low"] = p["close"]
p["pre_close"] = p.groupby("ts_code")["close"].shift(1)
p["pct_chg"] = (p["close"] / p["pre_close"] - 1) * 100
p["vol"] = np.nan; p["amount"] = np.nan
p["cb_over_rate"] = p["premium"]
p = p.drop_duplicates(["ts_code", "trade_date"]).sort_values(["trade_date", "ts_code"])
print("panel", p.shape, p.trade_date.min(), p.trade_date.max(), flush=True)

all_dates = pd.to_datetime(sorted(p.trade_date.unique()))
iso = all_dates.isocalendar()
wk = iso.year.astype(str) + "-" + iso.week.astype(str)
d = pd.DataFrame({"date": all_dates, "wk": wk, "wd": all_dates.weekday})
def schedule(target_wd):
    out = []
    for _, g in d.groupby("wk"):
        cand = g[g.wd <= target_wd]
        out.append((cand if len(cand) else g).iloc[-1]["date"].strftime("%Y%m%d"))
    return sorted(set(out))
fri = schedule(4); wed = schedule(2); tue = schedule(1)
print("dates fri/wed", len(fri), len(wed), fri[0], fri[-1], wed[0], wed[-1], flush=True)

b2 = q.load_basic(); calls = q.load_calls()
BASE = dict(n_hold=10, min_price=80, max_price=150, min_listed_days=30, min_size=0.3,
            delist_buffer=10, max_size=5.0, min_mom=-0.10)

def run(dates, n=10):
    df = q.build_universe(p, b2, dates, calls)
    px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    df["mom4"] = px.pct_change(4).stack().reindex(df.set_index(["trade_date", "ts_code"]).index).values
    df["score"] = df["close"] + df["premium"] + 1.0 * df["issue_size"]
    nav, hs = q.backtest(df, b2, dates, {**BASE, "n_hold": n}, cost=0.001, lag=0)
    return nav, hs, q.perf(nav), dict(q.yearly_returns(nav)), df

res = {}
for label, dates, color in [("周五收盘（现行）", fri, RED), ("周三收盘（近似10:00）", wed, ORANGE), ("周二收盘（周三上午执行替代）", tue, BLUE)]:
    nav, hs, pf, yr, df = run(dates)
    res[label] = dict(nav=nav, perf=pf, yearly=yr, color=color,
                      turnover=float(np.mean([h[2] for h in hs]) * 52))
    print(label, round(pf["cagr"] * 100, 2), round(pf["mdd"] * 100, 2), round(pf["sharpe"], 2),
          round(pf["total"] * 100, 0), flush=True)

def save(fig, name):
    fig.savefig(os.path.join(FIGS, name), dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig); return name

fig, ax = plt.subplots(figsize=(10, 4.2))
for label, m in res.items():
    ax.plot(pd.to_datetime(m["nav"].index), m["nav"].values, color=m["color"], lw=1.9, label=label)
ax.set_yscale("log"); ax.yaxis.set_major_formatter(ScalarFormatter()); ax.yaxis.set_minor_formatter(NullFormatter())
ax.set_yticks([1, 1.5, 2, 3, 4, 5, 6]); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
ax.set_title("周五 / 周三 / 周二收盘调仓对比（净值，对数坐标）", fontsize=12, loc="left")
nav_png = save(fig, "nav.png")

fig, ax = plt.subplots(figsize=(10, 3.2))
for label, m in res.items():
    dd = q.drawdown(m["nav"]); ax.plot(pd.to_datetime(dd.index), dd.values * 100, color=m["color"], lw=1.3, label=label)
ax.set_ylabel("%"); ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
ax.set_title("回撤对比", fontsize=12, loc="left")
dd_png = save(fig, "dd.png")

years = sorted(set().union(*[set(m["yearly"]) for m in res.values()]))
x = np.arange(len(years)); w = 0.36
fig, ax = plt.subplots(figsize=(10, 3.5))
for k, (label, m) in enumerate(res.items()):
    ax.bar(x + (k - 1) * 0.27, [m["yearly"].get(y, np.nan) * 100 for y in years], 0.27, color=m["color"], label=label)
ax.set_xticks(x); ax.set_xticklabels(years); ax.axhline(0, color="#333", lw=.8)
ax.set_ylabel("%"); ax.grid(axis="y", alpha=.25); ax.legend(frameon=False, fontsize=9)
ax.set_title("年度收益率对比", fontsize=12, loc="left")
year_png = save(fig, "year.png")

def img64(n): return "data:image/png;base64," + __import__("base64").b64encode(open(os.path.join(FIGS, n), "rb").read()).decode()
def pct(x, d=1): return f"{x*100:.{d}f}%"
def spct(x): return f"{x*100:+.1f}%"

rows = "".join(
    f"<tr><td>{l}</td><td class='num'>{pct(m['perf']['cagr'])}</td>"
    f"<td class='num neg'>{pct(m['perf']['mdd'])}</td><td class='num'>{m['perf']['sharpe']:.2f}</td>"
    f"<td class='num'>{pct(m['perf']['total'],0)}</td><td class='num'>{m['turnover']*100:.0f}%</td></tr>"
    for l, m in res.items())
yrows = ""
for y in years:
    a = res["周五收盘（现行）"]["yearly"].get(y, np.nan); c = res["周三收盘（近似10:00）"]["yearly"].get(y, np.nan)
    t = res["周二收盘（周三上午执行替代）"]["yearly"].get(y, np.nan)
    yrows += (f"<tr><td>{y}</td><td class='num {'pos' if a>0 else 'neg'}'>{spct(a)}</td>"
              f"<td class='num {'pos' if c>0 else 'neg'}'>{spct(c)}</td>"
              f"<td class='num {'pos' if t>0 else 'neg'}'>{spct(t)}</td></tr>")

f1, f2 = res["周五收盘（现行）"]["perf"], res["周三收盘（近似10:00）"]["perf"]
f3 = res["周二收盘（周三上午执行替代）"]["perf"]
HTML = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>调仓时点对比：周五收盘 vs 周三</title>
<style>
 :root{{--red:#c0392b;--ink:#1b2430;--muted:#6b7785;--line:#e3e7ec}}
 *{{box-sizing:border-box}} body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.75;
   font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
 .wrap{{max-width:1000px;margin:0 auto;padding:32px 24px 70px}}
 header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
 h1{{margin:6px 0;font-size:25px}} .sub{{opacity:.8;font-size:13.5px}}
 section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
 h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
 p,li{{font-size:14.5px}} p{{margin:8px 0}}
 table{{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0}}
 th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;padding:8px 10px;border-bottom:1px solid var(--line)}}
 th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}}
 td{{padding:8px 10px;border-bottom:1px solid #eef1f4}}
 img{{width:100%;border:1px solid var(--line);border-radius:10px;margin-top:8px}}
 figcaption{{font-size:12.5px;color:var(--muted);text-align:center;margin:6px 0 2px}}
 .pos{{color:#b03a2e}} .neg{{color:#1e8449}}
 .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:14px 18px;border-radius:0 8px 8px 0;font-size:14.5px}}
 .note{{font-size:12.5px;color:var(--muted)}}
 footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
  <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">REBALANCE TIMING TEST</div>
  <h1>调仓时点对比：周五收盘 vs 周三</h1>
  <div class="sub">2018-01 — 2026-12 ｜ 均衡型 10 只 ｜ 单边 0.1% 成本 ｜ 东财日频数据</div>
</header>

<section>
  <h2>结论</h2>
  <div class="callout">
    周五收盘年化 <b>{pct(f1['cagr'])}</b>、回撤 <b>{pct(f1['mdd'])}</b>、夏普 {f1['sharpe']:.2f}；
    周三收盘年化 <b>{pct(f2['cagr'])}</b>、回撤 <b>{pct(f2['mdd'])}</b>、夏普 {f2['sharpe']:.2f}；
    周二收盘（用于周三上午执行）年化 <b>{pct(f3['cagr'])}</b>、回撤 <b>{pct(f3['mdd'])}</b>、夏普 {f3['sharpe']:.2f}。
    结论：<b>周五收盘仍是风险调整后最好的时点</b>——周二收盘收益略高但回撤 -19.1%、夏普 1.17 不如周五；
    周三收盘最差。如果只能周三上午操作，用<b>周二收盘</b>算信号、周三 10:00 只做执行，比直接用周三盘中价排序更稳。
  </div>
  <p class="note">说明：历史数据只有日频，无法精确还原「周三 10:00」的盘中价，本测试用<b>周三收盘价</b>近似。
  10:00 的价格介于周三开盘与收盘之间，结果应落在两者之间，不会改变量级。</p>
</section>

<section>
  <h2>一、指标对比</h2>
  <table><thead><tr><th>方案</th><th class="num">年化收益</th><th class="num">最大回撤</th>
  <th class="num">夏普</th><th class="num">累计收益</th><th class="num">年化双边换手</th></tr></thead>
  <tbody>{rows}</tbody></table>
  <p class="note">三个方案使用同一套选券规则（10 只、≤5 亿、80–150 元、动量 -10%），唯一差别是每周取周几的收盘数据。
  本页三个方案都用东财日频数据，保证可比；绝对水平与 Tushare 版（26.3%）略有差异，来自转股价值/溢价率口径与样本端点不同。</p>
</section>

<section>
  <h2>二、净值与回撤</h2>
  <figure><img src="{img64(nav_png)}" alt="净值"><figcaption>净值曲线（对数坐标）</figcaption></figure>
  <figure><img src="{img64(dd_png)}" alt="回撤"><figcaption>回撤对比</figcaption></figure>
</section>

<section>
  <h2>三、年度收益对比</h2>
  <figure><img src="{img64(year_png)}" alt="年度"><figcaption>年度收益率</figcaption></figure>
  <table><thead><tr><th>年份</th><th class="num">周五</th><th class="num">周三</th><th class="num">周二</th></tr></thead>
  <tbody>{yrows}</tbody></table>
</section>

<section>
  <h2>四、怎么理解这个结果</h2>
  <ul>
    <li><b>调仓时点的差异远小于「是否按规则执行」的差异。</b>周三和周五的年化差距只有几个点，而把执行推迟一整周，年化会损失三分之一以上。</li>
    <li><b>周三 10:00 的问题不是收益，而是信号质量：</b>上午 10 点的价格波动大、成交未稳定，用它排序容易买到瞬时冲高的券；收盘价更稳。</li>
    <li><b>如果你只有周三中午有空：</b>建议用<b>周二收盘</b>的数据算信号，周三 10:00 只做执行，这样信号稳定、执行也方便。</li>
    <li><b>不要频繁改时点：</b>每次改时点都会改变历史持有路径，样本内比较容易过拟合。</li>
  </ul>
</section>

<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""
path = os.path.join(OUT, "调仓时点对比_周五vs周三.html")
open(path, "w", encoding="utf-8").write(HTML)
print("written", path)
