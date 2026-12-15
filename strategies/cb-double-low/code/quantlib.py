"""Convertible-bond double-low strategy: data loading + backtest engine."""
import os, json, glob
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
if not os.path.isdir(DATA):
    _alt = os.path.join(os.path.dirname(HERE), "data")
    if os.path.isdir(_alt):
        DATA = _alt

def load_panel():
    files = sorted(glob.glob(os.path.join(DATA, "cb_*.json")))
    frames = []
    for f in files:
        d = os.path.basename(f)[3:11]
        with open(f) as fh:
            obj = json.load(fh)
        if not obj.get("items"):
            continue
        df = pd.DataFrame(obj["items"], columns=obj["fields"])
        df["trade_date"] = d
        frames.append(df)
    p = pd.concat(frames, ignore_index=True)
    for c in ["open", "high", "low", "close", "pre_close", "pct_chg", "vol", "amount",
              "cb_value", "cb_over_rate"]:
        if c in p:
            p[c] = pd.to_numeric(p[c], errors="coerce")
        else:
            p[c] = np.nan
    # vendor quotes prices per 100 yuan of face value, same as exchange convention
    for c in ["open", "high", "low", "close", "pre_close", "cb_value"]:
        p.loc[p[c] <= 0, c] = np.nan
    p["premium"] = p["cb_over_rate"]          # already in percentage points
    p["score"] = p["close"] + p["premium"]
    p["trade_date"] = p["trade_date"].astype(str)

    # optional 2015-2017 extension (Eastmoney value history)
    ext = os.path.join(DATA, "em_panel.csv")
    if os.path.exists(ext):
        e = pd.read_csv(ext, dtype={"ts_code": str, "trade_date": str})
        e["trade_date"] = e["trade_date"].astype(str)
        p = pd.concat([e, p], ignore_index=True)
        p = p.drop_duplicates(subset=["ts_code", "trade_date"], keep="last")
        p = p.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)
    return p

def load_basic():
    b = pd.read_csv(os.path.join(DATA, "cb_basic.csv"), dtype={"ts_code": str, "list_date": str,
                                                               "delist_date": str, "conv_start_date": str,
                                                               "maturity_date": str})
    b["issue_size"] = pd.to_numeric(b["issue_size"], errors="coerce") / 1e8   # 亿元
    return b

def load_index():
    idx = pd.read_csv(os.path.join(DATA, "idx_000832.csv"), dtype={"trade_date": str})
    ext = os.path.join(DATA, "idx_1517.csv")
    if os.path.exists(ext):
        e = pd.read_csv(ext, dtype={"trade_date": str})
        idx = pd.concat([e[["trade_date", "close"]], idx[["trade_date", "close"]]], ignore_index=True)
        idx = idx.drop_duplicates("trade_date", keep="last")
    idx["close"] = pd.to_numeric(idx["close"], errors="coerce")
    return idx.sort_values("trade_date").set_index("trade_date")["close"]

def load_calls():
    c = pd.read_csv(os.path.join(DATA, "cb_call.csv"), dtype=str)
    return c

def build_universe(panel, basic, dates, calls=None):
    """Attach metadata and a redemption veto flag."""
    meta = basic.set_index("ts_code")[["bond_short_name", "list_date", "delist_date",
                                       "issue_size", "conv_price", "conv_start_date", "cb_type"]]
    df = panel.merge(meta, left_on="ts_code", right_index=True, how="left")
    df = df[df["cb_type"].fillna("CB") != "EB"].copy()
    if calls is not None and len(calls):
        c = calls[calls["is_call"].isin(["公告实施强赎", "公告到期赎回"])].copy()
        c["ann_dt"] = pd.to_datetime(c["ann_date"], format="%Y%m%d", errors="coerce")
        first = c.groupby("ts_code")["ann_dt"].min()
        df["redeem_dt"] = df["ts_code"].map(first)
    df["list_dt"] = pd.to_datetime(df["list_date"], format="%Y%m%d", errors="coerce")
    df["delist_dt"] = pd.to_datetime(df["delist_date"], format="%Y%m%d", errors="coerce")
    df["conv_start_dt"] = pd.to_datetime(df["conv_start_date"], format="%Y%m%d", errors="coerce")
    df["trade_dt"] = pd.to_datetime(df["trade_date"], format="%Y%m%d", errors="coerce")
    df["listed_days"] = (df["trade_dt"] - df["list_dt"]).dt.days
    return df

