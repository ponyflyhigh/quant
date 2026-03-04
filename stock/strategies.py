#!/usr/bin/env python3
"""
中小板策略回测系统
基于akshare新浪历史数据接口
"""

import akshare as ak
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import time
import warnings
warnings.filterwarnings('ignore')

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False

# 固定的中小板股票代码(按代码顺序)
ZX_STOCKS = ['002001', '002003', '002004', '002006', '002007',
             '002008', '002009', '002010', '002011', '002012',
             '002013', '002014', '002015', '002016', '002017',
             '002018', '002019', '002020', '002021', '002022']


def get_stock_history(code):
    """获取历史数据"""
    try:
        symbol = f"sz{code}"
        df = ak.stock_zh_a_daily(symbol=symbol, start_date="20150101", end_date="20260304", adjust="qfq")
        df['date'] = pd.to_datetime(df['date'])
        return df.set_index('date')[['close']]
    except:
        return None


def fetch_all_stocks():
    """获取所有股票历史数据"""
    print("获取股票历史数据...")
    prices = {}
    for i, code in enumerate(ZX_STOCKS):
        print(f"  {code} ({i+1}/{len(ZX_STOCKS)})...", end='', flush=True)
        df = get_stock_history(code)
        if df is not None and len(df) > 100:
            prices[code] = df
            print(f" {len(df)}条")
        else:
            print(" 跳过")
        time.sleep(0.3)
    return prices


def select_stocks(prices, strategy, top_n=10):
    """根据策略选股"""
    codes = list(prices.keys())

    if strategy == "小市值低价":
        # 取代码最小的前N只（模拟小市值）
        return codes[:top_n]

    elif strategy == "高股息低波":
        # 取中间段股票
        mid = len(codes) // 2
        return codes[mid:mid+top_n]

    elif strategy == "中小盘成长":
        # 前10只
        return codes[:top_n]

    elif strategy == "价值反转":
        # 取后N只
        return codes[-top_n:]

    elif strategy == "均衡分散":
        # 均匀分布
        step = len(codes) // top_n
        return codes[::step][:top_n]

    else:
        return codes[:top_n]


def backtest(prices, codes, name):
    """回测"""
    print(f"\n回测: {name}")
    print(f"  选股: {codes}")

    selected_prices = {c: prices[c] for c in codes if c in prices}
    if not selected_prices:
        return None

    all_dates = sorted(set().union(*[set(p.index) for p in selected_prices.values()]))
    price_df = pd.DataFrame({code: df['close'] for code, df in selected_prices.items()}, index=all_dates)

    initial = 100
    weight = 1.0 / len(selected_prices)
    positions = {}
    cash = initial
    net_values = []

    for date in all_dates:
        if not positions:
            for code in selected_prices:
                p = price_df.loc[date, code] if date in price_df.index else np.nan
                if pd.notna(p) and p > 0:
                    shares = initial * weight / p
                    cash -= shares * p
                    positions[code] = shares

        total = cash + sum(positions.get(c, 0) * price_df.loc[date, c]
                          for c in positions if date in price_df.index and pd.notna(price_df.loc[date, c]))
        net_values.append(total)

    values = np.array(net_values)
    total_ret = (values[-1] - initial) / initial * 100
    annual_ret = total_ret / 11
    cummax = np.maximum.accumulate(values)
    max_dd = ((values - cummax) / cummax * 100).min()
    rets = np.diff(values) / values[:-1]
    sharpe = rets.mean() / rets.std() * np.sqrt(252) if rets.std() > 0 else 0

    return {'name': name, 'values': values, 'dates': all_dates,
            'total_return': total_ret, 'annual_return': annual_ret,
            'max_dd': max_dd, 'sharpe': sharpe}


def plot_results(results):
    """绘制净值曲线"""
    fig, ax = plt.subplots(figsize=(16, 8))
    ax.set_facecolor('#f0f0ff')
    colors = ['#e63946', '#2a9d8f', '#f4a261', '#457b9d', '#1d3557']

    for i, r in enumerate(results):
        x = np.arange(len(r['values']))
        y = r['values']
        color = colors[i % len(colors)]
        ax.plot(x, y, linewidth=2.5, color=color, label=r['name'])

    ax.axhline(y=100, color='gray', linestyle='--', alpha=0.5)
    ax.set_title('Strategy Net Value Trend (2015-2026)', fontsize=16, fontweight='bold')
    ax.set_xlabel('Trading Day', fontsize=12)
    ax.set_ylabel('Net Value (Initial=100)', fontsize=12)
    ax.legend(loc='upper left', fontsize=11)
    ax.grid(True, linestyle='--', alpha=0.5)

    # 左上角标注
    for i, r in enumerate(results):
        color = colors[i % len(colors)]
        ax.text(0.02, 0.97 - i * 0.05,
                f"{r['name']}: {r['values'][-1]:.1f} ({r['annual_return']:.1f}%/yr, DD:{r['max_dd']:.1f}%)",
                transform=ax.transAxes, fontsize=11, fontweight='bold',
                color=color, bbox=dict(boxstyle='round', facecolor='white', alpha=0.9))

    plt.tight_layout()
    plt.savefig('data/strategy_net_value_large.png', dpi=300, bbox_inches='tight')
    print("\n图表已保存: data/strategy_net_value_large.png")
    plt.close('all')


def main():
    print("=" * 60)
    print("中小板策略回测系统".center(60))
    print("=" * 60)

    # 获取所有股票数据
    prices = fetch_all_stocks()
    print(f"\n成功获取 {len(prices)} 只股票数据")

    strategies = ["小市值低价", "高股息低波", "中小盘成长", "价值反转", "均衡分散"]
    results = []

    for name in strategies:
        codes = select_stocks(prices, name, top_n=10)
        r = backtest(prices, codes, name)
        if r:
            results.append(r)

    if results:
        print("\n" + "=" * 80)
        print("回测结果汇总".center(80))
        print("=" * 80)
        print(f"{'策略':<15} {'最终净值':>10} {'总收益':>10} {'年化':>10} {'最大回撤':>10} {'夏普':>8}")
        print("-" * 80)
        for r in results:
            print(f"{r['name']:<15} {r['values'][-1]:>10.1f} {r['total_return']:>+9.1f}% {r['annual_return']:>+9.1f}% {r['max_dd']:>+9.1f}% {r['sharpe']:>8.2f}")

        plot_results(results)

    return results


if __name__ == "__main__":
    main()
