#!/usr/bin/env python3
"""Render reports/17_cb_holdings_history.html from holdings_history.json."""
import os, json
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUTDIR = os.path.join(PKG, "data_summary")
REPORTS = os.path.join(PKG, "reports")


def pct(x):
    return "%.0f%%" % (x * 100)


def main():
    D = json.load(open(os.path.join(OUTDIR, "holdings_history.json")))
    years = sorted(D["years"].keys())
    recent_years = [y for y in years if int(y) >= 2021]

    # ---- per-year table ----
    yrows = ""
    for y in years:
        b = D["years"][y]
        top = "、".join("%s(%d周)" % (n, c) for _, n, c in b["top"][:5])
        sw = D["switches"].get(y, {}).get("avg", 0)
        yrows += ("<tr><td>%s</td><td>%d</td><td>%d</td><td>%.1f 只</td><td class='names'>%s</td></tr>"
                  % (y, b["weeks"], b["unique"], sw, top))

    # ---- overlap matrix ----
    head = "".join("<th>%s</th>" % y for y in years)
    mrows = ""
    for a in years:
        cells = ""
        for b in years:
            v = D["overlap"]["%s|%s" % (a, b)]
            if a == b:
                cells += "<td class='diag'>%d</td>" % v["inter"]
            else:
                shade = int(min(1, v["jaccard"] * 3) * 120)
                cells += ("<td style='background:rgba(44,111,184,%.2f)'>%d<span class='jc'>%s</span></td>"
                          % (shade / 255, v["inter"], pct(v["jaccard"])))
        mrows += "<tr><td class='sname'>%s</td>%s</tr>" % (a, cells)

    # ---- consecutive-year overlap names ----
    cons = ""
    by_year = {bb["code"]: bb.get("by_year", {}) for bb in D["bonds"]}
    for a, b in zip(years[:-1], years[1:]):
        sa = {c: w.get(a, 0) for c, w in by_year.items() if w.get(a)}
        sb = {c: w.get(b, 0) for c, w in by_year.items() if w.get(b)}
        common = sorted(set(sa) & set(sb), key=lambda c: -(sa[c] + sb[c]))
        if not common:
            continue
        nm = lambda c: D["names"].get(c, c)
        cons += ("<tr><td>%s → %s</td><td>%s</td></tr>"
                 % (a, b, "、".join("%s(%d/%d周)" % (nm(c), sa[c], sb[c]) for c in common[:8])))

    # ---- bond table ----
    brows = ""
    for b in D["bonds"][:30]:
        brows += ("<tr><td>%s</td><td>%s</td><td>%d 周</td><td>%d 年</td><td>%s</td><td>%s</td></tr>"
                  % (b["name"], b["code"], b["weeks"], b["n_years"],
                     "、".join(b["years"]), b["last"]))

    vets = [b for b in D["bonds"] if b["n_years"] >= 3]
    vets.sort(key=lambda x: -x["n_years"])
    vrows = "".join("<tr><td>%s</td><td>%s</td><td>%d 年</td><td>%d 周</td><td>%s</td></tr>"
                    % (b["name"], b["code"], b["n_years"], b["weeks"], "、".join(b["years"]))
                    for b in vets[:25])

    # ---- recent rebalances ----
    rrows = ""
    for r in reversed(D["recent"]):
        names = "、".join(n for _, n in r["codes"])
        rrows += "<tr><td>%s</td><td class='names'>%s</td></tr>" % (r["date"], names)

    # ---- 2025-2026 all rebalances ----
    hist = [r for r in D["recent"] if r["date"][:4] >= "2025"]
    hrows = ""
    for r in reversed(hist):
        hrows += "<tr><td>%s</td><td class='names'>%s</td></tr>" % (
            r["date"], "、".join(n for _, n in r["codes"]))

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>5 只组合：历年持仓与重合分析</title><style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;background:#f4f6f8;color:#22303c;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:25px;margin:0 0 6px}} h2{{font-size:18px;margin:32px 0 10px;border-left:4px solid #2c6fb8;padding-left:10px}}
.sub{{color:#5d6d7e;font-size:13px}}
.card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:16px}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;font-weight:600;position:sticky;top:0}}
td:first-child,th:first-child{{text-align:left}}
td.names{{text-align:left}} td.sname{{font-weight:600}}
td.diag{{background:#dfe9f5;font-weight:600}}
span.jc{{color:#7b8a97;font-size:10px;margin-left:3px}}
ul{{line-height:1.8;font-size:13.5px}} p{{font-size:13.5px;line-height:1.75}}
.scroll{{overflow:auto;max-height:560px}}
</style></head><body><div class="wrap">
<h1>5 只组合：历年持仓名单与重合分析</h1>
<div class="sub">{D['window'][0]}～{D['window'][1]} · 双低得分排序 · 价格≤140 · 规模 0.3–5 亿 · 动量≥-10% · 剩余期限>1年 · 剔除 ST · 每周调仓</div>

<h2>1. 每年持仓概况</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>年份</th><th>调仓周数</th><th>出现过的券数</th><th>平均每周新进</th><th>持有时间最长的 5 只</th></tr></thead>
<tbody>{yrows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">“平均每周新进”= 每周相对上周新买入的只数，最大 5。数字越小说明组合越稳定。</p></div>

<h2>2. 年度之间重合了多少只（对角线上方为交集数量，括号内为 Jaccard 重合度）</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>年</th>{head}</tr></thead><tbody>{mrows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">Jaccard = 两年都出现过的券数 ÷ 两年出现过的券总数；颜色越深越重合。</p></div>

<h2>3. 相邻年份的重合名单</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>年份</th><th>两年都被持有过的券（括号内为各自持有周数）</th></tr></thead>
<tbody>{cons}</tbody></table></div>

<h2>4. 跨年“常客”（至少 3 年进入过组合）</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>转债</th><th>代码</th><th>出现年数</th><th>总持有周数</th><th>年份</th></tr></thead>
<tbody>{vrows}</tbody></table></div>

<h2>5. 持有周数排行（前 30）</h2>
<div class="card scroll"><table><thead><tr><th>转债</th><th>代码</th><th>持有周数</th><th>出现年数</th><th>年份</th><th>最后一次入选</th></tr></thead>
<tbody>{brows}</tbody></table></div>

<h2>6. 2025–2026 每一期的 5 只名单</h2>
<div class="card scroll"><table><thead><tr><th>信号日</th><th>持仓（5 只）</th></tr></thead><tbody>{hrows}</tbody></table></div>

<h2>7. 最近 60 周名单</h2>
<div class="card scroll"><table><thead><tr><th>信号日</th><th>持仓（5 只）</th></tr></thead><tbody>{rrows}</tbody></table></div>

<h2>8. 怎么读这份表</h2>
<div class="card"><ul>
<li><b>换手很高</b>：双低是周频排序策略，热门券经常进出。看“平均每周新进”这一列，超过 2 只就说明组合很不稳定。</li>
<li><b>年度重合偏低是正常的</b>：双低选的是“当前最便宜”的券，行情换了，名单自然换。相邻年份重合度高、隔 2-3 年几乎不重合，是策略在轮动而不是在长期持有。</li>
<li><b>跨年常客值得留意</b>：能连续多年被选中的券，通常是长期低溢价、小规模、且没被强赎的品种，可以单独建一个“熟悉名单”跟踪。</li>
<li><b>名单只是信号</b>：这里按每周收盘选出的目标组合，未考虑停牌、涨跌停、实际成交价差。</li>
</ul></div>

<div class="foot">脚本：<code>code/holdings_history.py</code> → <code>data_summary/holdings_history.json</code>；渲染 <code>code/report_hist.py</code>。仅供研究，不构成投资建议。</div>
</div></body></html>"""
    path = os.path.join(REPORTS, "17_cb_holdings_history.html")
    open(path, "w", encoding="utf-8").write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
