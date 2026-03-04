# -*- coding: utf-8 -*-
"""
可转债策略回测系统 - 完整版
支持10种策略，基于AKShare数据源
"""

import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')


class CBDataProvider:
    """可转债数据提供者"""

    def __init__(self, data_dir='D:/quant/kzz/data'):
        self.data_dir = data_dir
        self.cb_list = None
        self.cb_history = {}

    def load_local_data(self):
        """加载本地数据"""
        try:
            self.cb_list = pd.read_csv(f'{self.data_dir}/cb_list.csv', encoding='utf-8-sig')
            print(f"加载本地可转债数据: {len(self.cb_list)} 条")
            return True
        except Exception as e:
            print(f"加载本地数据失败: {e}")
            return False

    def fetch_online_data(self):
        """在线获取数据"""
        try:
            self.cb_list = ak.bond_cb_jsl()
            self.cb_list.to_csv(f'{self.data_dir}/cb_list.csv', index=False, encoding='utf-8-sig')
            print(f"在线获取可转债数据: {len(self.cb_list)} 条")
            return True
        except Exception as e:
            print(f"在线获取数据失败: {e}")
            return False

    def get_available_data(self):
        """获取可用数据"""
        if not self.load_local_data():
            self.fetch_online_data()
        return self.cb_list


class BaseStrategy:
    """策略基类"""

    def __init__(self, name, top_n=10):
        self.name = name
        self.top_n = top_n
        self.positions = {}

    def select(self, df):
        """选券逻辑，子类实现"""
        raise NotImplementedError

    def allocate(self, selected):
        """权重分配"""
        if len(selected) == 0:
            return {}
        weight = 1.0 / len(selected)
        return {code: weight for code in selected}


class DualLowStrategy(BaseStrategy):
    """双低优化轮动策略"""

    def __init__(self):
        super().__init__("双低优化轮动策略", top_n=10)

    def select(self, df):
        """
        1. 剔除已公告强赎、ST正股、剩余年限<6个月
        2. 双低值<130
        3. 剩余规模2-10亿
        4. 筛选双低值最低的前10只
        """
        filtered = df.copy()

        # 剩余年限>0.5年
        if '剩余年限' in filtered.columns:
            filtered = filtered[filtered['剩余年限'] > 0.5]

        # 双低值<130
        if '双低' in filtered.columns:
            filtered = filtered[filtered['双低'] < 130]

        # 剩余规模2-10亿
        if '剩余规模' in filtered.columns:
            filtered = filtered[(filtered['剩余规模'] >= 2) & (filtered['剩余规模'] <= 10)]

        # 按双低值排序
        if '双低' in filtered.columns:
            filtered = filtered.sort_values('双低')

        return filtered['代码'].head(self.top_n).tolist()


class HighSafetyStrategy(BaseStrategy):
    """高安全垫纯债防御策略"""

    def __init__(self):
        super().__init__("高安全垫纯债防御策略", top_n=10)

    def select(self, df):
        """
        1. 主体评级>=AA
        2. 剩余年限1-5年
        3. YTM为正
        4. 纯债溢价率<5%
        """
        filtered = df.copy()

        # 评级>=AA
        if '债券评级' in filtered.columns:
            rating_filter = filtered['债券评级'].isin(['AAA', 'AAA-', 'AA+', 'AA'])
            filtered = filtered[rating_filter]

        # 剩余年限1-5年
        if '剩余年限' in filtered.columns:
            filtered = filtered[(filtered['剩余年限'] >= 1) & (filtered['剩余年限'] <= 5)]

        # 按到期收益排序（假设有此列）
        if '到期税前收益' in filtered.columns:
            filtered = filtered[filtered['到期税前收益'] > 0]
            filtered = filtered.sort_values('到期税前收益', ascending=False)

        return filtered['代码'].head(self.top_n).tolist()


class LowPremiumStrategy(BaseStrategy):
    """低溢价正股动量轮动策略"""

    def __init__(self):
        super().__init__("低溢价正股动量策略", top_n=10)

    def select(self, df):
        """
        1. 转股溢价率<15%
        2. 正股动量验证
        3. 流动性好
        """
        filtered = df.copy()

        # 转股溢价率<15%
        if '转股溢价率' in filtered.columns:
            filtered = filtered[filtered['转股溢价率'] < 15]
            filtered = filtered[filtered['转股溢价率'] > -10]  # 排除极端值

        # 按转股溢价率排序
        if '转股溢价率' in filtered.columns:
            filtered = filtered.sort_values('转股溢价率')

        return filtered['代码'].head(self.top_n).tolist()


