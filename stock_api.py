# -*- coding: utf-8 -*-
"""
stock_api.py — Request Function（資料擷取模組）
================================================
系統四大模組的第一棒。只負責「向外部伺服器發出 HTTP 請求、把原始資料要回來」，
不做格式轉換、不做分析、不印表格、不畫圖。

    使用者輸入 → [ Request Function ] → Import Database → Analyze Data → Matplotlib → GUI
                      ↑ 本檔案

生活比喻（到餐廳點餐）：
    我們跟櫃台說要什麼餐  → 送出請求 requests.get()
    廚房把餐點做好        → 伺服器回應 Response
    服務生把餐端回來      → 程式收到資料 res.json()

資料來源
    證交所 STOCK_DAY          個股每日開高低收量（一次一個月，日期為民國年）
    證交所 OpenAPI STOCK_DAY_ALL   全上市股票代號↔名稱對照
    證交所 OpenAPI t187ap05_L      月營收彙總（含公司自述增減原因）
    FinMind                   三大法人、大盤法人、本益比、月營收、財務季報

單位地雷（交給 Analyze Data 前務必記得）
    個股三大法人 = 股數        大盤三大法人 = 金額（元）
    證交所月營收 = 千元        FinMind 月營收 = 元
    四者不可直接相比。
"""
import time
import requests
from datetime import datetime, timedelta

__all__ = [
    "PERIODS", "load_stock_list", "find_code",
    "get_price_raw", "get_institution_raw", "get_market_inst_raw",
    "get_per_raw", "get_month_revenue_raw", "get_revenue_note_raw",
    "get_financials_raw", "fetch_all",
]

# ---------- 資料來源網址 ----------
LIST_URL = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
DAY_URL = "https://www.twse.com.tw/exchangeReport/STOCK_DAY"
REVENUE_URL = "https://openapi.twse.com.tw/v1/opendata/t187ap05_L"
FINMIND_URL = "https://api.finmindtrade.com/api/v4/data"

TIMEOUT = 30

# 期間代號 -> (名稱, 取幾個交易日, 股價連抓幾個月, 法人往前抓幾個日曆天)
#
# 「股價連抓幾個月」會比「取幾個交易日」多抓一些，多出來的資料不會顯示，
# 是留給 K 線圖的均線用的：要畫出圖表最左邊那天的 MA20，必須先有它前面 20 天的收盤價。
PERIODS = {
    "1": ("當天", 1, 2, 10),
    "2": ("近三天", 3, 2, 16),
    "3": ("近一週", 5, 2, 12),
    "4": ("近一月", 22, 3, 45),       # 3 個月才夠畫近一月的 MA20
    "5": ("近一季", 66, 6, 120),      # 6 個月才夠畫近一季的 MA60
    "6": ("近一年", 252, 13, 400),
}


# ---------- 共用小工具 ----------
def _roc_to_ad(d):
    """民國日期 '115/10/30' -> 西元 '2026-10-30'；轉不了就原樣回傳。"""
    try:
        y, m, dd = d.split("/")
        return "%d-%02d-%02d" % (int(y) + 1911, int(m), int(dd))
    except Exception:
        return d


def _days_ago(n):
    return (datetime.now() - timedelta(days=n)).strftime("%Y-%m-%d")


def _finmind(dataset, start, end=None, stock_id=None):
    """統一的 FinMind 查詢窗口；任何失敗都回傳空 list，不讓 GUI 整個掛掉。"""
    params = {
        "dataset": dataset,
        "start_date": start,
        "end_date": end or datetime.now().strftime("%Y-%m-%d"),
    }
    if stock_id:
        params["data_id"] = stock_id
    try:
        res = requests.get(FINMIND_URL, params=params, timeout=TIMEOUT + 10)
        payload = res.json()
    except Exception:
        return []
    return payload.get("data", []) if payload.get("status") == 200 else []


def _month_params(n_months):
    """回傳最近 n 個月的查詢日期字串 ['20261201', '20261101', ...]。"""
    y, m = datetime.now().year, datetime.now().month
    out = []
    for i in range(n_months):
        yy, mm = y, m - i
        while mm <= 0:
            mm += 12
            yy -= 1
        out.append("%d%02d01" % (yy, mm))
    return out


# ---------- 股票清單與代號查找 ----------
def load_stock_list():
    """取得全上市股票的代號↔名稱對照表。回傳 (id2name, name2id)。"""
    rows = requests.get(LIST_URL, timeout=TIMEOUT).json()
    return ({r["Code"]: r["Name"] for r in rows},
            {r["Name"]: r["Code"] for r in rows})


def find_code(keyword, id2name, name2id):
    """
    使用者可以輸入代號或名稱，回傳 (代號, 名稱)，找不到回 (None, None)：
        代號 2330、00981A（主動式 ETF 尾碼是英文字母，小寫也接受）
        全名 台積電 / 關鍵字 台積
    """
    keyword = (keyword or "").strip()
    if not keyword:
        return None, None

    # 1) 先當代號查。ETF 代號可能帶英文字母（00981A、00632R），一律轉大寫比對
    code = keyword.upper()
    if code in id2name:
        return code, id2name[code]

    # 2) 長得就像代號（4 碼以上、開頭是數字）卻查不到 → 直接回報找不到，
    #    不要掉到名稱比對誤中「統一美國50」這種帶數字的名稱
    if len(code) >= 4 and code[0].isdigit():
        return None, None

    # 3) 名稱完全比對
    if keyword in name2id:
        return name2id[keyword], keyword

    # 4) 名稱模糊比對：輸入「台積」也找得到
    for name, c in name2id.items():
        if keyword in name:
            return c, name
    return None, None


