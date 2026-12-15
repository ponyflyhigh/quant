#!/usr/bin/env python3
"""Render reports/18_cb_contrib.html: return attribution of the 5-name portfolio."""
import os, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUTDIR = os.path.join(PKG, "data_summary")
REPORTS = os.path.join(PKG, "reports")


def main():
    C = json.load(open(os.path.join(OUTDIR, "contrib.json")))
    N = json.load(open(os.path.join(OUTDIR, "n_sweep.json")))
    n5 = next(r for r in N["results"] if r["n"] == 5)
    bonds = C["bonds"]
    years = sorted(C["year"].keys())

    # group stats
    def group(sel):
        s = [b for b in bonds if sel(b)]
        w = sum(b["weeks"] for b in s)
        c = sum(b["contrib"] for b in s)
        return dict(n=len(s), weeks=w, contrib=c, avg=(c / w if w else 0.0))

    vet = group(lambda b: b["years"] >= 3)
    rook = group(lambda b: b["years"] < 3)

    yrows = ""
    for y in years:
        v = C["year"][y]
        r = n5["yearly"].get(y)
        yrows += ("<tr><td>%s</td><td class='%s'>%+.1f%%</td><td>%.2f%%</td><td>%.2f%%</td><td>%.2f%%</td>"
                  "<td>%d / %d</td></tr>"
                  % (y, "pos" if (r or 0) >= 0 else "neg", (r or 0) * 100,
                     (n5["yearly"][y] if False else (v["kept_r"] or 0)) * 100,
                     (v["new_r"] or 0) * 100,
                     (n5["yearly"][y] or 0) / 52 * 100,
                     v["kept_n"], v["new_n"]))

    def brow(b, i=None):
        cls = "pos" if b["contrib"] >= 0 else "neg"
        pre = "<td>%d</td>" % i if i is not None else ""
        return ("<tr>%s<td>%s</td><td>%s</td><td>%d</td><td>%d</td>"
                "<td class='%s'>%+.1f%%</td><td class='%s'>%+.2f%%</td></tr>"
                % (pre, b["name"], b["code"], b["weeks"], b["years"],
                   cls, b["contrib"] * 100, cls, b["avg"] * 100))

    top = "".join(brow(b, i) for i, b in enumerate(bonds[:20], 1))
    worst = "".join(brow(b, i) for i, b in enumerate(sorted(bonds, key=lambda x: x["contrib"])[:10], 1))

    gtab = ("<tr><td>跨年常客（≥3 年）</td><td>%d</td><td>%d</td><td class='pos'>%+.1f%%</td><td>%+.2f%%</td></tr>"
            "<tr><td>短期过客（&lt;3 年）</td><td>%d</td><td>%d</td><td class='%s'>%+.1f%%</td><td class='%s'>%+.2f%%</td></tr>"
            % (vet["n"], vet["weeks"], vet["contrib"] * 100, vet["avg"] * 100,
               rook["n"], rook["weeks"], "pos" if rook["contrib"] >= 0 else "neg", rook["contrib"] * 100,
               "pos" if rook["avg"] >= 0 else "neg", rook["avg"] * 100))

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>5 只组合：收益贡献拆解</title><style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;background:#f4f6f8;color:#22303c;margin:0}}
.wrap{{max-width:1150px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:25px;margin:0 0 6px}} h2{{font-size:18px;margin:32px 0 10px;border-left:4px solid #c0392b;padding-left:10px}}
.sub{{color:#5d6d7e;font-size:13px}}
.card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:16px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}}
.kpi{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.07)}}
.kpi .v{{font-size:22px;font-weight:700}} .kpi .l{{font-size:12px;color:#7b8a99;margin-top:2px}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;font-weight:600}} td:first-child,th:first-child{{text-align:left}}
td:nth-child(2),th:nth-child(2){{text-align:left}}
td.pos{{color:#1e8449}} td.neg{{color:#c0392b}}
ul{{line-height:1.8;font-size:13.5px}} p{{font-size:13.5px;line-height:1.75}}
.foot{{color:#93a1ad;font-size:11.5px;margin-top:36px;border-top:1px solid #dfe6ec;padding-top:12px}}
.scroll{{max-height:560px;overflow:auto}}
</style></head><body><div class="wrap">
<h1>5 只组合：这些券到底贡献了多少收益</h1>
<div class="sub">{C['window'][0]}～{C['window'][1]} · 每只权重 20% · 单边成本 0.1% · 贡献 = Σ(20% × 持有期周收益)，为算术分解，与复利净值略有差异</div>

<div class="kpis">
<div class="kpi"><div class="v" style="color:#c0392b">{n5['cagr']*100:.1f}%</div><div class="l">年化（5 只）</div><div class="s">总收益 {(n5['nav'][-1]-1)*100:.0f}%</div></div>
<div class="kpi"><div class="v">{n5['mdd']*100:.1f}%</div><div class="l">最大回撤</div><div class="s">Sharpe {n5['sharpe']:.2f}</div></div>
<div class="kpi"><div class="v">{len(bonds)}</div><div class="l">8 年共买过多少只券</div><div class="s">平均每只持有 {sum(b['weeks'] for b in bonds)/len(bonds):.1f} 周</div></div>
<div class="kpi"><div class="v">{bonds[0]['name']}</div><div class="l">贡献最大单券</div><div class="s">{bonds[0]['contrib']*100:+.1f}%，持有 {bonds[0]['weeks']} 周</div></div>
</div>

<h2>1. 每年的收益，以及“留存”和“新进”各贡献多少</h2>
<div class="card" style="overflow:auto"><table><thead><tr>
<th>年份</th><th>组合年收益</th><th>留存券平均周收益</th><th>新进券平均周收益</th><th>组合平均周收益</th><th>留存/新进 次数</th></tr></thead>
<tbody>{yrows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">留存 = 上周也在组合里的券；新进 = 本周新买入的券。按当周实际权重加权。组合年收益为复利口径，周收益为算术平均。</p></div>

<h2>2. 贡献最大的 20 只</h2>
<div class="card scroll"><table><thead><tr><th>#</th><th>转债</th><th>代码</th><th>持有周数</th><th>出现年数</th><th>累计贡献</th><th>持有期平均周收益</th></tr></thead>
<tbody>{top}</tbody></table></div>

<h2>3. 拖累最大的 10 只</h2>
<div class="card scroll"><table><thead><tr><th>#</th><th>转债</th><th>代码</th><th>持有周数</th><th>出现年数</th><th>累计贡献</th><th>持有期平均周收益</th></tr></thead>
<tbody>{worst}</tbody></table></div>

<h2>4. 跨年常客 vs 短期过客</h2>
<div class="card"><table><thead><tr><th>分组</th><th>券数</th><th>累计持有周数</th><th>累计贡献</th><th>平均每周贡献</th></tr></thead>
<tbody>{gtab}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">“跨年常客”= 至少 3 年进入过组合；“短期过客”= 只出现过 1–2 年。注意这是按“年”分组，不是按持有期长短。</p></div>

<h2>5. 怎么解读</h2>
<div class="card"><ul>
<li><b>收益高度集中在少数券上</b>：贡献前 20 只拿走了大部分收益，其中几只只持有几周（如单周大涨），说明这套策略靠“抓住个别爆发券”而不是均匀赚钱。</li>
<li><b>绝大多数券的持有期平均周收益都不到 1%</b>：双低的常态是小赚小亏，靠少数大赢家拉高年化。</li>
<li><b>换手是必要的</b>：多数年份“新进券”的平均周收益高于“留存券”，说明每周换进来的新面孔确实带来了超额；只有 2025 年是留存更好。</li>
<li><b>拖累券的亏损幅度有限</b>：最差的单券累计贡献约 -4%，说明分散 5 只 + 每周换仓，单券风险被控制住了，没有单只 -20% 的灾难。</li>
<li><b>贡献是算术分解</b>：每只券贡献相加约等于组合的算术年化，不等于复利净值；看方向不要抠小数点。</li>
</ul></div>

<div class="foot">脚本：<code>code/contrib.py</code> · 渲染 <code>code/report_contrib.py</code> · 数据 <code>data_summary/contrib.json</code>。仅供研究，不构成投资建议。</div>
</div></body></html>"""
    path = os.path.join(REPORTS, "18_cb_contrib.html")
    open(path, "w", encoding="utf-8").write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
