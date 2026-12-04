# -*- coding: utf-8 -*-
"""
import_database.py — Import Database（資料整理模組）
=====================================================
系統第二棒。把 Request Function 拿回來的原始資料（字串、長格式、民國年）
整理成乾淨、可直接計算的 Pandas DataFrame。

    Request Function → [ Import Database ] → Analyze Data → Matplotlib → GUI
                             ↑ 本檔案

核心概念：把看起來是數字、其實是字串的資料轉成可計算的數值與日期型態。
    "115/10/01"    -> Timestamp('2026-10-01')
    "1,010.00"     -> 1010.0
    "25,000,000"   -> 25000000
    "--" / "" / "X" -> NaN（用 errors="coerce"，方便後續檢查缺漏）

資料結構：股票資訊是時間序列資料（Time-Series Data），
每筆對應特定股票與交易日期，一律用 DataFrame 承接並依日期排序。
"""
import pandas as pd

__all__ = [
    "price_df", "institution_df", "institution_acc_df", "market_inst_df",
    "per_df", "revenue_df", "financial_df", "build_all",
    "to_number", "convert_roc_date",
]

# 個股三大法人：FinMind 的細分法人名稱 -> 併成三大類
GROUP = {
    "Foreign_Investor": "外資",
    "Foreign_Dealer_Self": "外資",
    "Investment_Trust": "投信",
    "Dealer_self": "自營商",
    "Dealer_Hedging": "自營商",
}
INVESTORS = ["外資", "投信", "自營商"]

# FinMind 財報欄位 -> 中文
FS_FIELDS = {
    "Revenue": "營業收入",
    "GrossProfit": "營業毛利",
    "OperatingIncome": "營業利益",
    "IncomeAfterTaxes": "稅後淨利",
    "EPS": "每股盈餘",
}


# ---------- 格式轉換基本功 ----------
def to_number(value):
    """去除千分位與正號後轉數值；轉不了回 None（進 DataFrame 後是 NaN）。"""
    try:
        return float(str(value).replace(",", "").replace("+", "").strip())
    except (ValueError, AttributeError):
        return None


def convert_roc_date(value):
    """民國日期字串 -> Timestamp。本系統在擷取階段已轉西元，這裡同時相容兩種。"""
    try:
        parts = str(value).replace("-", "/").split("/")
        y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        if y < 1911:                        # 小於 1911 視為民國年
            y += 1911
        return pd.Timestamp(y, m, d)
    except Exception:
        return pd.NaT


def _numeric(series):
    """整欄轉數值，無法轉換的設為 NaN。"""
    return pd.to_numeric(
        series.astype(str).str.replace(",", "", regex=False).str.replace("+", "", regex=False),
        errors="coerce",
    )


# ---------- 股價 ----------
# 證交所 STOCK_DAY 的欄位順序。注意：證交所曾在欄位尾端加過「註記」欄，
# 所以欄數是會變的，下面用「對得上幾個就命名幾個，多的自動補 Extra_n」的寫法，
# 來源多加欄位時程式不會掛掉。
PRICE_COLUMNS = ["Date", "Volume", "Amount", "Open", "High", "Low",
                 "Close", "Change", "Trades"]
NUMERIC_PRICE_COLUMNS = ["Open", "High", "Low", "Close", "Change",
                         "Volume", "Amount", "Trades"]


def _price_columns(n):
    """依實際欄數產生欄名，多出來的欄位命名為 Extra_1, Extra_2…"""
    if n <= len(PRICE_COLUMNS):
        return PRICE_COLUMNS[:n]
    extra = ["Extra_%d" % i for i in range(1, n - len(PRICE_COLUMNS) + 1)]
    return PRICE_COLUMNS + extra


def price_df(raw):
    """
    證交所 STOCK_DAY 原始列 -> DataFrame
        Date(datetime) Open High Low Close Change(float) Volume(股) Lots(張) Amount Trades
    """
    if not raw:
        return pd.DataFrame(columns=PRICE_COLUMNS + ["Lots"])

    width = max(len(r) for r in raw)
    rows = [list(r) + [None] * (width - len(r)) for r in raw]   # 列長不齊時補齊
    df = pd.DataFrame(rows, columns=_price_columns(width))
    df["Date"] = df["Date"].apply(convert_roc_date)
    for col in NUMERIC_PRICE_COLUMNS:
        if col in df.columns:
            df[col] = _numeric(df[col])

    df = df.dropna(subset=["Date", "Close"])            # 缺漏值處理：沒日期或沒收盤價的丟掉
    df = df.sort_values("Date").reset_index(drop=True)
    df = df.drop(columns=[c for c in df.columns if c.startswith("Extra_")])
    df["Lots"] = (df["Volume"] / 1000).round().astype("Int64")   # 股 -> 張
    return df


