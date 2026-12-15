"""Fetch 2015-2017 CB history (price / conversion value / premium) from Eastmoney."""
import os, json, time, requests, pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

DATA="data"; os.makedirs(f"{DATA}/em", exist_ok=True)
URL="https://datacenter-web.eastmoney.com/api/data/get"
TOKEN="894050c76af8597a853f5b408b759f5d"

b=pd.read_csv(f"{DATA}/cb_basic.csv",dtype=str)
b["list_date"]=pd.to_datetime(b.list_date,format="%Y%m%d",errors="coerce")
b["delist_date"]=pd.to_datetime(b.delist_date,format="%Y%m%d",errors="coerce")
u=b[(b.cb_type=="CB")&(b.list_date<="2017-12-31")&((b.delist_date.isna())|(b.delist_date>="2015-01-01"))]
codes=[(r.ts_code, r.ts_code[:6]) for r in u.itertuples()]
print("bonds",len(codes),flush=True)

def fetch(code):
    f=f"{DATA}/em/{code}.json"
    if os.path.exists(f): return code, True
    params={"sty":"ALL","token":TOKEN,"st":"date","sr":"1","source":"WEB",
            "type":"RPTA_WEB_KZZ_LS","filter":f'(zcode="{code}")',"p":"1","ps":"8000"}
    for i in range(20):
        try:
            d=requests.get(URL,params=params,timeout=30).json()
            if d.get("code")==0:
                rows=(d.get("result") or {}).get("data") or []
                json.dump(rows,open(f,"w"))
                return code, True
        except Exception: pass
        time.sleep(0.5+0.2*i)
    return code, False

t0=time.time(); ok=fail=0
with ThreadPoolExecutor(max_workers=6) as ex:
    for i,fut in enumerate(as_completed([ex.submit(fetch,c) for _,c in codes]),1):
        _,good=fut.result(); ok+=good; fail+=not good
        if i%20==0: print(f"[{i}/{len(codes)}] ok={ok} fail={fail} {time.time()-t0:.0f}s",flush=True)
print("done",ok,fail,f"{time.time()-t0:.0f}s",flush=True)
# quick coverage check
dates=set()
for _,c in codes:
    f=f"{DATA}/em/{c}.json"
    if os.path.exists(f):
        for r in json.load(open(f)):
            if r.get("FCLOSE") and r["DATE"][:4] in ("2015","2016","2017"):
                dates.add(r["DATE"][:10])
print("trade dates",len(dates),min(dates) if dates else None,max(dates) if dates else None)
