# -*- coding: utf-8 -*-
"""
analyze_data.py — Analyze Data（數據分析模組）
================================================
系統第三棒。把 Import Database 整理好的 DataFrame 做清理與運算，
轉成可視化、可解讀的分析結果。

    Request Function → Import Database → [ Analyze Data ] → Matplotlib → GUI
                                               ↑ 本檔案

三個分析面向（對應簡報）
    一、漲跌分析：漲跌金額／幅度、期間高低、上漲機率、年化波動率、風險等級
    二、籌碼分析：三大法人資金流向、多空力道、主力方向、與大盤同向或逆勢
    三、連買連賣：連續買超／賣超天數、連買後隔日平均漲幅與勝率

所有函式都只吃 DataFrame、只回傳 dict 或 DataFrame，不印任何東西、不畫圖，
方便 GUI 跟製圖模組各自取用。
"""
import math
import pandas as pd

__all__ = [
    "price_analysis", "chip_analysis", "streak_analysis", "streak_backtest",
    "market_compare", "valuation_analysis", "revenue_analysis",
    "financial_analysis", "analyze_all",
]

INVESTORS = ["外資", "投信", "自營商"]


def _safe_pct(now, before):
    return (now - before) / before * 100 if before else None


# ---------- 一、漲跌分析 ----------
def price_analysis(df):
    """
    回傳 dict：
        交易日數 期初收盤 期末收盤 漲跌 漲跌幅 最高 最高日 最低 最低日 振幅
        上漲天數 下跌天數 平盤天數 上漲機率 下跌機率
        平均成交量(張) 最新成交量(張) 量能比 年化波動率 風險等級
    """
    if df is None or df.empty:
        return {}

    close = df["Close"].dropna()
    first, last = close.iloc[0], close.iloc[-1]

    # 基準價＝查詢區間「第一個交易日的前一日收盤」。
    # 證交所有給每日漲跌價差，所以用 收盤 − 漲跌 就能回推，不必多抓一天。
    # 沒有這個基準的話，查「當天」會變成期初＝期末，漲跌永遠是 0。
    first_chg = df["Change"].iloc[0]
    baseline = first
    if pd.notna(first_chg) and (first - first_chg) > 0:
        baseline = first - first_chg
    hi_idx, lo_idx = df["High"].idxmax(), df["Low"].idxmin()
    hi, lo = df.loc[hi_idx, "High"], df.loc[lo_idx, "Low"]

    # 漲跌天數：證交所有給漲跌欄，但期間只有一天時以自身漲跌為準
    chg = df["Change"].fillna(0)
    ups = int((chg > 0).sum())
    downs = int((chg < 0).sum())
    flats = int((chg == 0).sum())
    total = ups + downs + flats

    # 波動度：日報酬率標準差年化（一年約 252 個交易日）
    rets = close.pct_change().dropna()
    vol = float(rets.std() * math.sqrt(252) * 100) if len(rets) >= 2 else None
    if vol is None:
        level = "資料不足"
    elif vol < 20:
        level = "低"
    elif vol < 35:
        level = "中"
    elif vol < 50:
        level = "高"
    else:
        level = "極高"

    lots = df["Lots"].dropna().astype(float)
    avg_lots = float(lots.mean()) if len(lots) else None
    last_lots = float(lots.iloc[-1]) if len(lots) else None

    return {
        "交易日數": len(df),
        "起日": df["Date"].iloc[0].strftime("%Y-%m-%d"),
        "迄日": df["Date"].iloc[-1].strftime("%Y-%m-%d"),
        "基準收盤": float(baseline),
        "期初收盤": float(first),
        "期末收盤": float(last),
        "漲跌": float(last - baseline),
        "漲跌幅": _safe_pct(last, baseline),
        "最高": float(hi),
        "最高日": df.loc[hi_idx, "Date"].strftime("%Y-%m-%d"),
        "最低": float(lo),
        "最低日": df.loc[lo_idx, "Date"].strftime("%Y-%m-%d"),
        "振幅": _safe_pct(hi, lo),
        "上漲天數": ups,
        "下跌天數": downs,
        "平盤天數": flats,
        "上漲機率": ups / total * 100 if total else None,
        "下跌機率": downs / total * 100 if total else None,
        "平均成交量": avg_lots,
        "最新成交量": last_lots,
        "量能比": last_lots / avg_lots * 100 if (avg_lots and last_lots) else None,
        "年化波動率": vol,
        "風險等級": level,
    }


