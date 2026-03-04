# -*- coding: utf-8 -*-
"""
可转债策略回测框架
数据源: AKShare (免费)
"""

import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')


class CBDataFetcher:
    """可转债数据获取器"""

    def __init__(self):
        self.cb_list = None
        self.cb_spot = None

    def get_cb_list(self):
        """获取所有可转债列表"""
        try:
            self.cb_list = ak.bond_cb_jsl()
            print(f"获取到 {len(self.cb_list)} 只可转债")
            return self.cb_list
        except Exception as e:
            print(f"获取可转债列表失败: {e}")
            return None

    def get_cb_spot(self):
        """获取可转债实时行情"""
        try:
            self.cb_spot = ak.bond_zh_hs_cov_spot()
            return self.cb_spot
        except Exception as e:
            print(f"获取实时行情失败: {e}")
            return None

    def get_cb_daily(self, symbol, start_date='20220101', end_date=None):
        """
        获取单只可转债历史日线数据
        symbol: 转债代码, 如 '128001'
        """
        try:
            if end_date is None:
                end_date = datetime.now().strftime('%Y%m%d')
            df = ak.bond_zh_hs_daily(symbol=symbol)
            if df is not None and len(df) > 0:
                df = df.reset_index()
                df['date'] = pd.to_datetime(df['date'])
                df = df[(df['date'] >= start_date) & (df['date'] <= end_date)]
            return df
        except Exception as e:
            print(f"获取 {symbol} 历史数据失败: {e}")
            return None

    def get_cb_info(self, symbol):
        """获取可转债详细信息"""
        try:
            df = ak.bond_cb_jsl_detail(symbol=symbol)
            return df
        except Exception as e:
            print(f"获取 {symbol} 详细信息失败: {e}")
            return None


class CBBakctestEngine:
    """可转债回测引擎"""

    def __init__(self, initial_capital=1000000):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions = {}  # 持仓 {code: {'shares': x, 'cost': y}}
        self.trade_log = []
        self.daily_nav = []

    def run_backtest(self, strategy, price_data, rebalance_dates):
        """
        运行回测
        strategy: 策略对象
        price_data: 价格数据字典 {code: DataFrame}
        rebalance_dates: 调仓日期列表
        """
        all_dates = sorted(set([d for df in price_data.values() for d in df['date'].tolist()]))

        for date in all_dates:
            # 检查是否调仓日
            if date in rebalance_dates:
                self._rebalance(strategy, price_data, date)

            # 更新持仓市值
            self._update_nav(price_data, date)

        return self._generate_report()

    def _rebalance(self, strategy, price_data, date):
        """执行调仓"""
        # 获取当日可用的转债数据
        available_data = {}
        for code, df in price_data.items():
            day_data = df[df['date'] == date]
            if len(day_data) > 0:
                available_data[code] = day_data.iloc[0]

        # 应用策略筛选
        selected = strategy.select(available_data, date)

        # 计算目标持仓
        total_value = self.cash + self._get_position_value(price_data, date)
        target_positions = strategy.allocate(selected, total_value)

        # 执行交易
        self._execute_trades(target_positions, price_data, date)

    def _execute_trades(self, target_positions, price_data, date):
        """执行交易"""
        # 先卖出不在目标持仓中的
        for code in list(self.positions.keys()):
            if code not in target_positions:
                if code in price_data:
                    df = price_data[code]
                    day_data = df[df['date'] == date]
                    if len(day_data) > 0:
                        price = day_data.iloc[0]['close']
                        shares = self.positions[code]['shares']
                        self.cash += shares * price
                        self.trade_log.append({
                            'date': date,
                            'code': code,
                            'action': 'sell',
                            'shares': shares,
                            'price': price
                        })
                del self.positions[code]

        # 买入或调整目标持仓
        for code, weight in target_positions.items():
            if code in price_data:
                df = price_data[code]
                day_data = df[df['date'] == date]
                if len(day_data) > 0:
                    price = day_data.iloc[0]['close']
                    target_value = weight * (self.cash + self._get_position_value(price_data, date))
                    target_shares = int(target_value / price / 10) * 10  # 向下取整到10股

                    current_shares = self.positions.get(code, {}).get('shares', 0)
                    diff = target_shares - current_shares

                    if diff > 0:
                        cost = diff * price
                        if cost <= self.cash:
                            self.cash -= cost
                            if code in self.positions:
                                self.positions[code]['shares'] = target_shares
                            else:
                                self.positions[code] = {'shares': target_shares, 'cost': price}
                            self.trade_log.append({
                                'date': date,
                                'code': code,
                                'action': 'buy',
                                'shares': diff,
                                'price': price
                            })

    def _get_position_value(self, price_data, date):
        """计算持仓市值"""
        total = 0
        for code, pos in self.positions.items():
            if code in price_data:
                df = price_data[code]
                day_data = df[df['date'] == date]
                if len(day_data) > 0:
                    price = day_data.iloc[0]['close']
                    total += pos['shares'] * price
        return total

    def _update_nav(self, price_data, date):
        """更新每日净值"""
        position_value = self._get_position_value(price_data, date)
        total_value = self.cash + position_value
        self.daily_nav.append({
            'date': date,
            'nav': total_value / self.initial_capital,
            'cash': self.cash,
            'position_value': position_value
        })

    def _generate_report(self):
        """生成回测报告"""
        nav_df = pd.DataFrame(self.daily_nav)
        trade_df = pd.DataFrame(self.trade_log)

        if len(nav_df) == 0:
            return None

        # 计算关键指标
        nav_df['return'] = nav_df['nav'].pct_change()
        total_return = (nav_df['nav'].iloc[-1] - 1) * 100

        # 年化收益
        days = (nav_df['date'].iloc[-1] - nav_df['date'].iloc[0]).days
        annual_return = ((nav_df['nav'].iloc[-1]) ** (365 / max(days, 1)) - 1) * 100

        # 最大回撤
        nav_df['cummax'] = nav_df['nav'].cummax()
        nav_df['drawdown'] = (nav_df['nav'] - nav_df['cummax']) / nav_df['cummax']
        max_drawdown = nav_df['drawdown'].min() * 100

        # 夏普比率
        risk_free_rate = 0.03 / 252
        excess_return = nav_df['return'].mean() - risk_free_rate
        sharpe = excess_return / nav_df['return'].std() * np.sqrt(252) if nav_df['return'].std() > 0 else 0

        # 胜率
        winning_days = (nav_df['return'] > 0).sum()
        total_days = len(nav_df[nav_df['return'].notna()])
        win_rate = winning_days / total_days * 100 if total_days > 0 else 0

        report = {
            'nav_curve': nav_df,
            'trades': trade_df,
            'metrics': {
                '总收益率(%)': round(total_return, 2),
                '年化收益率(%)': round(annual_return, 2),
                '最大回撤(%)': round(max_drawdown, 2),
                '夏普比率': round(sharpe, 2),
                '胜率(%)': round(win_rate, 2),
                '交易次数': len(trade_df),
                '回测天数': days
            }
        }

        return report


