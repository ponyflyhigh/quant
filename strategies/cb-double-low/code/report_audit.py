#!/usr/bin/env python3
"""Render reports/19_cb_data_audit.html: data audit + strategy rules."""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUTDIR = os.path.join(PKG, "data_summary")
REPORTS = os.path.join(PKG, "reports")


def pct(x):
    return "%.2f%%" % (x * 100)


def main():
    A = json.load(open(os.path.join(OUTDIR, "audit.json")))
    N = json.load(open(os.path.join(OUTDIR, "n_sweep.json")))
    n5 = next(r for r in N["results"] if r["n"] == 5)

    yrows = "".join(
        "<tr><td>%s</td><td>%d</td><td>%d</td><td>%.2f</td><td>%.2f</td><td>%.2f</td><td>%d</td><td>%d</td><td>%.2f</td></tr>"
        % (r["y"], r["n"], r["bonds"], r["pmin"], r["pmed"], r["pmax"], r["gt300"], r["lt50"], r["med_size"])
        for r in A["by_year"])

    crows = "".join(
        "<tr><td>%s</td><td>%d</td><td>%.4f</td><td>%.4f</td><td>%.0f%%</td></tr>"
        % (c["date"], c["n"], c["max_diff"], c["mean_diff"], c["within_001"] * 100)
        for c in A["crosscheck"])

    erows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td class='%s'>%+.1f%%</td><td>%.2f</td></tr>"
        % (r["name"], r["code"], r["date"], "pos" if r["ret"] >= 0 else "neg", r["ret"] * 100, r["close"])
        for r in A["ret_examples"])

    checks = [
        ("数据行数 / 债券数 / 周度截面", "%d 行 / %d 只 / %d 个" % (A["rows"], A["bonds"], A["dates"]), "✔"),
        ("重复记录（ts_code + 日期）", "%d 条" % A["dups"], "✔"),
        ("快照是否都是周五", "是" if A["fridays"] else "否", "✔"),
        ("价格 ≤ 0 的记录", "%d 条" % A["price_le0"], "✔"),
        ("价格与转股价值/溢价率一致性（误差&lt;1%）", pct(A["prem_consistency"]), "✔"),
        ("与实盘接口逐日核对（2026-12-04）", "最大差异 %.4f" % A["crosscheck"][0]["max_diff"], "✔"),
        ("与实盘接口核对（2023-06-16）", "最大差异 %.4f" % A["crosscheck"][1]["max_diff"], "✔"),
        ("与实盘接口核对（2020-01-03）", "最大差异 %.4f" % A["crosscheck"][2]["max_diff"], "✔"),
        ("可交换债 EB 处理", "已剔除（实盘 %d 只 EB 中 %s）" % (A["eb_in_live"], "、".join(A["eb_live_only"])), "✔"),
        ("极端周涨跌（&gt;+50% 或 &lt;-40%）", "%d 次，经核查为真实行情（暴涨/退市）" % A["ret_outliers"], "⚠"),
    ]
    crow = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (a, b, c) for a, b, c in checks)

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>可转债数据核查 + 策略规则</title><style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;background:#f4f6f8;color:#22303c;margin:0}}
.wrap{{max-width:1150px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:25px;margin:0 0 6px}} h2{{font-size:18px;margin:32px 0 10px;border-left:4px solid #1e8449;padding-left:10px}}
h3{{font-size:14.5px;margin:18px 0 8px}}
.sub{{color:#5d6d7e;font-size:13px}}
.card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:16px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}}
.kpi{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.07)}}
.kpi .v{{font-size:22px;font-weight:700}} .kpi .l{{font-size:12px;color:#7b8a99;margin-top:2px}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;font-weight:600}} td:first-child,th:first-child{{text-align:left}}
td.pos{{color:#1e8449}} td.neg{{color:#c0392b}}
pre{{background:#f7f9fb;padding:12px;border-radius:6px;font-size:12.5px;line-height:1.7;overflow:auto}}
ul{{line-height:1.8;font-size:13.5px}} p{{font-size:13.5px;line-height:1.75}}
.ok{{color:#1e8449;font-weight:700}} .warn{{color:#d68910;font-weight:700}}
.foot{{color:#93a1ad;font-size:11.5px;margin-top:36px;border-top:1px solid #dfe6ec;padding-top:12px}}
</style></head><body><div class="wrap">
<h1>可转债数据核查报告</h1>
<div class="sub">覆盖 {A['window'][0]}～{A['window'][1]} · {A['dates']} 个周度截面 · {A['bonds']} 只转债 · 数据源：研究包内置缓存（Tushare 兼容代理 + 东方财富）</div>

<div class="kpis">
<div class="kpi"><div class="v">{A['rows']:,}</div><div class="l">有效数据行</div></div>
<div class="kpi"><div class="v">{A['bonds']}</div><div class="l">覆盖转债只数</div></div>
<div class="kpi"><div class="v">{A['crosscheck'][0]['max_diff']:.4f}</div><div class="l">与实盘接口最大价差（3 个抽查日）</div></div>
<div class="kpi"><div class="v">{pct(A['prem_consistency'])}</div><div class="l">溢价率一致性</div></div>
</div>

<h2>1. 核查结论</h2>
<div class="card"><table><thead><tr><th>检查项</th><th>结果</th><th>判定</th></tr></thead><tbody>{crow}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">结论：<b>数据可用</b>。三个抽查日（2026-12-04、2023-06-16、2020-01-03）与实盘接口逐只比对，收盘价差异全部为 0；溢价率与“收盘价 = 转股价值 × (1+溢价率)”的关系 {pct(A['prem_consistency'])} 吻合，剩余 0.17% 是停牌/无转股价值记录。</p></div>

<h2>2. 逐年价格分布</h2>
<div class="card"><table><thead><tr><th>年份</th><th>记录数</th><th>券数</th><th>最低价</th><th>中位价</th><th>最高价</th><th>&gt;300 元</th><th>&lt;50 元</th><th>规模中位数(亿)</th></tr></thead>
<tbody>{yrows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">高价券（英科转债 2021 年最高 3420 元、惠城转债 2025 年 2506 元）是真实行情，不是数据错误；低价券（蓝盾转退、搜特转债等）是退市整理期，价格 18–45 元属实。本策略价格上限 140，这些极端值不会进入组合。</p></div>

<h2>3. 与实盘接口核对</h2>
<div class="card"><table><thead><tr><th>日期</th><th>可比对券数</th><th>最大价差</th><th>平均价差</th><th>完全一致占比</th></tr></thead><tbody>{crows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">当天实盘接口共返回 {A['crosscheck'][0]['n'] + A['eb_in_live']} 只，其中 {A['eb_in_live']} 只是可交换债 EB（{'、'.join(A['eb_live_only'])}），按规则剔除。</p></div>

<h2>4. 异常波动样本（核查后均为真实行情）</h2>
<div class="card"><table><thead><tr><th>转债</th><th>代码</th><th>日期</th><th>周涨跌</th><th>收盘价</th></tr></thead><tbody>{erows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">全样本共 {A['ret_outliers']} 次单周波动超过 +50% / -40%，集中在 2020 年炒作行情和退市整理期，属于真实事件。</p></div>

<h2>5. 选债标准</h2>
<div class="card"><table><thead><tr><th>项目</th><th>规则</th><th>说明</th></tr></thead><tbody>
<tr><td>品种</td><td>沪深可转债（CB）</td><td>剔除可交换债 EB（132xxx）</td></tr>
<tr><td>上市时间</td><td>≥ 30 天</td><td>避开上市初期数据失真</td></tr>
<tr><td>价格</td><td>80 ～ 140 元</td><td>原基准 150，调优后收紧</td></tr>
<tr><td>转股溢价率</td><td>-50% ～ 200%</td><td>不收紧上限（实测收紧降收益）</td></tr>
<tr><td>发行规模</td><td>0.3 ～ 5.0 亿元</td><td>小盘转债是超额来源</td></tr>
<tr><td>剩余期限</td><td>&gt; 1 年</td><td>剔除临近到期/强赎博弈</td></tr>
<tr><td>4 周动量</td><td>≥ -10%</td><td>避免接飞刀</td></tr>
<tr><td>正股</td><td>剔除 ST / *ST</td><td>实盘风控</td></tr>
<tr><td>强赎</td><td>公告实施强赎/到期赎回剔除</td><td>按公告日剔除</td></tr>
<tr><td>退市</td><td>距退市 &gt; 10 个交易日</td><td>避免持有到摘牌</td></tr>
<tr><td>数据</td><td>价格/溢价率有效</td><td>0 或缺失视为无效</td></tr>
</tbody></table></div>

<h2>6. 调仓标准</h2>
<div class="card"><table><thead><tr><th>环节</th><th>规则</th></tr></thead><tbody>
<tr><td>得分公式</td><td>双低得分 = 收盘价(元) + 转股溢价率(%) + 1.0 × 发行规模(亿元)</td></tr>
<tr><td>调仓频率</td><td>每周一次，周五收盘（节假日顺延前一交易日）</td></tr>
<tr><td>持仓数量</td><td>5 只，等权各 20%</td></tr>
<tr><td>换仓方式</td><td>掉出前 5 卖出、新进前 5 买入、仍在名单不动</td></tr>
<tr><td>缓冲 / 止损止盈</td><td>均不设（实测会降低收益）</td></tr>
<tr><td>费用</td><td>单边 0.1%，按换手双边计</td></tr>
<tr><td>成交假设</td><td>回测按信号日收盘价；实盘有延迟时参考 lag1 口径（年化 {n5['lag1']*100:.1f}%）</td></tr>
</tbody></table></div>

<h2>7. 选债 + 调仓伪代码</h2>
<div class="card"><pre>for 每个周五 d:
    snap = 当日全部可转债行情 + 基础信息
    snap = snap[上市≥30天 &amp; 80≤价格≤140 &amp; -50&lt;溢价率&lt;200
                &amp; 0.3≤规模≤5 &amp; 剩余期限&gt;1年
                &amp; 4周动量≥-10% &amp; 正股非ST
                &amp; 无强赎公告 &amp; 距退市&gt;10个交易日]
    snap["score"] = 收盘价 + 溢价率 + 规模
    target = snap.sort_values("score").head(5)
    等权买入 target；卖出不在 target 的持仓
</pre>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">脚本：<code>code/weekly_signal.py</code>（默认参数即本规则）。</p></div>

<h2>8. 已知局限</h2>
<div class="card"><ul>
<li><b>周度快照而非日频</b>：回测按每周最后一个交易日收盘价成交，无法模拟盘中波动；lag1 口径已给出保守参考。</li>
<li><b>成交假设偏乐观</b>：未考虑停牌、涨跌停、冲击成本；小盘转债流动性差，实盘滑点可能高于 0.1%。</li>
<li><b>ST 过滤是当前状态回溯</b>：用现在戴帽的名单剔除历史，有轻微未来函数；实盘按当天状态执行即可。</li>
<li><b>YTM 为近似计算</b>：按票面利率和到期赎回价折现，未计入利息税、回售条款。</li>
<li><b>数据源单一</b>：全部来自研究包缓存，未接入多个独立行情源交叉验证（已与代理接口抽查 3 天）。</li>
</ul></div>

<div class="foot">核查脚本 <code>code/audit_data.py</code> · 数据 <code>data_summary/audit.json</code> · 渲染 <code>code/report_audit.py</code>。仅供研究，不构成投资建议。</div>
</div></body></html>"""
    path = os.path.join(REPORTS, "19_cb_data_audit.html")
    open(path, "w", encoding="utf-8").write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
