# -*- coding: utf-8 -*-
"""
自動截圖：開啟股票查詢器，查「台積電 近一季」，把每個分頁與每種圖表都截下來，
並記錄這台電腦的環境資訊。由 2_執行測試.bat 呼叫，不用自己執行。
用法：python 自動截圖.py <輸出資料夾>
"""
import ctypes
import os
import platform
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "股票查詢器")
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "測試結果"))
SHOTS = os.path.join(OUT, "截圖")
os.makedirs(SHOTS, exist_ok=True)
sys.path.insert(0, PROJ)
os.chdir(PROJ)

from PIL import ImageGrab  # noqa: E402  (matplotlib 會一起裝 Pillow)
import stock_demo_v8 as app_mod  # noqa: E402


def window_rect(app):
    """用 Windows 的 DWM 取視窗實際像素範圍，螢幕縮放 125%/150% 也抓得準。"""
    try:
        hwnd = int(app.wm_frame(), 16)
        rect = (ctypes.c_long * 4)()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect))   # 9 = EXTENDED_FRAME_BOUNDS
        if rect[2] > rect[0] and rect[3] > rect[1]:
            return tuple(rect)
    except Exception:
        pass
    x, y = app.winfo_rootx(), app.winfo_rooty()
    return (x, y, x + app.winfo_width(), y + app.winfo_height())


def write_env(app):
    import matplotlib
    import pandas
    import requests
    try:
        scale = ctypes.windll.shcore.GetScaleFactorForDevice(0)
    except Exception:
        scale = "?"
    lines = [
        "Windows    %s（%s）" % (platform.platform(), platform.machine()),
        "螢幕縮放   %s%%" % scale,
        "Python     %s" % sys.version.split()[0],
        "pandas     %s" % pandas.__version__,
        "matplotlib %s" % matplotlib.__version__,
        "requests   %s" % requests.__version__,
        "Tk         %s" % app.tk.call("info", "patchlevel"),
        "介面字體   %s" % app_mod.UI_FONT,
        "圖表字體   %s" % (app_mod.charts.CHINESE_FONT or "（沒有找到中文字體！）"),
    ]
    with open(os.path.join(OUT, "環境資訊.txt"), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join("  " + s for s in lines))


app = app_mod.StockApp()
app.geometry("1200x820+20+20")
saved = []
started = time.time()


def grab(name):
    app.update()
    time.sleep(0.4)
    app.update()
    hwnd = int(app.wm_frame(), 16)
    try:
        # 直接請 Windows 畫出這個視窗，就算被其他視窗蓋住也截得到
        img = ImageGrab.grab(window=hwnd)
    except Exception:
        app.lift()
        img = ImageGrab.grab(window_rect(app), all_screens=True)
    img.save(os.path.join(SHOTS, name))
    saved.append(name)


def wait_list():
    if not app.id2name:
        if time.time() - started > 60:
            return give_up("股票清單 60 秒都沒載入，請檢查網路")
        return app.after(200, wait_list)
    app.attributes("-topmost", True)
    app.entry.insert(0, "台積電")
    app.period_key.set("5")          # 近一季：會畫 MA5/MA20/MA60 三條均線
    app.on_query()
    wait_done()


def wait_done():
    if app.result is None:
        if time.time() - started > 120:
            return give_up("查詢 2 分鐘都沒完成，請檢查網路")
        return app.after(300, wait_done)
    app.after(800, take_all)


def take_all():
    tabs = ["01_查詢總覽", "02_股價明細", "03_三大法人", "04_基本面", "05_圖表", "06_AI分析摘要"]
    for i, name in enumerate(tabs):
        app.nb.select(i)
        grab(name + ".png")
    app.nb.select(4)
    kinds = [("kline", "07_圖表_日K線"), ("volume", "08_圖表_成交量"),
             ("line", "09_圖表_折線"), ("pie", "10_圖表_圓餅"), ("all", "11_圖表_四張一起看")]
    for key, name in kinds:
        app.chart_kind.set(key)
        app.on_chart_kind()
        grab(name + ".png")
    write_env(app)
    print("  已存 %d 張截圖到 %s" % (len(saved), SHOTS))
    app.destroy()


def give_up(msg):
    print("  ✗ " + msg)
    try:
        write_env(app)
    finally:
        app.destroy()


app.after(300, wait_list)
app.mainloop()
