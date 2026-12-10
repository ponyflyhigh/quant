# convertible-bond-double-low-tuned

可转债双低轮动策略（调优版）的 agent skill。

## 用法

1. 把本目录放到技能的扫描根：
   - 项目级：`<project>/.dsh/skills/convertible-bond-double-low-tuned/`
   - 用户级：`~/.dsh/skills/convertible-bond-double-low-tuned/`
2. 数据放在 `data/`（同原研究包结构），或修改脚本里的 DATA 路径。
3. 生成信号：`cd .. && python3 scripts/weekly_signal.py --n 5`
4. 数据核查：`python3 scripts/audit_data.py`

## 结构

```
SKILL.md                 # 触发条件、规则、工作流
references/strategy-spec.md  # 完整规则+调优+变体
references/results.md        # 年度/月度/回撤/对比表
references/data.md           # 数据源与字段
scripts/quantlib.py          # 数据+回测引擎
scripts/weekly_signal.py     # 周频信号
scripts/audit_data.py        # 数据质量核查
```
