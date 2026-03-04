# -*- coding: utf-8 -*-
"""
可转债数据获取模块
支持从AKShare获取可转债实时数据和历史数据
"""

import akshare as ak
import pandas as pd
import time
from datetime import datetime
import os


class CBDataManager:
    """可转债数据管理器"""

    def __init__(self, data_dir='D:/quant/kzz/data'):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    def get_all_cb_info(self):
        """
        获取所有可转债基本信息
        返回包含: 转债代码, 转债名称, 正股代码, 正股名称, 转股价, etc.
        """
        print("获取可转债列表...")
        try:
            # 集思录可转债数据
            df = ak.bond_cb_jsl()
            df.to_csv(f'{self.data_dir}/cb_list.csv', index=False, encoding='utf-8-sig')
            print(f"  获取到 {len(df)} 只可转债，已保存至 cb_list.csv")
            return df
        except Exception as e:
            print(f"  获取失败: {e}")
            return None

    def get_cb_spot_full(self):
        """
        获取可转债实时行情(完整版)
        包含: 价格, 涨跌幅, 成交额, 转股溢价率, 纯债溢价率, etc.
        """
        print("获取可转债实时行情...")
        try:
            df = ak.bond_cb_jsl()
            df.to_csv(f'{self.data_dir}/cb_spot.csv', index=False, encoding='utf-8-sig')
            print(f"  获取到 {len(df)} 条记录，已保存至 cb_spot.csv")
            return df
        except Exception as e:
            print(f"  获取失败: {e}")
            return None

    def get_cb_daily_history(self, codes, start_date='20200101'):
        """
        批量获取可转债历史日线数据
        codes: 转债代码列表
        """
        print(f"获取 {len(codes)} 只可转债历史数据...")
        all_data = {}

        for i, code in enumerate(codes):
            try:
                # 使用正确的AKShare API获取可转债历史数据
                df = ak.bond_zh_hs_cov_hist(symbol=str(code), period="daily", start_date=start_date, end_date="20991231")
                if df is not None and len(df) > 0:
                    # 检查日期列名
                    date_col = '日期' if '日期' in df.columns else 'date'
                    df['date'] = pd.to_datetime(df[date_col])
                    df['code'] = code
                    # 重命名列
                    col_map = {'开盘': 'open', '收盘': 'close', '最高': 'high', '最低': 'low', '成交量': 'volume'}
                    df = df.rename(columns=col_map)
                    all_data[code] = df
                    print(f"  [{i+1}/{len(codes)}] {code}: {len(df)} 条记录")
            except Exception as e:
                # 备用方法：尝试其他接口
                try:
                    df = ak.bond_zh_cov_daily(symbol=str(code))
                    if df is not None and len(df) > 0:
                        df = df.reset_index()
                        date_col = 'date' if 'date' in df.columns else df.columns[0]
                        df['date'] = pd.to_datetime(df[date_col])
                        df['code'] = code
                        all_data[code] = df
                        print(f"  [{i+1}/{len(codes)}] {code}: {len(df)} 条记录 (备用接口)")
                except Exception as e2:
                    print(f"  [{i+1}/{len(codes)}] {code}: 获取失败 - {e}")

            time.sleep(0.5)  # 避免请求过快

        # 合并所有数据
        if all_data:
            combined = pd.concat(all_data.values(), ignore_index=True)
            combined.to_csv(f'{self.data_dir}/cb_daily_history.csv', index=False, encoding='utf-8-sig')
            print(f"  历史数据已保存至 cb_daily_history.csv")

        return all_data

    def get_stock_daily(self, codes, start_date='20200101'):
        """
        获取正股历史数据
        codes: 正股代码列表
        """
        print(f"获取 {len(codes)} 只正股历史数据...")
        all_data = {}

        for i, code in enumerate(codes):
            try:
                # 尝试不同格式
                for symbol in [str(code), f"sh{code}", f"sz{code}"]:
                    try:
                        df = ak.stock_zh_a_hist(symbol=symbol, period='daily', start_date=start_date)
                        if df is not None and len(df) > 0:
                            all_data[code] = df
                            print(f"  [{i+1}/{len(codes)}] {code}: {len(df)} 条记录")
                            break
                    except:
                        continue
            except Exception as e:
                print(f"  [{i+1}/{len(codes)}] {code}: 获取失败")

            time.sleep(0.3)

        if all_data:
            combined = pd.concat(all_data.values(), ignore_index=True)
            combined.to_csv(f'{self.data_dir}/stock_daily_history.csv', index=False, encoding='utf-8-sig')
            print(f"  正股历史数据已保存至 stock_daily_history.csv")

        return all_data


def fetch_backtest_data():
    """获取回测所需的全部数据"""
    dm = CBDataManager()

    # 1. 获取可转债列表
    cb_list = dm.get_all_cb_info()
    if cb_list is None or len(cb_list) == 0:
        print("无法获取可转债列表")
        return None

    print(f"\n可转债列表列名: {cb_list.columns.tolist()}")
    print(cb_list.head())

    # 2. 获取实时行情(含估值指标)
    cb_spot = dm.get_cb_spot_full()
    if cb_spot is not None:
        print(f"\n实时行情列名: {cb_spot.columns.tolist()}")

    # 3. 获取部分转债的历史数据（示例：取活跃转债）
    # 根据实际列名获取代码
    code_col = '转债代码' if '转债代码' in cb_list.columns else cb_list.columns[0]
    sample_codes = cb_list[code_col].head(20).tolist()  # 取前20只作为示例

    cb_history = dm.get_cb_daily_history(sample_codes, start_date='20230101')

    return {
        'cb_list': cb_list,
        'cb_spot': cb_spot,
        'cb_history': cb_history
    }


if __name__ == '__main__':
    print("=" * 60)
    print("可转债数据获取工具")
    print("=" * 60)
    fetch_backtest_data()
    print("\n数据获取完成!")