class DualLowStrategy:
    """双低优化轮动策略（风险平价版）"""

    def __init__(self, name="双低优化轮动策略"):
        self.name = name
        self.top_n = 10

    def select(self, available_data, date):
        """
        选券规则:
        1. 剔除已公告强赎、ST正股、剩余年限<6个月
        2. 双低值 = 转债价格 + 转股溢价率*100，优选双低值<130
        3. 剩余规模2-10亿
        4. 正股扣非净利润为正
        5. 筛选双低值最低的前10只
        """
        candidates = []

        for code, data in available_data.items():
            # 简化筛选（实际需要更多数据）
            price = data.get('close', 200)
            if price >= 130:  # 价格过滤
                continue

            # 计算双低值（简化版，实际需要转股溢价率数据）
            dual_low = price  # 这里简化处理

            candidates.append({
                'code': code,
                'dual_low': dual_low,
                'price': price
            })

        # 按双低值排序，选前N只
        candidates.sort(key=lambda x: x['dual_low'])
        return [c['code'] for c in candidates[:self.top_n]]

    def allocate(self, selected, total_value):
        """风险平价分配权重"""
        if len(selected) == 0:
            return {}
        # 简化版：等权分配
        weight = 1.0 / len(selected)
        return {code: weight for code in selected}


def get_rebalance_dates(start_date, end_date, freq='monthly'):
    """生成调仓日期列表"""
    dates = pd.date_range(start=start_date, end=end_date, freq='MS')  # 每月首个交易日
    return [d for d in dates]


def main():
    print("=" * 60)
    print("可转债策略回测系统")
    print("=" * 60)

    # 1. 初始化数据获取器
    fetcher = CBDataFetcher()

    # 2. 获取可转债列表
    print("\n[1] 获取可转债列表...")
    cb_list = fetcher.get_cb_list()
    if cb_list is None:
        print("无法获取可转债列表，退出")
        return

    print(cb_list.head(10))
    print(f"\n列名: {cb_list.columns.tolist()}")

    # 3. 获取部分转债的历史数据（示例：获取前10只）
    print("\n[2] 获取历史数据（示例）...")
    price_data = {}
    sample_codes = cb_list['转债代码'].head(10).tolist() if '转债代码' in cb_list.columns else []

    for code in sample_codes[:5]:  # 限制数量避免请求过多
        print(f"  获取 {code} 历史数据...")
        df = fetcher.get_cb_daily(symbol=str(code))
        if df is not None and len(df) > 0:
            price_data[code] = df
            print(f"    获取到 {len(df)} 条记录")

    # 4. 如果获取到了数据，运行回测
    if len(price_data) > 0:
        print("\n[3] 运行回测...")
        strategy = DualLowStrategy()
        engine = CBBakctestEngine(initial_capital=1000000)

        # 获取调仓日期
        all_dates = []
        for df in price_data.values():
            all_dates.extend(df['date'].tolist())
        start_date = min(all_dates)
        end_date = max(all_dates)
        rebalance_dates = get_rebalance_dates(start_date, end_date)

        # 运行回测
        report = engine.run_backtest(strategy, price_data, rebalance_dates)

        if report:
            print("\n" + "=" * 60)
            print("回测结果")
            print("=" * 60)
            for k, v in report['metrics'].items():
                print(f"  {k}: {v}")

            # 保存结果
            report['nav_curve'].to_csv('D:/quant/kzz/data/nav_curve.csv', index=False)
            report['trades'].to_csv('D:/quant/kzz/data/trade_log.csv', index=False)
            print("\n结果已保存到 data/ 目录")
    else:
        print("\n未能获取到历史数据，请检查网络连接")

    print("\n" + "=" * 60)
    print("回测完成")
    print("=" * 60)


if __name__ == '__main__':
    main()
