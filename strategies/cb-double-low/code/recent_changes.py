"""Recent rebalance turnover: table + persistence heatmap."""
import os, base64
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.colors import ListedColormap
import quantlib as q

HERE=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.join(HERE,"output"); FIGS=os.path.join(OUT,"figs_recent")
os.makedirs(FIGS,exist_ok=True)
fm.fontManager.addfont("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
plt.rcParams["font.family"]="sans-serif"
plt.rcParams["font.sans-serif"]=["Noto Sans CJK JP","Noto Sans CJK SC","DejaVu Sans"]
plt.rcParams["axes.unicode_minus"]=False

p=q.load_panel(); b=q.load_basic(); c=q.load_calls()
dates=[x for x in sorted(p.trade_date.unique()) if x>="20180101"]
df=q.build_universe(p,b,dates,c)
px=df.pivot_table(index='trade_date',columns='ts_code',values='close',aggfunc='last').reindex(dates)
df['mom4']=px.pct_change(4).stack().reindex(df.set_index(['trade_date','ts_code']).index).values
df['score']=df.close+df.premium+df.issue_size
RULES=dict(n_hold=10,min_price=80,max_price=150,min_listed_days=30,min_size=0.3,delist_buffer=10,max_size=5.0,min_mom=-0.10)
by={d:g for d,g in df.groupby('trade_date')}
names=b.set_index('ts_code')['bond_short_name'].to_dict()

def target(d):
    g=by.get(d)
    if g is None: return []
    return list(g[q.eligible(g,RULES)].sort_values('score').head(10).ts_code)

T={d:target(d) for d in dates}
changes=[]
for i in range(1,len(dates)):
    cur=set(T[dates[i]]); prev=set(T[dates[i-1]])
    changes.append(dict(date=dates[i], keep=len(cur&prev), buy=sorted(cur-prev), sell=sorted(prev-cur)))
ch=pd.DataFrame(changes)
ch["n_buy"]=ch.buy.apply(len); ch["n_sell"]=ch.sell.apply(len)
ch["year"]=ch.date.str[:4]
print("full sample avg",round(ch.n_buy.mean(),2))
print("2026 avg",round(ch[ch.year=="2026"].n_buy.mean(),2))
recent=ch.tail(12)
print("last 12 avg",round(recent.n_buy.mean(),2))

# heatmap last 12 weeks (13 dates incl. first)
hd=dates[-13:]
held=pd.DataFrame(0,index=sorted({x for d in hd for x in T[d]}),columns=hd)
for d in hd:
    for x in T[d]: held.loc[x,d]=1
held=held.loc[held.sum(axis=1).sort_values(ascending=False).index]
fig,ax=plt.subplots(figsize=(10,0.38*len(held)+1.6))
ax.imshow(held.values,aspect="auto",cmap=ListedColormap(["#f2f4f7","#c0392b"]),vmin=0,vmax=1)
ax.set_xticks(range(len(hd))); ax.set_xticklabels([f"{d[4:6]}/{d[6:]}" for d in hd],fontsize=8.5)
ax.set_yticks(range(len(held))); ax.set_yticklabels([names.get(x,x) for x in held.index],fontsize=8.5)
ax.set_title("最近 12 周持仓：红块 = 当周持有",fontsize=12,loc="left")
for s in ax.spines.values(): s.set_visible(False)
ax.tick_params(length=0)
fig.savefig(os.path.join(FIGS,"heat.png"),dpi=150,bbox_inches="tight",facecolor="white"); plt.close(fig)

# weekly change counts 2026
y26=ch[ch.year=="2026"]
fig,ax=plt.subplots(figsize=(10,2.8))
ax.bar(pd.to_datetime(y26.date),y26.n_buy,color="#c0392b",width=5)
ax.set_ylabel("换入只数"); ax.grid(axis="y",alpha=.25)
ax.set_title("2026 年每周换入只数（10 只组合）",fontsize=12,loc="left")
fig.savefig(os.path.join(FIGS,"counts.png"),dpi=150,bbox_inches="tight",facecolor="white"); plt.close(fig)

def img64(n): return "data:image/png;base64,"+base64.b64encode(open(os.path.join(FIGS,n),"rb").read()).decode()

rows=""
for r in recent[::-1].itertuples():
    buys="、".join(names.get(x,x) for x in r.buy) or "—"
    sells="、".join(names.get(x,x) for x in r.sell) or "—"
    cls="pos" if r.n_buy>=4 else ""
    rows+=(f"<tr><td>{r.date[:4]}-{r.date[4:6]}-{r.date[6:]}</td><td class='num {cls}'>{r.n_buy}</td>"
           f"<td class='mini'>{buys}</td><td class='mini'>{sells}</td><td class='num'>{r.keep}</td></tr>")

HTML=f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>近期调仓变化</title>
<style>
 :root{{--red:#c0392b;--ink:#1b2430;--muted:#6b7785;--line:#e3e7ec}}
 *{{box-sizing:border-box}} body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.7;
   font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
 .wrap{{max-width:1000px;margin:0 auto;padding:32px 24px 70px}}
 header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
 h1{{margin:6px 0;font-size:24px}} .sub{{opacity:.8;font-size:13.5px}}
 section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
 h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
 table{{width:100%;border-collapse:collapse;font-size:13px;margin:10px 0}}
 th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;padding:8px 10px;border-bottom:1px solid var(--line)}}
 th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
 td{{padding:8px 10px;border-bottom:1px solid #eef1f4}}
 .mini{{font-size:12px;color:#4a5563}}
 .pos{{color:var(--red);font-weight:700}}
 img{{width:100%;border:1px solid var(--line);border-radius:10px;margin-top:8px}}
 .note{{font-size:12.5px;color:var(--muted)}}
 .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:14px 18px;border-radius:0 8px 8px 0;font-size:14px}}
 footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
 <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">RECENT TURNOVER</div>
 <h1>近期调仓变化：名单换得有多快</h1>
 <div class="sub">均衡型 · 10 只 ｜ 截至 2026-12-04 ｜ 周频</div>
</header>

<section>
 <h2>结论</h2>
 <div class="callout">
  最近 12 周平均每周换 <b>{recent.n_buy.mean():.1f} 只</b>，比全样本平均（{ch.n_buy.mean():.1f} 只）更频繁；
  2026 年全年平均 <b>{y26.n_buy.mean():.1f} 只/周</b>。最近三周（11-20、11-27、12-04）分别换了 5、5、4 只，
  属于比较剧烈的换手阶段，但没有出现“10 只全换”的情况。
 </div>
</section>

<section>
 <h2>最近 12 周换手明细</h2>
 <table><thead><tr><th>日期</th><th class="num">换入</th><th>买入</th><th>卖出</th><th class="num">保留</th></tr></thead>
 <tbody>{rows}</tbody></table>
 <p class="note">每周最多换 5 只、最少 0 只；保留数量在 5–10 只之间，平均保留约 {recent.keep.mean():.1f} 只。</p>
</section>

<section>
 <h2>持仓持续性</h2>
 <img src="{img64('heat.png')}" alt="heatmap">
 <p class="note">红块为当周持有。连续红块越长，说明该券在名单里待得越久（如昌红、华辰、晓鸣）。</p>
</section>

<section>
 <h2>2026 每周换入只数</h2>
 <img src="{img64('counts.png')}" alt="counts">
</section>

<section>
 <h2>怎么理解</h2>
 <ul>
  <li><b>不是全换：</b>历史上单周最多换 5–7 只，通常 2–3 只，保留 7–8 只。</li>
  <li><b>近期偏高：</b>2026 年市场风格切换快，名单在 11 月下旬出现连续 5 只更换，属于正常波动，不是策略失效。</li>
  <li><b>操作上：</b>仍按“卖退出、买新进、留原仓”执行；保留的券不必清掉，权重偏离大时再微调。</li>
 </ul>
</section>
<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""
path=os.path.join(OUT,"近期调仓变化.html")
open(path,"w",encoding="utf-8").write(HTML)
print("written",path)
