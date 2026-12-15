"""Fetch daily CB history (close, conversion value, premium) for all bonds from Eastmoney."""
import os, json, time, requests, pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

DATA="data"; os.makedirs(f"{DATA}/em_daily", exist_ok=True)
URL="https://datacenter-web.eastmoney.com/api/data/get"
TOKEN="894050c76af8597a853f5b408b759f5d"
b=pd.read_csv(f"{DATA}/cb_basic.csv",dtype=str)
b["list_date"]=pd.to_datetime(b.list_date,format="%Y%m%d",errors="coerce")
u=b[(b.cb_type=="CB")&(b.list_date<="2026-12-31")]
codes=[(r.ts_code, r.ts_code[:6]) for r in u.itertuples()]
print("bonds",len(codes),flush=True)

def fetch(code):
    f=f"{DATA}/em_daily/{code}.json"
    if os.path.exists(f) and os.path.getsize(f)>10: return code, True
    params={"sty":"ALL","token":TOKEN,"st":"date","sr":"1","source":"WEB",
            "type":"RPTA_WEB_KZZ_LS","filter":f'(zcode="{code}")',"p":"1","ps":"8000"}
    for i in range(15):
        try:
            d=requests.get(URL,params=params,timeout=30).json()
            if d.get("code")==0:
                rows=(d.get("result") or {}).get("data") or []
                json.dump(rows,open(f,"w")); return code, True
        except Exception: pass
        time.sleep(0.4+0.2*i)
    return code, False

t0=time.time(); ok=fail=0
with ThreadPoolExecutor(max_workers=8) as ex:
    for i,fut in enumerate(as_completed([ex.submit(fetch,c) for _,c in codes]),1):
        _,good=fut.result(); ok+=good; fail+=not good
        if i%100==0: print(f"[{i}/{len(codes)}] ok={ok} fail={fail} {time.time()-t0:.0f}s",flush=True)
print("done",ok,fail,f"{time.time()-t0:.0f}s",flush=True)
