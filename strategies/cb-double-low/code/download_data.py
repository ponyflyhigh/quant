"""Download convertible-bond market data from the Tushare-compatible proxy."""
import json, os, time, sys, threading
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

URL = "http://tus.sxdata.top/tu_share/"
TOKEN = "b3bccdcde41a9c53ad597470ca2d7dd00d76d064c693a18e0909cd4e945dd77c"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
if not os.path.isdir(DATA):
    _alt = os.path.join(os.path.dirname(HERE), "data")
    if os.path.isdir(_alt):
        DATA = _alt
os.makedirs(DATA, exist_ok=True)
_tls = threading.local()

def session():
    s = getattr(_tls, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
        _tls.s = s
    return s

def api(api_name, params=None, fields="", retries=40):
    body = {"api_name": api_name, "token": TOKEN, "params": params or {}, "fields": fields}
    last = None
    for i in range(retries):
        try:
            r = session().post(URL, data=json.dumps(body), timeout=180)
            d = r.json()
            if d.get("code") == 0:
                return d.get("data") or {}
            last = d
        except Exception as e:
            last = e
        time.sleep(min(0.5 + 0.15 * i, 4))
    print(f"[FAIL] {api_name} {params} -> {last}", flush=True)
    return None

def as_df(data):
    import pandas as pd
    if not data or not data.get("items"):
        return pd.DataFrame(columns=data.get("fields") if data else [])
    return pd.DataFrame(data["items"], columns=data["fields"])

def fetch_ref():
    print("[ref] trade_cal", flush=True)
    cal = as_df(api("trade_cal", {"exchange": "SSE", "start_date": "20171201", "end_date": "20261231"},
                    "cal_date,is_open"))
    cal = cal.sort_values("cal_date").reset_index(drop=True)
    cal.to_csv(os.path.join(DATA, "trade_cal.csv"), index=False)

    print("[ref] cb_basic", flush=True)
    basic = as_df(api("cb_basic", {}, "ts_code,bond_short_name,stk_code,stk_short_name,list_date,delist_date,"
                                        "issue_size,remain_size,conv_price,first_conv_price,conv_start_date,"
                                        "maturity_date,par,issue_price,rate_clause"))
    basic.to_csv(os.path.join(DATA, "cb_basic.csv"), index=False, encoding="utf-8-sig")

    print("[ref] cb_call", flush=True)
    call = as_df(api("cb_call", {}, ""))
    call.to_csv(os.path.join(DATA, "cb_call.csv"), index=False, encoding="utf-8-sig")

    print("[ref] cb_price_chg", flush=True)
    chg = as_df(api("cb_price_chg", {}, ""))
    chg.to_csv(os.path.join(DATA, "cb_price_chg.csv"), index=False, encoding="utf-8-sig")

    print("[ref] index_daily 000832.CSI", flush=True)
    idx = as_df(api("index_daily", {"ts_code": "000832.CSI", "start_date": "20180101", "end_date": "20261231"},
                    "ts_code,trade_date,close,open,high,low,vol,amount"))
    idx.to_csv(os.path.join(DATA, "idx_000832.csv"), index=False)
    print("[ref] done", flush=True)
    return cal

def main():
    if "--ref" in sys.argv or not os.path.exists(os.path.join(DATA, "trade_cal.csv")):
        cal = fetch_ref()
    else:
        import pandas as pd
        cal = pd.read_csv(os.path.join(DATA, "trade_cal.csv"), dtype=str)

    open_days = cal[cal["is_open"].astype(int) == 1]["cal_date"].tolist()
    import pandas as pd
    fridays = [d for d in open_days if 20180101 <= int(d) <= 20261208 and pd.Timestamp(d).weekday() == 4]
    if "20261208" in open_days and "20261208" not in fridays:
        fridays.append("20261208")
    fridays = sorted(set(fridays))
    print(f"[plan] {len(fridays)} dates", flush=True)

    CB_FIELDS = "ts_code,trade_date,open,high,low,close,pre_close,pct_chg,vol,amount,cb_value,cb_over_rate"

    def job(d):
        cb_f = os.path.join(DATA, f"cb_{d}.json")
        if not os.path.exists(cb_f):
            data = api("cb_daily", {"trade_date": d}, CB_FIELDS)
            if data is None:
                return d, False
            with open(cb_f, "w") as f:
                json.dump(data, f)
        return d, True

    todo = [d for d in fridays if not os.path.exists(os.path.join(DATA, f"cb_{d}.json"))]
    print(f"[plan] todo {len(todo)}", flush=True)
    t0 = time.time()
    ok = fail = 0
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "8"))) as ex:
        futs = {ex.submit(job, d): d for d in todo}
        for i, fut in enumerate(as_completed(futs), 1):
            d, good = fut.result()
            ok += good; fail += (not good)
            if i % 20 == 0 or not good:
                el = time.time() - t0
                print(f"[{i}/{len(todo)}] ok={ok} fail={fail} elapsed={el/60:.1f}min eta={el/i*(len(todo)-i)/60:.1f}min", flush=True)
    print(f"[done] ok={ok} fail={fail} total={(time.time()-t0)/60:.1f}min", flush=True)

if __name__ == "__main__":
    main()
