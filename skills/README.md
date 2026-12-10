# 技能库（Skills）

放可复用的 agent 技能，每个技能一个目录（`<name>/SKILL.md`），方便随时查看、拷贝和版本管理。

## 已收录

| 技能 | 用途 | 状态 |
|---|---|---|
| [convertible-bond-double-low-tuned](convertible-bond-double-low-tuned/SKILL.md) | 可转债双低轮动（调优版）：选债、周频信号、回测、数据核查、HTML 报告 | 已安装（见下） |

## 安装方式（让 agent 能自动发现）

技能需要放进 DSH 扫描的目录才会出现在会话技能列表里，本机已做软链接：

- 项目级：`/home/quant/.dsh/skills/<name>` → `../../skills/<name>`
- 用户级：`/root/.dsh/skills/<name>` → `/home/quant/skills/<name>`

也就是**只维护 `skills/` 这一份源码**，两个安装位置都是软链接，改了立刻生效。

## 新增技能

1. 在 `skills/` 下新建目录，写 `SKILL.md`（必须带 YAML frontmatter：`name`、`description`，可选 `whenToUse`）；
2. 需要带脚本就放 `scripts/`，带资料放 `references/`；
3. 建软链接：
   ```bash
   ln -s ../../skills/<name> /home/quant/.dsh/skills/<name>
   ln -s /home/quant/skills/<name> /root/.dsh/skills/<name>
   ```
4. 在本 README 表格里登记一行。

## 打包

`convertible-bond-double-low-tuned.zip` 是技能目录的压缩包，方便发给别人或归档。
