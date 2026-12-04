# -*- coding: utf-8 -*-
"""
ai_summary.py — AI 分析用資料摘要
===================================
把整理後的 DataFrame 與分析結果，排版成一份結構化純文字，
存成 .txt 並複製到剪貼簿，使用者可直接貼給 Claude / ChatGPT 做趨勢分析。

本模組不呼叫任何 AI API，不需要金鑰、不需付費。
"""
import os
import subprocess
import sys
import unicodedata
from datetime import datetime

import pandas as pd

__all__ = ["safe_filename", "build_summary", "copy_to_clipboard", "save_summary", "table"]

MAX_ROWS = 40          # 每日明細最多列幾筆


# ---------- 中英混排對齊 ----------
def disp_width(s):
    """中文字佔兩個半形寬，用來做純文字表格對齊。"""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in str(s))


def cell(s, width):
    return " " * max(width - disp_width(s), 0) + str(s)


def table(df, columns=None, formatters=None, widths=None, max_rows=None):
    """
    把 DataFrame 排成等寬純文字表格。
    formatters: {欄名: 函式}，用來把數字格式化成字串。
    """
    if df is None or len(df) == 0:
        return "（無資料）"

    columns = columns or list(df.columns)
    formatters = formatters or {}
    rows = df.tail(max_rows) if max_rows else df

    def fmt(col, v):
        if pd.isna(v):
            return "--"
        f = formatters.get(col)
        return f(v) if f else str(v)

    body = [[fmt(c, r[c]) for c in columns] for _, r in rows.iterrows()]
    if widths is None:
        widths = [max([disp_width(c)] + [disp_width(x) for x in col]) + 3
                  for c, col in zip(columns, zip(*body))] if body else \
                 [disp_width(c) + 3 for c in columns]

    out = ["".join(cell(c, w) for c, w in zip(columns, widths)), "-" * sum(widths)]
    out += ["".join(cell(x, w) for x, w in zip(r, widths)) for r in body]

    if max_rows and len(df) > max_rows:
        out.insert(0, "（共 %d 筆，以下僅列最近 %d 筆）" % (len(df), max_rows))
    return "\n".join(out)


def _pct(v, digits=1):
    return "--" if v is None or pd.isna(v) else ("%+." + str(digits) + "f%%") % v


def _num(v, digits=2):
    return "--" if v is None or pd.isna(v) else ("%." + str(digits) + "f") % v


def _lots(v):
    if v is None or pd.isna(v):
        return "--"
    n = int(round(v))
    return ("+" if n > 0 else "") + format(n, ",")


# ---------- 給 AI 的提問與免責 ----------
ASK = """【請協助分析】
請你扮演一位謹慎的股市資料分析助理，根據「以上所有數據」用繁體中文做分層分析：

一、籌碼面
  1. 三大法人分別站買方還是賣方？外資與投信是同方向還是對做？
  2. 對照「大盤對照」那張表：本檔是順著全市場的法人動向，還是逆勢？
     若逆勢，代表什麼意義？
  3. 連買連賣天數透露出什麼樣的籌碼穩定度？

二、基本面
  4. 月營收的年增率（YoY）趨勢是加速、持平還是轉弱？公司自述的原因說明了什麼？
  5. 季報三率（毛利率／營益率／淨利率）與 EPS 的變化方向為何？獲利體質是改善還是衰退？
  6. 以目前的本益比在近一年區間的位置來看，評價偏貴還是偏便宜？

三、價量與綜合
  7. 價格走勢與成交量是否一致？有沒有量價背離？
  8. 年化波動率與風險等級，對這段期間的解讀有什麼影響？
  9. 把上面三面向交叉比對，指出「互相印證」與「互相矛盾」的地方。
     例如：法人賣超但營收創高、或股價下跌但三率改善，這類訊號該怎麼解讀？
 10. 最後用三到五句話，總結這段期間的多空傾向與最值得留意的一項風險。

請嚴格遵守：
- 只依據上面提供的數據推論，不要引用任何未提供的資訊（新聞、法說會、分析師預估）。
- 數據不足以判斷的項目，直接說「資料不足」，不要臆測。
- 財報與月營收的公布時間比股價晚，比較時請注意期間不一致的問題。
- 不要提供任何買賣建議或目標價。
"""

DISCLAIMER = """---
※ 本摘要由「股票資訊查詢與籌碼分析系統 V8」自動產生，
   資料來自公開資訊（證交所、FinMind），僅供課程研究與學習使用，不構成任何投資建議。
   資料可能因來源延遲、財報公布時程而與實際有出入。
"""


