# -*- coding: utf-8 -*-
"""RPD 第 9 章 A1–F5 验收脚本（可复跑）。

用法：
    python 验收脚本.py

覆盖 A1–F5 中可自动化的 26 条；D1（强平弹窗）由 `--smoke` 的「强制平仓」项覆盖，
F2（弹窗独占输入）由 `grab_set` 机制保证，属人工确认项。
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "FX久留美")
sys.path.insert(0, APP_DIR)

import fx_terminal as f  # noqa: E402

RESULTS = []


def rec(code, ok, note=""):
    RESULTS.append((bool(ok), code, note))
    print(("PASS  " if ok else "FAIL  ") + code + (("  " + note) if note else ""))


def money(text):
    digits = re.sub(r"[^0-9]", "", str(text).split(".")[0])
    return float(digits) if digits else 0.0


def clean(stem):
    for name in os.listdir(APP_DIR):
        if name.startswith(stem) and name.endswith((".json", ".tmp")):
            try:
                os.remove(os.path.join(APP_DIR, name))
            except OSError:
                pass


def new_app(stem):
    app = f.App(base_dir=APP_DIR, stem=stem, skip_dialogs=True)
    app.update()
    return app


def shutdown(app):
    """走正常关闭路径：保存存档并取消定时器，避免 Tk 定时回调报错。"""
    try:
        app.on_close()
    except Exception:
        pass


def main():
    # ---------- A 启动与首屏 ----------
    bat = io.open(os.path.join(APP_DIR, "启动.bat"), encoding="utf-8",
                  errors="ignore").read().lower()
    rec("A1 启动脚本", "pythonw" in bat and "http" not in bat,
        "使用 pythonw 启动，不打开浏览器")

    stem = "acc_a"
    clean(stem)
    app = new_app(stem)
    try:
        ok_a2 = all(hasattr(app, k) for k in
                    ("market_view", "detail_view", "account_panel",
                     "positions_panel", "history_panel", "lbl_balance"))
        rec("A2 窗口结构", ok_a2 and len(app.tab_btns) == 3,
            "顶栏/主区/底部三页签均存在")

        rec("A3 首次启动新建账户",
            app.need_new_account and abs(app.account.balance - f.DEFAULT_BALANCE) < 1e-6,
            f"need_new_account=True balance={app.account.balance:.0f}")

        app.open_pair("EURJPY")
        app.account.open(app.market, "EURJPY", 1, 1, 100)
        app.save_now()
    finally:
        shutdown(app)

    app = new_app(stem)
    try:
        rec("A4 关闭再打开",
            len(app.account.positions) == 1
            and app.detail_view.code == "EURJPY",
            f"持仓={len(app.account.positions)} 选中={app.detail_view.code}")
    finally:
        shutdown(app)
        clean(stem)

    # ---------- B 行情 ----------
    stem = "acc_b"
    clean(stem)
    snap = None
    app = new_app(stem)
    try:
        cards = app.market_view.cards
        ok_b1 = len(cards) == 6 and all(
            c.lbl_price.cget("text") not in ("", "—") and
            c.lbl_chg.cget("text").endswith("%") for c in cards.values())
        rec("B1 六张卡片", ok_b1, f"{len(cards)} 张卡片，价格与涨跌幅均已填充")

        p0 = app.market["CADJPY"].price
        for _ in range(20):
            app.tick_once()
        rec("B2 行情持续变化", abs(app.market["CADJPY"].price - p0) > 1e-6,
            f"20 次推进后 {p0:.3f}→{app.market['CADJPY'].price:.3f}")

        app.toggle_pause()
        frozen = app.market["USDJPY"].price
        for _ in range(5):
            app.tick_once()
        rec("B3 暂停停止波动", app.market["USDJPY"].price == frozen,
            f"暂停后 5 次推进价格未变（{frozen:.3f}）")
        app.toggle_pause()

        rec("B4 5x 更快", f.SPEEDS == {1: 1, 2: 2, 3: 5},
            f"步数 1/2/5，SPEEDS={f.SPEEDS}")

        app.open_pair("AUDJPY")
        app.update()
        rec("B5 进入详情页", app.detail_view.code == "AUDJPY"
            and app.detail_view.lbl_name.cget("text") == "AUD/JPY",
            f"标题={app.detail_view.lbl_name.cget('text')}")

        app.show_market()
        app.update()
        rec("B6 返回行情", app.detail_view.code is None, "已回到行情页")

        keys = ("<space>", "<KeyPress-1>", "<KeyPress-2>", "<KeyPress-3>",
                "<KeyPress-b>", "<KeyPress-B>", "<KeyPress-s>", "<KeyPress-S>")
        missing = [k for k in keys if not app.bind_all(k)]
        rec("F3/F4 快捷键绑定", not missing,
            "空格/1/2/3/B/S 均已绑定" if not missing else f"缺少 {missing}")

        # ---------- C 下单与平仓 ----------
        app.open_pair("USDJPY")
        app.update()
        p = app.market["USDJPY"]
        panel = app.detail_view.panel
        panel.set_lots(3)
        panel.set_leverage(100)
        panel.set_side(-1)
        app.update()
        expect_nominal = 3 * f.LOT_UNIT * p.bid
        ok_c1 = (abs(money(panel.pv["nominal"].cget("text")) - expect_nominal) < 2
                 and abs(money(panel.pv["margin"].cget("text"))
                         - expect_nominal / 100) < 2
                 and abs(money(panel.pv["spread"].cget("text"))
                         - p.spread * 3 * f.LOT_UNIT) < 2)
        rec("C1 预览联动", ok_c1,
            f"卖出3手：名义={money(panel.pv['nominal'].cget('text')):.0f} "
            f"保证金={money(panel.pv['margin'].cget('text')):.0f} "
            f"点差={money(panel.pv['spread'].cget('text')):.0f}")

        nominal_ui = money(panel.pv["nominal"].cget("text"))
        rec("C2 手算核对", abs(nominal_ui / 100 - money(panel.pv["margin"].cget("text"))) < 2,
            f"名义={nominal_ui:.0f} / 100 = {nominal_ui/100:.0f}，"
            f"界面={money(panel.pv['margin'].cget('text')):.0f}")

        panel.set_side(1)
        app.update()
        ask_now = p.ask
        bal0 = app.account.balance
        pos = app.do_open(1)
        rec("C3 买入开仓", pos is not None and pos.lots == 3
            and pos.leverage == 100 and abs(pos.open_price - ask_now) < 1e-9
            and len(app.account.positions) == 1,
            f"方向=买入 手数=3 杠杆=100x 开仓价={pos.open_price:.3f}")

        p.price = pos.open_price + 0.5
        expect_pnl = (p.bid - pos.open_price) * f.LOT_UNIT * 3
        rec("C4 浮动盈亏随价格",
            abs(app.account.position_pnl(app.market, pos) - expect_pnl) < 1e-6,
            f"价格上涨 0.5 → 盈亏={app.account.position_pnl(app.market, pos):+,.0f}")

        app.do_close(pos.pid)
        rec("C5 平仓", not app.account.positions and app.account.records
            and app.account.records[-1].reason == "手动",
            f"记录={len(app.account.records)} 余额 {bal0:.0f}→{app.account.balance:.0f}")

        panel.set_lots(100)
        panel.set_leverage(500)
        app.account = f.Account(50_000)          # 本金压到 5 万，100 手必然超出可用保证金
        app.refresh_all()
        app.update()
        ok_c6 = (str(panel.btn_open.cget("state")) == "disabled"
                 and "最多可开" in panel.lbl_hint.cget("text"))
        rec("C6 保证金不足禁用", ok_c6, panel.lbl_hint.cget("text"))

        app.account = f.Account(f.DEFAULT_BALANCE)
        panel.set_leverage(100)
        panel.set_lots(1)
        app.refresh_all()
        app.do_open(1)
        app.do_open(1)
        app.do_open(1)
        n_before = len(app.account.records)
        app.do_close_all()
        rec("C7 一键全平", not app.account.positions
            and len(app.account.records) > n_before,
            f"记录 {n_before}→{len(app.account.records)}，持仓已清空")

        # ---------- D 风控 ----------
        app.account = f.Account(f.DEFAULT_BALANCE)
        app.refresh_all()
        p.price = 151.000
        app.account.open(app.market, "USDJPY", 1, 66, 500)
        app.refresh_all()
        ratio = app.account.maintenance(app.market)
        rec("D3 维持率黄色", app.account_panel.vars["maint"].cget("fg") == f.WARN,
            f"维持率={ratio:.1f}% fg={app.account_panel.vars['maint'].cget('fg')}")

        p.price = 150.700
        app.blink = True
        app.account_panel.refresh()
        ratio = app.account.maintenance(app.market)
        rec("D4 维持率红色闪烁",
            app.account_panel.vars["maint"].cget("fg") == f.DANGER,
            f"维持率={ratio:.1f}% fg={app.account_panel.vars['maint'].cget('fg')}")

        p.price = 148.000
        app.tick_once()
        rec("D2 记录为强制平仓", not app.account.positions
            and app.account.records
            and app.account.records[-1].reason == "强制平仓",
            f"记录数={len(app.account.records)} 类型={app.account.records[-1].reason}")

        # ---------- E 存档 ----------
        app.account = f.Account(f.DEFAULT_BALANCE)
        app.refresh_all()
        app.open_pair("USDJPY")
        app.detail_view.panel.set_lots(1)
        app.do_open(1)
        app.save_now()
        save_path = os.path.join(APP_DIR, stem + ".json")
        bak_path = os.path.join(APP_DIR, stem + ".bak.json")
        rec("E1 存档文件生成", os.path.exists(save_path) and os.path.exists(bak_path),
            f"{stem}.json=True {stem}.bak.json=True")

        with io.open(save_path, encoding="utf-8") as fh:
            data = json.load(fh)
        need = ["account", "market", "positions", "records", "saved_at",
                "settings", "version"]
        rec("E3 可读 JSON", all(k in data for k in need),
            f"顶层键={sorted(data.keys())}")

        snap = (app.account.balance, len(app.account.positions),
                len(app.account.records))
    finally:
        shutdown(app)

    app2 = new_app(stem)
    try:
        ok_e2 = (snap is not None
                 and abs(app2.account.balance - snap[0]) < 1e-6
                 and len(app2.account.positions) == snap[1]
                 and len(app2.account.records) == snap[2])
        rec("E2 重开一致", ok_e2,
            f"余额={app2.account.balance:.0f} 持仓={len(app2.account.positions)} "
            f"记录={len(app2.account.records)}")
    finally:
        shutdown(app2)
        clean(stem)

    # ---------- F 颜色与稳定性 ----------
    ur, ug, ub = f.hex2rgb(f.UP)
    dr, dg, db = f.hex2rgb(f.DOWN)
    rec("F1 红涨蓝跌", ur > ug and ur > ub and db > dr and db > dg,
        f"UP={f.UP} DOWN={f.DOWN}")

    src = io.open(os.path.join(APP_DIR, "fx_terminal.py"), encoding="utf-8").read()
    banned = [w for w in ("import socket", "import urllib", "import requests",
                          "http://", "https://") if w in src]
    rec("F5 无联网依赖", not banned,
        "源码中无网络调用" if not banned else f"发现 {banned}")

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    print()
    print(f"{passed}/{len(RESULTS)} passed")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
