"""One-page operating manual with the live signal."""
import os, base64
import pandas as pd
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")

p = q.load_panel(); b = q.load_basic(); c = q.load_calls()
dates = sorted(p["trade_date"].unique())
df = q.build_universe(p, b, dates, c)
px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
df["mom4"] = px.pct_change(4).stack().reindex(df.set_index(["trade_date", "ts_code"]).index).values
df["score"] = df["close"] + df["premium"] + 1.0 * df["issue_size"]
BASE = dict(min_price=80, max_price=150, min_listed_days=30, min_size=0.3,
            delist_buffer=10, max_size=5.0, min_mom=-0.10)
names = b.set_index("ts_code")["bond_short_name"].to_dict()
d = dates[-1]
snap = df[df.trade_date == d].copy()

def target(n):
    return snap[q.eligible(snap, {**BASE, "n_hold": n})].sort_values("score").head(n)

def hold_table(t):
    rows = ""
    for i, r in enumerate(t.itertuples(), 1):
        rows += (f"<tr><td>{i}</td><td>{r.ts_code}</td><td>{r.bond_short_name}</td>"
                 f"<td class='num'>{r.close:.2f}</td><td class='num'>{r.premium:.1f}%</td>"
                 f"<td class='num'>{r.issue_size:.1f}</td><td class='num'>{r.mom4*100:+.1f}%</td>"
                 f"<td class='num'>{r.score:.1f}</td></tr>")
    return rows

t10, t5 = target(10), target(5)
nav, holds = q.backtest(df, b, dates, {**BASE, "n_hold": 10}, cost=0.001, lag=0)
prev10 = set(holds[-1][1])
codes10 = list(t10["ts_code"])
buys10 = [x for x in codes10 if x not in prev10]
sells10 = [x for x in prev10 if x not in codes10]
nav5, holds5 = q.backtest(df, b, dates, {**BASE, "n_hold": 5}, cost=0.001, lag=0)
prev5 = set(holds5[-1][1])
codes5 = list(t5["ts_code"])
buys5 = [x for x in codes5 if x not in prev5]
sells5 = [x for x in prev5 if x not in codes5]

def fmt(lst):
    return "、".join(f"{names.get(x, x)}（{x}）" for x in lst) if lst else "无"

