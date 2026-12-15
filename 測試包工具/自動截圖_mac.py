# -*- coding: utf-8 -*-
"""
自動截圖（macOS 版）：開啟股票查詢器，查「台積電 近一季」，把每個分頁與每種圖表都截下來，
並記錄這台 Mac 的環境資訊。由 2_執行測試.command 呼叫，不用自己執行。
用法：python 自動截圖.py <輸出資料夾>

截圖有兩種：
  截圖/        整個視窗的畫面（用 macOS 內建的 screencapture，需要「螢幕錄製」權限）
  圖表原檔/    直接由 matplotlib 存出的圖表 PNG（不需要任何權限，一定拿得到）

截圖是「指定視窗」而不是「指定螢幕範圍」：
  screencapture -l<視窗ID> 直接跟視窗管理員要這個視窗的畫面，
  所以就算被別的視窗蓋住也照樣截得到，也不會把使用者桌面上其他東西拍進去。
  視窗 ID 用系統內建的 osascript（JavaScript + CoreGraphics）依本程式的 PID 查，不用裝任何套件。
  查不到 ID 時才退回舊的「截螢幕範圍」做法。
"""
import os
import platform
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "股票查詢器")
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "測試結果"))
SHOTS = os.path.join(OUT, "截圖")
FIGS = os.path.join(OUT, "圖表原檔")
os.makedirs(SHOTS, exist_ok=True)
os.makedirs(FIGS, exist_ok=True)
sys.path.insert(0, PROJ)
os.chdir(PROJ)

import stock_demo_v8 as app_mod  # noqa: E402

app = app_mod.StockApp()
app.geometry("1200x820+40+60")
saved = []
started = time.time()


# 依 PID 找出這個程式自己的視窗 ID（kCGWindowLayer 0＝一般視窗，取面積最大的那個）
_FIND_WIN = r"""
ObjC.import("CoreGraphics"); ObjC.import("Foundation");
function run(argv) {
  var pid = parseInt(argv[0], 10);
  var arr = ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1 | 16, 0));
  var best = null;
  for (var i = 0; i < arr.count; i++) {
    var w = arr.objectAtIndex(i);
    if (w.objectForKey("kCGWindowOwnerPID").js !== pid) continue;
    if (w.objectForKey("kCGWindowLayer").js !== 0) continue;
    var b = ObjC.deepUnwrap(w.objectForKey("kCGWindowBounds"));
    var area = b.Width * b.Height;
    if (!best || area > best.area) best = {id: w.objectForKey("kCGWindowNumber").js, area: area};
  }
  return best ? String(best.id) : "";
}
"""
_win_id = None


def window_id():
    """查一次就記起來：視窗沒關掉之前 ID 不會變。"""
    global _win_id
    if _win_id is None:
        try:
            r = subprocess.run(["osascript", "-l", "JavaScript", "-e", _FIND_WIN, str(os.getpid())],
                               capture_output=True, text=True, timeout=10)
            _win_id = r.stdout.strip()
        except Exception:
            _win_id = ""
        print("  視窗 ID：%s" % (_win_id or "查不到，改用截螢幕範圍"))
    return _win_id


def grab(name):
    app.lift()
    app.update()
    time.sleep(0.5)
    app.update()
    path = os.path.join(SHOTS, name)
    wid = window_id()
    if wid:
        # -l 只截這一個視窗（連標題列），被蓋住也沒關係；-o 不要視窗陰影
        subprocess.run(["screencapture", "-x", "-o", "-l" + wid, path], check=False)
    if not os.path.exists(path):
        # 退路：截螢幕上的這塊範圍。
        # Tk 在 macOS 回報的座標單位是「點」，screencapture -R 也吃「點」，Retina 不用換算
        x, y = app.winfo_rootx(), app.winfo_rooty()
        w, h = app.winfo_width(), app.winfo_height()
        subprocess.run(["screencapture", "-x", "-R%d,%d,%d,%d" % (x, y, w, h), path], check=False)
    if os.path.exists(path):
        saved.append(name)


def save_fig(name):
    if getattr(app, "fig", None) is not None:
        app.fig.savefig(os.path.join(FIGS, name), dpi=120, facecolor="white")


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return "?"


def write_env():
    import matplotlib
    import pandas
    import requests
    chip = sh(["sysctl", "-n", "machdep.cpu.brand_string"])
    arm = sh(["sysctl", "-n", "hw.optional.arm64"]) == "1"
    lines = [
        "macOS      %s" % (platform.mac_ver()[0] or "?"),
        "晶片       %s（%s）" % (chip, "Apple Silicon" if arm else "Intel"),
        "執行架構   %s" % platform.machine(),
        "Python     %s（%s）" % (sys.version.split()[0], sys.executable),
        "pandas     %s" % pandas.__version__,
        "matplotlib %s" % matplotlib.__version__,
        "requests   %s" % requests.__version__,
        "Tk         %s" % app.tk.call("info", "patchlevel"),
        "介面字體   %s" % app_mod.UI_FONT,
        "圖表字體   %s" % (app_mod.charts.CHINESE_FONT or "（沒有找到中文字體！）"),
    ]
    with open(os.path.join(OUT, "環境資訊.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join("  " + s for s in lines))


def wait_list():
    if not app.id2name:
        if time.time() - started > 60:
            return give_up("股票清單 60 秒都沒載入，請檢查網路")
        return app.after(200, wait_list)
    app.attributes("-topmost", True)      # 壓在終端機上面，截圖才不會截到別的視窗
    app.entry.insert(0, "台積電")
    app.period_key.set("5")               # 近一季：會畫 MA5/MA20/MA60 三條均線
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
    # 先把六個分頁都點過一輪。第一個分頁從頭到尾都沒被切換過，
    # 文字塞進去之後 Tk 不一定已經把它畫出來，直接截會得到一片空白。
    for i in range(len(tabs)):
        app.nb.select(i)
        app.update()
    time.sleep(0.3)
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
        save_fig(name + ".png")
    write_env()
    print("  已存 %d 張視窗截圖到 %s" % (len(saved), SHOTS))
    print("  已存 5 張圖表原檔到 %s" % FIGS)
    app.destroy()


def give_up(msg):
    print("  ✗ " + msg)
    try:
        write_env()
    finally:
        app.destroy()


app.after(300, wait_list)
app.mainloop()