# ---------- 個股三大法人 ----------
def institution_df(raw):
    """
    FinMind 個股法人 -> 每日淨買賣超寬表（單位：股，正=買超、負=賣超）
        Date 外資 投信 自營商 合計
    """
    if not raw:
        return pd.DataFrame(columns=["Date"] + INVESTORS + ["合計"])

    df = pd.DataFrame(raw)
    df["群組"] = df["name"].map(GROUP)
    df = df.dropna(subset=["群組"])
    df["net"] = _numeric(df["buy"]) - _numeric(df["sell"])

    wide = df.pivot_table(index="date", columns="群組", values="net",
                          aggfunc="sum").fillna(0)
    for col in INVESTORS:
        if col not in wide.columns:
            wide[col] = 0
    wide = wide[INVESTORS]
    wide["合計"] = wide.sum(axis=1)
    wide = wide.reset_index().rename(columns={"date": "Date"})
    wide.columns.name = None
    wide["Date"] = pd.to_datetime(wide["Date"], errors="coerce")
    return wide.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)


def institution_acc_df(raw):
    """
    同一批資料的期間累計表（買進／賣出／淨額／買占比），單位：股
        法人 買進 賣出 買賣超 買占比
    """
    if not raw:
        return pd.DataFrame(columns=["法人", "買進", "賣出", "買賣超", "買占比"])

    df = pd.DataFrame(raw)
    df["群組"] = df["name"].map(GROUP)
    df = df.dropna(subset=["群組"])
    df["buy"] = _numeric(df["buy"])
    df["sell"] = _numeric(df["sell"])

    acc = df.groupby("群組")[["buy", "sell"]].sum()
    acc = acc.reindex(INVESTORS).fillna(0)
    acc.loc["三大法人"] = acc.sum()

    out = pd.DataFrame({
        "法人": acc.index,
        "買進": acc["buy"].values,
        "賣出": acc["sell"].values,
    })
    out["買賣超"] = out["買進"] - out["賣出"]
    total = out["買進"] + out["賣出"]
    out["買占比"] = (out["買進"] / total * 100).where(total > 0, 0)
    return out.reset_index(drop=True)


# ---------- 大盤三大法人 ----------
def market_inst_df(raw, keep_dates=None):
    """
    全市場三大法人 -> 每日淨買賣超（單位：元）。keep_dates 可限定只留這些日期。
        Date 外資 投信 自營商 合計
    """
    if not raw:
        return pd.DataFrame(columns=["Date"] + INVESTORS + ["合計"])

    df = pd.DataFrame(raw)
    df["群組"] = df["name"].map(GROUP)
    df = df.dropna(subset=["群組"])
    if keep_dates is not None:
        wanted = set(pd.to_datetime(pd.Series(list(keep_dates))).dt.strftime("%Y-%m-%d"))
        df = df[df["date"].isin(wanted)]
    if df.empty:
        return pd.DataFrame(columns=["Date"] + INVESTORS + ["合計"])

    df["net"] = _numeric(df["buy"]) - _numeric(df["sell"])
    wide = df.pivot_table(index="date", columns="群組", values="net",
                          aggfunc="sum").fillna(0)
    for col in INVESTORS:
        if col not in wide.columns:
            wide[col] = 0
    wide = wide[INVESTORS]
    wide["合計"] = wide.sum(axis=1)
    wide = wide.reset_index().rename(columns={"date": "Date"})
    wide.columns.name = None
    wide["Date"] = pd.to_datetime(wide["Date"], errors="coerce")
    return wide.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)


# ---------- 評價指標 ----------
def per_df(raw):
    """本益比 / 股價淨值比 / 殖利率 -> Date PER PBR 殖利率"""
    if not raw:
        return pd.DataFrame(columns=["Date", "PER", "PBR", "殖利率"])

    df = pd.DataFrame(raw)
    df["Date"] = pd.to_datetime(df["date"], errors="coerce")
    out = pd.DataFrame({
        "Date": df["Date"],
        "PER": _numeric(df["PER"]) if "PER" in df else pd.NA,
        "PBR": _numeric(df["PBR"]) if "PBR" in df else pd.NA,
        "殖利率": _numeric(df["dividend_yield"]) if "dividend_yield" in df else pd.NA,
    })
    return out.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)