# ---------- 主體 ----------
def build_summary(name, code, period_label, data, analysis):
    """產生完整摘要文字。data 來自 build_all()，analysis 來自 analyze_all()。"""
    price = data.get("price")
    inst = data.get("inst")
    inst_acc = data.get("inst_acc")
    pa = analysis.get("price", {})
    chip = analysis.get("chip", {})
    streak = analysis.get("streak", {})
    bt = analysis.get("backtest", {})
    mkt = analysis.get("market", {})
    val = analysis.get("valuation", {})
    rev = analysis.get("revenue", {})
    fin = analysis.get("financial", {})

    out = ["=" * 64,
           "股票資料摘要（供 AI 分析使用）",
           "=" * 64, "",
           "【基本資料】",
           "股票：%s（%s）" % (name, code),
           "查詢期間：%s" % period_label,
           "產生時間：%s" % datetime.now().strftime("%Y-%m-%d %H:%M"),
           "資料來源：證交所 STOCK_DAY / OpenAPI、FinMind"]

    if pa:
        out.append("股價資料期間：%s ~ %s（共 %d 個交易日）"
                   % (pa["起日"], pa["迄日"], pa["交易日數"]))
    if inst is not None and not inst.empty:
        d0 = inst["Date"].iloc[0].strftime("%Y-%m-%d")
        d1 = inst["Date"].iloc[-1].strftime("%Y-%m-%d")
        out.append("法人資料期間：%s ~ %s（共 %d 個交易日）" % (d0, d1, len(inst)))
        if pa and (d1 != pa["迄日"] or d0 != pa["起日"]):
            out.append("※ 注意：股價與三大法人的資料區間不完全相同"
                       "（法人資料公布時間較晚，兩邊來源的交易日起算點也不同），"
                       "比對時請以各表自己標示的日期為準，不要假設兩張表逐列對齊。")
    out.append("")

    sections = []

    # 一、價格概況
    if pa:
        sections.append(("價格概況", "\n".join([
            "基準收盤：%.2f 元（%s 的前一交易日）" % (pa["基準收盤"], pa["起日"]),
            "期初收盤：%.2f 元（%s）" % (pa["期初收盤"], pa["起日"]),
            "期末收盤：%.2f 元（%s）" % (pa["期末收盤"], pa["迄日"]),
            "期間漲跌：%+.2f 元（%s）　※ 以基準收盤起算，含期初當日的漲跌"
            % (pa["漲跌"], _pct(pa["漲跌幅"], 2)),
            "期間最高：%.2f 元（%s）" % (pa["最高"], pa["最高日"]),
            "期間最低：%.2f 元（%s）" % (pa["最低"], pa["最低日"]),
            "高低振幅：%s" % _num(pa["振幅"]) + "%",
            "上漲天數：%d 天／下跌天數：%d 天／平盤：%d 天（上漲機率 %s）"
            % (pa["上漲天數"], pa["下跌天數"], pa["平盤天數"],
               _num(pa["上漲機率"], 0) + "%"),
            "年化波動率：%s（風險等級：%s）"
            % (_num(pa["年化波動率"], 1) + "%" if pa["年化波動率"] else "資料不足",
               pa["風險等級"]),
            "平均成交量：%s 張；最新成交量：%s 張（為均量的 %s）"
            % (format(int(pa["平均成交量"] or 0), ","),
               format(int(pa["最新成交量"] or 0), ","),
               _num(pa["量能比"], 0) + "%"),
        ])))

    # 二、每日股價明細
    if price is not None and not price.empty:
        show = price.copy()
        show["日期"] = show["Date"].dt.strftime("%Y-%m-%d")
        show = show.rename(columns={"Open": "開盤", "High": "最高", "Low": "最低",
                                    "Close": "收盤", "Change": "漲跌",
                                    "Lots": "成交量(張)"})
        money = lambda v: "%.2f" % v
        sections.append(("每日股價明細", table(
            show,
            ["日期", "開盤", "最高", "最低", "收盤", "漲跌", "成交量(張)"],
            {"開盤": money, "最高": money, "最低": money, "收盤": money,
             "漲跌": lambda v: "%+.2f" % v,
             "成交量(張)": lambda v: format(int(v), ",")},
            max_rows=MAX_ROWS)))

    # 三、評價指標
    if val:
        lines = ["資料日期：%s" % val["資料日期"],
                 "本益比 PER：%s 倍" % _num(val.get("PER")),
                 "股價淨值比 PBR：%s 倍" % _num(val.get("PBR")),
                 "現金殖利率：%s" % (_num(val.get("殖利率")) + "%")]
        if val.get("PER區間"):
            lo, hi = val["PER區間"]
            lines.append("近一年 PER 區間：%.2f ~ %.2f 倍（目前位於區間 %s 位置，"
                         "0%% 最便宜、100%% 最貴 → 評價%s）"
                         % (lo, hi, _num(val.get("PER落點"), 0) + "%",
                            val.get("評價位置", "")))
        if val.get("PBR區間"):
            lines.append("近一年 PBR 區間：%.2f ~ %.2f 倍" % val["PBR區間"])
        sections.append(("評價指標", "\n".join(lines)))

    # 四、月營收
    rdf = data.get("revenue")
    if rdf is not None and not rdf.empty:
        body = table(rdf.rename(columns={"營收": "營收(億元)"}),
                     ["年月", "營收(億元)", "YoY", "MoM"],
                     {"營收(億元)": lambda v: "%.2f" % v,
                      "YoY": lambda v: "%+.1f%%" % v,
                      "MoM": lambda v: "%+.1f%%" % v},
                     max_rows=13)
        extra = []
        if rev.get("趨勢"):
            extra.append("近三月 YoY 平均 %s，前三月 %s → 年增趨勢%s"
                         % (_pct(rev["近三月YoY均"]), _pct(rev["前三月YoY均"]), rev["趨勢"]))
        if rev.get("公司自述"):
            extra.append("公司自述增減原因（%s）：%s" % (rev.get("自述年月", ""), rev["公司自述"]))
        sections.append(("月營收趨勢（單位：億元）",
                         body + ("\n\n" + "\n".join(extra) if extra else "")))

    # 五、財務季報
    fdf = data.get("financial")
    if fdf is not None and not fdf.empty:
        body = table(fdf, ["季別", "營業收入", "毛利率", "營益率", "淨利率", "每股盈餘"],
                     {"營業收入": lambda v: "%.2f" % v,
                      "毛利率": lambda v: "%.1f%%" % v,
                      "營益率": lambda v: "%.1f%%" % v,
                      "淨利率": lambda v: "%.1f%%" % v,
                      "每股盈餘": lambda v: "%.2f" % v},
                     max_rows=8)
        tail = []
        if fin.get("營收YoY") is not None:
            tail.append("最新季（%s）營收較去年同季（%s）：%s"
                        % (fin["最新季"], fin.get("去年同季", ""), _pct(fin["營收YoY"])))
        if fin.get("EPS_YoY") is not None:
            tail.append("最新季 EPS 較去年同季：%s" % _pct(fin["EPS_YoY"]))
        if fin.get("獲利體質"):
            tail.append("毛利率較去年同季 %s 個百分點 → 獲利體質%s"
                        % (_num(fin["毛利率變化"]), fin["獲利體質"]))
        tail.append("※ 單位為單季數字（非累計）；財報公布有時間差，最新一季可能尚未收錄。")
        sections.append(("財務季報（金額單位：億元）", body + "\n\n" + "\n".join(tail)))

    # 六、本檔三大法人累計
    if inst_acc is not None and not inst_acc.empty:
        acc = inst_acc.copy()
        for c in ["買進", "賣出", "買賣超"]:
            acc[c] = acc[c] / 1000                      # 股 -> 張
        sections.append(("本檔三大法人累計（單位：張，正=買超、負=賣超）", table(
            acc, ["法人", "買賣超", "買進", "賣出", "買占比"],
            {"買賣超": _lots,
             "買進": lambda v: format(int(v), ","),
             "賣出": lambda v: format(int(v), ","),
             "買占比": lambda v: "%.1f%%" % v},
        ) + "\n\n主力方向：%s；外資與投信%s。"
            % (chip.get("主力方向", "--"), chip.get("外資投信", "--"))))

    # 七、每日法人
    if inst is not None and not inst.empty:
        show = inst.copy()
        show["日期"] = show["Date"].dt.strftime("%Y-%m-%d")
        for c in ["外資", "投信", "自營商", "合計"]:
            show[c] = show[c] / 1000
        sections.append(("本檔每日三大法人淨買賣超（張）", table(
            show, ["日期", "外資", "投信", "自營商", "合計"],
            {c: _lots for c in ["外資", "投信", "自營商", "合計"]},
            max_rows=MAX_ROWS)))

    # 八、連買連賣
    if streak:
        lines = []
        for who, v in streak.items():
            lines.append("%s：目前 %s %d 天（期間最長連買 %d 天、最長連賣 %d 天）"
                         % (who, v["目前方向"], v["目前天數"], v["最長連買"], v["最長連賣"]))
        if bt.get("可用"):
            lines.append("")
            lines.append("連買迴測：%s 連買滿 %d 天之後，隔一個交易日的表現"
                         % (bt["法人"], bt["門檻天數"]))
            lines.append("  樣本 %d 次／平均漲幅 %s／勝率 %s／單日最大 %s、最小 %s"
                         % (bt["樣本數"], _pct(bt["平均漲幅"], 2),
                            _num(bt["勝率"], 0) + "%", _pct(bt["最大單日"], 2),
                            _pct(bt["最小單日"], 2)))
            lines.append("  ※ 樣本數少時僅供參考，不具統計顯著性。")
        elif bt.get("原因"):
            lines.append("")
            lines.append("連買迴測：%s" % bt["原因"])
        sections.append(("連買連賣分析", "\n".join(lines)))

    # 九、大盤對照
    if mkt:
        rows = [{"法人": k, "全市場(億元)": v["全市場億元"],
                 "本檔(張)": v["本檔張"], "方向比較": v["比較"]}
                for k, v in mkt.items()]
        sections.append(("大盤對照：全市場三大法人 vs 本檔",
                         "※ 全市場為「金額（億元）」、本檔為「股數（張）」，"
                         "單位不同不可直接相比，請只看買賣方向是否一致。\n" +
                         table(pd.DataFrame(rows),
                               ["法人", "全市場(億元)", "本檔(張)", "方向比較"],
                               {"全市場(億元)": lambda v: ("+" if v > 0 else "") + "%.2f" % v,
                                "本檔(張)": _lots})))

    # 組裝
    cn = "一二三四五六七八九十"
    for i, (title, body) in enumerate(sections):
        out += ["【%s、%s】" % (cn[i], title), body, ""]

    out += [ASK, DISCLAIMER]
    return "\n".join(out)


