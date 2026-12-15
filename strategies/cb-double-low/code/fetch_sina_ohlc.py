#!/usr/bin/env python3
"""Fetch daily OHLC (Sina) for bonds ever held by the strategy, cache to pickle."""
import os, sys, time
import pandas as pd
import akshare as ak

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")

def main():
    codes = [l.strip() for l in open("/tmp/held_codes.txt") if l.strip()]
    rows = []
    t0 = time.time()
    for i, c in enumerate(codes):
        sym = ("sh" if c.endswith(".SH") else "sz") + c[:6]
        for k in range(4):
            try:
                df = ak.bond_zh_hs_cov_daily(symbol=sym)
                if df is None or df.empty:
                    break
                df = df.copy()
                df["ts_code"] = c
                rows.append(df)
                break
            except Exception:
                time.sleep(1 + k)
        if i % 20 == 0:
            print("%d/%d %.0fs" % (i, len(codes), time.time() - t0), flush=True)
        time.sleep(0.15)
    all_df = pd.concat(rows, ignore_index=True)
    all_df["date"] = pd.to_datetime(all_df["date"]).dt.strftime("%Y%m%d")
    all_df = all_df[["ts_code", "date", "open", "close", "high", "low", "volume"]]
    all_df.to_pickle(os.path.join(OUTDIR, "sina_ohlc.pkl"))
    print("saved", len(all_df), "rows", all_df.ts_code.nunique(), "bonds")

if __name__ == "__main__":
    main()
