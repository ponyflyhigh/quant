#!/usr/bin/env python3
"""Render reports/16_cb_top5.html — the 5-name variant report."""
import os, sys, json, base64, io
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quantlib as q
import strategy_lab as lab

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
OUTDIR = os.path.join(PKG, "data_summary")
REPORTS = os.path.join(PKG, "reports")

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "Noto Sans CJK JP", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
BLUE, RED, GREEN, ORANGE, GREY, PURPLE = "#2c6fb8", "#c0392b", "#1e8449", "#d68910", "#95a5a6", "#7d3c98"

BIZ = {
    "113695.SH": "江苏华辰：节能变压器、箱变、智能成套设备（输配电）",
    "123189.SZ": "晓鸣股份：蛋鸡育繁推一体化、商品代雏鸡（农业）",
    "123199.SZ": "山河药辅：药用辅料（医药）",
    "113686.SH": "泰瑞机器：注塑机/模压成型设备，汽车客户为主",
    "127059.SZ": "永东股份：炭黑及橡胶助剂（化工）",
    "118044.SH": "赛特新材：真空绝热板 VIP（家电/冷链）",
    "123160.SZ": "泰福泵业：民用水泵（农业/生活用水）",
    "123171.SZ": "共同药业：甾体药物原料（医药）",
    "111003.SH": "聚合顺：尼龙6切片（化工）",
    "118036.SH": "力合微：电力线载波通信芯片（半导体）",
}