def eligible(df, rules):
    d = df
    m = (d["close"] >= rules["min_price"]) & (d["close"] <= rules["max_price"])
    _lo = rules.get("min_prem", -50); _hi = rules.get("max_prem", 200)
    m &= d["premium"].notna() & (d["premium"] > _lo) & (d["premium"] < _hi)
    m &= d["cb_value"] > 0
    m &= d["listed_days"] >= rules["min_listed_days"]
    m &= d["issue_size"].fillna(0) >= rules["min_size"]
    if rules.get("max_size"):
        m &= d["issue_size"].fillna(1e9) <= rules["max_size"]
    # avoid holding into a known redemption / delisting window
    if "delist_dt" in d:
        m &= d["delist_dt"].isna() | ((d["delist_dt"] - d["trade_dt"]).dt.days > rules["delist_buffer"])
    if "redeem_dt" in d:
        m &= d["redeem_dt"].isna() | (d["trade_dt"] < d["redeem_dt"])
    if rules.get("min_mom") is not None and "mom4" in d:
        m &= d["mom4"].isna() | (d["mom4"] >= rules["min_mom"])
    if rules.get("price_score"):
        d = d  # score column already overridden by caller
    return m

def select_weights(snap, rules, held=None):
    snap = snap[eligible(snap, rules)].copy()
    if snap.empty:
        return {}
    snap = snap.sort_values("score")
    n = int(rules["n_hold"])
    buffer = float(rules.get("buffer", 0))
    if buffer > 0 and held:
        score_map = dict(zip(snap["ts_code"], snap["score"]))
        cutoff = snap["score"].iloc[min(n, len(snap)) - 1]
        keep = [c for c in held if c in score_map and score_map[c] <= cutoff + buffer]
        keep = sorted(keep, key=lambda c: score_map[c])[:n]
        rest = snap[~snap["ts_code"].isin(keep)].head(max(0, n - len(keep)))
        codes = keep + list(rest["ts_code"])
    else:
        skip = int(rules.get("skip", 0))
        codes = list(snap["ts_code"].iloc[skip: skip + n])
    if not codes:
        return {}
    w = 1.0 / len(codes)
    return {c: w for c in codes}

def backtest(panel, basic, dates, rules, cost=0.001, lag=1, index=None):
    """Weekly rebalance. Signal on date t uses data <= t; with lag=1 the target
    selected on t is executed at the close of t+1 (no same-bar look-ahead)."""
    by_date = {d: g for d, g in panel.groupby("trade_date")}
    px = panel.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last")
    px = px.reindex(dates)
    rets = px.pct_change().shift(-1)             # return from t to t+1

    nav = {dates[lag]: 1.0}
    prev_w, prev_ret = {}, {}
    hold_log = []
    net = 1.0
    every = int(rules.get("rebalance_every", 1))
    for i in range(lag, len(dates) - 1):
        sig_date = dates[i - lag]
        snap = by_date.get(sig_date)
        drift = {}
        if prev_w:
            denom = sum(w * (1 + prev_ret.get(k, 0.0)) for k, w in prev_w.items()) or 1.0
            drift = {k: w * (1 + prev_ret.get(k, 0.0)) / denom for k, w in prev_w.items()}
        if snap is not None and (i % every == 0):
            target = select_weights(snap, rules, held=list(drift.keys()))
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
        hold_log.append((dates[i], list(target.keys()), turnover, cost_t))
        prev_w, prev_ret = target, r_t
    nav = pd.Series(nav).sort_index()
    nav.index.name = "trade_date"
    return nav, hold_log

def perf(nav, freq=52, rf=0.02):
    r = nav.pct_change().dropna()
    if len(r) < 2:
        return {}
    years = len(r) / freq
    cagr = nav.iloc[-1] ** (1 / years) - 1 if nav.iloc[-1] > 0 else np.nan
    vol = r.std() * np.sqrt(freq)
    dd = nav / nav.cummax() - 1
    mdd = dd.min()
    sharpe = (cagr - rf) / vol if vol > 0 else np.nan
    calmar = cagr / abs(mdd) if mdd < 0 else np.nan
    win = (r > 0).mean()
    return dict(total=nav.iloc[-1] - 1, cagr=cagr, vol=vol, mdd=mdd, sharpe=sharpe,
                calmar=calmar, win=win, n=len(r), years=years)

def yearly_returns(nav):
    r = nav.pct_change().dropna()
    return (1 + r).groupby(r.index.str[:4]).prod() - 1

def drawdown(nav):
    return nav / nav.cummax() - 1