HTML = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>可转债双低轮动 · 策略操作手册</title>
<style>
  :root{{--red:#c0392b;--ink:#1b2430;--muted:#6b7785;--line:#e3e7ec}}
  *{{box-sizing:border-box}} body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.75;
    font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
  .wrap{{max-width:980px;margin:0 auto;padding:32px 24px 70px}}
  header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
  h1{{margin:6px 0;font-size:26px}} .sub{{opacity:.8;font-size:13.5px}}
  section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
  h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
  h3{{font-size:14.5px;margin:18px 0 6px;color:#2c3e50}}
  p,li{{font-size:14.5px}} p{{margin:8px 0}}
  table{{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0}}
  th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;
    padding:8px 10px;border-bottom:1px solid var(--line)}}
  th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}}
  td{{padding:8px 10px;border-bottom:1px solid #eef1f4}}
  code{{background:#f2f4f7;padding:1px 6px;border-radius:4px;font-size:13px}}
  pre{{background:#1e2530;color:#e6edf3;padding:14px 16px;border-radius:10px;overflow-x:auto;font-size:12.5px;line-height:1.6}}
  .steps{{counter-reset:s;list-style:none;padding:0}}
  .steps li{{counter-increment:s;position:relative;padding:10px 0 10px 46px;border-bottom:1px dashed #eef1f4}}
  .steps li:before{{content:counter(s);position:absolute;left:0;top:10px;width:28px;height:28px;
    border-radius:50%;background:#fbeae7;color:var(--red);font-weight:700;text-align:center;line-height:28px;font-size:13px}}
  .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:12px 16px;border-radius:0 8px 8px 0;font-size:14px}}
  .grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}
  @media(max-width:760px){{.grid{{grid-template-columns:1fr}}}}
  .note{{font-size:12.5px;color:var(--muted)}}
  .pill{{display:inline-block;font-size:12px;padding:1px 9px;border-radius:999px;background:#fbeae7;color:var(--red);margin-left:6px}}
  footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
  <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">CONVERTIBLE BOND · DOUBLE-LOW ROTATION</div>
  <h1>策略操作手册（5 只 / 10 只）</h1>
  <div class="sub">信号日期 {d[:4]}-{d[4:6]}-{d[6:]} ｜ 周频调仓 ｜ 单边成本 0.1% ｜ 数据源 Tushare Pro 代理</div>
</header>

<section>
  <h2>一句话版本</h2>
  <div class="callout">
    每周五收盘前，把全市场可转债按 <b>价格 + 转股溢价率(%) + 1.0×发行规模(亿)</b> 从小到大排序，
    剔除不合格的（价格不在 80–150、规模 &gt;5 亿、上市不足 30 天、已公告强赎、近 4 周跌超 10%），
    买入排名最靠前的 <b>10 只（或 5 只）</b>，每只等权，下周五重新排一次。
  </div>
</section>

<section>
  <h2>一、选券规则（五个条件缺一不可）</h2>
  <table>
    <thead><tr><th>步骤</th><th>规则</th><th>说明</th></tr></thead>
    <tbody>
      <tr><td>1. 样本</td><td>沪深上市可转债，剔除可交换债（EB）</td><td>代码 110/111/113/118/123/127/128 等开头</td></tr>
      <tr><td>2. 硬过滤</td><td>上市 ≥30 天；发行规模 0.3–5 亿元；价格 80–150 元</td><td>剔除新券、大盘银行转债、极端高价券</td></tr>
      <tr><td>3. 估值过滤</td><td>转股溢价率 &gt; -50% 且 &lt; 200%</td><td>剔除数据异常与极端炒作</td></tr>
      <tr><td>4. 风险过滤</td><td>已公告强赎 / 到期赎回的剔除；退市前 10 个交易日剔除；近 4 周跌幅 &gt;10% 的剔除</td><td>避开强赎归零与下跌中继</td></tr>
      <tr><td>5. 排序</td><td>综合得分 = 价格 + 溢价率(%) + 1.0 × 规模(亿)</td><td>得分越低越好，取前 10（或前 5）</td></tr>
    </tbody>
  </table>
  <p class="note">溢价率 = 转债价格 ÷ 转股价值 − 1；转股价值 = 100 ÷ 转股价 × 正股价格。数据源已直接给出转股价值与溢价率。</p>
</section>

<section>
  <h2>二、每周怎么操作（6 步）</h2>
  <ol class="steps">
    <li><b>周五 14:30 更新数据</b>：运行 <code>python3 download_data.py</code> 拉当日行情（或用行情软件导出全市场转债的价格、溢价率、规模、强赎公告）。</li>
    <li><b>跑信号</b>：<code>python3 weekly_signal.py --n 10</code>，得到本周目标名单与买卖清单。</li>
    <li><b>人工复核</b>：看一遍名单里有没有刚公告强赎、正股 ST、评级下调、临近到期（&lt;1 年）的，有就手动剔除，用第 11 名补上。</li>
    <li><b>对比持仓</b>：只做差额交易——新进前 N 的买入，掉出前 N 的卖出，仍在名单里的不动（减少摩擦）。</li>
    <li><b>14:50 前下单</b>：每只目标仓位 = 总资金 ÷ N（10 只各 10%，5 只各 20%）；用限价单，成交价偏离目标价 1% 以上就放弃该券。</li>
    <li><b>记录</b>：记下本周净值与持仓，下周五重复。若某只触发强赎/违约公告，不等周五，次日直接卖出。</li>
  </ol>
</section>

<section>
  <h2>三、本周实盘清单（{d[:4]}-{d[4:6]}-{d[6:]} 收盘信号）</h2>
  <div>
    <div>
      <h3>10 只组合</h3>
      <table><thead><tr><th>#</th><th>代码</th><th>名称</th><th class="num">价格</th><th class="num">溢价率</th>
      <th class="num">规模</th><th class="num">4周动量</th><th class="num">得分</th></tr></thead>
      <tbody>{hold_table(t10)}</tbody></table>
      <p class="note">每只 10% 仓位。本周买入：{fmt(buys10)}；卖出：{fmt(sells10)}。</p>
    </div>
    <div>
      <h3>5 只组合</h3>
      <table><thead><tr><th>#</th><th>代码</th><th>名称</th><th class="num">价格</th><th class="num">溢价率</th>
      <th class="num">规模</th><th class="num">4周动量</th><th class="num">得分</th></tr></thead>
      <tbody>{hold_table(t5)}</tbody></table>
      <p class="note">每只 20% 仓位。本周买入：{fmt(buys5)}；卖出：{fmt(sells5)}。</p>
    </div>
  </div>
  <p class="note">5 只组合就是 10 只名单的前 5 名，两者不冲突；资金少选 5 只，资金多建议 10 只分散。</p>

  <h3>调仓是「换名单」，不是「清仓重买」</h3>
  <div class="callout">
    每周只交易<b>差额</b>：仍在前 N 名的转债继续持有，不清掉；只有掉出前 N 的卖出、新进前 N 的买入。
    2018–2026 回测中，10 只组合平均每周只换 <b>2.4 只</b>（中位数 2 只，最多 7 只），也就是每周大约 7–8 只不动。
    本周就是「卖 4 买 4、留 6」。
  </div>
  <ul>
    <li><b>保留的券：</b>仓位不动；只有当它的权重偏离 1/N 超过 20%（例如从 10% 涨到 12% 以上）时才小幅减仓，避免为再平衡付多余成本。</li>
    <li><b>卖出的券：</b>掉出前 N、触发过滤（价格 &gt;150、规模变化、近 4 周跌 &gt;10%）、或公告强赎/退市。</li>
    <li><b>买入的券：</b>用卖出所得按 1/N 补齐；现金不足时优先买排名更靠前的。</li>
    <li><b>不要卖出再买回同一只：</b>除了多付一次成本，没有任何好处；名单里有它就继续拿着。</li>
  </ul>
  <p class="note">回测里每周会把持仓调回等权（保留的券有少量加减），但换手几乎都来自换名：平均每周双边换手约 50%，其中约 24 个百分点来自名单更替，再平衡的贡献很小。</p>
</section>

<section>
  <h2>四、卖出与仓位规则</h2>
  <ul>
    <li><b>常规卖出：</b>每周排名掉出前 N，或触碰任一过滤条件（价格 &gt;150、规模变化、强赎公告、临近退市）。</li>
    <li><b>事件卖出：</b>公告强赎、正股退市风险、评级大幅下调、违约传闻——不等周五，次日处理。</li>
    <li><b>不设价格止损：</b>策略靠「低价 + 低溢价 + 分散」控制回撤，单独止损会破坏轮动逻辑；但单券仓位不超过 1/N。</li>
    <li><b>仓位：</b>始终满仓等权，不留择时仓位；合格标的不足 N 只时，剩余资金放货币基金/逆回购。</li>
    <li><b>成本：</b>按单边 0.1% 估算，年化换手约 2400%–3300%，实际佣金和冲击成本要压到万一以下才有意义。</li>
  </ul>
</section>

<section>
  <h2>五、可直接运行的代码</h2>
  <pre># 1) 更新行情（首次约 40 分钟，之后只补最新）
python3 download_data.py

# 2) 生成本周信号 + 买卖清单
python3 weekly_signal.py --n 10     # 10 只组合
python3 weekly_signal.py --n 5      # 5 只组合</pre>
  <p>核心计算只有三行：</p>
  <pre>snap = df[df.trade_date == date]
elig = snap[eligible(snap, rules)].sort_values("score")
target = elig.head(N)</pre>
  <p class="note">代码在 <code>cb_quant/</code> 目录：<code>quantlib.py</code>（过滤与回测）、<code>weekly_signal.py</code>（每周信号）。</p>
</section>

<section>
  <h2>六、这套策略的边界</h2>
  <ul>
    <li><b>不是稳赚：</b>2018 年 -10%、2026 年 -6.7%，最大回撤 -16%（10 只）/ -15%（5 只）。</li>
    <li><b>执行敏感：</b>信号推迟一周执行，年化从 26.3% 降到约 17.1%，尽量周五尾盘完成。</li>
    <li><b>容量有限：</b>小盘转债成交额低，单只日成交几百万到几千万，资金量大时买不到量。</li>
    <li><b>信用风险：</b>低价小盘债有违约/退市先例，需人工复核评级与正股质量。</li>
    <li><b>参数过拟合：</b>-10% 动量阈值、1.0×规模惩罚是样本内选择，未来可能失效。</li>
  </ul>
</section>

<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""

path = os.path.join(OUT, "策略操作手册_双低轮动.html")
open(path, "w", encoding="utf-8").write(HTML)
print("written", path)