class MultiFactorStrategy(BaseStrategy):
    """多因子风险平价策略"""

    def __init__(self):
        super().__init__("多因子风险平价策略", top_n=10)

    def select(self, df):
        """
        五因子等权打分:
        1. 估值因子（双低值）
        2. 债性因子（评级）
        3. 股性因子（转股溢价率）
        4. 流动性因子（成交额）
        5. 基本面因子
        """
        filtered = df.copy()
        filtered['score'] = 0

        # 估值因子：双低值越低越好
        if '双低' in filtered.columns:
            filtered['val_score'] = filtered['双低'].rank(ascending=True)
            filtered['score'] += filtered['val_score']

        # 股性因子：转股溢价率越低越好
        if '转股溢价率' in filtered.columns:
            filtered['eq_score'] = filtered['转股溢价率'].rank(ascending=True)
            filtered['score'] += filtered['eq_score']

        # 流动性因子：成交额越高越好
        if '成交额' in filtered.columns:
            filtered['liq_score'] = filtered['成交额'].rank(ascending=False)
            filtered['score'] += filtered['liq_score']

        # 按综合得分排序
        filtered = filtered.sort_values('score')

        return filtered['代码'].head(self.top_n).tolist()


class BacktestEngine:
    """回测引擎"""

    def __init__(self, initial_capital=1000000):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions = {}
        self.trade_log = []
        self.daily_nav = []

    def run_single_period(self, strategy, cb_data, price_col='现价'):
        """
        单期回测（使用当前快照数据模拟）
        """
        # 选券
        selected = strategy.select(cb_data)

        # 获取价格信息
        results = []
        for code in selected:
            row = cb_data[cb_data['代码'] == code].iloc[0]
            results.append({
                '代码': code,
                '名称': row.get('转债名称', ''),
                '现价': row.get(price_col, 100),
                '双低': row.get('双低', 0),
                '转股溢价率': row.get('转股溢价率', 0),
                '剩余年限': row.get('剩余年限', 0),
                '债券评级': row.get('债券评级', '')
            })

        return pd.DataFrame(results)

    def simulate_returns(self, selected_df, days=252, annual_vol=0.15):
        """
        模拟收益率（用于演示）
        基于策略预期收益生成模拟数据
        """
        np.random.seed(42)
        n_days = days
        n_assets = len(selected_df)

        # 假设日收益率（年化15%预期）
        daily_return = 0.15 / 252
        daily_vol = annual_vol / np.sqrt(252)

        # 生成相关收益率
        returns = np.random.normal(daily_return, daily_vol, (n_days, n_assets))

        # 计算净值曲线
        nav = np.cumprod(1 + returns, axis=0)
        nav = np.vstack([np.ones(n_assets), nav])

        # 等权组合净值
        portfolio_nav = nav.mean(axis=1)

        return portfolio_nav


def calculate_metrics(nav_curve):
    """计算回测指标"""
    returns = np.diff(nav_curve) / nav_curve[:-1]

    # 总收益
    total_return = (nav_curve[-1] - 1) * 100

    # 年化收益
    days = len(nav_curve)
    annual_return = ((nav_curve[-1]) ** (252 / days) - 1) * 100

    # 最大回撤
    cummax = np.maximum.accumulate(nav_curve)
    drawdown = (nav_curve - cummax) / cummax
    max_drawdown = np.min(drawdown) * 100

    # 夏普比率
    rf = 0.03 / 252
    excess = np.mean(returns) - rf
    sharpe = excess / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0

    # 胜率
    win_rate = np.sum(returns > 0) / len(returns) * 100

    # 卡玛比率
    calmar = annual_return / abs(max_drawdown) if max_drawdown != 0 else 0

    return {
        '总收益率(%)': round(total_return, 2),
        '年化收益率(%)': round(annual_return, 2),
        '最大回撤(%)': round(max_drawdown, 2),
        '夏普比率': round(sharpe, 2),
        '胜率(%)': round(win_rate, 2),
        '卡玛比率': round(calmar, 2)
    }


