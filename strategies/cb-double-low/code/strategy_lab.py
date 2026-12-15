#!/usr/bin/env python3
"""Strategy lab: test CB strategy variants on the cached weekly panel.

Reuses quantlib for data loading / universe / eligibility, adds factors
(momentum, volatility, liquidity, YTM, rating, RSRS) and a generic weekly
backtest engine with pluggable selection.

Usage: python3 code/strategy_lab.py
Outputs: data_summary/lab_results.json
"""
import os, sys, json, glob, re
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q

DATA = q.DATA
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_summary")
START = "20180101"

BASE_RULES = dict(min_price=80, max_price=150, min_prem=-50, max_prem=200,
                  min_listed_days=30, min_size=0.3, max_size=5.0,
                  delist_buffer=10, min_mom=None, n_hold=10)

RATING_SCORE = {"AAA": 5.0, "AA+": 4.5, "AA": 4.0, "AA-": 3.5,
                "A+": 3.0, "A": 2.5, "A-": 2.0, "BBB+": 1.5, "BBB": 1.0}


# ---------------------------------------------------------------- metadata
def load_meta():
    basic = q.load_basic()
    meta = basic.set_index("ts_code")[["issue_size", "remain_size", "maturity_date",
                                       "rate_clause", "conv_price", "cb_type"]].copy()
    meta["remain_size"] = pd.to_numeric(meta["remain_size"], errors="coerce") / 1e8
    meta["maturity_date"] = meta["maturity_date"].astype(str)

    rating, redeem = {}, {}
    for f in glob.glob(os.path.join(DATA, "detail", "*.json")):
        try:
            d = json.load(open(f))[0]
        except Exception:
            continue
        code = d.get("SECUCODE") or ""
        if code:
            rating[code] = RATING_SCORE.get(str(d.get("RATING") or "").strip(), np.nan)
        clause = (d.get("REDEEM_CLAUSE") or "") + (d.get("INTEREST_RATE_EXPLAIN") or "")
        m = re.search(r"面值的?(\d{2,3})(?:\.\d+)?%", clause) or re.search(r"(\d{2,3})元", clause)
        if m:
            v = float(m.group(1))
            if 95 <= v <= 130:
                redeem[code] = v
    meta["rating"] = pd.Series(rating)
    meta["redeem_price"] = pd.Series(redeem)

    def parse_schedule(txt):
        out = []
        if not isinstance(txt, str):
            return out
        for p in txt.split(";"):
            m = re.search(r"(\d{8})-(\d{8}),票面利率:([\d.]+)%", p)
            if m:
                out.append((m.group(2), float(m.group(3)) / 100.0))
        return out

    meta["coupons"] = meta["rate_clause"].map(parse_schedule)
    return meta


def ytm_of(price, date, coupons, maturity, redeem_price):
    """Approximate YTM: annual coupons at period ends, redemption at maturity."""
    if not (price > 0) or not coupons:
        return np.nan
    t = pd.to_datetime(str(date), format="%Y%m%d", errors="coerce")
    mat = pd.to_datetime(maturity, format="%Y%m%d", errors="coerce")
    if pd.isna(t) or pd.isna(mat) or mat <= t:
        return np.nan
    flows = []
    for d, r in coupons:
        dd = pd.to_datetime(d, format="%Y%m%d", errors="coerce")
        if pd.isna(dd) or dd <= t:
            continue
        if (mat - dd).days < 15:     # final coupon is inside the redemption price
            continue
        flows.append(((dd - t).days / 365.25, 100.0 * r))
    flows.append(((mat - t).days / 365.25, redeem_price))   # redemption includes final coupon
    if max(x[0] for x in flows) < 0:
        return np.nan

    def pv(y):
        return sum(a / (1 + y) ** tt for tt, a in flows)

    lo, hi = -0.9, 2.0
    if pv(lo) < price or pv(hi) > price:
        return np.nan
    for _ in range(60):
        mid = (lo + hi) / 2
        if pv(mid) > price:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ---------------------------------------------------------------- factors
def build_panel(meta):
    p = q.load_panel()
    p = p[p["trade_date"] >= START].copy()
    p = p.sort_values(["ts_code", "trade_date"])
    g = p.groupby("ts_code")
    p["ret1"] = g["close"].pct_change()
    p["mom4"] = g["close"].pct_change(4)
    p["stk_ret1"] = g["cb_value"].pct_change()
    p["stk_mom4"] = g["cb_value"].pct_change(4)
    p["vol8"] = g["ret1"].rolling(8).std().reset_index(level=0, drop=True)
    p["amt4"] = g["amount"].rolling(4).mean().reset_index(level=0, drop=True)

    p = p.merge(meta[["rating", "redeem_price", "remain_size"]], left_on="ts_code",
                right_index=True, how="left")
    return p


