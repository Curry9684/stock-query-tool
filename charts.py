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
    ┌──────────────────┬─────────────┐
    │ 日 K 線圖 + 均線   │             │
    ├──────────────────┤  收盤價折線  │
    │ 成交量            │             │
    ├────────┬─────────┴─────────────┤
    │ 文字摘要 │  圓餅圖  │   圖例      │
    └────────┴─────────┴─────────────┘

    K 線與成交量共用一條時間軸（日期只在下方標一次），和看盤軟體一樣。
"""
import matplotlib
matplotlib.use("Agg")                      # 先設不開視窗的後端，由 GUI 自行接手畫布
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib import font_manager as fm
from matplotlib.ticker import FuncFormatter

__all__ = ["setup_font", "draw_kline", "draw_volume", "draw_line",
           "draw_pie", "build_figure", "save_figure", "CHART_KINDS",
           "CHINESE_FONT"]

# 台股配色：紅=上漲、綠=下跌
UP_COLOR = "#d32f2f"
DOWN_COLOR = "#00897b"
FLAT_COLOR = "#78909c"
PIE_COLORS = ["#e57373", "#64b5f6", "#ffb74d"]   # 外資 / 投信 / 自營商

# 均線（移動平均線）：最近 N 天收盤價的平均，把每天的漲跌雜訊抹平，只留趨勢。
#   MA5  一週  → 短期　MA20 一個月 → 中期　MA60 一季 → 長期
# 資料不夠長的期間會自動不畫，例如近一月只有 22 天，就畫不出 MA60。
MA_SPECS = [(5, "#1e88e5"), (20, "#fb8c00"), (60, "#8e24aa")]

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
    """
    挑一個系統裝得到的中文字體，否則圖上的中文會變成一堆空心方框。
    回傳選中的字體名稱；一個都沒找到回 None，讓 GUI 可以提醒使用者。
    """
    plt.rcParams["axes.unicode_minus"] = False     # 負號不要變成亂碼
    plt.rcParams["font.size"] = 9
    available = {f.name for f in fm.fontManager.ttflist}
    for name in _FONT_CANDIDATES:
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            return name
    return None


# 模組載入時就決定好。GUI 會讀這個值，None 代表這台電腦沒有中文字體。
CHINESE_FONT = setup_font()


def _blank(ax, msg):
    ax.text(0.5, 0.5, msg, ha="center", va="center",
            transform=ax.transAxes, color="#90a4ae")
    ax.set_xticks([])
    ax.set_yticks([])


def _date_axis(ax, dates):
    """交易日多的時候自動減少刻度，避免日期標籤疊在一起。"""
    n = len(dates)
    step = max(1, n // 8)
    idx = list(range(0, n, step))
    ax.set_xticks(idx)
    ax.set_xticklabels([dates[i].strftime("%m/%d") for i in idx],
                       rotation=0 if n <= 12 else 30,
                       ha="center" if n <= 12 else "right", fontsize=8.5)


def _lots_formatter(peak):
    """
    成交量刻度格式。8 萬比 80000 好讀，但整張圖要統一單位，
    不能上面寫「1 萬」下面寫「5,000」，所以看整體最大值決定一次就好。
    """
    use_wan = peak >= 100000
    def fmt(v, _pos=None):
        v = abs(v)
        if use_wan:
            return "%.0f 萬" % (v / 10000) if v else "0"
        return format(int(v), ",")
    return fmt


def _xlim(n):
    """x 軸範圍。只有一根時要置中，否則蠟燭會偏到一邊。"""
    if n <= 1:
        return -0.5, 0.5
    return -0.8, n - 0.2


def _bar_width(n):
    """根數很少的時候（例如近三天）蠟燭要變細，不然三根就變成三塊大色塊。"""
    if n <= 3:
        return 0.28
    if n <= 6:
        return 0.40
    return 0.6


def _ma(price, price_full, period):
    """
    算 N 日均線，並對齊到「畫面上顯示的那段期間」。

    重點：均線一定要連同顯示區間「之前」的歷史一起算。
    例如畫近一月（22 天）的 MA20，最左邊那一天的 MA20 需要它前面 20 天的收盤價，
    所以 stock_api 會多抓幾個月，多出來的只拿來算均線、不畫出來。

    回傳 (均線值, 有效點數)。資料不夠算的位置會是 NaN。
    """
    base = price_full if (price_full is not None
                          and not price_full.empty
                          and len(price_full) >= len(price)) else price
    close = base["Close"].astype(float).reset_index(drop=True)
    ma = close.rolling(period).mean()
    shown = ma.iloc[-len(price):].reset_index(drop=True)
    return shown, int(shown.notna().sum())


# ---------- K 線圖 ----------
def draw_kline(ax, price, price_full=None, show_dates=True):
    """
    日 K 線：每根蠟燭的實體 = 開盤↔收盤，上下影線 = 最高↔最低。
    用 x 軸索引而非真實日期，這樣週末與休市日不會留下空白。
    另外疊上均線（MA），把每天的漲跌雜訊抹平，只留下趨勢方向。
    """
    if price is None or price.empty:
        ax.set_title("日 K 線圖", fontweight="bold", fontsize=11)
        _blank(ax, "無股價資料")
        return

    dates = list(price["Date"])
    n = len(price)
    body_w = _bar_width(n)
    for i, (_, r) in enumerate(price.iterrows()):
        o, h, l, c = r["Open"], r["High"], r["Low"], r["Close"]
        if any(x != x for x in (o, h, l, c)):      # NaN 檢查
            continue
        color = UP_COLOR if c > o else (DOWN_COLOR if c < o else FLAT_COLOR)
        ax.vlines(i, l, h, color=color, linewidth=1, zorder=2)          # 上下影線
        height = abs(c - o)
        if height < (h - l) * 0.002 or height == 0:            # 開收同價畫一條橫線
            ax.hlines(c, i - body_w / 2, i + body_w / 2, color=color,
                      linewidth=1.6, zorder=2)
        else:
            ax.add_patch(plt.Rectangle((i - body_w / 2, min(o, c)), body_w, height,
                                       facecolor=color, edgecolor=color, zorder=2))

    # 均線：點數太少畫出來只是一小截，反而誤導，所以要蓋過顯示區間六成以上才畫
    drawn = []
    need = max(2, int(n * 0.6))
    lows = [float(price["Low"].min())]
    highs = [float(price["High"].max())]
    for period, color in MA_SPECS:
        series, valid = _ma(price, price_full, period)
        if valid >= need:
            ax.plot(range(n), series, color=color, linewidth=1.3,
                    label="MA%d" % period, zorder=3, alpha=0.95)
            drawn.append(period)
            lows.append(float(series.min()))      # 均線可能跑到最高最低價之外
            highs.append(float(series.max()))

    title = "日 K 線圖"
    if drawn:
        title += "（含 %s 均線）" % "、".join("MA%d" % d for d in drawn)
    ax.set_title(title, fontweight="bold", fontsize=11, pad=16 if drawn else 6)
    if drawn:
        # 圖例放在圖框「外面的上方」，才不會蓋到蠟燭
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=len(drawn),
                  frameon=False, fontsize=8.5, handlelength=1.6,
                  columnspacing=1.6, borderpad=0)

    ax.set_xlim(*_xlim(n))
    ax.set_ylabel("價格（元）", fontsize=9.5)
    ax.tick_params(labelsize=8.5)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    if show_dates:
        _date_axis(ax, dates)
    else:
        ax.tick_params(labelbottom=False)       # 日期交給正下方的成交量圖標，不重複
    # 自己決定上下範圍並留白，否則最高那根的上影線會貼著圖框被切掉
    lo, hi = min(lows), max(highs)
    span = hi - lo
    pad = span * 0.08 if span > 0 else max(hi * 0.02, 0.5)
    ax.set_ylim(lo - pad, hi + pad)
    if n == 1:
        # 只有一天時把尺度放大才看得出蠟燭，但不能把當天的最高最低切掉
        c = float(price["Close"].iloc[0])
        ax.set_ylim(min(lo - pad, c * 0.97), max(hi + pad, c * 1.03))


# ---------- 成交量長條圖 ----------
def draw_volume(ax, price, show_dates=True):
    """成交量長條圖，顏色跟著當天漲跌走，放在 K 線正下方並共用同一條時間軸。"""
    if price is None or price.empty:
        ax.set_title("成交量", fontweight="bold", fontsize=10.5)
        _blank(ax, "無成交量資料")
        return

    colors = []
    for _, r in price.iterrows():
        o, c = r["Open"], r["Close"]
        colors.append(UP_COLOR if c > o else (DOWN_COLOR if c < o else FLAT_COLOR))

    lots = price["Lots"].astype(float).fillna(0)
    ax.bar(range(len(price)), lots, color=colors, width=_bar_width(len(price)), zorder=2)

    avg = lots.mean()
    title = "成交量"
    if avg > 0:
        # 均量寫進標題，不再用圖例方塊，免得蓋住長條
        title += "（虛線＝均量 %s 張）" % format(int(avg), ",")
        ax.axhline(avg, color="#5c6bc0", linestyle="--", linewidth=1, zorder=3)
    ax.set_title(title, fontweight="bold", fontsize=10.5, pad=6)

    ax.set_xlim(*_xlim(len(price)))
    ax.set_ylabel("張", fontsize=9.5, rotation=0, labelpad=12, va="center")
    ax.yaxis.set_major_formatter(FuncFormatter(_lots_formatter(float(lots.max() or 0))))
    ax.tick_params(labelsize=8.5)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    if show_dates:
        _date_axis(ax, list(price["Date"]))


# ---------- 折線圖 ----------
def draw_line(ax, price):
    """收盤價折線圖，標出期間最高與最低點。"""
    ax.set_title("收盤價走勢（折線圖）", fontweight="bold", fontsize=11, pad=6)
    if price is None or price.empty:
        _blank(ax, "無股價資料")
        return

    close = price["Close"].astype(float).reset_index(drop=True)
    x = range(len(price))
    rise = close.iloc[-1] >= close.iloc[0]
    color = UP_COLOR if rise else DOWN_COLOR

    ax.plot(x, close, color=color, linewidth=1.8,
            marker="o" if len(price) <= 30 else None, markersize=3, zorder=3)

    # 先把 y 範圍留好上下空間，標註才不會被圖框切掉
    lo, hi = float(close.min()), float(close.max())
    span = hi - lo
    pad = span * 0.14 if span > 0 else max(hi * 0.03, 0.5)
    ax.set_ylim(lo - pad, hi + pad)
    ax.fill_between(x, close, lo - pad, color=color, alpha=0.08, zorder=1)

    if len(price) > 1:
        hi_i, lo_i = int(close.idxmax()), int(close.idxmin())
        for i, label, dy, va in ((hi_i, "最高 %.2f" % close.iloc[hi_i], 10, "bottom"),
                                 (lo_i, "最低 %.2f" % close.iloc[lo_i], -10, "top")):
            # 靠近左右邊緣的標註往內推，避免被圖框切掉
            ha = "center"
            if i <= len(price) * 0.08:
                ha = "left"
            elif i >= len(price) * 0.92:
                ha = "right"
            ax.annotate(label, (i, close.iloc[i]), textcoords="offset points",
                        xytext=(0, dy), ha=ha, va=va, fontsize=8.5, color="#37474f",
                        bbox=dict(boxstyle="round,pad=0.22", facecolor="white",
                                  edgecolor="none", alpha=0.75))

    ax.set_ylabel("收盤價（元）", fontsize=9.5)
    ax.tick_params(labelsize=8.5)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    _date_axis(ax, list(price["Date"]))
    if len(price) == 1:
        c = close.iloc[0]
        ax.set_ylim(c * 0.97, c * 1.03)


# ---------- 圓餅圖 ----------
def draw_pie(ax, chip, legend_ax=None, scale=1.0):
    """
    三大法人買進占比圓餅圖。
    用「買進量」而不是淨買賣超，因為淨額可能有負數，圓餅圖畫不出負的扇形。

    圖例另外畫在 legend_ax 這塊獨立區域，和圓餅分開，兩者就不可能互相蓋住。
    """
    ax.set_title("三大法人買進占比（圓餅圖）", fontweight="bold",
                 fontsize=10.5 * scale, pad=6)
    if legend_ax is not None:
        legend_ax.axis("off")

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
    explode = [0.06 if v / total < 0.1 else 0 for v in values]
    wedges, _, _ = ax.pie(
        values, colors=colors, startangle=90, explode=explode, radius=1.0,
        # 小扇形上的百分比會互相壓住，只在大扇形標示；完整數字看旁邊的圖例
        autopct=lambda pct: "%.1f%%" % pct if pct >= 12 else "",
        pctdistance=0.66,
        textprops={"fontsize": 9 * scale, "color": "white", "fontweight": "bold"},
        wedgeprops={"edgecolor": "white", "linewidth": 1.4},
    )
    ax.axis("equal")

    entries = ["%s　%s 張（%.1f%%）" % (n, format(int(v), ","), v / total * 100)
               for n, v in zip(labels, values)]
    target = legend_ax if legend_ax is not None else ax
    target.legend(wedges, entries, loc="center left", bbox_to_anchor=(0, 0.5),
                  fontsize=8.5 * scale, frameon=False, handlelength=1.1,
                  labelspacing=0.9 * scale)


# ---------- 左下角的文字摘要 ----------
def _summary_lines(analysis):
    """把分析結果整理成兩欄文字，填滿左下角那塊空間。"""
    p = (analysis or {}).get("price", {})
    chip = (analysis or {}).get("chip", {})
    if not p:
        return [], []

    left = [
        "期間漲跌　%+.2f 元（%+.2f%%）" % (p.get("漲跌", 0), p.get("漲跌幅") or 0),
        "期間高低　%.2f ～ %.2f 元" % (p.get("最低") or 0, p.get("最高") or 0),
        "上漲機率　%.0f%%（漲 %d 天 / 跌 %d 天）"
        % (p.get("上漲機率") or 0, p.get("上漲天數", 0), p.get("下跌天數", 0)),
    ]
    right = [
        "年化波動率　%s"
        % (("%.1f%%" % p["年化波動率"]) if p.get("年化波動率") else "資料不足"),
        "風險等級　%s" % p.get("風險等級", "—"),
    ]
    if chip:
        net = chip.get("三大法人淨額", 0)
        right.append("三大法人　%s %s 張"
                     % (chip.get("主力方向", ""),
                        ("+" if net > 0 else "") + format(int(net), ",")))
    return left, right


# ---------- 可以選擇要看哪一張圖 ----------
# (畫面上的按鈕文字, 內部代號)。四張擠在一起時每張都小，
# 所以預設讓使用者一次只看一張，需要整體對照時再切到「四張一起看」。
CHART_KINDS = [
    ("日 K 線", "kline"),
    ("成交量", "volume"),
    ("收盤價折線", "line"),
    ("三大法人圓餅", "pie"),
    ("四張一起看", "all"),
]


def _keep_top_inches(fig, gs, inches):
    """讓圖框上緣永遠距離圖片頂端固定的實際高度，而不是固定比例。"""
    def apply(_event=None):
        h = fig.get_figheight()
        if h <= 0:
            return
        gs.update(top=max(0.5, 1 - inches / h))
        # gs.update() 只會重排 pyplot 管理的圖，嵌在 tkinter 裡的圖要自己重排
        for ax in fig.axes:
            ss = ax.get_subplotspec()
            if ss is not None and ss.get_gridspec() is gs:
                ax.set_position(ss.get_position(fig))
    apply()
    # GUI 把 Figure 嵌進視窗後，視窗大小改變會觸發 resize_event，這時重算
    fig.canvas.mpl_connect("resize_event", apply)


def _build_single(fig, kind, price, price_full, chip):
    """單張模式：一張圖獨占整個畫面，看得清楚很多。"""
    if kind == "pie":
        # 上下多留白，否則圓餅會把整個高度吃滿、頂到圖的邊緣
        gs = fig.add_gridspec(1, 2, width_ratios=[1.15, 1], wspace=0.02,
                              left=0.05, right=0.95, top=0.84, bottom=0.08)
        ax = fig.add_subplot(gs[0, 0])
        draw_pie(ax, chip, legend_ax=fig.add_subplot(gs[0, 1]), scale=1.45)
        # 標題改由整張圖置中，不然會偏在圓餅那一半的中央、看起來歪掉
        ax.set_title("")
        fig.text(0.5, 0.885, "三大法人買進占比（圓餅圖）",
                 ha="center", va="top", fontsize=12, fontweight="bold")
        return

    gs = fig.add_gridspec(1, 1, left=0.085, right=0.97, top=0.88, bottom=0.14)
    ax = fig.add_subplot(gs[0, 0])
    if kind == "kline":
        draw_kline(ax, price, price_full, show_dates=True)
        # K 線上方要疊三層：大標題、小標題、均線圖例。用比例留白的話，
        # 視窗一矮（Windows 預設 1200x820 就會）三層就擠在一起，
        # 所以改成固定留 0.85 吋，視窗拉大拉小都跟著重算。
        _keep_top_inches(fig, gs, 0.85)
    elif kind == "volume":
        draw_volume(ax, price)
    else:
        draw_line(ax, price)


# ---------- 組成一整張圖 ----------
def build_figure(data, analysis=None, title="", figsize=(11, 7), dpi=100, kind="all"):
    """
    回傳一個 matplotlib Figure，含四張圖。GUI 直接把它交給 FigureCanvasTkAgg。
    data 是 import_database.build_all() 的輸出。

    版面
        ┌──────────────────┬─────────────┐
        │ 日 K 線圖 + 均線   │             │
        ├──────────────────┤  收盤價折線  │   ← K 線與成交量共用一條時間軸，
        │ 成交量            │             │      日期只標在成交量下方一次
        ├────────┬─────────┴─────────────┤
        │ 文字摘要 │  圓餅圖  │   圖例      │   ← 圓餅與圖例各佔一塊，不會互相蓋住
        └────────┴─────────┴─────────────┘
    """
    price = data.get("price")
    price_full = data.get("price_full")
    chip = (analysis or {}).get("chip", {})

    fig = Figure(figsize=figsize, dpi=dpi)
    fig.patch.set_facecolor("white")

    if kind != "all":
        _build_single(fig, kind, price, price_full, chip)
        if title:
            fig.suptitle(title, fontsize=13, fontweight="bold", y=0.975)
        return fig

    outer = fig.add_gridspec(2, 1, height_ratios=[3.0, 1.2], hspace=0.30,
                             left=0.075, right=0.975, top=0.875, bottom=0.06)

    # 上半：左邊 K 線＋成交量（共用 x 軸），右邊折線圖
    top = outer[0].subgridspec(2, 2, height_ratios=[2.3, 1.0],
                              width_ratios=[1.15, 1], hspace=0.22, wspace=0.22)
    ax_k = fig.add_subplot(top[0, 0])
    ax_v = fig.add_subplot(top[1, 0], sharex=ax_k)
    ax_line = fig.add_subplot(top[:, 1])

    draw_kline(ax_k, price, price_full, show_dates=False)
    draw_volume(ax_v, price)
    draw_line(ax_line, price)

    # 下半：文字摘要 / 圓餅 / 圓餅圖例
    bottom = outer[1].subgridspec(1, 3, width_ratios=[1.45, 0.7, 1.0], wspace=0.05)
    ax_txt = fig.add_subplot(bottom[0, 0])
    ax_pie = fig.add_subplot(bottom[0, 1])
    ax_leg = fig.add_subplot(bottom[0, 2])

    ax_txt.axis("off")
    left, right = _summary_lines(analysis)
    if left:
        ax_txt.text(0, 0.92, "\n".join(left), va="top", ha="left", fontsize=9.5,
                    linespacing=1.95, color="#263238")
    if right:
        ax_txt.text(0.56, 0.92, "\n".join(right), va="top", ha="left", fontsize=9.5,
                    linespacing=1.95, color="#263238")

    draw_pie(ax_pie, chip, legend_ax=ax_leg)

    if title:
        # y 寫死，否則視窗拉寬時主標題會跟 K 線圖的標題疊在一起
        fig.suptitle(title, fontsize=13, fontweight="bold", y=0.975)
    return fig


def save_figure(fig, path):
    """把圖存成 PNG，報告或簡報要用圖的時候方便。"""
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    return path