# ---------- 六個擷取函式 ----------
def get_price_raw(stock_id, n_months, progress=None):
    """
    個股每日股價。證交所一次只回一個月，所以連抓 n_months 個月再合併去重。
    回傳 list[list]，每一列 = 一個交易日：
        [日期(西元), 成交股數, 成交金額, 開盤, 最高, 最低, 收盤, 漲跌, 成交筆數]
    """
    all_rows = []
    months = _month_params(n_months)
    for i, date in enumerate(months, 1):
        if progress:
            progress("股價：第 %d/%d 個月" % (i, len(months)))
        try:
            payload = requests.get(
                DAY_URL,
                params={"response": "json", "date": date, "stockNo": stock_id},
                timeout=TIMEOUT,
            ).json()
            if payload.get("stat") == "OK":
                all_rows += payload["data"]
        except Exception:
            pass
        time.sleep(0.3)                     # 禮貌性間隔，避免被證交所限流
    for r in all_rows:
        r[0] = _roc_to_ad(r[0])
    uniq = {r[0]: r for r in all_rows}      # 同一天只留一筆
    return [uniq[k] for k in sorted(uniq)]


def get_institution_raw(stock_id, days_back):
    """本檔三大法人買賣（單位：股）。"""
    return _finmind("TaiwanStockInstitutionalInvestorsBuySell",
                    _days_ago(days_back), stock_id=stock_id)


def get_market_inst_raw(days_back):
    """全市場（大盤）三大法人買賣（單位：元）。"""
    return _finmind("TaiwanStockTotalInstitutionalInvestors", _days_ago(days_back))


def get_per_raw(stock_id, days_back):
    """本益比 PER / 股價淨值比 PBR / 現金殖利率。至少抓一年，才有區間可比。"""
    return _finmind("TaiwanStockPER", _days_ago(max(days_back, 400)), stock_id=stock_id)


def get_month_revenue_raw(stock_id):
    """近兩年月營收（FinMind，單位：元）。"""
    return _finmind("TaiwanStockMonthRevenue", _days_ago(800), stock_id=stock_id)


def get_revenue_note_raw(stock_id):
    """證交所月營收彙總表，只有最新一期，但有「公司自述增減原因」，FinMind 沒有。"""
    try:
        rows = requests.get(REVENUE_URL, timeout=TIMEOUT).json()
    except Exception:
        return None
    for r in rows:
        if r.get("公司代號") == stock_id:
            return r
    return None


def get_financials_raw(stock_id):
    """財務季報（長格式 type/value，要由 Import Database 轉成寬表）。"""
    return _finmind("TaiwanStockFinancialStatements", _days_ago(900), stock_id=stock_id)


# ---------- 一次抓齊 ----------
def fetch_all(stock_id, period_key, progress=None):
    """
    GUI 按下「查詢」後呼叫的總入口。依期間一次把六種原始資料抓齊。
    progress 是可選的回呼函式，用來把進度文字送回視窗狀態列。
    回傳 dict，key 固定如下，缺資料就是空 list / None。
    """
    label, n_days, n_months, days_back = PERIODS[period_key]

    def step(msg):
        if progress:
            progress(msg)

    step("取得股價…")
    price_full = get_price_raw(stock_id, n_months, progress)   # 含期間之前的歷史，供均線計算
    price = price_full[-n_days:]                               # 實際顯示的區間

    step("取得本檔三大法人…")
    inst = get_institution_raw(stock_id, days_back)
    if inst:                                 # 只留最後 n_days 個交易日
        dates = sorted(set(x["date"] for x in inst))
        keep = set(dates[-n_days:])
        inst = [x for x in inst if x["date"] in keep]

    step("取得大盤三大法人…")
    market = get_market_inst_raw(days_back)

    step("取得本益比／殖利率／股價淨值比…")
    per = get_per_raw(stock_id, days_back)

    step("取得月營收…")
    revenue = get_month_revenue_raw(stock_id)
    revenue_note = get_revenue_note_raw(stock_id)

    step("取得財務季報…")
    financial = get_financials_raw(stock_id)

    step("擷取完成")
    return {
        "stock_id": stock_id,
        "period_key": period_key,
        "period_label": label,
        "price": price,
        "price_full": price_full,
        "institution": inst,
        "market": market,
        "per": per,
        "revenue": revenue,
        "revenue_note": revenue_note,
        "financial": financial,
    }


# ---------- 單獨執行時的自我測試 ----------
if __name__ == "__main__":
    print("Request Function 自我測試")
    id2name, name2id = load_stock_list()
    print("  股票清單：%d 檔" % len(id2name))
    code, name = find_code("台積電", id2name, name2id)
    print("  代號查找：台積電 -> %s %s" % (code, name))
    raw = fetch_all(code, "3", progress=lambda m: print("  …", m))
    print("  股價 %d 列／法人 %d 列／大盤 %d 列／PER %d 列／月營收 %d 列／季報 %d 列"
          % (len(raw["price"]), len(raw["institution"]), len(raw["market"]),
             len(raw["per"]), len(raw["revenue"]), len(raw["financial"])))
