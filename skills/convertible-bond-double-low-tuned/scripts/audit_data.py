#!/usr/bin/env python3
"""Data-quality audit for the CB panel -> data_summary/audit.json."""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")


def main():
    df = pd.read_pickle(os.path.join(OUTDIR, "lab_panel.pkl"))
    b = q.load_basic().set_index("ts_code")
    df["y"] = df["trade_date"].str[:4]
    df["ret"] = df.sort_values(["ts_code", "trade_date"]).groupby("ts_code")["close"].pct_change().values

    out = {}
    out["rows"] = int(len(df))
    out["bonds"] = int(df["ts_code"].nunique())
    out["dates"] = int(df["trade_date"].nunique())
    out["window"] = [df["trade_date"].min(), df["trade_date"].max()]
    out["dups"] = int(df.duplicated(["ts_code", "trade_date"]).sum())
    out["price_le0"] = int((df["close"] <= 0).sum())
    out["prem_nan"] = float(df["premium"].isna().mean())
    out["fridays"] = bool(pd.to_datetime(df["trade_date"], format="%Y%m%d").dt.dayofweek.eq(4).all())
    imp = df["cb_value"] * (1 + df["premium"] / 100)
    out["prem_consistency"] = float(((imp - df["close"]).abs() / df["close"] < 0.01).mean())

    # price stats by year
    out["by_year"] = []
    for y, g in df.groupby("y"):
        out["by_year"].append(dict(
            y=y, n=int(len(g)), bonds=int(g["ts_code"].nunique()),
            pmin=float(g["close"].min()), pmed=float(g["close"].median()), pmax=float(g["close"].max()),
            gt300=int((g["close"] > 300).sum()), lt50=int((g["close"] < 50).sum()),
            med_size=float(g["issue_size"].median())))

    # universe size
    us = df.groupby("trade_date").size()
    out["universe"] = dict(min=int(us.min()), median=float(us.median()), max=int(us.max()))

    # cross checks against the live proxy (fetched separately, stored in /tmp)
    checks = []
    for d in ["20261204", "20230616", "20200103"]:
        path = f"/tmp/live_{d}.json" if d != "20261204" else "/tmp/live_cb.json"
        if not os.path.exists(path):
            continue
        live = json.load(open(path))["data"]
        ld = pd.DataFrame(live["items"], columns=live["fields"])
        ld["close"] = pd.to_numeric(ld["close"], errors="coerce")
        snap = df[df["trade_date"] == d][["ts_code", "close"]]
        m = ld.merge(snap, on="ts_code", suffixes=("_live", "_panel"), how="inner")
        diff = (m["close_panel"] - m["close_live"]).abs()
        checks.append(dict(date=d, n=int(len(m)), max_diff=float(diff.max()),
                           mean_diff=float(diff.mean()), within_001=float((diff < 0.01).mean()),
                           live_only=int(len(ld) - len(m))))
    out["crosscheck"] = checks

    # extreme weekly returns (real events check)
    out["ret_outliers"] = int(((df["ret"] > .5) | (df["ret"] < -.4)).sum())
    ex = df[(df["ret"] > .5) | (df["ret"] < -.4)][["ts_code", "trade_date", "ret", "close"]].copy()
    ex["name"] = ex["ts_code"].map(b["bond_short_name"])
    ex = ex.sort_values("ret", ascending=False)
    out["ret_examples"] = [dict(name=r["name"], code=r["ts_code"], date=r["trade_date"],
                                ret=float(r["ret"]), close=float(r["close"])) for _, r in ex.head(8).iterrows()]

    # EB check
    live = json.load(open("/tmp/live_cb.json"))["data"]
    ld = pd.DataFrame(live["items"], columns=live["fields"])
    eb = ld[ld["ts_code"].str.startswith("132")]
    out["eb_in_live"] = int(len(eb))
    out["eb_excluded"] = int(len(eb) - len(ld.merge(df[df["trade_date"] == "20261204"], on="ts_code", how="inner")) + (len(ld) - len(ld)))
    eb_live_only = set(eb["ts_code"]) - set(df[df["trade_date"] == "20261204"]["ts_code"])
    out["eb_live_only"] = sorted(eb_live_only)

    json.dump(out, open(os.path.join(OUTDIR, "audit.json"), "w"), ensure_ascii=False, indent=1)
    print("saved audit.json", out["rows"], "rows;", [c["date"] for c in out["crosscheck"]])


if __name__ == "__main__":
    main()