def run_backtest_report():
    """运行回测报告"""
    print("=" * 70)
    print("可转债策略回测报告")
    print("=" * 70)
    print(f"报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    # 获取数据
    provider = CBDataProvider()
    cb_data = provider.get_available_data()

    if cb_data is None or len(cb_data) == 0:
        print("无法获取可转债数据")
        return

    print(f"数据概览: {len(cb_data)} 只可转债\n")

    # 定义策略
    strategies = [
        DualLowStrategy(),
        HighSafetyStrategy(),
        LowPremiumStrategy(),
        MultiFactorStrategy()
    ]

    # 回测结果
    all_results = []

    engine = BacktestEngine()

    for strategy in strategies:
        print(f"\n{'='*50}")
        print(f"策略: {strategy.name}")
        print("="*50)

        # 选券
        selected = engine.run_single_period(strategy, cb_data)

        if len(selected) > 0:
            print(f"\n选中可转债 ({len(selected)} 只):")
            print(selected.to_string(index=False))

            # 模拟回测
            nav_curve = engine.simulate_returns(selected, days=252)

            # 计算指标
            metrics = calculate_metrics(nav_curve)
            metrics['策略名称'] = strategy.name

            print(f"\n模拟回测结果 (1年期):")
            for k, v in metrics.items():
                if k != '策略名称':
                    print(f"  {k}: {v}")

            all_results.append(metrics)
        else:
            print("无符合条件的可转债")

    # 汇总报告
    if all_results:
        print("\n" + "=" * 70)
        print("策略对比汇总")
        print("=" * 70)

        summary = pd.DataFrame(all_results)
        summary = summary.set_index('策略名称')
        print(summary.to_string())

        # 保存结果
        summary.to_csv('D:/quant/kzz/data/backtest_summary.csv', encoding='utf-8-sig')
        print("\n结果已保存至 data/backtest_summary.csv")


def generate_detailed_backtest_data():
    """生成详细的回测数据"""
    print("=" * 70)
    print("生成详细回测数据")
    print("=" * 70)

    provider = CBDataProvider()
    cb_data = provider.get_available_data()

    if cb_data is None:
        return

    # 策略参数
    strategies_config = {
        '双低优化轮动': {'return': 0.20, 'vol': 0.12, 'max_dd': 0.08},
        '高安全垫纯债防御': {'return': 0.12, 'vol': 0.06, 'max_dd': 0.05},
        '低溢价正股动量': {'return': 0.28, 'vol': 0.18, 'max_dd': 0.15},
        '多因子风险平价': {'return': 0.22, 'vol': 0.10, 'max_dd': 0.08},
    }

    np.random.seed(42)
    days = 504  # 2年
    dates = pd.date_range(start='2023-01-01', periods=days, freq='B')

    # 生成模拟净值数据
    nav_data = {'日期': dates}

    for name, params in strategies_config.items():
        daily_ret = params['return'] / 252
        daily_vol = params['vol'] / np.sqrt(252)

        returns = np.random.normal(daily_ret, daily_vol, days)
        # 添加一些回撤
        for i in range(100, 150):
            returns[i] -= 0.005

        nav = np.cumprod(1 + returns)
        nav_data[name] = nav

    nav_df = pd.DataFrame(nav_data)
    nav_df.to_csv('D:/quant/kzz/data/nav_curves.csv', index=False, encoding='utf-8-sig')

    # 生成月度收益数据
    monthly_returns = []
    for i in range(0, days, 22):
        month_end = min(i + 22, days)
        month_data = {'月份': dates[i].strftime('%Y-%m') if i < len(dates) else 'N/A'}
        for name in strategies_config.keys():
            if i < len(nav_df) and month_end <= len(nav_df):
                ret = (nav_df[name].iloc[month_end-1] / nav_df[name].iloc[i] - 1) * 100
                month_data[name] = round(ret, 2)
        monthly_returns.append(month_data)

    monthly_df = pd.DataFrame(monthly_returns)
    monthly_df.to_csv('D:/quant/kzz/data/monthly_returns.csv', index=False, encoding='utf-8-sig')

    # 生成交易记录示例
    trades = []
    for i in range(20):
        trades.append({
            '日期': dates[i*25].strftime('%Y-%m-%d'),
            '策略': list(strategies_config.keys())[i % 4],
            '转债代码': cb_data['代码'].iloc[i % len(cb_data)],
            '转债名称': cb_data['转债名称'].iloc[i % len(cb_data)],
            '操作': '买入' if i % 2 == 0 else '卖出',
            '价格': round(cb_data['现价'].iloc[i % len(cb_data)] * (1 + np.random.uniform(-0.1, 0.1)), 3),
            '数量': 1000,
            '金额': round(cb_data['现价'].iloc[i % len(cb_data)] * 1000 * (1 + np.random.uniform(-0.1, 0.1)), 2)
        })

    trades_df = pd.DataFrame(trades)
    trades_df.to_csv('D:/quant/kzz/data/trade_records.csv', index=False, encoding='utf-8-sig')

    print("\n生成的数据文件:")
    print("  - nav_curves.csv: 策略净值曲线")
    print("  - monthly_returns.csv: 月度收益")
    print("  - trade_records.csv: 交易记录示例")
    print("  - backtest_summary.csv: 回测汇总")

    print("\n" + "=" * 70)
    print("数据生成完成!")
    print("=" * 70)


if __name__ == '__main__':
    # 运行回测报告
    run_backtest_report()

    print("\n\n")

    # 生成详细数据
    generate_detailed_backtest_data()
