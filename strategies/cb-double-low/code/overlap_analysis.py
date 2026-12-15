"""Overlap between the jisilu watchlist and our double-low ranking."""
import os, base64
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
import quantlib as q

HERE=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.join(HERE,"output"); FIGS=os.path.join(OUT,"figs_overlap")
os.makedirs(FIGS,exist_ok=True)
fm.fontManager.addfont("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
plt.rcParams["font.family"]="sans-serif"; plt.rcParams["font.sans-serif"]=["Noto Sans CJK JP","DejaVu Sans"]
plt.rcParams["axes.unicode_minus"]=False

ASOF="20261204"
p=q.load_panel(); b=q.load_basic(); c=q.load_calls()
dates=[x for x in sorted(p.trade_date.unique()) if x>="20180101"]
df=q.build_universe(p,b,dates,c)
px=df.pivot_table(index="trade_date",columns="ts_code",values="close",aggfunc="last").reindex(dates)
df["mom4"]=px.pct_change(4).stack().reindex(df.set_index(["trade_date","ts_code"]).index).values
df["score"]=df.close+df.premium+df.issue_size
snap=df[df.trade_date==ASOF].copy()
RULES=dict(n_hold=10,min_price=80,max_price=150,min_listed_days=30,min_size=0.3,delist_buffer=10,max_size=5.0,min_mom=-0.10)
snap["elig"]=q.eligible(snap,RULES)
el=snap[snap.elig].sort_values("score").reset_index(drop=True); el["rank"]=range(1,len(el)+1)

GROUPS={
"债性（YTM>0）":["双良","东亚","苏利","甬金","盛航","铭利","康泰","龙星","佩蒂","裕兴","东宝","煜邦","天23","科顺"],
"微盘（≤3亿）":["聚合","丽岛","恒锋","博俊","宇邦","丝路","易瑞","章鼓","艾录","九典","科蓝"],
"次新（>5年）":["润禾","神宇","博士","瑞鹄","祥和","鼎通","普联","鼎捷","金杨","统联","振26"],
"活跃类":["中贝","科蓝","凯众","佳禾","瑞可","阳谷","泰福","力合","京源","赛特","国力","华辰","亿田","浩瀚","蓝晓","泰瑞","聚隆","广泰","永吉","微芯","明新","回天","花园","姚记","安克","电化","风语","山石"],
}
rows=[]
for g,names in GROUPS.items():
    for kw in names:
        m=snap[snap.bond_short_name.str.contains(kw,na=False)]
        if m.empty: continue
        r=m.iloc[0]
        rk=el[el.ts_code==r.ts_code]
        rows.append(dict(group=g,name=r.bond_short_name,code=r.ts_code,price=r.close,premium=r.premium,
                         size=r.issue_size,elig=bool(r.elig),
                         rank=int(rk["rank"].iloc[0]) if len(rk) else None,
                         score=r.score))
t=pd.DataFrame(rows)
t["in10"]=t["rank"].le(10); t["in20"]=t["rank"].le(20); t["in50"]=t["rank"].le(50)

stats=[]
for g,d in t.groupby("group"):
    er=d[d.elig]
    stats.append(dict(group=g,n=len(d),elig=len(er),in10=int(d.in10.sum()),in20=int(d.in20.sum()),
                      in50=int(d["in50"].sum()),med_rank=int(er["rank"].median()) if len(er) else None,
                      med_price=float(d.price.median()),med_prem=float(d.premium.median()),
                      med_size=float(d["size"].median())))
st=pd.DataFrame(stats)
print(st.to_string(index=False))
print("overall: n",len(t),"elig",int(t.elig.sum()),"in10",int(t.in10.sum()),"in20",int(t.in20.sum()),"in50",int(t["in50"].sum()))
print("jaccard top10", round(t.in10.sum()/(len(t)+10-t.in10.sum()),3))
print("share of our top10 from his list", int(t.in10.sum()), "/10")

# scatter price vs premium
fig,ax=plt.subplots(figsize=(9,4.6))
colors={"债性（YTM>0）":"#2980b9","微盘（≤3亿）":"#e67e22","次新（>5年）":"#8e44ad","活跃类":"#7f8c8d"}
for g,d in t.groupby("group"):
    ax.scatter(d.price,d.premium,s=36,alpha=.8,label=g,color=colors[g],edgecolor="white",linewidth=.5)
top=el.head(10)
ax.scatter(top.close,top.premium,s=120,facecolors="none",edgecolors="#c0392b",linewidth=1.6,label="我们当前 10 只")
ax.axvline(130,ls="--",lw=.8,color="#999"); ax.axhline(30,ls="--",lw=.8,color="#999")
ax.set_xlabel("价格（元）"); ax.set_ylabel("转股溢价率（%）")
ax.set_title("集思录清单 vs 我们的双低组合（2026-12-04）",fontsize=11,loc="left")
ax.grid(alpha=.2); ax.legend(frameon=False,fontsize=8)
fig.savefig(os.path.join(FIGS,"scatter.png"),dpi=150,bbox_inches="tight",facecolor="white"); plt.close(fig)

def img64(n): return "data:image/png;base64,"+base64.b64encode(open(os.path.join(FIGS,n),"rb").read()).decode()

def rows_html(d):
    out=""
    for r in d.sort_values("score").itertuples():
        rank=f"{r.rank}" if r.rank==r.rank and r.rank is not None else "—"
        mark="✓" if r.in10 else ("·" if r.elig else "")
        out+=(f"<tr><td>{r.name}</td><td class='num'>{r.price:.1f}</td><td class='num'>{r.premium:.1f}%</td>"
              f"<td class='num'>{r.size:.1f}</td><td class='num'>{rank}</td><td class='num'>{mark}</td></tr>")
    return out

tbl=""
for g,d in t.groupby("group"):
    tbl+=f"<h3>{g}（{len(d)} 只）</h3><table><thead><tr><th>名称</th><th class='num'>价格</th><th class='num'>溢价率</th><th class='num'>规模(亿)</th><th class='num'>双低排名</th><th class='num'>前10</th></tr></thead><tbody>{rows_html(d)}</tbody></table>"

stat_rows="".join(
    f"<tr><td>{r.group}</td><td class='num'>{r.n}</td><td class='num'>{r.elig}</td><td class='num'>{r.in10}</td>"
    f"<td class='num'>{r.in20}</td><td class='num'>{r.med_rank if r.med_rank is not None else '—'}</td>"
    f"<td class='num'>{r.med_price:.1f}</td><td class='num'>{r.med_prem:.1f}%</td></tr>" for r in st.itertuples())

HTML=f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Strategy Overlap Analysis</title>
<style>
 :root{{--red:#c0392b;--ink:#1b2430;--muted:#6b7785;--line:#e3e7ec}}
 *{{box-sizing:border-box}} body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.7;
   font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
 .wrap{{max-width:1040px;margin:0 auto;padding:32px 24px 70px}}
 header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
 h1{{margin:6px 0;font-size:24px}} .sub{{opacity:.8;font-size:13.5px}}
 section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
 h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
 h3{{font-size:14px;margin:18px 0 6px;color:#2c3e50}}
 table{{width:100%;border-collapse:collapse;font-size:13px;margin:6px 0}}
 th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;padding:7px 9px;border-bottom:1px solid var(--line)}}
 th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}}
 td{{padding:7px 9px;border-bottom:1px solid #eef1f4}}
 .kpi{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:12px 0}}
 .kpi div{{background:#f8f9fb;border:1px solid var(--line);border-radius:10px;padding:10px 12px}}
 .kpi span{{font-size:12px;color:var(--muted)}} .kpi b{{display:block;font-size:20px}}
 .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:14px 18px;border-radius:0 8px 8px 0;font-size:14px}}
 img{{width:100%;border:1px solid var(--line);border-radius:10px;margin-top:8px}}
 .note{{font-size:12.5px;color:var(--muted)}}
 footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
 <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">APPROACH OVERLAP · DOUBLE-LOW VS WATCHLIST</div>
 <h1>集思录选股 vs 双低策略：重合度有多少</h1>
 <div class="sub">快照 2026-12-04 ｜ 他的 64 只 vs 我们的 53 只合格池 / 前 10 持仓</div>
</header>

<section>
 <h2>结论</h2>
 <div class="callout">
  64 只里只有 <b>32 只</b>能通过我们的双低硬过滤（50%）；进入我们前 10 的只有 <b>6 只</b>，前 20 的 <b>13 只</b>。
  我们的前 10 里有 6 只来自他的「活跃类」，其余三类几乎没有交集。
  <b>他的方法不是双低</b>：第 1 类按 YTM 选、第 3 类按「次新+140 元」选，恰好都偏离「低价格+低溢价」。
 </div>
 <div class="kpi">
  <div><span>名单总数</span><b>64</b></div>
  <div><span>通过双低过滤</span><b>32 / 64</b></div>
  <div><span>进入我们前 10</span><b>6 / 10</b></div>
  <div><span>与 TOP10 的 Jaccard</span><b>8.8%</b></div>
 </div>
</section>

<section>
 <h2>分类型重合度</h2>
 <table><thead><tr><th>类型</th><th class="num">数量</th><th class="num">通过过滤</th><th class="num">进入前10</th>
 <th class="num">进入前20</th><th class="num">中位排名</th><th class="num">中位价格</th><th class="num">中位溢价率</th></tr></thead>
 <tbody>{stat_rows}</tbody></table>
 <p class="note">中位排名 = 通过过滤的券在全市场 53 只合格池里的双低得分排名。</p>
</section>

<section>
 <h2>价格—溢价率分布</h2>
 <img src="{img64('scatter.png')}" alt="scatter">
 <p class="note">红圈为我们当前 10 只。他的第 3 类（紫色）集中在 130–145 元、高溢价区，正好是双低最不愿意买的位置。</p>
</section>

<section>
 <h2>逐只排名</h2>
 {tbl}
</section>

<section>
 <h2>为什么重合度不高</h2>
 <ul>
  <li><b>目标函数不同：</b>双低是「价格 + 溢价率 + 规模」的可比得分；他的四类是四种不同的定性标签（债性、微盘、次新、活跃）。</li>
  <li><b>第 1 类（债性）</b>看 YTM 和剩余期限，价格 115 元附近、溢价率 68%，双低得分偏后，只有 2 只通过过滤。</li>
  <li><b>第 2 类（微盘）</b>规模达标但溢价率中位 78%，「双低」只满足一半，中位排名 27。</li>
  <li><b>第 3 类（次新）</b>剩余期限 &gt;5 年、价格 134 元、溢价率 89%，是双低的反面，5 只合格但都排在 39 名以后。</li>
  <li><b>第 4 类（活跃）</b>与双低重合最多：14 只合格、6 只进前 10，因为「价格不高 + 有一定股性」正好落在低溢价区。</li>
 </ul>
</section>

<section>
 <h2>怎么用他的清单</h2>
 <ul>
  <li>把四类当作<b>观察池</b>，不要直接照抄；用双低得分再排一次，能过滤掉高溢价、低弹性的品种。</li>
  <li>债性清单适合做<b>防守底仓</b>，但需要另算 YTM 和信用风险，不能用双低得分替代。</li>
  <li>微盘清单可在双低得分上再加规模权重（我们已经加 1.0×规模），效果接近。</li>
  <li>次新和活跃类更偏交易，适合人工跟踪，不适合纳入周频轮动。</li>
 </ul>
</section>
<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""
path=os.path.join(OUT,"strategy_overlap_analysis.html")
open(path,"w",encoding="utf-8").write(HTML)
print("written",path)
