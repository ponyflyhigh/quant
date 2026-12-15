import os, json, time, requests, pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
DATA="data"; os.makedirs(f"{DATA}/detail",exist_ok=True)
URL="https://datacenter-web.eastmoney.com/api/data/v1/get"
params_base={"reportName":"RPT_BOND_CB_LIST","columns":"ALL","quoteType":"0","source":"WEB","client":"WEB"}
b=pd.read_csv(f"{DATA}/cb_basic.csv",dtype=str)
codes=[c for c in b.ts_code if c[:2] in ("11","12","13")]
print("codes",len(codes))
def fetch(code):
    f=f"{DATA}/detail/{code}.json"
    if os.path.exists(f) and os.path.getsize(f)>10: return code,True
    p={**params_base,"filter":f'(SECURITY_CODE="{code[:6]}")'}
    for i in range(12):
        try:
            d=requests.get(URL,params=p,timeout=30).json()
            if d.get("code")==0:
                rows=(d.get("result") or {}).get("data") or []
                json.dump(rows,open(f,"w")); return code,True
        except Exception: pass
        time.sleep(0.5+0.2*i)
    return code,False
t0=time.time(); ok=fail=0
with ThreadPoolExecutor(max_workers=8) as ex:
    for i,fut in enumerate(as_completed([ex.submit(fetch,c) for c in codes]),1):
        _,g=fut.result(); ok+=g; fail+=not g
        if i%200==0: print(i,ok,fail,f"{time.time()-t0:.0f}s",flush=True)
print("done",ok,fail,f"{time.time()-t0:.0f}s")