# ---------- 輸出 ----------
def copy_to_clipboard(text, widget=None):
    """
    複製到剪貼簿（跨平台）。

    優先用 tkinter 自己的剪貼簿：三個作業系統都支援，而且不會有編碼問題
    （Windows 的 clip 指令走主控台編碼，中文容易變亂碼）。
    沒有視窗物件可用時，才退回各平台的原生指令。
    """
    if widget is not None:
        try:
            widget.clipboard_clear()
            widget.clipboard_append(text)
            widget.update()          # 讓剪貼簿內容真的送出去
            return True
        except Exception:
            pass

    if sys.platform == "darwin":
        cmd = ["pbcopy"]
    elif sys.platform.startswith("win"):
        cmd = ["clip"]
    else:                            # Linux
        cmd = ["xclip", "-selection", "clipboard"]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        proc.communicate(text.encode("utf-8"))
        return proc.returncode == 0
    except Exception:
        return False


# Windows 檔名不能出現這些字元（macOS 只禁止 / 和 :，所以在 Mac 測不出問題）
_BAD_FILENAME_CHARS = '\\/:*?"<>|'


def safe_filename(name):
    """
    把字串整理成三個平台都能用的檔名。

    台股有「國巨*」「可寧衛*」這類帶星號的名稱（共 12 檔），
    星號在 macOS 存得起來、到 Windows 一定失敗，所以換成全形星號保留原意。
    其餘禁用字元換成底線，結尾的點和空白也要去掉（Windows 不允許）。
    """
    out = []
    for ch in str(name):
        if ch == "*":
            out.append("＊")
        elif ch in _BAD_FILENAME_CHARS:
            out.append("_")
        else:
            out.append(ch)
    return "".join(out).strip().rstrip(".") or "未命名"


def save_summary(text, name, period_label, folder=None):
    """存成「分析資料_台積電_近一月_20261203_1430.txt」。回傳完整路徑。"""
    folder = folder or os.path.dirname(os.path.abspath(__file__))
    fname = "分析資料_%s_%s_%s.txt" % (
        safe_filename(name), safe_filename(period_label),
        datetime.now().strftime("%Y%m%d_%H%M"))
    path = os.path.join(folder, fname)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path
