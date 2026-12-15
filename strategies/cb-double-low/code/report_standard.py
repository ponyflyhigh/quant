"""Strategy standard / specification one-pager."""
import os, pandas as pd

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
combos = [
    ("均衡型 · 10 只", "10", "≤5 亿", "80–150", "不限（-50~200）", "每周", "默认方案"),
    ("进攻型 · 5 只", "5", "≤5 亿", "80–150", "不限（-50~200）", "每周", "小资金"),
    ("低溢价 · 10 只", "10", "≤5 亿", "80–150", "≤30%", "每周", "只买低溢价"),
    ("稳健型 · 20 只", "20", "≤5 亿", "80–150", "不限（-50~200）", "每周", "大资金"),
    ("低换手 · 双周", "10", "≤5 亿", "80–150", "不限（-50~200）", "每两周", "没时间盯盘"),
]
rows = "".join(
    f"<tr><td><b>{a}</b></td><td class='num'>{b}</td><td>{c}</td><td>{d}</td><td>{e}</td><td>{f}</td><td>{g}</td></tr>"
    for a, b, c, d, e, f, g in combos)

HTML = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>策略标准说明书</title>
<style>
 :root{{--red:#c0392b;--ink:#1b2430;--muted:#6b7785;--line:#e3e7ec}}
 *{{box-sizing:border-box}} body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.75;
   font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
 .wrap{{max-width:1000px;margin:0 auto;padding:32px 24px 70px}}
 header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
 h1{{margin:6px 0;font-size:25px}} .sub{{opacity:.82;font-size:13.5px}}
 section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
 h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
 h3{{font-size:14.5px;margin:18px 0 6px;color:#2c3e50}}
 p,li{{font-size:14.5px}} p{{margin:8px 0}}
 table{{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0}}
 th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;padding:8px 10px;border-bottom:1px solid var(--line)}}
 th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}}
 td{{padding:8px 10px;border-bottom:1px solid #eef1f4}}
 .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:14px 18px;border-radius:0 8px 8px 0;font-size:14.5px}}
 .note{{font-size:12.5px;color:var(--muted)}}
 code{{background:#f2f4f7;padding:1px 6px;border-radius:4px;font-size:13px}}
 pre{{background:#1e2530;color:#e6edf3;padding:14px 16px;border-radius:10px;overflow-x:auto;font-size:12.5px;line-height:1.65}}
 .timeline{{display:grid;grid-template-columns:110px 1fr;gap:8px 16px;font-size:14px;margin:10px 0}}
 .timeline div:nth-child(odd){{color:var(--red);font-weight:600}}
 footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
  <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">STRATEGY SPECIFICATION</div>
  <h1>策略标准说明书</h1>
  <div class="sub">可转债双低轮动 ｜ 周频 ｜ 五个组合的统一口径与差异参数</div>
</header>

<section>
  <h2>先回答：调仓时点是「每周五收盘」，不是周一开盘</h2>
  <div class="callout">
    回测与实盘口径一致：<b>每周五 14:30 计算信号，14:45–14:55 下单，按周五收盘价成交，持有到下一个周五</b>。
    如果周五休市，就用该周的最后一个交易日。周一开盘不交易；所谓「周频」指的是两次调仓间隔约 5 个交易日。
  </div>
  <div class="timeline">
    <div>周五 14:30</div><div>更新行情，计算全市场转债的双低得分、过滤不合格标的</div>
    <div>周五 14:35</div><div>生成目标名单，与当前持仓对比，得到买卖清单（只做差额）</div>
    <div>周五 14:45–14:55</div><div>限价单执行；成交价偏离目标价 1% 以上放弃该券，不追价</div>
    <div>下周五 14:30</div><div>重复上述流程；期间除强赎/违约公告外不做交易</div>
  </div>
</section>

<section>
  <h2>一、所有组合的共同标准</h2>
  <table><tbody>
    <tr><td style="width:150px">标的范围</td><td>沪深上市可转债，剔除可交换债（EB）</td></tr>
    <tr><td>上市时间</td><td>≥ 30 个自然日</td></tr>
    <tr><td>发行规模</td><td>0.3–5 亿元（低换手、稳健型同）</td></tr>
    <tr><td>价格区间</td><td>80–150 元</td></tr>
    <tr><td>溢价率</td><td>默认 -50% ~ 200%（仅「低溢价」组合限制 ≤30%）</td></tr>
    <tr><td>风险剔除</td><td>已公告强赎/到期赎回；退市前 10 个交易日；近 4 周跌幅 &gt; 10%（动量过滤）</td></tr>
    <tr><td>得分公式</td><td><code>得分 = 收盘价 + 转股溢价率(%) + 1.0 × 发行规模(亿)</code>，升序排名</td></tr>
    <tr><td>调仓频率</td><td>每周一次（周五收盘）；「低换手」组合每两周一次</td></tr>
    <tr><td>权重</td><td>等权：每只 = 1 / 持仓数；合格标的不足时剩余仓位为现金</td></tr>
    <tr><td>交易成本</td><td>回测按单边 0.10% 计提，按换手额扣减</td></tr>
    <tr><td>卖出条件</td><td>掉出前 N 名；或触发任一过滤条件；强赎/违约公告次日卖出</td></tr>
    <tr><td>止损</td><td>不设价格止损，靠分散与低价低溢价控制回撤</td></tr>
  </tbody></table>
  <p class="note">动量过滤只用于「剔除下跌中继」，不是追涨：近 4 周跌幅超过 10% 的券直接不买；追涨（要求动量为正）的回测反而更差。</p>
</section>

<section>
  <h2>二、五个组合的差异参数</h2>
  <table><thead><tr><th>组合</th><th class="num">持仓数</th><th>规模上限</th><th>价格</th><th>溢价率</th><th>调仓</th><th>定位</th></tr></thead>
  <tbody>{rows}</tbody></table>
  <p class="note">其余条件（上市天数、强赎剔除、动量过滤、等权、成本）完全相同，差异只在持仓数、溢价率上限和调仓频率。</p>
</section>

<section>
  <h2>三、信号计算（可直接照做）</h2>
  <pre># 每周五 14:30 执行
universe = 全部可转债 (剔除 EB)
universe = universe[上市天数 >= 30]
universe = universe[0.3 <= 发行规模 <= 5]
universe = universe[80 <= 价格 <= 150]
universe = universe[-50 < 溢价率 < 200]        # 低溢价组合改为 溢价率 <= 30
universe = universe[未公告强赎/到期, 距退市 > 10 个交易日]
universe = universe[近4周涨跌幅 >= -10%]

score = 价格 + 溢价率(%) + 1.0 * 发行规模(亿)
target = universe.sort_values(score).head(N)   # N = 5 / 10 / 20
weight = 1 / len(target)</pre>
  <p class="note">数据字段：收盘价、转股溢价率、发行规模、上市/退市日、强赎公告。用 <code>weekly_signal.py --n 10</code> 可直接输出名单和买卖差额。</p>
</section>

<section>
  <h2>四、回测口径 vs 实盘口径</h2>
  <table><thead><tr><th>项目</th><th>回测设定</th><th>实盘注意</th></tr></thead><tbody>
    <tr><td>信号时点</td><td>周五收盘价</td><td>14:30 用当时价格近似，尾盘可能变动</td></tr>
    <tr><td>成交价</td><td>周五收盘价</td><td>尾盘限价单，滑点约 0.1%–0.3%</td></tr>
    <tr><td>执行滞后</td><td>无（当日收盘成交）</td><td>若拖到下周一，回测显示年化约打七折</td></tr>
    <tr><td>成本</td><td>单边 0.10%</td><td>佣金通常万 0.5–1，冲击成本看资金量</td></tr>
    <tr><td>停牌/涨跌停</td><td>按 0 收益处理</td><td>无法成交则顺延到下周处理</td></tr>
    <tr><td>强赎</td><td>公告后剔除</td><td>公告次日卖出，不等周五</td></tr>
  </tbody></table>
</section>

<section>
  <h2>五、仓位与资金</h2>
  <ul>
    <li>每只仓位 = 总资金 ÷ N；10 只各 10%，5 只各 20%，20 只各 5%。</li>
    <li>合格标的不足 N 只时，剩余资金放货币基金/逆回购，不降低标准凑数。</li>
    <li>不建议加杠杆；5 只是集中度下限，再少就接近押注单券。</li>
    <li>资金超过 300 万建议用 20 只或降低单券权重，避免小盘转债流动性冲击。</li>
  </ul>
</section>

<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""
path = os.path.join(OUT, "策略标准说明书.html")
open(path, "w", encoding="utf-8").write(HTML)
print("written", path)
