# -*- coding: utf-8 -*-
"""
自我測試 — 改完程式後跑這支，確認沒有弄壞既有功能。

用法（要用有 tkinter 的那個 Python）：
    /Library/Frameworks/Python.framework/Versions/3.10/bin/python3.10 測試/自我測試.py

會連網抓真實資料，整支約 30～60 秒。全部通過會印「>>> 全部通過」。
分成四段：資料流程 / 視窗操作 / 圖表 / 跨平台。
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, PROJ)

fails = []


def check(label, ok, detail=""):
    print("  %s  %s%s" % ("OK  " if ok else "失敗", label,
                          ("　" + detail) if detail else ""))
    if not ok:
        fails.append(label)
    return ok


# ---------- 1. 資料流程 ----------
def test_pipeline():
    print("\n[1] 資料流程（Request → Database → Analyze → 摘要）")
    import stock_api as api
    import import_database as db
    import analyze_data as az
    import ai_summary

    id2name, name2id = api.load_stock_list()
    check("股票清單載入", len(id2name) > 1000, "%d 檔" % len(id2name))

    # 代號查找：ETF 代號帶英文字母是以前踩過的坑
    cases = [("2330", "2330"), ("台積電", "2330"), ("台積", "2330"),
             ("00981a", "00981A"), ("00981A", "00981A"), ("00632r", "00632R")]
    bad = [kw for kw, want in cases
           if api.find_code(kw, id2name, name2id)[0] != want]
    check("代號／名稱／ETF 查找", not bad, "查不到：%s" % bad if bad else "6 種寫法都通")

    miss = [kw for kw in ("9999", "這不是股票", "")
            if api.find_code(kw, id2name, name2id)[0] is not None]
    check("查無資料要回 None", not miss)

    for code, name, key in (("2330", "台積電", "4"), ("2454", "聯發科", "1")):
        raw = api.fetch_all(code, key, progress=lambda m: None)
        data = db.build_all(raw)
        an = az.analyze_all(data)
        txt = ai_summary.build_summary(name, code, api.PERIODS[key][0], data, an)
        ok = (not data["price"].empty and an.get("price") and len(txt) > 1000)
        check("%s %s 完整流程" % (name, api.PERIODS[key][0]), ok,
              "股價 %d 列／摘要 %d 字" % (len(data["price"]), len(txt)))
        # 均線需要顯示區間之前的歷史
        check("  └ price_full 有多抓歷史", len(data["price_full"]) >= len(data["price"]),
              "顯示 %d／含歷史 %d" % (len(data["price"]), len(data["price_full"])))

    # ETF 沒有營收與財報，不可以因此崩潰
    raw = api.fetch_all("00981A", "2", progress=lambda m: None)
    data = db.build_all(raw)
    an = az.analyze_all(data)
    check("ETF 無基本面不崩潰", data["revenue"].empty and not data["price"].empty)


# ---------- 2. 視窗操作 ----------
def test_gui():
    print("\n[2] 視窗操作")
    import stock_demo_v8 as v8
    import charts

    app = v8.StockApp()
    t = time.time()
    while "disabled" in app.btn.state() and time.time() - t < 60:
        app.update()
        time.sleep(0.05)
    check("啟動並載入清單", "disabled" not in app.btn.state(),
          "%.1f 秒" % (time.time() - t))
    check("輸入框預設為空", app.entry.get() == "")
    check("六個分頁", len(app.nb.tabs()) == 6)

    # 白底的文字框一定要自己指定字色。macOS 深色模式下 Tk 的預設字色 systemTextColor
    # 解析出來是白的，配上 bg="white" 就變成白字白底，整頁看起來像空的。
    # （2026-12-15 在 Mac 上實際踩到，Windows 是淺色預設所以測不出來）
    bad = [label for label, w in [("查詢總覽", app.tab_summary), ("AI 分析摘要", app.txt_ai)]
           if app.winfo_rgb(w.cget("fg")) == app.winfo_rgb(w.cget("bg"))]
    check("白底文字框的字色看得見", not bad,
          ("白字白底：" + "、".join(bad)) if bad else "查詢總覽、AI 分析摘要")

    app.entry.delete(0, "end")
    app.entry.insert(0, "0050")
    app.period_key.set("4")
    app.on_query()
    t = time.time()
    while not app.result and time.time() - t < 180:
        app.update()
        time.sleep(0.05)
    check("查詢流程", bool(app.result), app.status.cget("text"))

    if app.result:
        app.nb.select(4)
        axes = {}
        for label, key in charts.CHART_KINDS:
            app.chart_kind.set(key)
            app.on_chart_kind()
            app.update()
            axes[key] = len(app.fig.axes)
        check("五種圖形都畫得出來", all(v > 0 for v in axes.values()), str(axes))
        check("切換圖形不用重新查詢", app.result is not None)
    app.destroy()


# ---------- 3. 圖表 ----------
def test_charts():
    print("\n[3] 圖表")
    import pandas as pd
    import stock_api as api
    import import_database as db
    import analyze_data as az
    import charts

    raw = api.fetch_all("2330", "5", progress=lambda m: None)
    data = db.build_all(raw)
    an = az.analyze_all(data)
    price = data["price"]

    drawn = []
    need = max(2, int(len(price) * 0.6))
    for period, _ in charts.MA_SPECS:
        _, valid = charts._ma(price, data["price_full"], period)
        if valid >= need:
            drawn.append(period)
    check("近一季畫得出 MA5/MA20/MA60", drawn == [5, 20, 60], "實際 %s" % drawn)

    fig = charts.build_figure(data, an, "測試", kind="kline")
    ax = fig.axes[0]
    lo, hi = ax.get_ylim()
    check("K 線上下影線沒被圖框切掉",
          lo < float(price["Low"].min()) and hi > float(price["High"].max()))

    for _, key in charts.CHART_KINDS:
        charts.build_figure(data, an, "測試", kind=key)
    check("五種圖形都不會丟例外", True)

    empty = {"price": pd.DataFrame(columns=["Date", "Open", "High", "Low",
                                            "Close", "Lots"]),
             "price_full": None}
    for _, key in charts.CHART_KINDS:
        charts.build_figure(empty, {}, "空資料", kind=key)
    check("空資料不崩潰", True)
    check("有抓到中文字體", charts.CHINESE_FONT is not None,
          charts.CHINESE_FONT or "None → 圖上中文會是空心方框")


# ---------- 4. 跨平台 ----------
def test_cross_platform():
    print("\n[4] 跨平台（這台是 macOS，只能驗證分支選對東西）")
    import ai_summary
    import charts
    from matplotlib import font_manager as fm

    bad_chars = set('\\/:*?"<>|')
    samples = ["國巨*", "可寧衛*", "材料*-KY", "台積電", "怪 名字. "]
    cleaned = [ai_summary.safe_filename(s) for s in samples]
    check("檔名去掉 Windows 禁用字元",
          not any(set(c) & bad_chars for c in cleaned), str(cleaned[:3]))

    bat = os.path.join(PROJ, "執行_Windows.bat")
    raw = open(bat, "rb").read()
    check("執行_Windows.bat 是 CRLF 換行",
          raw.count(b"\r\n") == raw.count(b"\n") and raw.count(b"\n") > 0)

    class FakeFont:
        def __init__(self, name):
            self.name = name

    orig = fm.fontManager.ttflist
    envs = [("Windows 繁中", ["Microsoft JhengHei", "Arial"], "Microsoft JhengHei"),
            ("Windows 簡中", ["Microsoft YaHei", "Arial"], "Microsoft YaHei"),
            ("Windows 細明體", ["MingLiU", "Arial"], "MingLiU"),
            ("Linux Noto", ["Noto Sans CJK TC"], "Noto Sans CJK TC"),
            ("沒有中文字體", ["Arial"], None)]
    wrong = []
    for label, fonts, want in envs:
        fm.fontManager.ttflist = [FakeFont(f) for f in fonts]
        if charts.setup_font() != want:
            wrong.append(label)
    fm.fontManager.ttflist = orig
    charts.setup_font()
    check("圖表字體在各平台挑對", not wrong, "錯的：%s" % wrong if wrong else "5 種環境都對")

    for fn in ("stock_api.py", "import_database.py", "analyze_data.py",
               "charts.py", "ai_summary.py", "stock_demo_v8.py"):
        text = open(os.path.join(PROJ, fn), encoding="utf-8").read()
        if "/Users/" in text or "/Library/" in text:
            check("%s 沒有寫死 Mac 路徑" % fn, False)
            break
    else:
        check("六個模組都沒有寫死 Mac 路徑", True)


if __name__ == "__main__":
    print("股票查詢器 V8　自我測試")
    print("=" * 60)
    for fn in (test_pipeline, test_gui, test_charts, test_cross_platform):
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            fails.append(fn.__name__)
    print("\n" + "=" * 60)
    if fails:
        print(">>> 有 %d 項失敗：%s" % (len(fails), "、".join(fails)))
        sys.exit(1)
    print(">>> 全部通過")
