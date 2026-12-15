#!/usr/bin/env python3
"""Fetch Monday open prices for realistic execution test (Tushare proxy)."""
import json, time, sys, os
import pandas as pd
import requests

URL = "http://tus.sxdata.top/tu_share/"
TOKEN = "b3bccdcde41a9c53ad597470ca2d7dd00d76d064c693a18e0909cd4e945dd77c"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "data_summary", "monday_open.json")


def api(trade_date):
    body = {"api_name": "cb_daily", "token": TOKEN,
            "params": {"trade_date": trade_date},
            "fields": "ts_code,trade_date,open,close"}
    for k in range(30):
        try:
            r = requests.post(URL, json=body, timeout=90)
            d = r.json()
            if d.get("code") == 0:
                return d.get("data") or {}
        except Exception:
            pass
        time.sleep(min(1 + 0.3 * k, 5))
    return None


def main():
    pkg = os.path.dirname(HERE)
    wk = pd.read_pickle(os.path.join(pkg, "data_summary", "lab_panel.pkl"))
    fri = sorted(wk["trade_date"].unique())
    cal = pd.read_csv(os.path.join(pkg, "data", "trade_cal.csv"), dtype={"cal_date": str})
    cal = cal[cal["is_open"] == 1]["cal_date"].tolist()
    cal = sorted(cal)
    pos = {d: i for i, d in enumerate(cal)}
    exec_dates = []
    for d in fri:
        if d not in pos:
            continue
        j = pos[d] + 1
        if j < len(cal):
            exec_dates.append(cal[j])
    exec_dates = sorted(set(exec_dates))
    print("exec dates", len(exec_dates), exec_dates[:3], exec_dates[-3:], flush=True)

    out = {}
    t0 = time.time()
    for i, d in enumerate(exec_dates):
        data = api(d)
        if not data or not data.get("items"):
            print("skip", d, flush=True)
            continue
        df = pd.DataFrame(data["items"], columns=data["fields"])
        df["open"] = pd.to_numeric(df["open"], errors="coerce")
        out[d] = dict(zip(df["ts_code"], df["open"]))
        if i % 25 == 0:
            print("%d/%d %.0fs" % (i, len(exec_dates), time.time() - t0), flush=True)
        time.sleep(0.45)
    json.dump(out, open(OUT, "w"))
    print("saved", OUT, len(out), "dates")


if __name__ == "__main__":
    main()