# ---------- 二、籌碼分析 ----------
def chip_analysis(acc_df, inst_df=None):
    """
    吃 institution_acc_df 的累計表（單位：股），回傳 dict：
        明細{法人:{買進,賣出,買賣超,買占比,方向}} 淨額{法人:張}
        主力方向 最大買超法人 最大賣超法人 外資投信是否同向
    """
    if acc_df is None or acc_df.empty:
        return {}

    detail, nets = {}, {}
    for _, r in acc_df.iterrows():
        name = r["法人"]
        net = float(r["買賣超"])
        nets[name] = net / 1000                       # 股 -> 張
        detail[name] = {
            "買進": float(r["買進"]) / 1000,
            "賣出": float(r["賣出"]) / 1000,
            "買賣超": net / 1000,
            "買占比": float(r["買占比"]),
            "方向": "買超" if net > 0 else ("賣超" if net < 0 else "持平"),
        }

    three = [k for k in INVESTORS if k in nets]
    total = nets.get("三大法人", sum(nets.get(k, 0) for k in three))
    buyers = [k for k in three if nets.get(k, 0) > 0]
    sellers = [k for k in three if nets.get(k, 0) < 0]

    f, t = nets.get("外資", 0), nets.get("投信", 0)
    if f == 0 or t == 0:
        same = "資料不足"
    elif (f > 0) == (t > 0):
        same = "同向"
    else:
        same = "對做"

    return {
        "明細": detail,
        "淨額": nets,
        "三大法人淨額": total,
        "主力方向": "資金流入" if total > 0 else ("資金流出" if total < 0 else "持平"),
        "買超法人": buyers,
        "賣超法人": sellers,
        "最大買超法人": max(three, key=lambda k: nets.get(k, 0)) if three else None,
        "最大賣超法人": min(three, key=lambda k: nets.get(k, 0)) if three else None,
        "外資投信": same,
    }


# ---------- 三、連買連賣分析 ----------
def _current_streak(values):
    """從最後一天往前算連續同方向的天數。回傳 (方向, 天數)。"""
    if not len(values):
        return "無", 0
    last = values[-1]
    if last == 0:
        return "持平", 0
    sign = 1 if last > 0 else -1
    n = 0
    for v in reversed(values):
        if (v > 0 and sign > 0) or (v < 0 and sign < 0):
            n += 1
        else:
            break
    return ("連買" if sign > 0 else "連賣"), n


def _max_streak(values, positive=True):
    best = cur = 0
    for v in values:
        ok = v > 0 if positive else v < 0
        cur = cur + 1 if ok else 0
        best = max(best, cur)
    return best


def streak_analysis(inst_df):
    """
    回傳 dict：{法人: {目前方向, 目前天數, 最長連買, 最長連賣}}
    期間太短（例如查「當天」）就只會有 1 天，屬正常。
    """
    if inst_df is None or inst_df.empty:
        return {}

    out = {}
    for name in INVESTORS + ["合計"]:
        if name not in inst_df.columns:
            continue
        vals = inst_df[name].fillna(0).tolist()
        direction, days = _current_streak(vals)
        out[name] = {
            "目前方向": direction,
            "目前天數": days,
            "最長連買": _max_streak(vals, True),
            "最長連賣": _max_streak(vals, False),
        }
    return out


def streak_backtest(price_df_, inst_df, investor="外資", min_streak=3):
    """
    連買後的隔日表現統計（簡易迴測）。
    做法：找出「連續買超滿 min_streak 天」的那一天，看隔一個交易日的漲跌幅，
          統計出現次數、平均漲幅與勝率（上漲比例）。
    資料不足時回傳 {"可用": False, "原因": ...}。
    """
    if price_df_ is None or price_df_.empty or inst_df is None or inst_df.empty:
        return {"可用": False, "原因": "缺少股價或法人資料"}
    if investor not in inst_df.columns:
        return {"可用": False, "原因": "沒有 %s 的資料" % investor}

    merged = pd.merge(
        price_df_[["Date", "Close"]],
        inst_df[["Date", investor]],
        on="Date", how="inner",
    ).sort_values("Date").reset_index(drop=True)

    if len(merged) < min_streak + 2:
        return {"可用": False,
                "原因": "交易日太少（%d 天），至少需要 %d 天" % (len(merged), min_streak + 2)}

    merged["隔日漲跌幅"] = merged["Close"].pct_change().shift(-1) * 100
    nets = merged[investor].fillna(0).tolist()

    run, hits = 0, []
    for i, v in enumerate(nets):
        run = run + 1 if v > 0 else 0
        if run >= min_streak:
            nxt = merged.loc[i, "隔日漲跌幅"]
            if pd.notna(nxt):
                hits.append(float(nxt))

    if not hits:
        return {"可用": False,
                "原因": "期間內沒有出現 %s 連買滿 %d 天的情形" % (investor, min_streak)}

    wins = sum(1 for x in hits if x > 0)
    return {
        "可用": True,
        "法人": investor,
        "門檻天數": min_streak,
        "樣本數": len(hits),
        "平均漲幅": sum(hits) / len(hits),
        "勝率": wins / len(hits) * 100,
        "最大單日": max(hits),
        "最小單日": min(hits),
    }


# ---------- 大盤對照 ----------
def market_compare(market_df, chip):
    """
    全市場（金額，元）vs 本檔（股數）→ 只比方向，不比大小。
    回傳 {法人: {全市場億元, 本檔張, 比較}}。
    """
    if market_df is None or market_df.empty or not chip:
        return {}

    nets = chip.get("淨額", {})
    out = {}
    for name in INVESTORS:
        if name not in market_df.columns:
            continue
        m = float(market_df[name].sum())
        s = nets.get(name, 0)
        if m == 0 or s == 0:
            cmp_ = "資料不足"
        else:
            cmp_ = "同向" if (m > 0) == (s > 0) else "逆勢"
        out[name] = {"全市場億元": m / 1e8, "本檔張": s, "比較": cmp_}

    if "合計" in market_df.columns:
        m = float(market_df["合計"].sum())
        s = nets.get("三大法人", 0)
        cmp_ = "資料不足" if (m == 0 or s == 0) else (
            "同向" if (m > 0) == (s > 0) else "逆勢")
        out["三大法人"] = {"全市場億元": m / 1e8, "本檔張": s, "比較": cmp_}
    return out


