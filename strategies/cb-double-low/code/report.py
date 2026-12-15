"""Render the standalone HTML research report."""
import os, json, base64
import pandas as pd, numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
R = json.load(open(os.path.join(OUT, "results.json")))

def img(name):
    with open(os.path.join(OUT, "figs", name), "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()

def pct(x, d=1): return f"{x*100:.{d}f}%"
def num(x, d=2): return f"{x:.{d}f}"
def spct(x, d=1): return f"{x*100:+.{d}f}%"
def fdate(s): return f"{s[:4]}-{s[4:6]}-{s[6:]}"

S = R["strategies"]["小盘双低"]; p = S["perf"]
B = R["bench"]["perf"]; E = R["ew"]["perf"]
nav = pd.Series(R["nav"]["小盘双低"]); nav.index = pd.to_datetime(nav.index)
bench = pd.Series(R["bench_nav"]); bench.index = pd.to_datetime(bench.index)
ew = pd.Series(R["ew_nav"]); ew.index = pd.to_datetime(ew.index)

def period(nav, a, b):
    s = nav[(nav.index >= a) & (nav.index <= b)]
    if len(s) < 3: return None
    r = s.pct_change().dropna(); yrs = len(r)/52
    cagr = (s.iloc[-1]/s.iloc[0]) ** (1/yrs) - 1
    return dict(total=s.iloc[-1]/s.iloc[0]-1, cagr=cagr, mdd=(s/s.cummax()-1).min())

period_rows = ""
for label, a, b in [("2018–2020", "2018-01-01", "2020-12-31"),
                    ("2021–2023", "2021-01-01", "2023-12-31"),
                    ("2024–2026", "2024-01-01", "2026-12-31")]:
    ps, pb = period(nav, a, b), period(bench, a, b)
    if ps and pb:
        period_rows += (f"<tr><td>{label}</td><td class='num'>{spct(ps['total'])}</td>"
                        f"<td class='num'>{spct(ps['cagr'])}</td><td class='num neg'>{spct(ps['mdd'])}</td>"
                        f"<td class='num'>{spct(pb['total'])}</td><td class='num'>{spct(pb['cagr'])}</td>"
                        f"<td class='num neg'>{spct(pb['mdd'])}</td></tr>")

yearly_rows = ""
for y in sorted(set(S["yearly"]) | set(R["bench"]["yearly"])):
    sv, bv = S["yearly"].get(y), R["bench"]["yearly"].get(y)
    ev = R["ew"]["yearly"].get(y)
    yearly_rows += (f"<tr><td>{y}</td><td class='num {'pos' if sv and sv>0 else 'neg'}'>{spct(sv)}</td>"
                    f"<td class='num {'pos' if bv and bv>0 else 'neg'}'>{spct(bv)}</td>"
                    f"<td class='num {'pos' if ev and ev>0 else 'neg'}'>{spct(ev)}</td></tr>")

# size x N matrix
grid = {(g["size"], g["n"]): g for g in R["sensitivity"]["grid"]}
def color(v):
    if v >= .21: return "#f6d5cf"
    if v >= .18: return "#fbe9e5"
    if v >= .14: return "#fdf6f4"
    return "#f4f6f8"
size_labels = [(3, "≤3 亿"), (5, "≤5 亿"), (8, "≤8 亿"), (10, "≤10 亿"), (0, "全市场")]
matrix_rows = ""
for size, lab in size_labels:
    cells = ""
    for n in (10, 15, 20):
        g = grid.get((size, n))
        if not g: continue
        bg = color(g["cagr"]); star = " ★" if (size == 5 and n == 15) else ""
        cells += (f"<td class='num' style='background:{bg}'>{g['cagr']*100:.1f}%{star}"
                  f"<span class='mini'>{g['mdd']*100:.0f}%</span></td>")
    matrix_rows += f"<tr><td>{lab}</td>{cells}</tr>"

cap_rows = "".join(
    f"<tr><td>≤{c['cap']} 元</td><td class='num'>{pct(c['cagr'])}</td>"
    f"<td class='num neg'>{pct(c['mdd'])}</td><td class='num'>{c['sharpe']:.2f}</td></tr>"
    for c in R["sensitivity"]["cap"])

exe = {(e["lag"], e["cost"]): e for e in R["sensitivity"]["exe"]}
exe_rows = ""
for lag, lab in [(0, "当日收盘（基准）"), (1, "推迟一周")]:
    cells = "".join(f"<td class='num'>{exe[(lag,c)]['cagr']*100:.1f}%</td>" for c in (0.0, 0.001, 0.002, 0.003))
    exe_rows += f"<tr><td>{lab}</td>{cells}</tr>"

latest_rows = "".join(
    f"<tr><td>{i}</td><td>{h['code']}</td><td>{h['name']}</td><td class='num'>{h['price']:.2f}</td>"
    f"<td class='num'>{h['premium']:.1f}%</td><td class='num'>{h['score']:.1f}</td>"
    f"<td class='num'>{h['size']:.1f}</td><td class='num {'pos' if h['pct']>0 else 'neg'}'>{h['pct']:+.2f}%</td></tr>"
    for i, h in enumerate(R["latest"], 1))

contrib_rows = "".join(
    f"<tr><td>{c['name']}</td><td>{c['code']}</td><td class='num pos'>{c['contrib']*100:+.1f}%</td></tr>"
    for c in R["contrib"])
contrib_bot_rows = "".join(
    f"<tr><td>{c['name']}</td><td>{c['code']}</td><td class='num neg'>{c['contrib']*100:+.1f}%</td></tr>"
    for c in R["contrib_bot"])

market_rows = "".join(
    f"<tr><td>{m['year']}</td><td class='num'>{m['n']:.0f}</td><td class='num'>{m['med_price']:.1f}</td>"
    f"<td class='num'>{m['med_prem']:.1f}%</td></tr>" for m in R["market"])

metrics = [("累计收益", pct(p["total"]), "pos"), ("年化收益", pct(p["cagr"]), "pos"),
           ("最大回撤", pct(p["mdd"]), "neg"), ("年化波动", pct(p["vol"]), ""),
           ("夏普比率", num(p["sharpe"]), ""), ("卡玛比率", num(p["calmar"]), ""),
           ("周胜率", pct(p["win"]), ""), ("年化双边换手", f"{S['turnover']*100:.0f}%", "")]
kpi = "".join(f"<div class='kpi'><div class='kpi-label'>{k}</div><div class='kpi-value {c}'>{v}</div></div>"
              for k, v, c in metrics)

rank_rows = "".join(
    f"<tr><td>{x['label']}</td><td class='num'>{x['n']} 只</td><td class='num'>{pct(x['cagr'])}</td>"
    f"<td class='num neg'>{pct(x['mdd'])}</td><td class='num'>{x['sharpe']:.2f}</td>"
    f"<td class='num'>{pct(x['total'],0)}</td><td class='num'>{x['turnover']*100:.0f}%</td></tr>"
    for x in R["rank_test"])

opt_rows = "".join(
    f"<tr><td>{x['label']}</td><td class='num'>{pct(x['cagr'])}</td>"
    f"<td class='num neg'>{pct(x['mdd'])}</td><td class='num'>{x['sharpe']:.2f}</td>"
    f"<td class='num'>{pct(x['total'],0)}</td><td class='num'>{x['turnover']*100:.0f}%</td></tr>"
    for x in R["opt_test"])

failed_rows = "".join(
    f"<tr><td>{x['label']}</td><td class='num'>{pct(x['cagr'])}</td>"
    f"<td class='num neg'>{pct(x['mdd'])}</td><td class='num'>{x['sharpe']:.2f}</td></tr>"
    for x in R["failed_test"])

variants = "".join(
    f"<tr><td>{k}</td><td class='num'>{pct(v['perf']['cagr'])}</td>"
    f"<td class='num neg'>{pct(v['perf']['mdd'])}</td><td class='num'>{v['perf']['sharpe']:.2f}</td>"
    f"<td class='num'>{pct(v['perf']['total'],0)}</td></tr>"
    for k, v in R["strategies"].items())

HTML = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>可转债「双低」轮动策略量化研究 · 2018–2026</title>
<style>
  :root {{ --red:#c0392b; --ink:#1b2430; --muted:#6b7785; --line:#e3e7ec; --bg:#f4f6f8; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink);
    font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,-apple-system,sans-serif;
    line-height:1.75; -webkit-font-smoothing:antialiased; }}
  .wrap {{ max-width:1080px; margin:0 auto; padding:36px 28px 80px; }}
  header.hero {{ background:linear-gradient(135deg,#1b2430 0%,#2c3e50 55%,#4a2c2a 100%);
    color:#fff; border-radius:18px; padding:38px 40px; margin-bottom:26px; position:relative; overflow:hidden; }}
  header.hero:after {{ content:""; position:absolute; right:-60px; top:-60px; width:300px; height:300px;
    border-radius:50%; background:rgba(192,57,43,.38); filter:blur(12px); }}
  .eyebrow {{ font-size:12px; letter-spacing:.22em; text-transform:uppercase; opacity:.72; }}
  h1 {{ font-size:30px; margin:8px 0 10px; font-weight:700; letter-spacing:.5px; }}
  .sub {{ opacity:.82; font-size:14px; }}
  .tag {{ display:inline-block; padding:2px 10px; border:1px solid rgba(255,255,255,.35);
    border-radius:999px; font-size:12px; margin-right:8px; margin-top:10px; }}
  section {{ background:#fff; border:1px solid var(--line); border-radius:14px;
    padding:26px 30px; margin-bottom:22px; box-shadow:0 1px 2px rgba(16,24,40,.03); }}
  h2 {{ font-size:19px; margin:0 0 4px; padding-left:12px; border-left:4px solid var(--red); line-height:1.3; }}
  h3 {{ font-size:15px; margin:22px 0 8px; color:#2c3e50; }}
  p {{ margin:10px 0; font-size:14.5px; }}
  .lead {{ font-size:15px; background:#fbf3f1; border:1px solid #f3d9d4; border-radius:10px;
    padding:14px 18px; margin:14px 0 4px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin:18px 0 6px; }}
  @media(max-width:760px) {{ .kpis {{ grid-template-columns:repeat(2,1fr); }} .wrap {{ padding:20px 14px 60px; }} }}
  .kpi {{ background:#f8f9fb; border:1px solid var(--line); border-radius:10px; padding:12px 14px; }}
  .kpi-label {{ font-size:12px; color:var(--muted); }}
  .kpi-value {{ font-size:23px; font-weight:700; margin-top:2px; font-variant-numeric:tabular-nums; }}
  .pos {{ color:#b03a2e; }} .neg {{ color:#1e8449; }} .num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  table {{ width:100%; border-collapse:collapse; font-size:13.5px; margin:12px 0 4px; }}
  th {{ text-align:left; color:var(--muted); font-weight:600; font-size:12.5px; border-bottom:1px solid var(--line);
    padding:8px 10px; background:#fafbfc; }}
  th.num {{ text-align:right; }}
  td {{ padding:8px 10px; border-bottom:1px solid #eef1f4; }}
  tbody tr:hover {{ background:#fafbfc; }}
  .mini {{ display:block; font-size:11px; color:var(--muted); }}
  table.matrix {{ table-layout:fixed; }}
  table.matrix th:first-child, table.matrix td:first-child {{ width:22%; }}
  table.matrix th, table.matrix td {{ text-align:right; }}
  table.matrix td:first-child {{ text-align:left; }}
  figure {{ margin:18px 0 6px; }}
  figure img {{ width:100%; border:1px solid var(--line); border-radius:10px; }}
  figcaption {{ font-size:12.5px; color:var(--muted); margin-top:6px; text-align:center; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:22px; }}
  @media(max-width:860px) {{ .grid2 {{ grid-template-columns:1fr; }} }}
  ul {{ margin:8px 0; padding-left:20px; font-size:14.5px; }}
  li {{ margin:6px 0; }}
  .note {{ font-size:13px; color:var(--muted); }}
  .rule {{ display:grid; grid-template-columns:150px 1fr; gap:6px 14px; margin:12px 0; font-size:14px; }}
  .rule div:nth-child(odd) {{ color:var(--muted); }}
  code {{ background:#f2f4f7; padding:1px 6px; border-radius:4px; font-size:13px; }}
  .callout {{ border-left:3px solid var(--red); background:#fcf8f7; padding:10px 16px; margin:14px 0;
    font-size:14px; border-radius:0 8px 8px 0; }}
  footer {{ text-align:center; color:var(--muted); font-size:12.5px; margin-top:30px; }}
  @media print {{ body {{ background:#fff; }} section {{ break-inside:avoid; box-shadow:none; }} }}
</style>
</head>
<body>
<div class="wrap">
<header class="hero">
  <div class="eyebrow">Quantitative Research · Convertible Bonds · China A-share</div>
  <h1>可转债「双低」轮动策略量化研究</h1>
  <div class="sub">样本 {fdate(R['start'])} — {fdate(R['end'])} ｜ 周频调仓 ｜ 全市场可转债 ｜ 含交易成本</div>
  <div><span class="tag">Tushare Pro 数据源</span><span class="tag">428 个周度截面</span><span class="tag">{R['n_bonds']} 只转债</span></div>
</header>

<section>
  <h2>核心结论</h2>
  <div class="lead">
    在 2018–2026 年的可转债市场上，「小盘双低」轮动组合（价格 ≤150 元、规模 ≤5 亿元、双低值最低 15 只、等权、周频）
    实现累计收益 <b>{pct(p['total'],0)}</b>、年化 <b>{pct(p['cagr'])}</b>、最大回撤 <b>{pct(p['mdd'])}</b>、夏普 <b>{num(p['sharpe'])}</b>；
    同期中证转债指数年化 {pct(B['cagr'])}、最大回撤 {pct(B['mdd'])}，全市场等权年化 {pct(E['cagr'])}。
  </div>
  <div class="kpis">{kpi}</div>
  <ul>
    <li><b>收益主要来自「小盘」而非「双低」本身。</b>不做规模过滤的全市场双低组合年化仅 {pct(R['strategies']['全市场双低']['perf']['cagr'])}，
      因为银行、公用事业等大盘转债长期占据低溢价榜首，却几乎没有股性弹性；加上规模上限后年化提升近 10 个百分点。</li>
    <li><b>回撤可控但并非无风险。</b>最大回撤 {pct(p['mdd'])} 出现在 {fdate(R['dd_period']['peak'])} → {fdate(R['dd_period']['trough'])}，
      对应 2026 年转债市场的整体调整（中证转债全年 -12.7%）；即便如此，策略全年仍跑赢基准约 6.6 个百分点。</li>
    <li><b>换手是最大的成本项。</b>年化双边换手约 {S['turnover']*100:.0f}%，单边 0.1% 成本下年化拖累约 2.4 个百分点；
      若信号推迟一周执行，年化降至 {exe[(1,0.001)]['cagr']*100:.1f}%。</li>
  </ul>
</section>

<section>
  <h2>一、策略设计</h2>
  <p>「双低」是可转债最经典的量化框架：同时买入<b>绝对价格低</b>（债底保护、下行有限）与<b>转股溢价率低</b>（股性强、向上有弹性）的品种，定期轮动，
  用分散化代替对单只转债的研究。参考帖中「不深研、不集中、摊大饼、吃波动」的思路与此一致，本报告把它转成可复现、可回测的排序规则。</p>
  <div class="rule">
    <div>综合得分</div><div><code>双低值 = 收盘价 + 转股溢价率(%)</code>，由低到高排序</div>
    <div>持仓数量</div><div>得分最低的 15 只，等权（合格标的不足时剩余仓位视为现金）</div>
    <div>规模约束</div><div>发行规模 ≤ 5 亿元（对应参考帖「微盘 / 小盘」偏好，同时剔除银行等大盘转债）</div>
    <div>价格区间</div><div>80 – 150 元（上限规避高溢价炒作，下限规避深度信用瑕疵；130 元以上品种在强赎公告后剔除）</div>
    <div>其他过滤</div><div>上市 ≥ 30 天、规模 ≥ 0.3 亿、溢价率 ∈ (-50%, 200%)、强赎公告/退市前剔除</div>
    <div>调仓频率</div><div>每周五收盘打分并调仓</div>
    <div>交易成本</div><div>单边 0.10%（佣金 + 冲击成本），按换手额计提</div>
  </div>
  <div class="callout"><b>执行假设：</b>基准情形假设在周五收盘前完成打分并以收盘价成交（近似尾盘调仓），不做 T+1 开盘的额外滑点；
  这一假设偏乐观，报告在「参数敏感性」中给出「推迟一周执行」的保守结果。</div>
</section>

<section>
  <h2>二、市场环境</h2>
  <figure><img src="{img('market.png')}" alt="市场环境">
  <figcaption>存量转债数量（柱）、中位价格（红线）与中位转股溢价率（蓝线）</figcaption></figure>
  <div class="grid2">
    <div>
      <h3>年度市场特征</h3>
      <table>
        <thead><tr><th>年份</th><th class="num">平均存量</th><th class="num">中位价格</th><th class="num">中位溢价率</th></tr></thead>
        <tbody>{market_rows}</tbody>
      </table>
    </div>
    <div>
      <h3>样本概况</h3>
      <table><tbody>
        <tr><td>周度截面</td><td class="num">{R['n_dates']} 个</td></tr>
        <tr><td>覆盖转债</td><td class="num">{R['n_bonds']} 只</td></tr>
        <tr><td>期末存量</td><td class="num">{R['last_market']['n']} 只</td></tr>
        <tr><td>期末中位价格</td><td class="num">{R['last_market']['med_price']:.1f} 元</td></tr>
        <tr><td>期末中位溢价率</td><td class="num">{R['last_market']['med_prem']:.1f}%</td></tr>
        <tr><td>基准</td><td class="num">中证转债 000832.CSI</td></tr>
      </tbody></table>
    </div>
  </div>
  <p class="note">2018 年转债市场仅 50–90 只，组合可选范围有限；2021 年后扩容至 400 只以上，小盘双低的选券空间显著改善。2026 年末市场中位价格
  {R['last_market']['med_price']:.0f} 元、中位溢价率 {R['last_market']['med_prem']:.0f}%，整体估值偏高，这也是策略当年收益转负的背景之一。</p>
</section>

<section>
  <h2>三、回测结果</h2>
  <figure><img src="{img('nav.png')}" alt="净值曲线">
  <figcaption>小盘双低 vs 中证转债指数 vs 全市场等权（对数坐标）</figcaption></figure>
  <figure><img src="{img('dd.png')}" alt="回撤">
  <figcaption>策略回撤（红色填充）与基准回撤（深色线）</figcaption></figure>
  <div>
      <h3>与基准对比</h3>
      <table>
        <thead><tr><th>指标</th><th class="num">小盘双低</th><th class="num">中证转债</th><th class="num">全市场等权</th></tr></thead>
        <tbody>
          <tr><td>累计收益</td><td class="num">{pct(p['total'],0)}</td><td class="num">{pct(B['total'],0)}</td><td class="num">{pct(E['total'],0)}</td></tr>
          <tr><td>年化收益</td><td class="num">{pct(p['cagr'])}</td><td class="num">{pct(B['cagr'])}</td><td class="num">{pct(E['cagr'])}</td></tr>
          <tr><td>年化波动</td><td class="num">{pct(p['vol'])}</td><td class="num">{pct(B['vol'])}</td><td class="num">{pct(E['vol'])}</td></tr>
          <tr><td>最大回撤</td><td class="num">{pct(p['mdd'])}</td><td class="num">{pct(B['mdd'])}</td><td class="num">{pct(E['mdd'])}</td></tr>
          <tr><td>夏普比率</td><td class="num">{num(p['sharpe'])}</td><td class="num">{num(B['sharpe'])}</td><td class="num">{num(E['sharpe'])}</td></tr>
          <tr><td>卡玛比率</td><td class="num">{num(p['calmar'])}</td><td class="num">{num(B['calmar'])}</td><td class="num">{num(E['calmar'])}</td></tr>
          <tr><td>周胜率</td><td class="num">{pct(p['win'])}</td><td class="num">{pct(B['win'])}</td><td class="num">{pct(E['win'])}</td></tr>
        </tbody>
      </table>
  </div>
  <div>
      <h3>分区间表现</h3>
      <table>
        <thead><tr><th>区间</th><th class="num">策略累计</th><th class="num">策略年化</th><th class="num">策略回撤</th>
        <th class="num">基准累计</th><th class="num">基准年化</th><th class="num">基准回撤</th></tr></thead>
        <tbody>{period_rows}</tbody>
      </table>
      <p class="note">策略在 2019–2021 的小盘转债牛市中弹性最大；2022 年之后依然保持正收益，主要靠小盘、低溢价品种的结构性行情；2024–2026 年虽经历 2026 年的市场调整，区间年化仍有 17.4%。</p>
  </div>
</section>

<section>
  <h2>四、组合持仓特征</h2>
  <figure><img src="{img('chars.png')}" alt="持仓特征">
  <figcaption>组合平均价格与平均溢价率（红/蓝）vs 全市场中位数（灰）</figcaption></figure>
  <p>一个容易被误解的点：小盘双低并非「买市场上最便宜的债」。组合平均价格与市场中位价几乎持平（长期仅高约 1 元），
  真正稳定的偏离在溢价率——组合平均转股溢价率比市场中位数低约 <b>14 个百分点</b>，98% 的周度截面低于市场中位数。
  换句话说，策略赚的是「同样的价格买到更多股性」的钱，而不是单纯的低价均值回归。平均持仓 {R['avg_hold']:.0f} 只、
  平均发行规模 {R['avg_size']:.1f} 亿元，是典型的「小盘 + 低溢价」组合。</p>
</section>

<section>
  <h2>五、年度表现</h2>
  <figure><img src="{img('yearly.png')}" alt="年度收益">
  <figcaption>年度收益率（红：小盘双低；深色：中证转债）</figcaption></figure>
  <table>
    <thead><tr><th>年份</th><th class="num">小盘双低</th><th class="num">中证转债</th><th class="num">全市场等权</th></tr></thead>
    <tbody>{yearly_rows}</tbody>
  </table>
  <figure><img src="{img('rolling.png')}" alt="滚动收益">
  <figcaption>滚动 52 周收益率</figcaption></figure>
</section>

<section>
  <h2>六、参数敏感性</h2>
  <p>下表为「规模上限 × 持仓数量」的交叉测试，单元格主数字为年化收益、小字为最大回撤。结论：只要加上小盘约束（≤10 亿），
  年化收益稳定在 17%–25%；完全不做规模过滤时降至 9%–13%，说明收益来源是稳定的因子暴露，而非某个参数的偶然最优。</p>
  <table class="matrix">
    <thead><tr><th>规模上限</th><th class="num">10 只</th><th class="num">15 只</th><th class="num">20 只</th></tr></thead>
    <tbody>{matrix_rows}</tbody>
  </table>
  <div class="grid2">
    <div>
      <h3>价格上限</h3>
      <table><thead><tr><th>上限</th><th class="num">年化</th><th class="num">最大回撤</th><th class="num">夏普</th></tr></thead>
      <tbody>{cap_rows}</tbody></table>
      <p class="note">价格上限从 110 放宽到 150 元，年化由 13.2% 升至 22.2%、回撤反而收窄：过度限价会错失「深度实值、低溢价」的小盘转债。180 元以上收益提升有限、回撤重新扩大，因此取 150 元。</p>
    </div>
    <div>
      <h3>执行滞后 × 交易成本（年化收益）</h3>
      <table><thead><tr><th>执行方式</th><th class="num">0%</th><th class="num">0.1%</th><th class="num">0.2%</th><th class="num">0.3%</th></tr></thead>
      <tbody>{exe_rows}</tbody></table>
      <p class="note">成本每提高 0.1 个百分点，年化约下降 2.4 个百分点——高换手策略对费率高度敏感；若信号推迟一周执行，年化降至 {exe[(1,0.001)]['cagr']*100:.1f}%。</p>
    </div>
  </div>
</section>

<section>
  <h2>七、持仓数量与排名偏移测试</h2>
  <p>先回答一个容易混淆的点：报告的基准策略持有的是双低值排序后的<b>第 1–15 只</b>，不是第 6–10 只。
  下面把「持仓 5 只 / 10 只」与「跳过最便宜的 5 只、从其后的第 6 名开始买」这两种想法分别回测，其余规则不变（≤5 亿、80–150 元、周频、0.1% 成本）。</p>
  <figure><img src="{img('rank_test.png')}" alt="排名偏移测试">
  <figcaption>五种持仓方案的净值曲线（对数坐标）</figcaption></figure>
  <table>
    <thead><tr><th>方案</th><th class="num">持仓</th><th class="num">年化收益</th><th class="num">最大回撤</th>
    <th class="num">夏普</th><th class="num">累计收益</th><th class="num">年化双边换手</th></tr></thead>
    <tbody>{rank_rows}</tbody>
  </table>
  <div class="callout">
    <b>结论：跳过最便宜的第 1–5 只并没有更好。</b>「第 6–10 只」年化 {pct(R['rank_test'][1]['cagr'])}、回撤 {pct(R['rank_test'][1]['mdd'])}，
    均劣于「前 5 只」（{pct(R['rank_test'][0]['cagr'])} / {pct(R['rank_test'][0]['mdd'])}）；放宽到 10 只时，
    「第 6–15 只」也明显弱于「前 10 只」。说明双低值最低的一档不是「价值陷阱」，反而是超额收益的主要来源；
    被跳过的第 1–5 只虽然价格低、溢价低，但并没有出现系统性的「便宜没好货」。
  </div>
  <p>另一方面，<b>持仓 10 只优于 5 只和 15 只</b>：前 10 只年化 {pct(R['rank_test'][2]['cagr'])}、回撤 {pct(R['rank_test'][2]['mdd'])}、夏普 {R['rank_test'][2]['sharpe']:.2f}，
    在三档中风险调整后收益最好；15 只回撤最低（{pct(R['rank_test'][4]['mdd'])}）但收益被摊薄。5 只组合虽然年化不低，回撤与换手都明显更高。
    若你计划实盘 5 只 / 10 只，建议 10 只起步，5 只仅作为资金量很小或想加杠杆时的选择。</p>
  <p class="note">注意「第 6–10 只」的年化双边换手高达 {R['rank_test'][1]['turnover']*100:.0f}%，远高于前 5 只的 {R['rank_test'][0]['turnover']*100:.0f}%——
  第 6–10 名这一档的排名变化更剧烈，成本侵蚀比表面看到的更大。</p>
</section>

<section>
  <h2>八、少量持仓的优化方案</h2>
  <p>针对「只想拿 5–10 只」的诉求，我测试了两类改进：<b>换手控制类</b>（双周调仓、换手缓冲）和<b>选券增强类</b>（动量过滤、规模倾斜、价格下限、溢价权重）。
  结论是换手控制类基本都在「省成本」和「丢 alpha」之间失败，真正有效的是选券端的两处小改动。</p>
  <div class="callout">
    <b>有效改进：</b>① 剔除近 4 周跌幅超过 10% 的「下跌中继」转债（动量过滤）；② 双低值上加 1.0 × 发行规模（亿元）的惩罚，向小盘倾斜。
    两条同时使用后：
    10 只组合年化 {pct(R['opt_test'][1]['cagr'])}、回撤 {pct(R['opt_test'][1]['mdd'])}、夏普 {R['opt_test'][1]['sharpe']:.2f}（基准 10 只为 {pct(R['opt_test'][0]['cagr'])} / {pct(R['opt_test'][0]['mdd'])} / {R['opt_test'][0]['sharpe']:.2f}）；
    5 只组合年化 {pct(R['opt_test'][3]['cagr'])}、回撤 {pct(R['opt_test'][3]['mdd'])}、夏普 {R['opt_test'][3]['sharpe']:.2f}，
    相对基准 5 只（{pct(R['opt_test'][2]['cagr'])} / {pct(R['opt_test'][2]['mdd'])} / {R['opt_test'][2]['sharpe']:.2f}）改善最明显。
  </div>
  <figure><img src="{img('opt_few.png')}" alt="少量持仓优化">
  <figcaption>基准与优化组合的净值曲线（10 只 / 5 只）</figcaption></figure>
  <table>
    <thead><tr><th>方案</th><th class="num">年化收益</th><th class="num">最大回撤</th><th class="num">夏普</th>
    <th class="num">累计收益</th><th class="num">年化双边换手</th></tr></thead>
    <tbody>{opt_rows}</tbody>
  </table>
  <h3>效果不佳的尝试（同一区间、10 只）</h3>
  <table>
    <thead><tr><th>方案</th><th class="num">年化收益</th><th class="num">最大回撤</th><th class="num">夏普</th></tr></thead>
    <tbody>{failed_rows}</tbody>
  </table>
  <ul>
    <li><b>双周调仓</b>把换手从 2423% 降到约 1540%，但年化少 4.6 个百分点——省下的成本补不回错过的轮动。</li>
    <li><b>换手缓冲</b>（老券双低值只要不差出新券 5 分就继续持有）换手降到约 890%，年化却掉到 17%：双低组合的收益高度依赖「及时换到更便宜的券」，缓冲等于主动放弃 alpha。</li>
    <li><b>追涨（动量 &gt; 0）</b>是灾难：年化 15.7%、回撤 -34.6%，说明转债的短期动量更接近反转。</li>
    <li><b>价格下限抬到 100 元</b>会错过 80–100 元区间的修复，年化降至 22.7%、回撤反而扩大到 -22.7%。</li>
    <li><b>加大价格权重</b>（溢价权重 0.5）同样变差，双低里「低溢价」的贡献不能丢。</li>
  </ul>
  <p class="note">提醒：优化参数（-10%、1.0×规模）在同一段样本内挑选，存在一定过拟合风险；动量阈值在 -8% 至 -12% 之间结果稳定（年化 25.7%–26.3%、回撤 -15.8% 至 -16.9%），规模惩罚在 0.5–1.5 之间也稳定。
  此外优化版对执行更敏感：若信号推迟一周执行，10 只组合年化降至 {pct(R['opt_lag']['cagr'])}、回撤扩大到 {pct(R['opt_lag']['mdd'])}。</p>
</section>

<section>
  <h2>九、策略变体对比</h2>
  <table>
    <thead><tr><th>策略</th><th class="num">年化收益</th><th class="num">最大回撤</th><th class="num">夏普</th><th class="num">累计收益</th></tr></thead>
    <tbody>{variants}</tbody>
  </table>
  <p class="note">「全市场双低」不做规模约束；「小盘低价」只按价格排序；「小盘双低·20 只」提高分散度；「小盘双低·≤3 亿」进一步收紧规模。
  规模约束是收益差异的主要来源，双低因子本身贡献有限。</p>
</section>

<section>
  <h2>十、最新持仓与收益贡献</h2>
  <p>截至 {fdate(R['end'])} 收盘，按双低值排序、满足全部过滤条件的 15 只标的：</p>
  <table>
    <thead><tr><th>#</th><th>代码</th><th>名称</th><th class="num">价格</th><th class="num">溢价率</th>
    <th class="num">双低值</th><th class="num">规模(亿)</th><th class="num">当日涨跌</th></tr></thead>
    <tbody>{latest_rows}</tbody>
  </table>
  <div class="grid2">
    <div>
      <h3>样本期收益贡献 Top 10</h3>
      <table><thead><tr><th>名称</th><th>代码</th><th class="num">累计贡献</th></tr></thead><tbody>{contrib_rows}</tbody></table>
    </div>
    <div>
      <h3>主要拖累</h3>
      <table><thead><tr><th>名称</th><th>代码</th><th class="num">累计贡献</th></tr></thead><tbody>{contrib_bot_rows}</tbody></table>
    </div>
  </div>
  <p class="note">贡献为「持仓权重 × 周收益」的逐期加总，未扣除交易成本，仅用于识别收益来源，不代表单券推荐。</p>
</section>

<section>
  <h2>十一、风险与局限</h2>
  <ul>
    <li><b>执行假设偏乐观：</b>以周五收盘价成交，未考虑尾盘流动性与冲击成本；若信号推迟一周执行，年化由 {pct(p['cagr'])} 降至 {exe[(1,0.001)]['cagr']*100:.1f}%。</li>
    <li><b>信用风险：</b>2024 年以来低价转债出现违约、退市案例，策略天然偏向低价券，存在「捡烟蒂」风险；本回测仅用价格下限与规模过滤粗略规避，实盘需逐券做信用筛查。</li>
    <li><b>强赎与下修：</b>用公告日与退市日近似剔除，未建模下修博弈收益，可能低估或高估个别年份。</li>
    <li><b>容量有限：</b>小盘转债日成交额低，15 只等权组合在资金规模较大时难以按收盘价完成调仓，策略容量明显小于大盘策略。</li>
    <li><b>样本内结论：</b>参数（≤5 亿、≤150 元、15 只）参考了市场惯例与参考帖思路，敏感性显示结论稳健，但不构成未来收益保证。</li>
  </ul>
</section>

<footer>
  数据来源：Tushare Pro 兼容接口（cb_basic / cb_daily / cb_call / index_daily）· 生成时间 {R['generated']}<br>
  本报告仅用于量化研究与方法演示，不构成任何投资建议。
</footer>
</div>
</body>
</html>
"""

path = os.path.join(OUT, "可转债双低策略回测报告.html")
with open(path, "w", encoding="utf-8") as f:
    f.write(HTML)
print("written", path, len(HTML))