# ---------- 月營收 ----------
def revenue_df(raw):
    """
    月營收 -> 年月 營收(億元) YoY MoM
    FinMind 的 revenue 單位是元，這裡一併換成億元，避免跟證交所的千元搞混。
    """
    cols = ["年月", "營收", "YoY", "MoM"]
    if not raw:
        return pd.DataFrame(columns=cols)

    df = pd.DataFrame(raw)
    df["年"] = pd.to_numeric(df["revenue_year"], errors="coerce")
    df["月"] = pd.to_numeric(df["revenue_month"], errors="coerce")
    df["營收"] = _numeric(df["revenue"]) / 1e8                  # 元 -> 億元
    df = df.dropna(subset=["年", "月", "營收"])
    df = df.sort_values(["年", "月"]).reset_index(drop=True)
    df["年月"] = df.apply(lambda r: "%d/%02d" % (r["年"], r["月"]), axis=1)

    lookup = {(int(r["年"]), int(r["月"])): r["營收"] for _, r in df.iterrows()}

    def pct(now, before):
        return (now - before) / before * 100 if before else None

    yoy, mom = [], []
    for _, r in df.iterrows():
        y, m = int(r["年"]), int(r["月"])
        yoy.append(pct(r["營收"], lookup.get((y - 1, m))))
        pm = (y, m - 1) if m > 1 else (y - 1, 12)
        mom.append(pct(r["營收"], lookup.get(pm)))
    df["YoY"] = yoy
    df["MoM"] = mom
    return df[cols]


# ---------- 財務季報 ----------
def financial_df(raw):
    """
    FinMind 財報是長格式（一列一個 type/value），要 pivot 成一季一列的寬表。
    數字是「單季」非累計。回傳：
        季別 營業收入(億) 營業毛利(億) 營業利益(億) 稅後淨利(億) 每股盈餘
        毛利率 營益率 淨利率
    """
    base = ["季別"] + list(FS_FIELDS.values()) + ["毛利率", "營益率", "淨利率"]
    if not raw:
        return pd.DataFrame(columns=base)

    df = pd.DataFrame(raw)
    df = df[df["type"].isin(FS_FIELDS)]
    if df.empty:
        return pd.DataFrame(columns=base)

    df["value"] = _numeric(df["value"])
    wide = df.pivot_table(index="date", columns="type", values="value", aggfunc="last")
    wide = wide.sort_index()

    out = pd.DataFrame(index=wide.index)
    out["季別"] = [_quarter(d) for d in wide.index]
    for key, zh in FS_FIELDS.items():
        if key not in wide.columns:
            out[zh] = pd.NA
        elif key == "EPS":
            out[zh] = wide[key]                       # EPS 是元，不換億
        else:
            out[zh] = wide[key] / 1e8                 # 元 -> 億元

    rev = out["營業收入"]
    out.columns.name = None
    out["毛利率"] = (out["營業毛利"] / rev * 100).where(rev > 0)
    out["營益率"] = (out["營業利益"] / rev * 100).where(rev > 0)
    out["淨利率"] = (out["稅後淨利"] / rev * 100).where(rev > 0)
    return out.reset_index(drop=True)[base]


def _quarter(date_str):
    """'2026-06-30' -> '2026Q2'"""
    try:
        y, m, _ = str(date_str).split("-")
        return "%sQ%d" % (y, (int(m) - 1) // 3 + 1)
    except Exception:
        return str(date_str)


# ---------- 一次整理完 ----------
def build_all(raw):
    """
    吃 stock_api.fetch_all() 的輸出，回傳一包整理好的 DataFrame。
    GUI 與 Analyze Data 之後都只看這一包，不再碰原始 JSON。
    """
    price = price_df(raw.get("price"))
    inst = institution_df(raw.get("institution"))
    return {
        "price": price,
        # 期間之前的歷史股價，畫面不顯示，只給 K 線圖算均線用
        "price_full": price_df(raw.get("price_full")) if raw.get("price_full") else price,
        "inst": inst,
        "inst_acc": institution_acc_df(raw.get("institution")),
        "market": market_inst_df(raw.get("market"),
                                 keep_dates=inst["Date"] if not inst.empty else None),
        "per": per_df(raw.get("per")),
        "revenue": revenue_df(raw.get("revenue")),
        "revenue_note": raw.get("revenue_note"),
        "financial": financial_df(raw.get("financial")),
    }
