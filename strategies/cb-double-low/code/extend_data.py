"""Extend the cached dataset back to 2015 and refresh the benchmark index."""
import os, json, time, requests, pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

URL = "http://tus.sxdata.top/tu_share/"
TOKEN = "b3bccdcde41a9c53ad597470ca2d7dd00d76d064c693a18e0909cd4e945dd77c"
DATA = "data"
CB_FIELDS = "ts_code,trade_date,open,high,low,close,pre_close,pct_chg,vol,amount,cb_value,cb_over_rate"

def api(name, params, fields="", retries=50):
    body = {"api_name": name, "token": TOKEN, "params": params, "fields": fields}
    for i in range(retries):
        try:
            d = requests.post(URL, json=body, timeout=120).json()
            if d.get("code") == 0:
                return d.get("data") or {}
        except Exception:
            pass
        time.sleep(min(0.4 + 0.15 * i, 4))
    return None

# calendar 2015+
d = api("trade_cal", {"exchange": "SSE", "start_date": "20141201", "end_date": "20261231"},
        "cal_date,is_open")
cal = pd.DataFrame(d["items"], columns=d["fields"]).sort_values("cal_date")
cal.to_csv(os.path.join(DATA, "trade_cal.csv"), index=False)
open_days = cal[cal["is_open"].astype(int) == 1]["cal_date"].tolist()
fridays = [x for x in open_days if 20150101 <= int(x) <= 20171231 and pd.Timestamp(x).weekday() == 4]
# first available date in 2015
fridays = [x for x in fridays if x >= "20150105"]
todo = [x for x in fridays if not os.path.exists(os.path.join(DATA, f"cb_{x}.json"))]
print("new dates", len(todo), flush=True)

def job(dt):
    f = os.path.join(DATA, f"cb_{dt}.json")
    if os.path.exists(f):
        return dt, True
    data = api("cb_daily", {"trade_date": dt}, CB_FIELDS)
    if data is None:
        return dt, False
    json.dump(data, open(f, "w"))
    return dt, True

t0 = time.time(); ok = fail = 0
with ThreadPoolExecutor(max_workers=6) as ex:
    for i, fut in enumerate(as_completed([ex.submit(job, x) for x in todo]), 1):
        _, good = fut.result(); ok += good; fail += (not good)
        if i % 20 == 0:
            print(f"[{i}/{len(todo)}] ok={ok} fail={fail} {time.time()-t0:.0f}s", flush=True)
print("done", ok, fail, f"{time.time()-t0:.0f}s", flush=True)

# index from 2015
d = api("index_daily", {"ts_code": "000832.CSI", "start_date": "20150101", "end_date": "20261231"},
        "ts_code,trade_date,close,open,high,low,vol,amount")
if d:
    pd.DataFrame(d["items"], columns=d["fields"]).to_csv(os.path.join(DATA, "idx_000832.csv"), index=False)
    print("index rows", len(d["items"]), flush=True)
