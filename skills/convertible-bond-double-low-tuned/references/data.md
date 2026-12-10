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
