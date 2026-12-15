#!/usr/bin/env python3
"""Weekly signal generator — akshare data source (default).

Data sources (no API token needed):
  - bond_zh_cov          (Eastmoney): price, conversion premium, issue size, list date
  - bond_cb_redeem_jsl   (Jisilu):    maturity, redemption status, last trading day
  - bond_zh_hs_cov_daily (Sina):      4-week momentum

Usage:
  python3 weekly_signal.py [--n 5] [--max-price 140] [--min-mom -0.10]
                           [--min-maturity-days 365] [--include-st] [--all]
"""
import os, sys, json, argparse
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(os.path.dirname(HERE), "data_summary")
os.makedirs(OUTDIR, exist_ok=True)


def fetch_snapshot(momentum=True, verbose=True):
    import akshare as ak

    redeem = ak.bond_cb_redeem_jsl()
    cov = ak.bond_zh_cov()
    redeem = redeem.copy()
    cov = cov.copy()
    redeem["code"] = redeem["代码"].astype(str).str.zfill(6)
    cov["code"] = cov["债券代码"].astype(str).str.zfill(6)
    m = redeem.merge(
        cov[["code", "债券简称", "正股简称", "债现价", "转股溢价率", "转股价值",
             "发行规模", "上市时间", "信用评级", "转股价"]],
        on="code", how="left", suffixes=("", "_em"))

    # as-of date: latest Sina trading day of a few sample bonds
    asof = None
    if momentum:
        try:
            sample = m[m["债现价"].notna()]["code"].head(5)
            for c in sample:
                sym = ("sh" if c.startswith("11") else "sz") + c
                d = ak.bond_zh_hs_cov_daily(symbol=sym)
                if len(d):
                    asof = d["date"].iloc[-1]
                    break
        except Exception:
            pass
    momentum_asof = asof
    asof = pd.Timestamp.today().normalize()

    m["price"] = pd.to_numeric(m["债现价"], errors="coerce")
    m["premium"] = pd.to_numeric(m["转股溢价率"], errors="coerce")
    m["issue_size"] = pd.to_numeric(m["发行规模"], errors="coerce")
    m["maturity"] = pd.to_datetime(m["到期日"], errors="coerce")
    m["last_trade"] = pd.to_datetime(m["最后交易日"], errors="coerce")
    m["list_dt"] = pd.to_datetime(m["上市时间"], errors="coerce")
    m["days_to_mat"] = (m["maturity"] - asof).dt.days
    m["listed_days"] = (asof - m["list_dt"]).dt.days
    m["stk"] = m["正股简称"].fillna(m.get("正股简称_em", ""))
    m["is_st"] = m["stk"].astype(str).str.contains("ST")
    m["redeem"] = m["强赎状态"].astype(str).str.contains("已公告强赎")

    # 4-week momentum from Sina daily
    m["mom4"] = np.nan
    if momentum:
        cand = m[(m["price"] >= 80) & (m["price"] <= 160) & (m["premium"] > -50)
                 & (m["premium"] < 200)]
        vals = []
        for i, (_, x) in enumerate(cand.iterrows()):
            code = x["code"]
            sym = ("sh" if code.startswith("11") else "sz") + code
            mom = np.nan
            try:
                d = ak.bond_zh_hs_cov_daily(symbol=sym)
                d = d.tail(21)
                if len(d) >= 21:
                    mom = float(d["close"].iloc[-1] / d["close"].iloc[-21] - 1)
            except Exception:
                pass
            vals.append((code, mom))
            if verbose and i % 30 == 0:
                print("momentum %d/%d" % (i, len(cand)), flush=True)
        mm = dict(vals)
        m["mom4"] = m["code"].map(mm)
    m["asof"] = asof.strftime("%Y%m%d")
    m.attrs["momentum_asof"] = str(momentum_asof)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--max-price", type=float, default=140.0)
    ap.add_argument("--min-mom", type=float, default=-0.10)
    ap.add_argument("--min-maturity-days", type=int, default=365)
    ap.add_argument("--include-st", action="store_true")
    ap.add_argument("--no-momentum", action="store_true", help="skip Sina daily momentum fetch")
    ap.add_argument("--all", action="store_true", help="print all candidates")
    args = ap.parse_args()

    m = fetch_snapshot(momentum=not args.no_momentum)
    asof = m["asof"].iloc[0]

    ok = ((m["price"] >= 80) & (m["price"] <= args.max_price)
          & (m["premium"] > -50) & (m["premium"] < 200)
          & (m["issue_size"] >= 0.3) & (m["issue_size"] <= 5.0)
          & (m["listed_days"] >= 30)
          & (m["days_to_mat"] > args.min_maturity_days)
          & (~m["redeem"])
          & m["premium"].notna() & m["price"].notna())
    if not args.include_st:
        ok &= ~m["is_st"]
    if args.min_mom is not None:
        ok &= m["mom4"].isna() | (m["mom4"] >= args.min_mom)
    # avoid bonds whose last trading day is within ~10 trading days
    lt = m["last_trade"]
    ok &= lt.isna() | ((lt - pd.Timestamp(asof)).dt.days > 14)

    cand = m[ok].copy()
    cand["score"] = cand["price"] + cand["premium"] + cand["issue_size"]
    cand = cand.sort_values("score")
    target = cand.head(args.n).copy()

    # snapshot + signal history (for next week's buy/sell diff)
    snap_path = os.path.join(OUTDIR, "akshare_snapshot_%s.csv" % asof)
    m.drop(columns=["asof"]).to_csv(snap_path, index=False, encoding="utf-8-sig")
    prev_path = os.path.join(OUTDIR, "last_signal_akshare.json")
    prev = []
    if os.path.exists(prev_path):
        try:
            prev = json.load(open(prev_path)).get("codes", [])
        except Exception:
            prev = []
    codes = list(target["code"])
    buys = [c for c in codes if c not in prev]
    sells = [c for c in prev if c not in codes]

    print("\n数据源: akshare（东财列表 + 集思录强赎/到期 + 新浪日线动量）")
    print("信号日期: %s（实时快照）   动量截至: %s   持有数量: %d   合格标的: %d"
          % (asof, m.attrs.get("momentum_asof", "-"), args.n, len(cand)))
    print("%3s %-8s%-9s%-8s%8s%9s%10s%9s%9s" % ("#", "代码", "转债", "正股", "价格", "溢价率", "规模(亿)", "4周动量", "得分"))
    show = cand if args.all else target
    for i, r in enumerate(show.itertuples(), 1):
        mom = "—" if pd.isna(r.mom4) else "%.1f%%" % (r.mom4 * 100)
        print("%3d %-8s%-9s%-8s%8.2f%8.1f%%%10.2f%10s%9.1f"
              % (i, r.code, getattr(r, "债券简称", ""), getattr(r, "stk", ""), r.price,
                 r.premium, r.issue_size, mom, r.score))
    names = dict(zip(m["code"], m["债券简称"]))
    print("\n本周买入 (%d): %s" % (len(buys), "、".join("%s(%s)" % (names.get(c, c), c) for c in buys) or "无"))
    print("本周卖出 (%d): %s" % (len(sells), "、".join("%s(%s)" % (names.get(c, c), c) for c in sells) or "无"))
    print("\n等权仓位: 每只 %.1f%%" % (100.0 / max(1, len(target))))

    json.dump(dict(asof=asof, n=args.n, codes=codes,
                   names={c: names.get(c, c) for c in codes},
                   weights={c: 1.0 / len(codes) for c in codes} if codes else {}),
              open(prev_path, "w"), ensure_ascii=False, indent=1)
    print("saved", prev_path, "snapshot", snap_path)


if __name__ == "__main__":
    main()
