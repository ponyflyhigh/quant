# 数据说明

## 来源

- 主数据：Tushare 兼容代理 `POST http://tus.sxdata.top/tu_share/`
  - token：`b3bccdcde41a9c53ad597470ca2d7dd00d76d064c693a18e0909cd4e945dd77c`（2026-12 仍有效，限速：过快返回 `code:429 您请求速度过快`，间隔 1–2 秒）
  - 接口：`cb_daily`、`cb_basic`、`cb_call`、`trade_cal`
- 备用：东方财富 datacenter-web（`RPTA_WEB_KZZ_LS`，公共 token `894050c76af8597a853f5b408b759f5d`）；`push2his` K 线接口常被断连，ETF 历史用腾讯 `stock_zh_a_hist_tx`。

## 缓存结构（`data/`）

| 文件 | 内容 |
|---|---|
| `cb_YYYYMMDD.json` | 每周五截面（Tushare 格式 fields/items） |
| `cb_basic.csv` | 转债基础信息：规模、转股价、上市/退市、到期日、利率条款 |
| `cb_call.csv` | 强赎/到期赎回公告 |
| `trade_cal.csv` / `idx_000832.csv` | 交易日历 / 中证转债指数 |
| `em_panel.csv`、`em_daily/`、`detail/` | 2015-2017 补充与东财明细（评级、赎回条款） |

## 字段与单位

- `close`、`cb_value`：每 100 元面值报价，正常 80–300。
- `cb_over_rate`：百分数（18.6 = 18.6%），满足 `cb_value × (1+溢价率/100) ≈ close`。
- `issue_size`：元，除以 1e8 得亿元。
- `cb_type`：`EB` 为可交换债，必须剔除。

## 数据质量（已核查）

- 148,234 行 / 988 只 / 427 个周五截面；重复 0；价格≤0 为 0。
- 与实盘接口抽查 2026-12-04、2023-06-16、2020-01-03：收盘价差异 0，100% 一致。
- 溢价率一致性 99.83%（剩余为停牌/无转股价值）。
- 极端价格（英科 3420 元、退市债 18 元）为真实行情。

## akshare 数据源（2026-12 起默认）

无需 token，三个接口拼出完整快照：

| 用途 | 接口 | 字段 |
|---|---|---|
| 列表/现价/溢价率/规模/上市日 | `ak.bond_zh_cov()` | 债券代码/简称、正股简称、债现价、转股溢价率、转股价值、发行规模、上市时间 |
| 到期日/强赎状态/最后交易日 | `ak.bond_cb_redeem_jsl()` | 到期日、强赎状态、最后交易日、剩余规模 |
| 日线价格（4周动量） | `ak.bond_zh_hs_cov_daily(symbol="sh113695")` | date/open/high/low/close/volume |

脚本：`scripts/weekly_signal.py`。`bond_cov_comparison` 接口常断连，不要用。

### 与 Tushare 缓存的等价性（同一规则、5 只、2018-2026）

| 指标 | Tushare | akshare（东财溢价+新浪价） |
|---|---|---|
| 年化 | 30.76% | 30.72% |
| 最大回撤 | -18.25% | -18.17% |
| Sharpe | 1.34 | 1.36 |
| 2023-2026 年化 | 24.00% | 25.04% |
| 2026 年持仓重合 | — | 99.1%（完全一致周数 95%） |

逐年有 2019/2021/2025 差 5pp 左右，长期抵消。Tushare token 于 2026-12 确认失效（`您的token已失效`），历史缓存仍可用。