# ---------- 評價 / 營收 / 財報 ----------
def valuation_analysis(df):
    """最新 PER／PBR／殖利率，加上近一年區間與目前落點（0%=最便宜、100%=最貴）。"""
    if df is None or df.empty:
        return {}

    last = df.iloc[-1]
    pers = df["PER"].dropna()
    pbrs = df["PBR"].dropna()
    out = {
        "資料日期": last["Date"].strftime("%Y-%m-%d"),
        "PER": float(last["PER"]) if pd.notna(last["PER"]) else None,
        "PBR": float(last["PBR"]) if pd.notna(last["PBR"]) else None,
        "殖利率": float(last["殖利率"]) if pd.notna(last["殖利率"]) else None,
    }
    if len(pers) >= 2:
        lo, hi = float(pers.min()), float(pers.max())
        out["PER區間"] = (lo, hi)
        out["PER落點"] = ((out["PER"] - lo) / (hi - lo) * 100) if (hi > lo and out["PER"]) else None
        out["評價位置"] = (
            "偏便宜" if (out["PER落點"] or 50) < 33 else
            "偏貴" if (out["PER落點"] or 50) > 67 else "中間"
        )
    if len(pbrs) >= 2:
        out["PBR區間"] = (float(pbrs.min()), float(pbrs.max()))
    return out


def revenue_analysis(df, note=None):
    """月營收趨勢：最新一期、YoY、近三期 YoY 平均與方向（加速／持平／轉弱）。"""
    if df is None or df.empty:
        return {}

    last = df.iloc[-1]
    yoy = df["YoY"].dropna()
    out = {
        "最新年月": last["年月"],
        "最新營收": float(last["營收"]),
        "YoY": float(last["YoY"]) if pd.notna(last["YoY"]) else None,
        "MoM": float(last["MoM"]) if pd.notna(last["MoM"]) else None,
    }
    if len(yoy) >= 6:
        recent = yoy.iloc[-3:].mean()
        before = yoy.iloc[-6:-3].mean()
        out["近三月YoY均"] = float(recent)
        out["前三月YoY均"] = float(before)
        diff = recent - before
        out["趨勢"] = "加速" if diff > 3 else ("轉弱" if diff < -3 else "持平")
    if note:
        text = (note.get("備註") or "").strip()
        if text:
            out["公司自述"] = text
            out["自述年月"] = note.get("資料年月", "")
    return out


def financial_analysis(df):
    """季報：最新一季三率與 EPS，並與去年同季比較（季報有四季週期，往前推 4 列）。"""
    if df is None or df.empty:
        return {}

    last = df.iloc[-1]
    out = {"最新季": last["季別"]}
    for col in ["營業收入", "每股盈餘", "毛利率", "營益率", "淨利率"]:
        out[col] = float(last[col]) if pd.notna(last[col]) else None

    if len(df) >= 5:
        ago = df.iloc[-5]
        out["去年同季"] = ago["季別"]
        out["營收YoY"] = _safe_pct(last["營業收入"], ago["營業收入"]) \
            if pd.notna(last["營業收入"]) and pd.notna(ago["營業收入"]) else None
        out["EPS_YoY"] = _safe_pct(last["每股盈餘"], ago["每股盈餘"]) \
            if pd.notna(last["每股盈餘"]) and pd.notna(ago["每股盈餘"]) else None
        if pd.notna(last["毛利率"]) and pd.notna(ago["毛利率"]):
            d = float(last["毛利率"] - ago["毛利率"])
            out["毛利率變化"] = d
            out["獲利體質"] = "改善" if d > 0.5 else ("衰退" if d < -0.5 else "持平")
    return out


def _best_backtest(data):
    """先用 3 天門檻；期間太短找不到樣本時退一步用 2 天，讓短期間查詢也有東西可看。"""
    for n in (3, 2):
        r = streak_backtest(data.get("price"), data.get("inst"), "外資", n)
        if r.get("可用"):
            return r
    return r


# ---------- 一次分析完 ----------
def analyze_all(data):
    """吃 import_database.build_all() 的輸出，回傳一包分析結果。"""
    chip = chip_analysis(data.get("inst_acc"), data.get("inst"))
    return {
        "price": price_analysis(data.get("price")),
        "chip": chip,
        "streak": streak_analysis(data.get("inst")),
        "backtest": _best_backtest(data),
        "market": market_compare(data.get("market"), chip),
        "valuation": valuation_analysis(data.get("per")),
        "revenue": revenue_analysis(data.get("revenue"), data.get("revenue_note")),
        "financial": financial_analysis(data.get("financial")),
    }