def add_ytm(df, meta):
    m = meta
    cache = {}
    vals = []
    for code, date, price in zip(df["ts_code"], df["trade_date"], df["close"]):
        key = (code, date)
        v = cache.get(key)
        if v is None:
            row = m.loc[code] if code in m.index else None
            coupons = row["coupons"] if row is not None else None
            mat = row["maturity_date"] if row is not None else None
            rp = row["redeem_price"] if row is not None and not pd.isna(row["redeem_price"]) else 105.0
            v = ytm_of(price, date, coupons, mat, rp)
            cache[key] = v
        vals.append(v)
    return pd.Series(vals, index=df.index)


# RSRS timing on the CB index (daily OHLC)
def rsrs_signal(index_df, n=18, m=600, thresh=0.7):
    d = index_df.copy()
    d["trade_date"] = d["trade_date"].astype(str)
    d = d.sort_values("trade_date")
    hi, lo = d["high"].astype(float).values, d["low"].astype(float).values
    slope = np.full(len(d), np.nan)
    r2 = np.full(len(d), np.nan)
    for i in range(n - 1, len(d)):
        x, y = lo[i - n + 1:i + 1], hi[i - n + 1:i + 1]
        if np.std(x) == 0:
            continue
        b, a = np.polyfit(x, y, 1)
        slope[i] = b
        pred = a + b * x
        ss_tot = ((y - y.mean()) ** 2).sum()
        r2[i] = 1 - ((y - pred) ** 2).sum() / ss_tot if ss_tot > 0 else np.nan
    s = pd.Series(slope)
    z = (s - s.rolling(m, min_periods=60).mean()) / s.rolling(m, min_periods=60).std()
    score = (z * r2).clip(-5, 5)
    sig = (score.rolling(12, min_periods=1).mean() > thresh)
    d["rsrs"] = score.values
    d["rsrs_on"] = sig.values
    return d.set_index("trade_date")[["rsrs", "rsrs_on"]]


# ---------------------------------------------------------------- engine
def run(panel, basic, dates, selector, cost=0.001, lag=0, every=1):
    """Generic weekly backtest. selector(snapshot, rules) -> list of codes."""
    by_date = {d: g for d, g in panel.groupby("trade_date")}
    px = panel.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    rets = px.pct_change().shift(-1)

    nav = {dates[lag]: 1.0}
    net = 1.0
    prev_w, prev_ret = {}, {}
    for i in range(lag, len(dates) - 1):
        snap = by_date.get(dates[i - lag])
        drift = {}
        if prev_w:
            denom = sum(w * (1 + prev_ret.get(k, 0.0)) for k, w in prev_w.items()) or 1.0
            drift = {k: w * (1 + prev_ret.get(k, 0.0)) / denom for k, w in prev_w.items()}
        if snap is not None and (i % every == 0):
            target = selector(dates[i - lag], snap, drift)
        else:
            target = drift
        keys = set(target) | set(drift)
        turnover = sum(abs(target.get(k, 0.0) - drift.get(k, 0.0)) for k in keys)
        cost_t = turnover * cost
        r_t = {}
        for k in target:
            v = rets.loc[dates[i], k] if k in rets.columns else np.nan
            r_t[k] = 0.0 if pd.isna(v) else float(v)
        port_r = sum(w * r_t[k] for k, w in target.items()) - cost_t
        net *= (1 + port_r)
        nav[dates[i + 1]] = net
        prev_w, prev_ret = target, r_t
    return pd.Series(nav).sort_index()


def equal_w(codes):
    codes = list(codes)
    return {c: 1.0 / len(codes) for c in codes} if codes else {}


def make_selector(score_fn, rules, extra_mask=None, timing=None):
    """score_fn(df) -> Series; rules dict; optional extra filter and timing."""
    def sel(date, snap, drift):
        if timing is not None and not timing(date):
            return {}
        d = snap.copy()
        mask = q.eligible(d, rules)
        if extra_mask is not None:
            mask = mask & extra_mask(d)
        d = d[mask]
        if d.empty:
            return {}
        d = d.assign(score=score_fn(d))
        d = d[d["score"].notna()]
        if d.empty:
            return {}
        n = int(rules["n_hold"])
        codes = list(d.sort_values("score")["ts_code"].head(n))
        return equal_w(codes)
    return sel
