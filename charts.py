# -*- coding: utf-8 -*-
"""
charts.py — Matplotlib（資料視覺化模組）
==========================================
系統第四棒。把 Analyze Data 的結果畫成圖，再由 GUI 嵌進視窗。

    Request Function → Import Database → Analyze Data → [ Matplotlib ] → GUI
                                                              ↑ 本檔案

四種圖表（對應簡報）
    K 線圖        一天一根蠟燭，融合開高低收 OHLC。台股配色：紅漲、綠跌。
    成交量長條圖  放在 K 線正下方，長條越高代表當天交易熱度與資金量越大。
    折線圖        用收盤價連成趨勢線，收盤價被視為最重要的價格資訊。
    圓餅圖        三大法人買進金額占比，看資金集中在哪一方。

版面安排
    ┌─────────────┬──────────┐
    │   K 線圖     │  折線圖  │
    ├─────────────┼──────────┤
    │  成交量      │  圓餅圖  │
    └─────────────┴──────────┘
"""
import matplotlib
matplotlib.use("Agg")                      # 先設不開視窗的後端，由 GUI 自行接手畫布
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib import font_manager as fm
import matplotlib.dates as mdates

__all__ = ["setup_font", "draw_kline", "draw_volume", "draw_line",
           "draw_pie", "build_figure", "save_figure"]

# 台股配色：紅=上漲、綠=下跌
UP_COLOR = "#d32f2f"
DOWN_COLOR = "#00897b"
FLAT_COLOR = "#78909c"
PIE_COLORS = ["#e57373", "#64b5f6", "#ffb74d"]   # 外資 / 投信 / 自營商

INVESTORS = ["外資", "投信", "自營商"]

# 中文字體候選，依序尋找第一個系統裝得到的。
# 三個平台都列進去，Windows 同學跑才不會整張圖變空心方框。
_FONT_CANDIDATES = [
    # macOS
    "PingFang TC", "Heiti TC", "Apple LiGothic", "LiHei Pro",
    "Hiragino Sans GB", "STHeiti", "Arial Unicode MS",
    # Windows
    "Microsoft JhengHei", "Microsoft YaHei", "MingLiU", "SimHei", "SimSun",
    # Linux
    "Noto Sans CJK TC", "Noto Sans CJK SC", "WenQuanYi Micro Hei",
    "Source Han Sans TW",
]


def setup_font():
    """挑一個系統裝得到的中文字體，否則圖上的中文會變成一堆空心方框。"""
    available = {f.name for f in fm.fontManager.ttflist}
    for name in _FONT_CANDIDATES:
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            break
    plt.rcParams["axes.unicode_minus"] = False     # 負號不要變成亂碼
    plt.rcParams["font.size"] = 9


setup_font()


def _blank(ax, msg):
    ax.text(0.5, 0.5, msg, ha="center", va="center",
            transform=ax.transAxes, color="#90a4ae")
    ax.set_xticks([])
    ax.set_yticks([])


