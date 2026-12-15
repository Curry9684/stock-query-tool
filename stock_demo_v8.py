# -*- coding: utf-8 -*-
"""
stock_demo_v8.py — 股票資訊查詢與籌碼分析系統（視窗版）
==========================================================
視窗程式設計期末專題。把四個模組整合進 GUI，提供直觀的操作環境。

    使用者輸入（股票代號、查詢期間）
          ↓
    stock_api.py        Request Function   向證交所／FinMind 發出請求、取回原始資料
          ↓
    import_database.py  Import Database    格式轉換、缺漏值處理、轉成 DataFrame
          ↓
    analyze_data.py     Analyze Data       漲跌分析、籌碼分析、連買連賣
          ↓
    charts.py           Matplotlib         圓餅圖、折線圖、日 K 線、成交量
          ↓
    本檔案              GUI                分頁顯示查詢結果與圖表
                        ai_summary.py      另外產生一份可貼給 AI 的資料摘要

執行方式（三個平台都可以跑）
    共通      IDLE 開啟本檔後按 F5，或命令列執行 python stock_demo_v8.py
    Windows   點兩下 執行_Windows.bat
    macOS     點兩下 股票查詢器.app

需要套件：requests、pandas、matplotlib（tkinter 為 Python 內建）
    pip install -r requirements.txt
"""
import queue
import sys
import threading
import traceback
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

import stock_api as api
import import_database as idb
import analyze_data as ana
import charts
import ai_summary

APP_TITLE = "股票資訊查詢與籌碼分析系統　V8"

# 介面字體依平台挑，寫死 Mac 字體的話 Windows 會掉到很醜的預設字體
if sys.platform == "darwin":
    UI_FONT, MONO_FONT = "Heiti TC", "Menlo"
elif sys.platform.startswith("win"):
    UI_FONT, MONO_FONT = "Microsoft JhengHei", "Consolas"
else:
    UI_FONT, MONO_FONT = "Noto Sans CJK TC", "DejaVu Sans Mono"
BG = "#f4f6f8"
UP, DOWN = "#d32f2f", "#00897b"          # 台股配色：紅漲、綠跌
TEXT_FG = "#1f2a33"                      # 白底文字框的字色，見 _text_tab()

# 期間下拉選單：顯示文字 -> stock_api.PERIODS 的代號
PERIOD_CHOICES = [(v[0], k) for k, v in sorted(api.PERIODS.items())]


def fmt(v, pattern="%.2f", dash="--"):
    """統一的數值格式化，None / NaN 一律顯示 --。"""
    try:
        if v is None or v != v:
            return dash
        return pattern % v
    except (TypeError, ValueError):
        return dash


def lots(v):
    """張數：正數加 + 號、加千分位。"""
    try:
        n = int(round(v))
    except (TypeError, ValueError):
        return "--"
    return ("+" if n > 0 else "") + format(n, ",")


class StockApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1200x820")
        self.minsize(1000, 680)
        self.configure(bg=BG)

        self.id2name = {}
        self.name2id = {}
        self.result = None               # 最近一次查詢的完整結果
        self.canvas = None
        self.toolbar = None
        self.fig = None
        self.queue = queue.Queue()

        self._build_style()
        self._build_toolbar()
        self._build_statusbar()      # 要先於分頁 pack，否則會被 expand 的分頁擠掉
        self._build_tabs()
        self._build_overlay()

        self._after_id = self.after(100, self._poll_queue)
        self._bring_to_front()
        self._load_stock_list()

    def _bring_to_front(self):
        """
        把視窗叫到最上層。

        從終端機（或 .command）啟動時，macOS 不會把程式設成「作用中」，
        視窗看得到卻點不動，前幾下點擊只是在搶焦點，用起來像卡住。
        先短暫設成 topmost 把視窗壓到 Terminal 上面，1 秒後解除，
        這樣第一下點擊就能正常作用。

        不用 focus_force()：那是強搶焦點，在 macOS 上反而會讓事件錯亂。
        """
        self.lift()
        self.attributes("-topmost", True)
        self.after(1000, lambda: self.attributes("-topmost", False))

    def destroy(self):
        """關視窗時先取消排程中的輪詢，否則主控台會噴 invalid command name。"""
        if getattr(self, "_after_id", None):
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        super().destroy()

    # ---------- 外觀 ----------
    def _build_style(self):
        st = ttk.Style(self)
        for theme in ("aqua", "clam", "default"):      # macOS 原生優先，其他平台退 clam
            if theme in st.theme_names():
                st.theme_use(theme)
                break
        st.configure("TLabel", font=(UI_FONT, 12))
        st.configure("TButton", font=(UI_FONT, 12))
        st.configure("TRadiobutton", font=(UI_FONT, 12))
        st.configure("TNotebook.Tab", font=(UI_FONT, 12), padding=(16, 7))
        st.configure("Treeview", font=(MONO_FONT, 11), rowheight=23)
        st.configure("Treeview.Heading", font=(UI_FONT, 11, "bold"))
        st.configure("Title.TLabel", font=(UI_FONT, 13, "bold"))
        st.configure("Hint.TLabel", font=(UI_FONT, 11), foreground="#607d8b")

    # ---------- 上方查詢列 ----------
    def _build_toolbar(self):
        bar = ttk.Frame(self, padding=(14, 12, 14, 8))
        bar.pack(fill="x")

        ttk.Label(bar, text="股票代號／名稱").pack(side="left")
        self.entry = ttk.Entry(bar, width=16, font=(UI_FONT, 13))
        self.entry.pack(side="left", padx=(8, 18))
        self.entry.bind("<Return>", lambda e: self.on_query())

        ttk.Label(bar, text="查詢期間").pack(side="left", padx=(0, 6))
        # 這裡刻意不用下拉選單（ttk.Combobox）：
        # macOS 的下拉選單會對整個螢幕做滑鼠獨占，偶爾解不開就會卡住，
        # 之後點視窗任何地方都沒反應。六個固定選項直接排開反而更好按。
        self.period_key = tk.StringVar(value="4")    # 預設「近一月」
        for label, key in PERIOD_CHOICES:
            ttk.Radiobutton(bar, text=label, value=key,
                            variable=self.period_key).pack(side="left", padx=(0, 10))
        ttk.Frame(bar, width=10).pack(side="left")

        self.btn = ttk.Button(bar, text="查　詢", command=self.on_query)
        self.btn.pack(side="left")



    # ---------- 分頁 ----------
    def _build_tabs(self):
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=(0, 6))

        self.tab_summary = self._text_tab("查詢總覽")
        self.tab_price = self._tree_tab(
            "股價明細",
            ["日期", "開盤", "最高", "最低", "收盤", "漲跌", "漲跌幅", "成交量(張)"],
            [110, 90, 90, 90, 90, 90, 90, 120])
        self._build_inst_tab()
        self._build_fundamental_tab()
        self._build_chart_tab()
        self._build_ai_tab()

    def _text_tab(self, title):
        frame = ttk.Frame(self.nb, padding=10)
        self.nb.add(frame, text=title)
        # fg 一定要寫死。不寫的話 Tk 會用系統的 systemTextColor，
        # 在 macOS 深色模式下那是「白色」，配上 bg="white" 就變成白字白底，整頁看起來是空的。
        txt = tk.Text(frame, wrap="none", font=(MONO_FONT, 12),
                      bg="white", fg=TEXT_FG, relief="flat", padx=14, pady=12)
        ys = ttk.Scrollbar(frame, orient="vertical", command=txt.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=txt.xview)
        txt.configure(yscrollcommand=ys.set, xscrollcommand=xs.set, state="disabled")
        txt.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return txt

    def _make_tree(self, parent, columns, widths, height=None):
        wrap = ttk.Frame(parent)
        tree = ttk.Treeview(wrap, columns=columns, show="headings",
                            height=height or 10)
        for c, w in zip(columns, widths):
            tree.heading(c, text=c)
            tree.column(c, width=w, anchor="e" if c != "日期" else "center")
        ys = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ys.set)
        tree.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        tree.tag_configure("up", foreground=UP)
        tree.tag_configure("down", foreground=DOWN)
        tree.tag_configure("total", font=(MONO_FONT, 11, "bold"))
        return wrap, tree

    def _tree_tab(self, title, columns, widths):
        frame = ttk.Frame(self.nb, padding=10)
        self.nb.add(frame, text=title)
        wrap, tree = self._make_tree(frame, columns, widths, height=26)
        wrap.pack(fill="both", expand=True)
        return tree

    def _build_inst_tab(self):
        frame = ttk.Frame(self.nb, padding=10)
        self.nb.add(frame, text="三大法人")

        ttk.Label(frame, text="期間累計（單位：張，正＝買超、負＝賣超）",
                  style="Title.TLabel").pack(anchor="w")
        wrap, self.tree_acc = self._make_tree(
            frame, ["法人", "買賣超", "買進", "賣出", "買占比", "方向"],
            [110, 130, 130, 130, 100, 90], height=4)
        wrap.pack(fill="x", pady=(4, 6))

        self.lbl_streak = ttk.Label(frame, text="", style="Hint.TLabel", justify="left")
        self.lbl_streak.pack(anchor="w", pady=(0, 10))

        ttk.Label(frame, text="每日淨買賣超（張）", style="Title.TLabel").pack(anchor="w")
        wrap2, self.tree_inst = self._make_tree(
            frame, ["日期", "外資", "投信", "自營商", "合計", "合計方向"],
            [120, 125, 125, 125, 125, 95], height=14)
        wrap2.pack(fill="both", expand=True, pady=(4, 0))

    def _build_fundamental_tab(self):
        frame = ttk.Frame(self.nb, padding=10)
        self.nb.add(frame, text="基本面")

        self.lbl_val = ttk.Label(frame, text="", style="Hint.TLabel", justify="left")
        ttk.Label(frame, text="評價指標", style="Title.TLabel").pack(anchor="w")
        self.lbl_val.pack(anchor="w", pady=(2, 10))

        ttk.Label(frame, text="月營收（單位：億元）", style="Title.TLabel").pack(anchor="w")
        wrap, self.tree_rev = self._make_tree(
            frame, ["年月", "營收", "年增率YoY", "月增率MoM"],
            [110, 140, 130, 130], height=10)
        wrap.pack(fill="x", pady=(4, 4))
        self.lbl_rev = ttk.Label(frame, text="", style="Hint.TLabel",
                                 justify="left", wraplength=1050)
        self.lbl_rev.pack(anchor="w", pady=(0, 10))

        ttk.Label(frame, text="財務季報（金額單位：億元、單季非累計）",
                  style="Title.TLabel").pack(anchor="w")
        self.wrap_fin, self.tree_fin = self._make_tree(
            frame, ["季別", "營業收入", "毛利率", "營益率", "淨利率", "每股盈餘"],
            [110, 140, 110, 110, 110, 110], height=9)
        self.wrap_fin.pack(fill="both", expand=True, pady=(4, 0))
        self.lbl_fin = ttk.Label(frame, text="", style="Hint.TLabel",
                                 justify="left", wraplength=1050)
        self.lbl_fin.pack(anchor="w", pady=(4, 0))

    def _build_chart_tab(self):
        self.tab_chart = ttk.Frame(self.nb, padding=6)
        self.nb.add(self.tab_chart, text="圖　表")

        # 四張圖擠在一起每張都很小，所以改成一次看一張，
        # 操作方式和上面的「查詢期間」一致（同樣用選鈕，不用下拉選單）。
        bar = ttk.Frame(self.tab_chart)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="顯示圖形").pack(side="left", padx=(4, 10))
        self.chart_kind = tk.StringVar(value="kline")
        for label, key in charts.CHART_KINDS:
            ttk.Radiobutton(bar, text=label, value=key, variable=self.chart_kind,
                            command=self.on_chart_kind).pack(side="left", padx=(0, 10))
        self.btn_png = ttk.Button(bar, text="將圖表存成 PNG", command=self.on_save_chart)
        self.btn_png.pack(side="right", padx=4)
        self.btn_png.state(["disabled"])

        # 圖畫在這塊裡面，切換圖形時只清掉這塊，上面的選鈕不會跟著消失
        self.chart_body = ttk.Frame(self.tab_chart)
        self.chart_body.pack(fill="both", expand=True)
        self.chart_hint = ttk.Label(
            self.chart_body, text="查詢後會在這裡顯示圖表。", style="Hint.TLabel")
        self.chart_hint.pack(pady=40)

        # 這台電腦找不到任何中文字體時，圖上的中文會全部變成空心方框。
        # 與其讓人以為程式壞了，不如直接說是字體問題、怎麼解決。
        if charts.CHINESE_FONT is None:
            ttk.Label(
                self.tab_chart, foreground="#c62828", wraplength=1050, justify="left",
                text="⚠ 這台電腦沒有偵測到中文字體，圖表上的中文會顯示成空心方框。\n"
                     "　 Windows 請確認已安裝「微軟正黑體」，"
                     "Linux 請安裝 Noto Sans CJK TC 或文泉驛字體。"
            ).pack(fill="x", pady=(4, 0))

    def _build_ai_tab(self):
        frame = ttk.Frame(self.nb, padding=10)
        self.nb.add(frame, text="AI 分析摘要")

        top = ttk.Frame(frame)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="把下面整份內容貼給 Claude 或 ChatGPT，即可取得趨勢分析。"
                            "（本程式不呼叫 AI API，不需金鑰）",
                  style="Hint.TLabel").pack(side="left")
        self.btn_copy = ttk.Button(top, text="存檔並複製到剪貼簿",
                                   command=self.on_copy_summary)
        self.btn_copy.pack(side="right")
        self.btn_copy.state(["disabled"])

        # 捲軸要用 grid 才對得齊，所以另開一層子框架，不跟上面的 pack 混用
        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        # fg 的理由同 _text_tab()：macOS 深色模式不寫死就會變白字白底
        self.txt_ai = tk.Text(body, wrap="none", font=(MONO_FONT, 11),
                              bg="white", fg=TEXT_FG, relief="flat", padx=12, pady=10)
        ys = ttk.Scrollbar(body, orient="vertical", command=self.txt_ai.yview)
        xs = ttk.Scrollbar(body, orient="horizontal", command=self.txt_ai.xview)
        self.txt_ai.configure(yscrollcommand=ys.set, xscrollcommand=xs.set,
                              state="disabled")
        self.txt_ai.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

    def _build_overlay(self):
        """
        蓋在分頁區上的載入提示。
        取資料要連線證交所／FinMind，查「近一年」要連抓 13 個月，可能十幾秒，
        畫面若毫無動靜會讓人以為程式當掉，所以用大字明確告知正在進行中。
        """
        self.overlay = tk.Frame(self, bg="white")
        box = tk.Frame(self.overlay, bg="white")
        box.place(relx=0.5, rely=0.42, anchor="center")

        self.ov_title = tk.Label(box, text="載入中…", bg="white", fg="#1f2a33",
                                 font=(UI_FONT, 22, "bold"))
        self.ov_title.pack(pady=(0, 14))

        self.ov_bar = ttk.Progressbar(box, mode="indeterminate", length=340)
        self.ov_bar.pack(pady=(0, 16))

        self.ov_msg = tk.Label(box, text="", bg="white", fg="#455a64",
                               font=(UI_FONT, 14))
        self.ov_msg.pack()

        tk.Label(box, text="程式沒有當掉，正在向證交所與 FinMind 取得資料，請稍候。",
                 bg="white", fg="#90a4ae", font=(UI_FONT, 12)).pack(pady=(14, 0))

    def _show_overlay(self, title, msg=""):
        self.ov_title.configure(text=title)
        self.ov_msg.configure(text=msg)
        self.overlay.place(in_=self.nb, relx=0, rely=0, relwidth=1, relheight=1)
        self.overlay.lift()
        self.ov_bar.start(12)

    def _hide_overlay(self):
        self.ov_bar.stop()
        self.overlay.place_forget()

    def _build_statusbar(self):
        self.status = ttk.Label(self, text="準備中…", style="Hint.TLabel",
                                anchor="w", padding=(16, 4))
        self.status.pack(fill="x", side="bottom")

    # ---------- 背景工作 ----------
    def set_status(self, text):
        self.status.configure(text=text)

    def _busy(self, on, title="載入中…", msg=""):
        """忙碌時蓋上載入提示並鎖住查詢鈕，完成後收起來。"""
        if on:
            self.btn.state(["disabled"])
            self._show_overlay(title, msg)
        else:
            self.btn.state(["!disabled"])
            self._hide_overlay()

    def _load_stock_list(self):
        """開啟程式就先在背景抓股票清單，不然視窗會卡住不動。"""
        self.set_status("載入股票清單中…")
        self._busy(True, "程式啟動中…", "正在載入上市股票清單（約 1400 檔）")

        def work():
            try:
                pair = api.load_stock_list()
                self.queue.put(("list", pair))
            except Exception as e:
                self.queue.put(("error", "股票清單載入失敗：%s" % e))

        threading.Thread(target=work, daemon=True).start()

    def on_query(self):
        keyword = self.entry.get().strip()
        if not keyword:
            messagebox.showwarning("提醒", "請先輸入股票代號或名稱，例如 2330 或 台積電。")
            return

        code, name = api.find_code(keyword, self.id2name, self.name2id)
        if not code:
            messagebox.showwarning(
                "查無此股票",
                "找不到「%s」。\n\n請確認是否為上市股票（不含上櫃、興櫃），可輸入：\n"
                "  ・代號，例如 2330\n"
                "  ・ETF 代號，例如 0050、00981A\n"
                "  ・名稱，例如 台積電（也可只打「台積」）" % keyword)
            return

        key = self.period_key.get()
        label = api.PERIODS[key][0]

        self.btn_copy.state(["disabled"])
        self._busy(True, "查詢 %s（%s）　%s" % (name, code, label), "準備中…")
        self.set_status("查詢 %s（%s）%s…" % (name, code, label))
        if key in ("5", "6"):
            self.ov_msg.configure(text="期間較長，需要連抓多個月份，可能要十幾秒")

        def work():
            try:
                raw = api.fetch_all(code, key,
                                    progress=lambda m: self.queue.put(("status", m)))
                data = idb.build_all(raw)
                analysis = ana.analyze_all(data)
                text = ai_summary.build_summary(name, code, label, data, analysis)
                self.queue.put(("done", {
                    "code": code, "name": name, "label": label,
                    "data": data, "analysis": analysis, "summary": text,
                }))
            except Exception:
                self.queue.put(("error", traceback.format_exc(limit=3)))

        threading.Thread(target=work, daemon=True).start()

    def _poll_queue(self):
        """主執行緒每 100 毫秒檢查一次背景訊息，所有畫面更新都在這裡做。"""
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "list":
                    self.id2name, self.name2id = payload
                    self._busy(False)
                    self.set_status("股票清單已載入（%d 檔），請輸入代號後按查詢。"
                                    % len(self.id2name))
                elif kind == "status":
                    self.set_status(payload)
                    self.ov_msg.configure(text=payload)
                elif kind == "done":
                    self._busy(False)
                    self.render(payload)
                elif kind == "error":
                    self._busy(False)
                    self.set_status("發生錯誤")
                    messagebox.showerror("錯誤", payload)
        except queue.Empty:
            pass
        self._after_id = self.after(100, self._poll_queue)

    # ---------- 畫面更新 ----------
    def render(self, res):
        self.result = res
        data, analysis = res["data"], res["analysis"]

        self._render_summary(res)
        self._render_price(data["price"])
        self._render_inst(data, analysis)
        self._render_fundamental(data, analysis, res["code"])
        self._render_chart(res)
        self._render_ai(res["summary"])

        self.btn_copy.state(["!disabled"])
        pa = analysis.get("price", {})
        self.set_status("完成：%s（%s）%s　%s"
                        % (res["name"], res["code"], res["label"],
                           ("期間 %s" % fmt(pa.get("漲跌幅"), "%+.2f%%")) if pa else ""))

    @staticmethod
    def _set_text(widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _render_summary(self, res):
        a = res["analysis"]
        pa, chip = a.get("price", {}), a.get("chip", {})
        streak, bt = a.get("streak", {}), a.get("backtest", {})
        mkt, val = a.get("market", {}), a.get("valuation", {})
        rev, fin = a.get("revenue", {}), a.get("financial", {})

        L = ["%s（%s）　%s" % (res["name"], res["code"], res["label"]), ""]

        if pa:
            L += ["【一、漲跌分析】",
                  "  期間　　　%s ~ %s（%d 個交易日）"
                  % (pa["起日"], pa["迄日"], pa["交易日數"]),
                  "  基準→期末 %s → %s 元（基準為 %s 的前一交易日收盤）"
                  % (fmt(pa["基準收盤"]), fmt(pa["期末收盤"]), pa["起日"]),
                  "  期間漲跌　%s 元（%s）"
                  % (fmt(pa["漲跌"], "%+.2f"), fmt(pa["漲跌幅"], "%+.2f%%")),
                  "  期間高低　最高 %s（%s）／最低 %s（%s）／振幅 %s"
                  % (fmt(pa["最高"]), pa["最高日"], fmt(pa["最低"]), pa["最低日"],
                     fmt(pa["振幅"], "%.2f%%")),
                  "  漲跌天數　漲 %d 天／跌 %d 天／平 %d 天　→ 上漲機率 %s"
                  % (pa["上漲天數"], pa["下跌天數"], pa["平盤天數"],
                     fmt(pa["上漲機率"], "%.0f%%")),
                  "  波動度　　年化波動率 %s　風險等級：%s"
                  % (fmt(pa["年化波動率"], "%.1f%%"), pa["風險等級"]),
                  "  量能　　　均量 %s 張／最新 %s 張（為均量的 %s）"
                  % (format(int(pa["平均成交量"] or 0), ","),
                     format(int(pa["最新成交量"] or 0), ","),
                     fmt(pa["量能比"], "%.0f%%")),
                  ""]

        if chip:
            L += ["【二、籌碼分析】",
                  "  主力方向　%s（三大法人合計 %s 張）"
                  % (chip["主力方向"], lots(chip["三大法人淨額"]))]
            for who in ["外資", "投信", "自營商"]:
                d = chip["明細"].get(who)
                if d:
                    L.append("  %s　　　%s %s 張（買占比 %s）"
                             % (who, d["方向"], lots(d["買賣超"]),
                                fmt(d["買占比"], "%.1f%%")))
            L.append("  外資投信　%s" % chip["外資投信"])
            if mkt:
                parts = ["%s %s" % (k, v["比較"]) for k, v in mkt.items()]
                L.append("  大盤對照　" + "／".join(parts))
            L.append("")

        if streak:
            L.append("【三、連買連賣分析】")
            for who, v in streak.items():
                L.append("  %-4s　　目前 %s %d 天　（最長連買 %d 天／最長連賣 %d 天）"
                         % (who, v["目前方向"], v["目前天數"],
                            v["最長連買"], v["最長連賣"]))
            if bt.get("可用"):
                L.append("  迴測　　　%s 連買滿 %d 天後，隔日平均 %s、勝率 %s（樣本 %d 次）"
                         % (bt["法人"], bt["門檻天數"], fmt(bt["平均漲幅"], "%+.2f%%"),
                            fmt(bt["勝率"], "%.0f%%"), bt["樣本數"]))
            elif bt.get("原因"):
                L.append("  迴測　　　%s" % bt["原因"])
            L.append("")

        if val or rev or fin:
            L.append("【四、基本面重點】")
            if val:
                L.append("  評價　　　PER %s 倍／PBR %s 倍／殖利率 %s　%s"
                         % (fmt(val.get("PER")), fmt(val.get("PBR")),
                            fmt(val.get("殖利率"), "%.2f%%"),
                            ("→ 近一年區間的 %s 位置，評價%s"
                             % (fmt(val.get("PER落點"), "%.0f%%"), val.get("評價位置", ""))
                             ) if val.get("PER落點") is not None else ""))
            if rev:
                L.append("  月營收　　%s　%s 億元（YoY %s／MoM %s）%s"
                         % (rev["最新年月"], fmt(rev["最新營收"]),
                            fmt(rev.get("YoY"), "%+.1f%%"), fmt(rev.get("MoM"), "%+.1f%%"),
                            ("　年增趨勢%s" % rev["趨勢"]) if rev.get("趨勢") else ""))
            if fin:
                L.append("  季報　　　%s　毛利率 %s／營益率 %s／淨利率 %s／EPS %s 元"
                         % (fin["最新季"], fmt(fin.get("毛利率"), "%.1f%%"),
                            fmt(fin.get("營益率"), "%.1f%%"),
                            fmt(fin.get("淨利率"), "%.1f%%"), fmt(fin.get("每股盈餘"))))
                if fin.get("獲利體質"):
                    L.append("  　　　　　較去年同季（%s）營收 %s、EPS %s → 獲利體質%s"
                             % (fin.get("去年同季", ""), fmt(fin.get("營收YoY"), "%+.1f%%"),
                                fmt(fin.get("EPS_YoY"), "%+.1f%%"), fin["獲利體質"]))
            L.append("")

        L += ["─" * 70,
              "※ 資料來自證交所與 FinMind 公開資訊，僅供課程研究與學習使用，",
              "　 不構成任何投資建議。財報與月營收的公布時間比股價晚，比較時請留意期間不一致。"]
        self._set_text(self.tab_summary, "\n".join(L))

    def _render_price(self, df):
        tree = self.tab_price
        tree.delete(*tree.get_children())
        if df is None or df.empty:
            return
        for _, r in df.iterrows():
            chg = r["Change"]
            # 前一日收盤＝本日收盤 − 本日漲跌，這樣第一列也算得出漲跌幅
            pct = None
            if chg == chg:
                prev_close = r["Close"] - chg
                if prev_close > 0:
                    pct = chg / prev_close * 100
            tag = "up" if (chg == chg and chg > 0) else ("down" if (chg == chg and chg < 0) else "")
            tree.insert("", "end", tags=(tag,), values=(
                r["Date"].strftime("%Y-%m-%d"),
                fmt(r["Open"]), fmt(r["High"]), fmt(r["Low"]), fmt(r["Close"]),
                fmt(chg, "%+.2f"), fmt(pct, "%+.2f%%"),
                format(int(r["Lots"]), ",") if r["Lots"] == r["Lots"] else "--"))
        tree.yview_moveto(1)

    def _render_inst(self, data, analysis):
        acc = data["inst_acc"]
        self.tree_acc.delete(*self.tree_acc.get_children())
        if acc is not None and not acc.empty:
            for _, r in acc.iterrows():
                net = r["買賣超"] / 1000
                tags = ["up" if net > 0 else ("down" if net < 0 else "")]
                if r["法人"] == "三大法人":
                    tags.append("total")
                self.tree_acc.insert("", "end", tags=tuple(tags), values=(
                    r["法人"], lots(net),
                    format(int(r["買進"] / 1000), ","),
                    format(int(r["賣出"] / 1000), ","),
                    fmt(r["買占比"], "%.1f%%"),
                    "買超" if net > 0 else ("賣超" if net < 0 else "持平")))

        streak = analysis.get("streak", {})
        bt = analysis.get("backtest", {})
        parts = ["%s 目前%s %d 天" % (k, v["目前方向"], v["目前天數"])
                 for k, v in streak.items() if k != "合計"]
        line = "連買連賣：" + "　｜　".join(parts) if parts else ""
        if bt.get("可用"):
            line += "\n連買迴測：%s 連買滿 %d 天後，隔日平均 %s、勝率 %s（樣本 %d 次，樣本少僅供參考）" % (
                bt["法人"], bt["門檻天數"], fmt(bt["平均漲幅"], "%+.2f%%"),
                fmt(bt["勝率"], "%.0f%%"), bt["樣本數"])
        elif bt.get("原因"):
            line += "\n連買迴測：%s" % bt["原因"]
        self.lbl_streak.configure(text=line)

        inst = data["inst"]
        self.tree_inst.delete(*self.tree_inst.get_children())
        if inst is not None and not inst.empty:
            # 這張表同一列裡各法人方向可能相反，整列染色會誤導，
            # 所以只靠數字的 +／- 號表示買超賣超，不上色。
            for _, r in inst.iterrows():
                total = r["合計"] / 1000
                self.tree_inst.insert("", "end", values=(
                    r["Date"].strftime("%Y-%m-%d"),
                    lots(r["外資"] / 1000), lots(r["投信"] / 1000),
                    lots(r["自營商"] / 1000), lots(total),
                    "買超" if total > 0 else ("賣超" if total < 0 else "持平")))
            self.tree_inst.yview_moveto(1)

    @staticmethod
    def _is_etf(code):
        """ETF／受益憑證代號一律以 00 開頭（0050、00981A、00632R）。"""
        return str(code).startswith("00")

    def _render_fundamental(self, data, analysis, code=""):
        etf = self._is_etf(code)
        # ETF 是一籃子股票，本身沒有營收、沒有財報，自然也沒有本益比
        why = ("這是 ETF（受益憑證），本身沒有公司財報。\n"
               "ETF 持有的是一籃子股票，不像個股有自己的營收與損益，"
               "所以下面三個區塊沒有資料是正常的。\n"
               "想看籌碼請切到「三大法人」，想看走勢請切到「圖　表」。")

        val = analysis.get("valuation", {})
        if val:
            t = "資料日期 %s　｜　本益比 PER %s 倍　｜　股價淨值比 PBR %s 倍　｜　現金殖利率 %s" % (
                val["資料日期"], fmt(val.get("PER")), fmt(val.get("PBR")),
                fmt(val.get("殖利率"), "%.2f%%"))
            if val.get("PER區間"):
                t += "\n近一年 PER 區間 %.2f ~ %.2f 倍，目前位於 %s 位置（0%% 最便宜、100%% 最貴）→ 評價%s" % (
                    val["PER區間"][0], val["PER區間"][1],
                    fmt(val.get("PER落點"), "%.0f%%"), val.get("評價位置", ""))
            self.lbl_val.configure(text=t)
        elif etf:
            self.lbl_val.configure(text=why)
        else:
            self.lbl_val.configure(text="（查無評價指標資料，證交所可能尚未更新這一檔）")

        rev = data["revenue"]
        self.tree_rev.delete(*self.tree_rev.get_children())
        has_rev = rev is not None and not rev.empty
        if has_rev:
            for _, r in rev.tail(13).iterrows():
                y = r["YoY"]
                tag = "up" if (y == y and y > 0) else ("down" if (y == y and y < 0) else "")
                self.tree_rev.insert("", "end", tags=(tag,), values=(
                    r["年月"], fmt(r["營收"]),
                    fmt(r["YoY"], "%+.1f%%"), fmt(r["MoM"], "%+.1f%%")))
            self.tree_rev.yview_moveto(1)
        # 沒資料就把表格縮小，不要留一大片空白讓人以為程式壞掉
        self.tree_rev.configure(height=10 if has_rev else 2)

        ra = analysis.get("revenue", {})
        note = []
        if ra.get("趨勢"):
            note.append("近三月 YoY 平均 %s，前三月 %s　→ 年增趨勢%s"
                        % (fmt(ra["近三月YoY均"], "%+.1f%%"),
                           fmt(ra["前三月YoY均"], "%+.1f%%"), ra["趨勢"]))
        if ra.get("公司自述"):
            note.append("公司自述增減原因（%s）：%s" % (ra.get("自述年月", ""), ra["公司自述"]))
        if not has_rev:
            note = ["↑ 無月營收資料" + ("：ETF 沒有營收。" if etf
                    else "，可能是該公司尚未公布，或資料來源未收錄。")]
        self.lbl_rev.configure(text="\n".join(note))

        fin = data["financial"]
        self.tree_fin.delete(*self.tree_fin.get_children())
        has_fin = fin is not None and not fin.empty
        if has_fin:
            for _, r in fin.tail(8).iterrows():
                self.tree_fin.insert("", "end", values=(
                    r["季別"], fmt(r["營業收入"]), fmt(r["毛利率"], "%.1f%%"),
                    fmt(r["營益率"], "%.1f%%"), fmt(r["淨利率"], "%.1f%%"),
                    fmt(r["每股盈餘"])))
            self.tree_fin.yview_moveto(1)
        self.tree_fin.configure(height=9 if has_fin else 2)
        # 沒資料時不要讓空表格撐滿整頁
        self.wrap_fin.pack_configure(fill="both" if has_fin else "x",
                                     expand=bool(has_fin))
        self.lbl_fin.configure(text="" if has_fin else
                               ("↑ 無財務季報：ETF 沒有損益表。" if etf
                                else "↑ 無財務季報，可能是該公司尚未公布，或資料來源未收錄。"))

    def on_chart_kind(self):
        """切換圖形。資料已經在手上，不用重新查詢，只要重畫。"""
        if self.result:
            self._render_chart(self.result)

    def _render_chart(self, res):
        for w in self.chart_body.winfo_children():
            w.destroy()

        self.fig = charts.build_figure(
            res["data"], res["analysis"],
            title="%s（%s）　%s" % (res["name"], res["code"], res["label"]),
            kind=self.chart_kind.get())
        self.btn_png.state(["!disabled"])

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.chart_body)
        self.canvas.draw()
        self.toolbar = NavigationToolbar2Tk(self.canvas, self.chart_body,
                                            pack_toolbar=False)
        self.toolbar.update()
        self.toolbar.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def _render_ai(self, text):
        self._set_text(self.txt_ai, text)

    # ---------- 按鈕動作 ----------
    def on_copy_summary(self):
        if not self.result:
            return
        text = self.result["summary"]
        path = ai_summary.save_summary(text, self.result["name"], self.result["label"])
        ok = ai_summary.copy_to_clipboard(text, widget=self)
        self.set_status("摘要已存檔：%s%s" % (path, "，並已複製到剪貼簿" if ok else ""))
        if messagebox.askyesno(
                "完成",
                "摘要已存成：\n%s\n\n%s\n\n要現在開啟 Claude 貼上嗎？"
                % (path, "內容已複製到剪貼簿，到 AI 對話框按 ⌘V 即可。"
                   if ok else "（剪貼簿複製失敗，請自行開啟檔案複製）")):
            webbrowser.open("https://claude.ai/new")

    def on_save_chart(self):
        """存目前畫面上這一張。檔名帶上圖形名稱，一次存好幾張才分得出來。"""
        if not getattr(self, "fig", None) or not self.result:
            return
        kind = dict((k, label) for label, k in charts.CHART_KINDS)[self.chart_kind.get()]
        path = filedialog.asksaveasfilename(
            defaultextension=".png", filetypes=[("PNG 圖檔", "*.png")],
            initialfile=ai_summary.safe_filename(
                "%s_%s_%s.png" % (self.result["name"], self.result["label"],
                                  kind.replace(" ", ""))))
        if path:
            charts.save_figure(self.fig, path)
            self.set_status("圖表已存檔：%s" % path)


if __name__ == "__main__":
    StockApp().mainloop()
