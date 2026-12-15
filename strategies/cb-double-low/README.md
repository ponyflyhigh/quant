# 可转债双低轮动量化研究

## 内容
- code/ 策略、回测、报告生成脚本
- reports/ 全部 HTML 报告（图表内嵌，离线可看）
- data_summary/ results.json、market_stats.csv
- skill/convertible-bond-double-low/ 可复用的 agent skill（SKILL.md + references + scripts）
- data/ 原始行情缓存（约 390MB，见 DATA_README.md）
- DATA_README.md 数据字典
- INDEX.html 报告索引

## 策略概要
双低得分 = 收盘价 + 转股溢价率(%) + 1.0 × 发行规模(亿)
过滤：上市≥30天、规模 0.3–5 亿、价格 80–150、近4周跌幅≤10%、强赎剔除
持仓：前 10 只等权，每周五收盘调仓，单边成本 0.1%

## 复现
```bash
pip install -r requirements.txt
python3 code/download_data.py   # 需要有效的 Tushare 兼容 token
python3 code/analysis.py
python3 code/report.py
python3 code/weekly_signal.py --n 10
```

## 数据说明
- 2018–2026：Tushare Pro 兼容接口（cb_basic / cb_daily / cb_call / index_daily）
- 2015–2017：东方财富可转债价值分析接口（价格、转股价值、溢价率）
- 原始数据约 390MB，未随包提供；脚本支持断点续传

## 免责声明
仅用于量化研究与方法演示，不构成投资建议。