def _date_axis(ax, dates):
    """交易日多的時候自動減少刻度，避免日期標籤疊在一起。"""
    n = len(dates)
    step = max(1, n // 8)
    ax.set_xticks(range(0, n, step))
    ax.set_xticklabels([dates[i].strftime("%m/%d") for i in range(0, n, step)],
                       rotation=0 if n <= 12 else 30, ha="center" if n <= 12 else "right")


# ---------- K 線圖 ----------
def draw_kline(ax, price):
    """
    日 K 線：每根蠟燭的實體 = 開盤↔收盤，上下影線 = 最高↔最低。
    用 x 軸索引而非真實日期，這樣週末與休市日不會留下空白。
    """
    ax.set_title("日 K 線圖", fontweight="bold")
    if price is None or price.empty:
        _blank(ax, "無股價資料")
        return

    dates = list(price["Date"])
    body_w = 0.6
    for i, (_, r) in enumerate(price.iterrows()):
        o, h, l, c = r["Open"], r["High"], r["Low"], r["Close"]
        if any(x != x for x in (o, h, l, c)):      # NaN 檢查
            continue
        color = UP_COLOR if c > o else (DOWN_COLOR if c < o else FLAT_COLOR)
        ax.vlines(i, l, h, color=color, linewidth=1)          # 上下影線
        height = abs(c - o)
        if height < (h - l) * 0.002 or height == 0:            # 開收同價畫一條橫線
            ax.hlines(c, i - body_w / 2, i + body_w / 2, color=color, linewidth=1.6)
        else:
            ax.add_patch(plt.Rectangle((i - body_w / 2, min(o, c)), body_w, height,
                                       facecolor=color, edgecolor=color))

    ax.set_xlim(-0.8, len(price) - 0.2)
    ax.set_ylabel("價格（元）")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    _date_axis(ax, dates)
    if len(price) == 1:                                        # 只有一天時放大一點才看得到
        c = price["Close"].iloc[0]
        ax.set_ylim(c * 0.97, c * 1.03)


# ---------- 成交量長條圖 ----------
def draw_volume(ax, price):
    """成交量長條圖，顏色跟著當天漲跌走，放在 K 線正下方。"""
    ax.set_title("成交量", fontweight="bold")
    if price is None or price.empty:
        _blank(ax, "無成交量資料")
        return

    dates = list(price["Date"])
    colors = []
    for _, r in price.iterrows():
        o, c = r["Open"], r["Close"]
        colors.append(UP_COLOR if c > o else (DOWN_COLOR if c < o else FLAT_COLOR))

    lots = price["Lots"].astype(float).fillna(0)
    ax.bar(range(len(price)), lots, color=colors, width=0.6)
    avg = lots.mean()
    if avg > 0:
        ax.axhline(avg, color="#5c6bc0", linestyle="--", linewidth=1,
                   label="均量 %s 張" % format(int(avg), ","))
        ax.legend(loc="upper left", fontsize=8, framealpha=0.8)

    ax.set_xlim(-0.8, len(price) - 0.2)
    ax.set_ylabel("張")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    _date_axis(ax, dates)


# ---------- 折線圖 ----------
def draw_line(ax, price):
    """收盤價折線圖，標出期間最高與最低點。"""
    ax.set_title("收盤價走勢（折線圖）", fontweight="bold")
    if price is None or price.empty:
        _blank(ax, "無股價資料")
        return

    close = price["Close"].astype(float)
    x = range(len(price))
    rise = close.iloc[-1] >= close.iloc[0]
    color = UP_COLOR if rise else DOWN_COLOR

    ax.plot(x, close, color=color, linewidth=1.8, marker="o" if len(price) <= 30 else None,
            markersize=3)
    ax.fill_between(x, close, close.min() * 0.995, color=color, alpha=0.08)

    hi_i, lo_i = int(close.idxmax()), int(close.idxmin())
    for i, label in ((hi_i, "最高 %.2f" % close.iloc[hi_i]),
                     (lo_i, "最低 %.2f" % close.iloc[lo_i])):
        if len(price) > 1:
            ax.annotate(label, (i, close.iloc[i]), textcoords="offset points",
                        xytext=(0, 9 if i == hi_i else -16), ha="center", fontsize=8,
                        color="#37474f")

    ax.set_ylabel("收盤價（元）")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    _date_axis(ax, list(price["Date"]))
    if len(price) == 1:
        c = close.iloc[0]
        ax.set_ylim(c * 0.97, c * 1.03)


# ---------- 圓餅圖 ----------
def draw_pie(ax, chip):
    """
    三大法人買進占比圓餅圖。
    用「買進量」而不是淨買賣超，因為淨額可能有負數，圓餅圖畫不出負的扇形。
    """
    ax.set_title("三大法人買進占比（圓餅圖）", fontweight="bold")
    detail = (chip or {}).get("明細", {})
    values, labels, colors = [], [], []
    for i, name in enumerate(INVESTORS):
        v = detail.get(name, {}).get("買進", 0)
        if v and v > 0:
            values.append(v)
            labels.append(name)
            colors.append(PIE_COLORS[i])

    if not values:
        _blank(ax, "無三大法人資料")
        return

    total = sum(values)
    # 小扇形的標籤會互相疊住，所以餅上只放百分比，名稱與張數改放右側圖例
    explode = [0.06 if v / total < 0.1 else 0 for v in values]
    ax.set_position(ax.get_position())
    wedges, _, autotexts = ax.pie(
        values, colors=colors, startangle=90, explode=explode, center=(-0.45, 0),
        # 小扇形上的百分比會互相壓住，只在大扇形標示；完整數字看右側圖例
        autopct=lambda pct: "%.1f%%" % pct if pct >= 15 else "",
        pctdistance=0.68, textprops={"fontsize": 9, "color": "white",
                                     "fontweight": "bold"},
        wedgeprops={"edgecolor": "white", "linewidth": 1.5},
    )
    # 圖例放在座標區「內部」的右側；放到外面會被圖邊切掉
    ax.legend(
        wedges,
        ["%s　%s 張（%.1f%%）" % (n, format(int(v), ","), v / total * 100)
         for n, v in zip(labels, values)],
        loc="center right", bbox_to_anchor=(1.0, 0.5),
        fontsize=8.5, frameon=False,
    )
    ax.axis("equal")


# ---------- 組成一整張圖 ----------
def build_figure(data, analysis=None, title="", figsize=(11, 7), dpi=100):
    """
    回傳一個 matplotlib Figure，含四張圖。GUI 直接把它交給 FigureCanvasTkAgg。
    data 是 import_database.build_all() 的輸出。
    """
    price = data.get("price")
    chip = (analysis or {}).get("chip", {})

    fig = Figure(figsize=figsize, dpi=dpi)
    fig.patch.set_facecolor("white")
    gs = fig.add_gridspec(3, 2, height_ratios=[2, 1, 1.4],
                          hspace=0.55, wspace=0.25,
                          left=0.07, right=0.97, top=0.90, bottom=0.08)

    draw_kline(fig.add_subplot(gs[0, 0]), price)
    draw_volume(fig.add_subplot(gs[1, 0]), price)
    draw_line(fig.add_subplot(gs[0:2, 1]), price)
    draw_pie(fig.add_subplot(gs[2, 1]), chip)

    # 左下角放一塊文字摘要，把分析結果跟圖放在一起看
    ax = fig.add_subplot(gs[2, 0])
    ax.axis("off")
    p = (analysis or {}).get("price", {})
    if p:
        lines = [
            "期間漲跌　%+.2f 元（%+.2f%%）" % (p.get("漲跌", 0), p.get("漲跌幅") or 0),
            "上漲機率　%.0f%%　（漲 %d 天 / 跌 %d 天）"
            % (p.get("上漲機率") or 0, p.get("上漲天數", 0), p.get("下跌天數", 0)),
            "年化波動率　%s　風險等級 %s"
            % (("%.1f%%" % p["年化波動率"]) if p.get("年化波動率") else "資料不足",
               p.get("風險等級", "—")),
        ]
        if chip:
            net = chip.get("三大法人淨額", 0)
            lines.append("三大法人　%s　%s 張"
                         % (chip.get("主力方向", ""),
                            ("+" if net > 0 else "") + format(int(net), ",")))
        ax.text(0, 0.95, "\n".join(lines), va="top", ha="left", fontsize=9.5,
                linespacing=1.9, color="#263238")

    if title:
        fig.suptitle(title, fontsize=13, fontweight="bold")
    return fig


def save_figure(fig, path):
    """把圖存成 PNG，報告或簡報要用圖的時候方便。"""
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    return path
