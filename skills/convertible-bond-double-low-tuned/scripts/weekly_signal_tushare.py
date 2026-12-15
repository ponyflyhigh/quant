"""Weekly signal generator (Tushare-compatible proxy cache version).

Usage:  python3 weekly_signal_tushare.py [--n 5]
Reads the local cache in ./data; kept for historical reproduction.
The default signal script is now weekly_signal.py (akshare based).
"""
import sys, argparse
import pandas as pd
import quantlib as q

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--max-price", type=float, default=140.0,
                    help="价格上限（调优后推荐 140；原基准 150）")
    ap.add_argument("--min-mom", type=float, default=-0.10,
                    help="4 周动量下限（默认 -0.10）")
    ap.add_argument("--min-maturity-days", type=int, default=365,
                    help="剩余期限下限，天（默认 365；0 表示不过滤）")
    ap.add_argument("--include-st", action="store_true",
                    help="默认剔除正股为 ST/*ST 的转债；加此参数则保留")
    ap.add_argument("--date", type=str, default=None, help="signal date YYYYMMDD (default: latest)")
    args = ap.parse_args()

    p = q.load_panel(); b = q.load_basic(); c = q.load_calls()
    dates = sorted(p["trade_date"].unique())
    df = q.build_universe(p, b, dates, c)
    px = df.pivot_table(index="trade_date", columns="ts_code", values="close", aggfunc="last").reindex(dates)
    df["mom4"] = px.pct_change(4).stack().reindex(df.set_index(["trade_date", "ts_code"]).index).values
    df["score"] = df["close"] + df["premium"] + 1.0 * df["issue_size"]

    rules = dict(n_hold=args.n, min_price=80, max_price=args.max_price, min_listed_days=30,
                 min_size=0.3, delist_buffer=10, max_size=5.0, min_mom=args.min_mom)
    mat = b.set_index("ts_code")["maturity_date"]
    stk = b.set_index("ts_code")["stk_short_name"]
    def select(date, n=None):
        snap = df[df.trade_date == date].copy()
        m = q.eligible(snap, rules)
        if not args.include_st:
            m &= ~snap["ts_code"].map(stk).fillna("").astype(str).str.contains("ST")
        if args.min_maturity_days > 0:
            md = pd.to_datetime(snap["ts_code"].map(mat), format="%Y%m%d", errors="coerce")
            td = pd.to_datetime(snap["trade_date"], format="%Y%m%d", errors="coerce")
            m &= (md - td).dt.days > args.min_maturity_days
        return snap[m].sort_values("score").copy()

    d = args.date or dates[-1]
    elig = select(d)
    target = elig.head(args.n)
    # previous week's holdings = same rules applied to the previous snapshot
    prev_date = dates[dates.index(d) - 1] if d in dates and dates.index(d) > 0 else None
    prev = set(select(prev_date).head(args.n)["ts_code"]) if prev_date else set()
    target_codes = list(target["ts_code"])
    buys = [x for x in target_codes if x not in prev]
    sells = [x for x in prev if x not in target_codes]
    names = b.set_index("ts_code")["bond_short_name"].to_dict()

    print(f"\n信号日期: {d}   持有数量: {args.n}   合格标的: {len(elig)}")
    print(f"{'#':>3} {'代码':<11}{'名称':<8}{'价格':>7}{'溢价率':>8}{'规模(亿)':>9}{'4周动量':>9}{'得分':>8}")
    for i, r in enumerate(target.itertuples(), 1):
        print(f"{i:>3} {r.ts_code:<11}{r.bond_short_name:<8}{r.close:>7.2f}{r.premium:>7.1f}%"
              f"{r.issue_size:>9.2f}{r.mom4*100:>8.1f}%{r.score:>8.1f}")

    print(f"\n本周买入 ({len(buys)}): ", "、".join(f"{names.get(x,x)}({x})" for x in buys) or "无")
    print(f"本周卖出 ({len(sells)}): ", "、".join(f"{names.get(x,x)}({x})" for x in sells) or "无")
    w = 1.0 / len(target)
    print(f"\n等权仓位: 每只 {w*100:.1f}%")
    print("执行: 周五收盘前按清单调仓；成交价偏离目标价 1% 以上可放弃该券。")

if __name__ == "__main__":
    main()
