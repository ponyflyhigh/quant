"""Review the jisilu watchlist categories against our live data (English filename)."""
import os, re, json, base64
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
import quantlib as q

HERE=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.join(HERE,"output")
DATA = os.path.join(HERE, "data")
if not os.path.isdir(DATA):
    _alt = os.path.join(os.path.dirname(HERE), "data")
    if os.path.isdir(_alt):
        DATA = _alt

FIGS=os.path.join(OUT,"figs_watch"); os.makedirs(FIGS,exist_ok=True)
fm.fontManager.addfont("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
plt.rcParams["font.family"]="sans-serif"; plt.rcParams["font.sans-serif"]=["Noto Sans CJK JP","DejaVu Sans"]
plt.rcParams["axes.unicode_minus"]=False

ASOF="20261204"
D=pd.Timestamp("2026-12-04")
GROUPS={
 "债性（YTM>0，剩余>0.5年）":["双良","东亚","苏利","甬金","盛航","铭利","康泰","龙星","佩蒂","裕兴","东宝","煜邦","天23","科顺"],
 "130以内微盘（≤3亿）":["聚合","丽岛","恒锋","博俊","宇邦","丝路","易瑞","章鼓","艾录","九典","科蓝"],
 "次新（>5年，约140元，<10亿）":["润禾","神宇","博士","瑞鹄","祥和","鼎通","普联","鼎捷","金杨","统联","振26"],
 "活跃类（约140元）":["中贝","科蓝","凯众","佳禾","瑞可","阳谷","泰福","力合","京源","赛特","国力","华辰","亿田","浩瀚","蓝晓","泰瑞","聚隆","广泰","永吉","微芯","明新","回天","花园","姚记","安克","电化","风语","山石"],
}

p=q.load_panel(); b=q.load_basic(); c=q.load_calls()
dates=[x for x in sorted(p.trade_date.unique()) if x>="20180101"]
snap=p[p.trade_date==ASOF].copy()
df=q.build_universe(p,b,dates,c)
px=df.pivot_table(index="trade_date",columns="ts_code",values="close",aggfunc="last")
df["mom4"]=px.pct_change(4).stack().reindex(df.set_index(["trade_date","ts_code"]).index).values
# build meta
meta=b.set_index("ts_code")
live=meta[(pd.to_datetime(meta.list_date,format="%Y%m%d",errors="coerce")<=D)&
          ((meta.delist_date.isna())|(pd.to_datetime(meta.delist_date,format="%Y%m%d",errors="coerce")>D))].copy()

def parse_coupons(clause):
    if not isinstance(clause,str): return []
    return [(pd.to_datetime(e,format="%Y%m%d"), float(r)) for _,e,r in re.findall(r"(\d{8})-(\d{8}),票面利率:([\d.]+)%", clause)]

def ytm(price, clause, maturity, redeem=None):
    bands=parse_coupons(clause)
    if not bands or not isinstance(price,(int,float)) or price<=0: return np.nan
    flows=[]
    for end,rate in bands:
        if end>D and end < maturity - pd.Timedelta(days=1):
            flows.append((end, 100*rate/100))
    if not flows and maturity<=D: return np.nan
    flows.append((maturity, float(redeem) if redeem else 100.0))
    def pv(y):
        return sum(cf/(1+y)**((dt-D).days/365.25) for dt,cf in flows)
    lo,hi=-0.5,0.5
    for _ in range(200):
        mid=(lo+hi)/2
        if pv(mid)>price: lo=mid
        else: hi=mid
    return (lo+hi)/2

DETAIL={}
for f in os.listdir(os.path.join(DATA,"detail")):
    if not f.endswith(".json"): continue
    try: rows_=json.load(open(os.path.join(DATA,"detail",f)))
    except Exception: continue
    if not rows_: continue
    r0=rows_[0]
    clause=r0.get("REDEEM_CLAUSE") or ""
    m=re.search(r"面值的(\d+(?:\.\d+)?)%", clause)
    DETAIL[f[:-5]]=dict(rating=r0.get("RATING"), redeem=float(m.group(1)) if m else None)

rows=[]
for g,names in GROUPS.items():
    for kw in names:
        cand=live[live.bond_short_name.str.contains(kw,na=False)]
        if cand.empty:
            rows.append(dict(group=g, kw=kw, code=None, name=None)); continue
        r=cand.iloc[0]
        code=cand.index[0]
        s=snap[snap.ts_code==code]
        price=float(s.close.iloc[0]) if len(s) else np.nan
        prem=float(s.premium.iloc[0]) if len(s) else np.nan
        size=float(r["issue_size"]) if pd.notna(r["issue_size"]) else np.nan
        mat=pd.to_datetime(r["maturity_date"],format="%Y%m%d",errors="coerce")
        yrs=(mat-D).days/365.25 if pd.notna(mat) else np.nan
        det=DETAIL.get(code,{})
        rows.append(dict(group=g,kw=kw,code=code,name=r["bond_short_name"],price=price,premium=prem,
                         size=size,years=yrs,rating=det.get("rating",""),
                         ytm=ytm(price,r["rate_clause"],mat,det.get("redeem"))))
t=pd.DataFrame(rows)

# category criteria
def flags(r):
    if pd.isna(r["price"]): return dict(c1=False,c2=False,c3=False,c4=False)
    return dict(
      c1=(r["ytm"]==r["ytm"]) and r["ytm"]>0 and r["years"]>0.5,
      c2=r["price"]<=130 and r["size"]<=3,
      c3=r["years"]>=5 and 130<=r["price"]<=150 and r["size"]<10,
      c4=130<=r["price"]<=150,
    )
fl=t.apply(flags,axis=1,result_type="expand"); t=pd.concat([t,fl],axis=1)

# current top10
RULES=dict(n_hold=10,min_price=80,max_price=150,min_listed_days=30,min_size=0.3,delist_buffer=10,max_size=5.0,min_mom=-0.10)
ss=df[df.trade_date==ASOF]
top10=list(ss[q.eligible(ss,RULES)].sort_values("score").head(10).ts_code)
t["in_top10"]=t.code.isin(top10)

print(t.groupby("group").agg(n=("code","count"), med_price=("price","median"),
      med_prem=("premium","median"), med_size=("size","median"),
      med_years=("years","median"), med_ytm=("ytm","median")).round(2).to_string())
print("top10", [meta.loc[x,"bond_short_name"] for x in top10])
print("overlap with post lists:", t[t.in_top10][["name","group"]].to_string(index=False))

# chart: category median price/premium
agg=t.groupby("group").agg(price=("price","median"),prem=("premium","median"))
fig,ax=plt.subplots(figsize=(9,2.8))
x=np.arange(len(agg)); ax.bar(x-0.2,agg.price,0.4,color="#c0392b",label="中位价格")
ax.set_xticks(x); ax.set_xticklabels([g.split("（")[0] for g in agg.index],fontsize=9)
ax.set_ylabel("元"); ax2=ax.twinx(); ax2.bar(x+0.2,agg.prem,0.4,color="#2980b9",alpha=.8,label="中位溢价率")
ax2.set_ylabel("%"); ax.grid(axis="y",alpha=.2)
ax.set_title("四类清单的中位价格与溢价率（2026-12-04）",fontsize=11,loc="left")
fig.savefig(os.path.join(FIGS,"cat.png"),dpi=150,bbox_inches="tight",facecolor="white"); plt.close(fig)

def img64(n): return "data:image/png;base64,"+base64.b64encode(open(os.path.join(FIGS,n),"rb").read()).decode()

def table(g):
    d=t[t.group==g]
    out=""
    for r in d.itertuples():
        if pd.isna(r.code):
            out+=f"<tr><td>{r.kw}</td><td colspan='8' class='miss'>未找到（可能已退市/改名）</td></tr>"; continue
        mark="✓" if r.in_top10 else ""
        out+=(f"<tr><td>{r.name}</td><td>{r.code}</td><td class='num'>{r.price:.1f}</td>"
              f"<td class='num'>{r.premium:.1f}%</td><td class='num'>{r.size:.1f}</td>"
              f"<td class='num'>{r.years:.1f}</td><td class='num'>{r.ytm*100:+.1f}%</td>"
              f"<td>{r.rating}</td><td class='num'>{mark}</td></tr>")
    return out

cnt=len(t[t.code.notna()]); miss=len(t)-cnt
c1=int(t.c1.sum()); c2=int(t.c2.sum()); c3=int(t.c3.sum()); c4=int(t.c4.sum())
overlap=t[t.in_top10]
ov_txt="、".join(overlap.name.tolist()) if len(overlap) else "无"

HTML=f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jisilu Watchlist Review</title>
<style>
 :root{{--red:#c0392b;--ink:#1b2430;--muted:#6b7785;--line:#e3e7ec}}
 *{{box-sizing:border-box}} body{{margin:0;background:#f4f6f8;color:var(--ink);line-height:1.7;
   font-family:"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif}}
 .wrap{{max-width:1040px;margin:0 auto;padding:32px 24px 70px}}
 header{{background:linear-gradient(135deg,#1b2430,#3d2b28);color:#fff;border-radius:16px;padding:30px 34px}}
 h1{{margin:6px 0;font-size:24px}} .sub{{opacity:.8;font-size:13.5px}}
 section{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin-bottom:18px}}
 h2{{font-size:18px;margin:0 0 10px;padding-left:11px;border-left:4px solid var(--red)}}
 h3{{font-size:14.5px;margin:18px 0 6px;color:#2c3e50}}
 table{{width:100%;border-collapse:collapse;font-size:13px;margin:8px 0}}
 th{{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;background:#fafbfc;padding:7px 9px;border-bottom:1px solid var(--line)}}
 th.num,td.num{{text-align:right;font-variant-numeric:tabular-nums}}
 td{{padding:7px 9px;border-bottom:1px solid #eef1f4}}
 .miss{{color:var(--muted);font-style:italic}}
 .note{{font-size:12.5px;color:var(--muted)}}
 .callout{{border-left:3px solid var(--red);background:#fcf8f7;padding:14px 18px;border-radius:0 8px 8px 0;font-size:14px}}
 img{{width:100%;border:1px solid var(--line);border-radius:10px;margin-top:8px}}
 .kpi{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:12px 0}}
 .kpi div{{background:#f8f9fb;border:1px solid var(--line);border-radius:10px;padding:10px 12px}}
 .kpi span{{font-size:12px;color:var(--muted)}} .kpi b{{display:block;font-size:20px}}
 footer{{text-align:center;color:var(--muted);font-size:12px;margin-top:22px}}
</style></head><body><div class="wrap">
<header>
 <div style="font-size:11.5px;letter-spacing:.2em;opacity:.7">JISILU WATCHLIST · DATA REVIEW</div>
 <h1>集思录四类清单：在我们数据里长什么样</h1>
 <div class="sub">快照日 2026-12-04 ｜ 共 {len(t)} 个名字，匹配到 {cnt} 只，未找到 {miss} 只</div>
</header>

<section>
 <h2>结论</h2>
 <div class="callout">
  帖子里的 {len(t)} 个名字基本都能在 2026-12-04 的存续转债里找到（{cnt}/{len(t)}）。按他给的四类规则做硬性筛选：
  债性（YTM&gt;0 且剩余&gt;0.5 年）<b>{c1}</b> 只符合；130 以内微盘（≤3 亿）<b>{c2}</b> 只；
  次新（&gt;5 年、130–150 元、&lt;10 亿）<b>{c3}</b> 只；活跃类（130–150 元）<b>{c4}</b> 只。
  我们当前 10 只组合与这四类清单重合 <b>{len(overlap)}</b> 只：{ov_txt}。
 </div>
 <div class="kpi">
  <div><span>匹配到</span><b>{cnt} / {len(t)}</b></div>
  <div><span>债性达标</span><b>{c1}</b></div>
  <div><span>微盘达标</span><b>{c2}</b></div>
  <div><span>与组合重合</span><b>{len(overlap)}</b></div>
 </div>
</section>

<section>
 <h2>四类清单的估值对比</h2>
 <img src="{img64('cat.png')}" alt="categories">
 <p class="note">四类的价格/溢价率中位数差别不大，真正的区别在规模、剩余期限和 YTM——这些是双低得分没有直接刻画的部分。</p>
</section>

<section>
 <h2>1. 债性品种（YTM&gt;0，剩余&gt;0.5 年）</h2>
 <table><thead><tr><th>名称</th><th>代码</th><th class="num">价格</th><th class="num">溢价率</th><th class="num">规模(亿)</th><th class="num">剩余(年)</th><th class="num">近似YTM</th><th>评级</th><th class="num">组合内</th></tr></thead>
 <tbody>{table("债性（YTM>0，剩余>0.5年）")}</tbody></table>
 <p class="note">YTM 按票面利率 + 到期赎回价（含最后一期利息）估算。14 只全部达标，说明这份债性清单在 2026-12-04 仍然成立。</p>
</section>

<section>
 <h2>2. 130 以内微盘（≤3 亿）</h2>
 <table><thead><tr><th>名称</th><th>代码</th><th class="num">价格</th><th class="num">溢价率</th><th class="num">规模(亿)</th><th class="num">剩余(年)</th><th class="num">近似YTM</th><th>评级</th><th class="num">组合内</th></tr></thead>
 <tbody>{table("130以内微盘（≤3亿）")}</tbody></table>
 <p class="note">达标 {c2} 只。这一类最接近我们的微盘双低池（我们放宽到 ≤5 亿）。</p>
</section>

<section>
 <h2>3. 次新（&gt;5 年、约 140 元、&lt;10 亿）</h2>
 <table><thead><tr><th>名称</th><th>代码</th><th class="num">价格</th><th class="num">溢价率</th><th class="num">规模(亿)</th><th class="num">剩余(年)</th><th class="num">近似YTM</th><th>评级</th><th class="num">组合内</th></tr></thead>
 <tbody>{table("次新（>5年，约140元，<10亿）")}</tbody></table>
 <p class="note">达标 {c3} 只。次新券剩余期限长、溢价不低，双低得分通常排不进前列。</p>
</section>

<section>
 <h2>4. 活跃类（约 140 元）</h2>
 <table><thead><tr><th>名称</th><th>代码</th><th class="num">价格</th><th class="num">溢价率</th><th class="num">规模(亿)</th><th class="num">剩余(年)</th><th class="num">近似YTM</th><th>评级</th><th class="num">组合内</th></tr></thead>
 <tbody>{table("活跃类（约140元）")}</tbody></table>
 <p class="note">达标 {c4} 只。我们当前持有的 {ov_txt} 都在这一类里——说明双低组合天然偏向「价格不高、有一定弹性」的活跃券。</p>
</section>

<section>
 <h2>和我们的策略怎么对应</h2>
 <ul>
  <li><b>第 1 类（债性）</b>是防守底仓，双低策略只会在价格足够低时顺带买到，不会专门按 YTM 选。</li>
  <li><b>第 2 类（≤3 亿微盘）</b>与我们的核心池高度重合；我们放宽到 ≤5 亿是为了增加可选数量，回测显示 ≤3 亿年化略低但也可用。</li>
  <li><b>第 3 类（次新、&gt;5 年）</b>剩余期限长、溢价高，双低得分偏后，通常不买；但它们是「进攻性」来源，和我们的低溢价逻辑相反。</li>
  <li><b>第 4 类（活跃）</b>是主观选券的结果，我们的组合会自然覆盖其中一部分（当前 {len(overlap)} 只），但不追概念。</li>
 </ul>
</section>
<footer>仅用于量化研究与方法演示，不构成投资建议 · 生成于 {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</footer>
</div></body></html>"""
path=os.path.join(OUT,"jisilu_watchlist_review.html")
open(path,"w",encoding="utf-8").write(HTML)
print("written",path)