def img(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()


def pct(x):
    return "%.1f%%" % (x * 100)


def main():
    N = json.load(open(os.path.join(OUTDIR, "n_sweep.json")))
    D5 = json.load(open(os.path.join(OUTDIR, "def5_sweep.json")))
    DG = json.load(open(os.path.join(OUTDIR, "dd_grid5.json")))
    L = json.load(open(os.path.join(OUTDIR, "lab_results.json")))
    dates = pd.to_datetime(L["nav_dates"], format="%Y%m%d")
    bench = pd.Series(L["bench_nav"], index=dates)
    R = {r["n"]: r for r in N["results"]}
    n5, n10 = R[5], R[10]
    nav5 = pd.Series(n5["nav"], index=dates)
    nav10 = pd.Series(n10["nav"], index=dates)

    # ---- current signal (ST excluded) ----
    with open(os.path.join(OUTDIR, "lab_panel.pkl"), "rb") as f:
        df = pd.read_pickle(f)
    b = q.load_basic().set_index("ts_code")
    df["maturity_date"] = df["ts_code"].map(b["maturity_date"])
    df["stk_name"] = df["ts_code"].map(b["stk_short_name"])
    df["days_to_mat"] = (pd.to_datetime(df["maturity_date"], format="%Y%m%d", errors="coerce")
                         - pd.to_datetime(df["trade_date"], format="%Y%m%d", errors="coerce")).dt.days
    rules = dict(lab.BASE_RULES)
    rules.update(max_price=140, min_mom=-0.10, n_hold=5)
    d = "20261204"
    snap = df[df["trade_date"] == d].copy()
    m = q.eligible(snap, rules) & (snap["days_to_mat"] > 365) & (~snap["stk_name"].astype(str).str.contains("ST", na=False))
    hold = snap[m].assign(score=snap[m]["close"] + snap[m]["premium"] + snap[m]["issue_size"]).sort_values("score").head(5)
    capital = 100000.0
    per = capital / 5.0
    rows = ""
    for i, r in enumerate(hold.itertuples(), 1):
        lots = int(per // (r.close * 10))  # 1手 = 10张
        amount = lots * 10 * r.close
        rows += ("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%.2f</td><td>%.1f%%</td>"
                 "<td>%.2f</td><td>%.1f%%</td><td>%.1f</td><td>%d手</td><td>%.0f</td></tr>"
                 % (i, r.ts_code, r.bond_short_name, r.stk_name, r.close, r.premium,
                    r.issue_size, r.mom4 * 100, r.score, lots, amount))

    biz = "".join("<li><b>%s（%s）</b>：%s</li>" % (r.bond_short_name, r.stk_name,
                                                    BIZ.get(r.ts_code, "")) for r in hold.itertuples())

    # ---- charts ----
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(nav5.index, nav5.values, lw=1.9, color=RED, label="5 只（推荐）")
    ax.plot(nav10.index, nav10.values, lw=1.4, color=BLUE, label="10 只（对照）")
    ax.plot(bench.index, bench.values, lw=1.1, ls="--", color=GREY, label="中证转债指数")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%.1fx" % v))
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_title("净值曲线（2018-01=1，对数坐标）", fontsize=12)
    fig.tight_layout()
    eq = img(fig)

    fig, ax = plt.subplots(figsize=(11, 3.2))
    for s, c, lbl in [(nav5, RED, "5 只"), (nav10, BLUE, "10 只")]:
        dd = (s / s.cummax() - 1) * 100
        ax.plot(dd.index, dd.values, lw=1.3, color=c, label=lbl)
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_title("回撤对比", fontsize=12)
    fig.tight_layout()
    dd = img(fig)

    comp = "".join(
        "<tr%s><td>%d 只</td><td>%.2f%%</td><td>%.2f%%</td><td>%.2f</td><td>%.2f%%</td><td>%.2f%%</td></tr>"
        % (' class="hl"' if r["n"] == 5 else "", r["n"], r["cagr"] * 100, r["mdd"] * 100,
           r["sharpe"], r["lag1"] * 100, r["cost3"] * 100)
        for r in N["results"])

    # ---------- per-year table (returns, drawdown, vol, sharpe) ----------
    def year_stats(nav, yearly):
        rows = []
        for y in sorted(yearly.keys()):
            sub = nav[nav.index.year == int(y)]
            mdd = float((sub / sub.cummax() - 1).min()) if len(sub) > 1 else np.nan
            r = sub.pct_change().dropna()
            vol = float(r.std() * np.sqrt(52)) if len(r) > 2 else np.nan
            ret = float(yearly[y])
            sharpe = (ret - 0.02) / vol if vol and vol > 0 else np.nan
            rows.append((y, ret, mdd, vol, sharpe))
        return rows

    ys5 = year_stats(nav5, n5["yearly"])
    ys10 = year_stats(nav10, n10["yearly"])
    ytab = ""
    for (y, ret, mdd, vol, sh), (_, ret10, mdd10, vol10, sh10) in zip(ys5, ys10):
        ytab += ("<tr><td>%s</td><td class='%s'>%+.1f%%</td><td class='neg'>%.1f%%</td><td>%.1f%%</td><td>%.2f</td>"
                 "<td class='%s'>%+.1f%%</td><td class='neg'>%.1f%%</td><td>%.2f</td></tr>"
                 % (y, "pos" if ret >= 0 else "neg", ret * 100, mdd * 100, vol * 100, sh,
                    "pos" if ret10 >= 0 else "neg", ret10 * 100, mdd10 * 100, sh10))

    # ---------- drawdown episodes ----------
    def dd_episodes(nav, top=6):
        peak = nav.cummax()
        dd = nav / peak - 1
        eps = []
        i = 0
        vals = dd.values
        idx = dd.index
        n = len(vals)
        while i < n:
            if vals[i] >= -1e-9:
                i += 1
                continue
            start = i - 1 if i > 0 else 0
            trough = i
            while i < n and vals[i] < 0:
                if vals[i] < vals[trough]:
                    trough = i
                i += 1
            end = i - 1 if i < n else n - 1
            depth = float(vals[trough])
            if depth < -0.005:
                eps.append((idx[start], idx[trough], idx[end], depth,
                            (end - start), (trough - start)))
        eps.sort(key=lambda x: x[3])
        return eps[:top]

    dd_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td class='neg'>%.1f%%</td><td>%d 周</td><td>%d 周</td></tr>"
        % (a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d"), c.strftime("%Y-%m-%d"),
           d * 100, dur, rec)
        for a, b, c, d, dur, rec in dd_episodes(nav5))

    # ---------- defense comparison ----------
    def_rets = {r["name"]: r for r in D5["results"]}
    grid = {(round(r["thr"], 2), r["factor"]): r for r in DG["results"]}
    show_def = [
        ("5只 周频（基准）", def_rets["5只 周频（基准）"]),
        ("5只 月频", def_rets["5只 月频"]),
        ("5只 + 回撤8%降至半仓", def_rets["5只 + 回撤8%半仓"]),
        ("5只 + 回撤10%降至半仓", def_rets["5只 + 回撤10%半仓"]),
        ("5只 + 回撤10%降至七成", grid[(0.10, 0.7)]),
        ("5只 + 回撤14%降至七成", grid[(0.14, 0.7)]),
        ("5只 月频 + 回撤10%半仓", def_rets["5只 月频 + 回撤10%半仓"]),
    ]
    def_tab = "".join(
        "<tr%s><td>%s</td><td>%.2f%%</td><td>%.2f%%</td><td>%.2f</td><td>%.2f</td></tr>"
        % (' class="hl"' if "基准" in nm else "", nm, r["cagr"] * 100, r["mdd"] * 100,
           r["sharpe"], r["calmar"]) for nm, r in show_def)

    fig, ax = plt.subplots(figsize=(11, 4.4))
    dd_dates = pd.to_datetime(L["nav_dates"], format="%Y%m%d")
    for nm, r, col in [(show_def[0][0], show_def[0][1], RED),
                       (show_def[4][0], show_def[4][1], BLUE),
                       (show_def[2][0], show_def[2][1], PURPLE)]:
        s2 = pd.Series(r["nav"], index=dd_dates)
        ax.plot(s2.index, s2.values, lw=1.6, color=col, label=nm)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%.1fx" % v))
    ax.legend(fontsize=9)
    ax.grid(alpha=.25)
    ax.set_title("回撤控制方案对比（对数净值）", fontsize=12)
    fig.tight_layout()
    def_png = img(fig)

    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>可转债双低 · 5 只持仓报告</title><style>
body{{font-family:-apple-system,"Segoe UI","Noto Sans CJK SC",Arial,sans-serif;background:#f4f6f8;color:#22303c;margin:0}}
.wrap{{max-width:1150px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:25px;margin:0 0 6px}} h2{{font-size:18px;margin:32px 0 10px;border-left:4px solid {RED};padding-left:10px}}
.sub{{color:#5d6d7e;font-size:13px}}
.card{{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.07);padding:16px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}}
.kpi{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.07)}}
.kpi .v{{font-size:22px;font-weight:700}} .kpi .l{{font-size:12px;color:#7b8a99;margin-top:2px}}
.kpi .s{{font-size:11px;color:#9aa7b4}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff}}
th,td{{padding:6px 8px;border-bottom:1px solid #e6ebef;text-align:right}}
th{{background:#eef3f8;font-weight:600}} td:first-child,th:first-child{{text-align:left}}
tr.hl{{background:#fff7e6}} td.pos{{color:{GREEN}}} td.neg{{color:{RED}}}
img{{max-width:100%}} ul{{line-height:1.8;font-size:13.5px}} p{{font-size:13.5px;line-height:1.75}}
code{{background:#eef3f8;padding:1px 5px;border-radius:4px;font-size:12px}}
.foot{{color:#93a1ad;font-size:11.5px;margin-top:36px;border-top:1px solid #dfe6ec;padding-top:12px}}
.warn{{background:#fff8e6;border-left:4px solid {ORANGE};padding:12px 14px;border-radius:6px;font-size:13px;line-height:1.75}}
</style></head><body><div class="wrap">
<h1>可转债双低策略 · 每期持有 5 只</h1>
<div class="sub">{N['window'][0]}～{N['window'][1]} · 周频调仓 · 单边成本 0.1% · 信号与成交同收盘 · 已剔除 ST 正股、剩余期限≤1年、价格>140、4周动量<-10%</div>

<div class="kpis">
<div class="kpi"><div class="v" style="color:{RED}">{pct(n5['cagr'])}</div><div class="l">年化收益</div><div class="s">总收益 {pct(n5['nav'][-1]-1)}</div></div>
<div class="kpi"><div class="v">{pct(n5['mdd'])}</div><div class="l">最大回撤</div><div class="s">Calmar {n5['calmar']:.2f}</div></div>
<div class="kpi"><div class="v">{n5['sharpe']:.2f}</div><div class="l">Sharpe</div><div class="s">Calmar {n5['calmar']:.2f}</div></div>
<div class="kpi"><div class="v">{pct(n5['lag1'])}</div><div class="l">lag1（次日成交）</div><div class="s">成本 0.3% 时 {pct(n5['cost3'])}</div></div>
</div>

<h2>1. 策略规则（完整版）</h2>
<div class="card">
<p><b>一句话：</b>每个周五收盘，把全市场可转债按「双低得分」从低到高排序，剔除不合格的，买最便宜的 5 只，等权，下周继续。</p>

<h3 style="font-size:14.5px;margin:18px 0 8px">1.1 选债范围（先过滤，再排序）</h3>
<table><thead><tr><th>项目</th><th>规则</th><th>说明</th></tr></thead><tbody>
<tr><td>品种</td><td>沪深两市可转债（CB）</td><td>剔除可交换债 EB（代码 132xxx）</td></tr>
<tr><td>上市时间</td><td>≥ 30 天</td><td>避开上市初期无溢价率数据、价格失真</td></tr>
<tr><td>价格</td><td>80 ～ <b>140</b> 元</td><td>原基准 150，调优后收紧到 140；>140 的券弹性差、强赎风险高</td></tr>
<tr><td>转股溢价率</td><td>-50% ～ 200%</td><td>不设上限收紧（实测收紧到 50%/30% 反而降收益）</td></tr>
<tr><td>发行规模</td><td>0.3 ～ 5.0 亿元</td><td>小盘转债是双低超额收益的主要来源</td></tr>
<tr><td>剩余期限</td><td><b>&gt; 1 年</b></td><td>剔除临近到期/强赎博弈的券，调优新增</td></tr>
<tr><td>4 周动量</td><td><b>≥ -10%</b></td><td>近 4 周跌幅超过 10% 的不买，避免接飞刀</td></tr>
<tr><td>正股状态</td><td>剔除 ST / *ST</td><td>实盘风控要求，回测约损失 1.2pp 年化</td></tr>
<tr><td>强赎</td><td>公告实施强赎/到期赎回的券剔除</td><td>从公告日起剔除，不等退市</td></tr>
<tr><td>退市</td><td>距退市 &lt; 10 个交易日剔除</td><td>避免持有到摘牌</td></tr>
<tr><td>数据</td><td>收盘价、转股价值、溢价率必须有效</td><td>价格为 0 或缺失视为数据错误，剔除</td></tr>
</tbody></table>

<h3 style="font-size:14.5px;margin:18px 0 8px">1.2 得分公式</h3>
<pre style="background:#f7f9fb;padding:12px;border-radius:6px;font-size:13px;line-height:1.7">双低得分 = 收盘价(元) + 转股溢价率(%) + 1.0 × 发行规模(亿元)

例：价格 123.8 + 溢价率 45.4 + 规模 3.2 = 172.4</pre>
<p style="color:#7b8a97;font-size:12.5px;margin:6px 0 0">得分越低越“便宜”。价格和溢价率是“双低”的两条腿，规模项把小盘券往前排；三项权重 1:1:1 经过网格验证，不是过拟合的尖点。</p>

<h3 style="font-size:14.5px;margin:18px 0 8px">1.3 建仓与换仓</h3>
<table><thead><tr><th>环节</th><th>规则</th></tr></thead><tbody>
<tr><td>调仓频率</td><td>每周一次，周五收盘（节假日顺延到前一个交易日）</td></tr>
<tr><td>持仓数量</td><td><b>5 只</b>，等权，各 20%</td></tr>
<tr><td>换仓方式</td><td>每周把目标组合与当前持仓对比：掉出前 5 的卖出，新进前 5 的买入，仍在名单里的不动</td></tr>
<tr><td>不设缓冲</td><td>不做“排名缓冲”，排名跌出前 5 就换出</td></tr>
<tr><td>无止损止盈</td><td>不设单券止损/止盈、不设组合回撤清仓（实测都会降低收益）</td></tr>
<tr><td>费用</td><td>单边 0.1%，按换手双边计</td></tr>
<tr><td>成交价假设</td><td>回测按“信号日收盘价”成交（略乐观）；另给 lag1（下周收盘成交）口径做参考</td></tr>
</tbody></table>

<h3 style="font-size:14.5px;margin:18px 0 8px">1.4 伪代码</h3>
<pre style="background:#f7f9fb;padding:12px;border-radius:6px;font-size:12.5px;line-height:1.7">for 每个周五 d:
    snap = 当日全部可转债行情 + 基础信息
    snap = snap[上市≥30天 &amp; 80≤价格≤140 &amp; -50&lt;溢价率&lt;200
                &amp; 0.3≤规模≤5 &amp; 剩余期限&gt;1年
                &amp; 4周动量≥-10% &amp; 正股非ST
                &amp; 无强赎公告 &amp; 距退市&gt;10个交易日]
    snap["score"] = 收盘价 + 溢价率 + 规模
    target = snap.sort_values("score").head(5)
    target_weight = 1 / len(target)
    卖出(当前持仓 - target)；买入(target - 当前持仓)；等权
</pre>
<p style="color:#7b8a97;font-size:12.5px;margin:6px 0 0">实际脚本：<code>code/weekly_signal.py</code>（参数默认即本规则），可加 <code>--n</code>、<code>--max-price</code>、<code>--min-mom</code>、<code>--min-maturity-days</code> 调整。</p>
</div>

<h2>2. 当前持仓（信号日 2026-12-04，10 万本金）</h2>
<div class="card" style="overflow:auto">
<table><thead><tr><th>#</th><th>代码</th><th>转债</th><th>正股</th><th>价格</th><th>溢价率</th><th>规模(亿)</th><th>4周动量</th><th>得分</th><th>张数</th><th>金额(元)</th></tr></thead>
<tbody>{rows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">等权 20%，每只约 2 万元；1 手 = 10 张，按 2026-12-04 收盘价估算，实际下单前按当天价格重算。仅供参考，不构成投资建议。</p></div>

<h2>3. 这 5 只的正股是做什么的</h2>
<div class="card"><ul>{biz}</ul></div>

<h2>4. 与 10 只版本的对比</h2>
<div class="card" style="overflow:auto"><table><thead><tr><th>持仓只数</th><th>年化</th><th>最大回撤</th><th>Sharpe</th><th>lag1 年化</th><th>成本0.3%</th></tr></thead><tbody>{comp}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">5 只年化最高（30.8%），但集中度也最高；8 只 Sharpe 最高、对执行延迟更不敏感。</p></div>

<h2>5. 月频调仓 vs 组合回撤控制</h2>
<div class="card"><table><thead><tr><th>方案</th><th>年化</th><th>最大回撤</th><th>Sharpe</th><th>Calmar</th></tr></thead>
<tbody>{def_tab}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">回撤控制规则：组合净值从高点回撤触及阈值后，仓位按比例下调（其余持现金），回撤回到阈值一半以内时恢复满仓。月频为每 4 周调仓一次。</p></div>
<div class="card" style="margin-top:14px"><img src="data:image/png;base64,{def_png}"></div>

<h2>6. 年度收益与年度回撤</h2>
<div class="card" style="overflow:auto"><table><thead><tr>
<th>年份</th><th>5只收益</th><th>5只年内回撤</th><th>5只波动率</th><th>5只Sharpe</th>
<th>10只收益</th><th>10只年内回撤</th><th>10只Sharpe</th></tr></thead>
<tbody>{ytab}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">年内回撤为该自然年内净值相对年内高点的最大跌幅，不跨年；波动率为周收益年化。</p></div>

<h2>7. 前 6 次最大回撤（5 只版本）</h2>
<div class="card" style="overflow:auto"><table><thead><tr>
<th>高点日期</th><th>谷底日期</th><th>修复日期</th><th>回撤幅度</th><th>总时长</th><th>下跌时长</th></tr></thead>
<tbody>{dd_rows}</tbody></table>
<p style="color:#7b8a97;font-size:12px;margin:8px 0 0">按回撤深度排序；时长为周数（按周度净值估算）。</p></div>

<h2>8. 净值与回撤</h2>
<div class="card"><img src="data:image/png;base64,{eq}"></div>
<div class="card" style="margin-top:14px"><img src="data:image/png;base64,{dd}"></div>

<h2>9. 风险提示</h2>
<div class="card"><div class="warn">
<b>执行延迟是最大的敌人</b>：5 只版本如果不能在周五收盘成交、要拖到下一周，年化会从 {pct(n5['cagr'])} 掉到 {pct(n5['lag1'])}。
单只权重 20%，任何一只停牌、强赎或大幅回撤都会明显影响净值。<br>
<b>集中度风险</b>：2025 年单年 +76%，2023 年仅 +3%，年度波动很大，要能承受单年不赚钱甚至回撤 18% 的情况。<br>
<b>规则本身无止损</b>：靠每周按双低得分换仓退出，前面已验证显式止盈止损会降低收益。<br>
<b>数据口径</b>：ST 过滤使用当前正股名称回溯剔除，存在轻微未来函数，实盘按当天 ST 状态执行即可。
</div></div>

<div class="foot">生成：<code>code/report_top5.py</code>；回测数据 <code>data_summary/n_sweep.json</code>（N=3/5/8/10/15 对照）。数据区间 {N['window'][0]}～{N['window'][1]}，原始数据为研究包内置缓存。</div>
</div></body></html>"""
    path = os.path.join(REPORTS, "16_cb_top5.html")
    open(path, "w", encoding="utf-8").write(html)
    print("wrote", path, "%.0f KB" % (os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
