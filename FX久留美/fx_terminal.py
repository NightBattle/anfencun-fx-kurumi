# -*- coding: utf-8 -*-
"""FX久留美 · 交易终端

本地单机外汇交易模拟器。单文件、零第三方依赖、完全离线。
运行：双击 启动.bat，或 python fx_terminal.py
自测：python fx_terminal.py --selftest
冒烟：python fx_terminal.py --smoke
"""

import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime

import tkinter as tk
from tkinter import ttk

# ============================================================================
# ① 常量与配置
# ============================================================================

APP_TITLE = "FX久留美 · 交易终端"

# 打包成 exe 后：素材在临时解压目录，存档要落在 exe 旁边
FROZEN = bool(getattr(sys, "frozen", False))
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if FROZEN:
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RES_DIR = getattr(sys, "_MEIPASS", SCRIPT_DIR)
else:
    APP_DIR = SCRIPT_DIR
    RES_DIR = SCRIPT_DIR
ERROR_LOG = os.path.join(APP_DIR, "error.log")
START_LOG = os.path.join(APP_DIR, "启动日志.txt")
ASSET_DIR = os.path.join(RES_DIR, "assets")
MASCOT_FACE = os.path.join(ASSET_DIR, "kurumi_face.png")   # 顶栏头像
MASCOT_BODY = os.path.join(ASSET_DIR, "kurumi.png")        # 空状态立绘
MASCOT_PANIC = os.path.join(ASSET_DIR, "kurumi_panic.png")  # 强制平仓时的崩溃表情
ICON_FILE = os.path.join(ASSET_DIR, "kurumi.ico")          # 窗口 / 任务栏图标
SHORTCUT_NAME = "FX久留美交易终端"

DISCLAIMER_TITLE = "使用前须知"
DISCLAIMER_LINES = (
    "本程序是单机模拟游戏，所有行情由随机数生成，与任何真实外汇市场无关；"
    "价格、盈亏、强平结果都不反映真实行情。",
    "本程序不构成任何投资建议，不能作为真实交易决策的依据。"
    "据此进行实盘操作产生的任何后果，由使用者自行承担。",
    "程序按「现状」提供，对运行中断、数据丢失、计算误差不作任何明示或默示担保。",
    "存档是程序目录下的 save.json / save.bak.json 明文文件，"
    "请勿在其中填写真实个人信息，建议定期手动备份。",
    "角色形象与素材版权归 ©でむにゃん・炭酸だいすき／KADOKAWA／"
    "「FX戦士くるみちゃん」製作委員会 所有，本程序仅供个人学习与非商业用途。",
    "若你不同意以上条款，请不要继续使用本程序。",
)

SAVE_VERSION = 1
LOT_UNIT = 10_000
MAX_LOTS = 100
LEVERAGES = (10, 20, 50, 100, 200, 300, 400, 500)
LIQ_RATIO = 0.50
TICK_MS = 100
SPEEDS = {1: 1, 2: 2, 3: 5}
SPEED_LABELS = {1: "1x", 2: "2x", 3: "5x"}
PRICE_FRAMES = 6        # 每 6 个界面帧（约 600ms）才推进一次价格，避免数字跳得太快
MOMENTUM = 0.62         # 动量自相关：越大越有趋势感、越不像纯噪声
MEAN_REV = 0.004        # 向基准价回归的力度，防止价格一路单边跑飞
AUTOSAVE_MS = 5000
MAX_RECORDS = 500
CHART_LEN = 600
SPARK_LEN = 120
SAVE_HISTORY_LEN = 120
CANDLE_STEPS = 6        # 每 6 个价格点合成一根 K 线（1x 下约 1.8 秒一根）
CANDLE_MAX = 240        # 最多保留多少根 K 线
CANDLE_VISIBLE = 90     # 图表上最多画多少根 K 线
MA_PERIOD = 5           # 均线周期
DEFAULT_BALANCE = 300_000

# ---- 账户货币 ----
# 所有汇率都由「1 美元 = 多少该货币」推导，换算关系始终自洽。
CURRENCY_ORDER = ("USD", "EUR", "GBP", "AUD", "CHF", "CAD", "JPY")
UNITS_PER_USD = {"USD": 1.0, "JPY": 150.0, "EUR": 0.92,
                 "GBP": 0.79, "AUD": 1.52, "CHF": 0.88, "CAD": 1.36}
CUR_NAMES = {"JPY": "日元", "USD": "美元", "EUR": "欧元", "GBP": "英镑",
             "AUD": "澳元", "CHF": "瑞郎", "CAD": "加元"}
CUR_VOL = {"USD": 0.00013, "EUR": 0.00014, "GBP": 0.00017,
           "AUD": 0.00015, "CHF": 0.00014, "CAD": 0.00014, "JPY": 0.00014}
DEFAULT_BALANCE_BY_CUR = {"JPY": 300_000.0, "USD": 3_000.0, "EUR": 3_000.0,
                          "GBP": 2_500.0, "AUD": 4_500.0, "CHF": 2_700.0,
                          "CAD": 4_000.0}
ACCOUNT_CURRENCY = "JPY"

# 配色：以《FX战士久留美》为基调——粉色短发、白色连衣裙、红丝带、黄色开衫
THEME = {
    "bg":         "#150f18",   # 夜色梅紫，比纯黑柔和
    "panel":      "#1f1622",   # 面板
    "panel2":     "#291c2b",   # 次级面板 / 表头
    "border":     "#432e42",   # 描边
    "text":       "#f9eff6",   # 正文
    "text_dim":   "#b9a3b6",   # 次要文字
    "up":         "#ff5470",   # 红涨（丝带红偏粉）
    "down":       "#56a8ff",   # 蓝跌
    "warn":       "#f3c64f",   # 开衫黄
    "danger":     "#ff3355",   # 爆仓 / 强平
    "green":      "#7ad7a0",
    "accent":     "#ff9ecb",   # 久留美粉（选中态）
    "accent_dim": "#c96b96",
    "btn":        "#2b1e2c",
    "btn_act":    "#3c2a3b",
    "on_accent":  "#1b1019",   # 粉底上的深色字
    "grid":       "#382838",   # 图表网格
    "grid_strong": "#4d374c",
    "hair":       "#ffb0d2",   # 吉祥物的粉色短发
    "hair_dark":  "#e88ab4",
    "skin":       "#ffe7da",
    "ribbon":     "#e2334f",
    "dress":      "#fdf7fb",
}
BG = THEME["bg"]
PANEL = THEME["panel"]
PANEL2 = THEME["panel2"]
BORDER = THEME["border"]
TEXT = THEME["text"]
TEXT_DIM = THEME["text_dim"]
UP = THEME["up"]
DOWN = THEME["down"]
WARN = THEME["warn"]
DANGER = THEME["danger"]
GREEN = THEME["green"]
BTN_BG = THEME["btn"]
BTN_ACT = THEME["btn_act"]
ACCENT = THEME["accent"]
ON_ACCENT = THEME["on_accent"]
GRID = THEME["grid"]
GRID_STRONG = THEME["grid_strong"]

# 字体（运行时按屏幕 DPI 缩放；负值表示像素字号）
UI_SCALE = 1.0
FONT_BASE = ("Microsoft YaHei UI", 10)
FONT_SMALL = ("Microsoft YaHei UI", 9)
FONT_TITLE = ("Microsoft YaHei UI", 13, "bold")
FONT_H2 = ("Microsoft YaHei UI", 12, "bold")
FONT_NUM = ("Consolas", 10)
FONT_NUM_BIG = ("Consolas", 14, "bold")
FONT_PRICE_BIG = ("Consolas", 20, "bold")
CHART_FONT = ("Consolas", 8)

BASE_W, BASE_H = 1280, 820
TOP_H = 54
BOTTOM_H = 200


def S(value):
    """按界面缩放系数换算像素值。"""
    return int(round(value * UI_SCALE))


def configure_fonts(scale: float) -> None:
    global UI_SCALE, FONT_BASE, FONT_SMALL, FONT_TITLE, FONT_H2
    global FONT_NUM, FONT_NUM_BIG, FONT_PRICE_BIG, CHART_FONT
    UI_SCALE = scale

    def px(base):
        return -max(9, int(round(base * scale)))

    FONT_BASE = ("Microsoft YaHei UI", px(13))
    FONT_SMALL = ("Microsoft YaHei UI", px(12))
    FONT_TITLE = ("Microsoft YaHei UI", px(17), "bold")
    FONT_H2 = ("Microsoft YaHei UI", px(16), "bold")
    FONT_NUM = ("Consolas", px(13))
    FONT_NUM_BIG = ("Consolas", px(18), "bold")
    FONT_PRICE_BIG = ("Consolas", px(26), "bold")
    CHART_FONT = ("Consolas", px(11))


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def apply_dark_titlebar(win) -> None:
    """Windows 10/11：把标题栏切成深色，避免深色窗口顶着一道白条。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        value = ctypes.c_int(1)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                return
    except Exception:
        pass


# ============================================================================
# ② 工具函数
# ============================================================================

def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def fmt_money(x: float) -> str:
    return f"{x:,.0f}"


def cur_unit() -> str:
    """金额后缀：日元用「円」，其它货币直接用代码。"""
    return "円" if ACCOUNT_CURRENCY == "JPY" else ACCOUNT_CURRENCY


def money(x: float) -> str:
    """金额文本。小于 1 的金额保留两位小数，免得点差成本显示成 0。"""
    if 0 < abs(x) < 1:
        return f"{x:,.2f} {cur_unit()}"
    return fmt_money(x) + " " + cur_unit()


def signed_money(x: float) -> str:
    if 0 < abs(x) < 1:
        return f"{x:+,.2f} {cur_unit()}"
    return fmt_signed(x) + " " + cur_unit()


def set_account_currency(cur: str) -> None:
    global ACCOUNT_CURRENCY
    ACCOUNT_CURRENCY = cur if cur in UNITS_PER_USD else "JPY"


def rate(base: str, quote: str) -> float:
    """1 单位 base 值多少 quote。"""
    return UNITS_PER_USD[quote] / UNITS_PER_USD[base]


def price_decimals(price: float) -> int:
    """按价格量级选小数位，使最小变动约为价格的 0.002%。"""
    if price <= 0:
        return 3
    dec = int(round(-math.log10(price * 2e-5)))
    return max(3, min(8, dec))


def fmt_price(x: float, dec: int = 3) -> str:
    return f"{x:.{dec}f}"


def fmt_signed(x: float) -> str:
    if x > 0:
        return "+" + f"{x:,.0f}"
    return f"{x:,.0f}"


def side_text(side: int) -> str:
    return "买入" if side > 0 else "卖出"


def trend_color(pct: float) -> str:
    if pct > 0:
        return UP
    if pct < 0:
        return DOWN
    return TEXT_DIM


class InsufficientMargin(Exception):
    """可用保证金不足。"""


# ============================================================================
# ③ 数据模型与行情引擎
# ============================================================================

@dataclass
class Position:
    pid: int
    pair: str
    side: int
    lots: int
    leverage: int
    open_price: float
    margin: float
    open_time: str


@dataclass
class TradeRecord:
    pair: str
    side: int
    lots: int
    leverage: int
    open_price: float
    close_price: float
    pnl: float
    reason: str
    close_time: str


class MarketPair:
    def __init__(self, code: str, display: str, base: float, vol: float,
                 spread: float, dec: int = 3):
        self.code = code
        self.display = display
        self.base = base
        self.vol = vol
        self.spread = spread
        self.dec = dec
        self.price = base
        self.start_price = base
        self.momentum = 0.0
        self.history = deque([base], maxlen=CHART_LEN)
        self.candles = deque(maxlen=CANDLE_MAX)
        self.cur_candle = None

    @property
    def bid(self) -> float:
        return round(self.price - self.spread / 2.0, self.dec)

    @property
    def ask(self) -> float:
        return round(self.price + self.spread / 2.0, self.dec)

    @property
    def change_pct(self) -> float:
        if self.start_price <= 0:
            return 0.0
        return (self.price - self.start_price) / self.start_price * 100.0

    def close_price(self, side: int) -> float:
        """平仓成交价：多头用买价(Bid)，空头用卖价(Ask)。"""
        return self.bid if side > 0 else self.ask

    def step_once(self) -> float:
        """走一步：带动量的随机游走 + 向基准价回归。返回新价格。"""
        drift = random.gauss(0.0, 1.0) * self.vol
        pull = MEAN_REV * math.log(self.base / self.price) if self.price > 0 else 0.0
        self.momentum = MOMENTUM * self.momentum + drift + pull
        self.price *= math.exp(self.momentum)
        lo, hi = self.base * 0.5, self.base * 2.0
        if self.price < lo:
            self.price = lo
            self.momentum = 0.0
        elif self.price > hi:
            self.price = hi
            self.momentum = 0.0
        return self.price

    def record_candle(self, price: float) -> None:
        """把一个价格点并进当前 K 线；攒够 CANDLE_STEPS 个点就收成一根。"""
        cur = self.cur_candle
        if cur is None:
            self.cur_candle = [price, price, price, price, 1]
            return
        cur[1] = max(cur[1], price)
        cur[2] = min(cur[2], price)
        cur[3] = price
        cur[4] += 1
        if cur[4] >= CANDLE_STEPS:
            self.candles.append((cur[0], cur[1], cur[2], cur[3]))
            self.cur_candle = None

    def rebuild_candles(self) -> None:
        """按已有历史重建 K 线（读档后调用）。"""
        self.candles.clear()
        self.cur_candle = None
        for v in self.history:
            self.record_candle(v)

    def visible_candles(self) -> list:
        """已完成的 K 线 + 正在走的那根（如果有）。"""
        out = list(self.candles)
        if self.cur_candle is not None:
            cur = self.cur_candle
            out.append((cur[0], cur[1], cur[2], cur[3]))
        return out

    def tick(self, steps: int = 1) -> None:
        for _ in range(steps):
            price = self.step_once()
            self.history.append(price)
            self.record_candle(price)

    def reset_start(self) -> None:
        self.start_price = self.price

    def prefill(self, n: int = CANDLE_VISIBLE * CANDLE_STEPS) -> None:
        """用一段随机游走填满历史，避免刚打开时迷你图几乎是空的。"""
        saved_momentum = self.momentum
        start = self.price
        back = [start]
        for _ in range(max(0, n - 1)):
            back.append(self.step_once())
        back.reverse()
        self.price = start
        self.momentum = saved_momentum
        self.history = deque(back, maxlen=CHART_LEN)
        self.candles.clear()
        self.cur_candle = None
        for v in back:
            self.record_candle(v)
        # 以填充出来的第一点作为「今日开盘价」，这样一打开卡片就有涨跌幅
        self.start_price = back[0]


class Market:
    def __init__(self, currency: str = "JPY"):
        self.currency = currency if currency in UNITS_PER_USD else "JPY"
        self.pairs = {}
        for base_cur in CURRENCY_ORDER:
            if base_cur == self.currency:
                continue
            code = base_cur + self.currency
            display = base_cur + "/" + self.currency
            price = rate(base_cur, self.currency)
            dec = price_decimals(price)
            spread = round(10.0 ** -dec * 4, dec)   # 4 个最小变动单位
            self.pairs[code] = MarketPair(code, display, price,
                                          CUR_VOL[base_cur], spread, dec)
        for pair in self.pairs.values():
            pair.prefill()

    def __getitem__(self, code: str) -> MarketPair:
        return self.pairs[code]

    def __contains__(self, code: str) -> bool:
        return code in self.pairs

    def codes(self) -> list:
        return list(self.pairs.keys())

    def tick(self, steps: int = 1) -> None:
        for pair in self.pairs.values():
            pair.tick(steps)

    def reset_start(self) -> None:
        for pair in self.pairs.values():
            pair.reset_start()


class Account:
    def __init__(self, initial_balance: float = DEFAULT_BALANCE,
                 currency: str = "JPY"):
        self.initial_balance = float(initial_balance)
        self.balance = float(initial_balance)
        self.currency = currency if currency in UNITS_PER_USD else "JPY"
        self.positions = []
        self.records = []
        self.next_pid = 1

    # ---- 计算 ----

    def _mark_price(self, market: Market, pos: Position) -> float:
        return market[pos.pair].close_price(pos.side)

    def position_pnl(self, market: Market, pos: Position) -> float:
        return (self._mark_price(market, pos) - pos.open_price) * LOT_UNIT * pos.lots * pos.side

    def float_pnl(self, market: Market) -> float:
        return sum(self.position_pnl(market, p) for p in self.positions)

    def equity(self, market: Market) -> float:
        return self.balance + self.float_pnl(market)

    def used_margin(self) -> float:
        return sum(p.margin for p in self.positions)

    def free_margin(self, market: Market) -> float:
        return self.equity(market) - self.used_margin()

    def maintenance(self, market: Market):
        used = self.used_margin()
        if used <= 0:
            return None
        return self.equity(market) / used * 100.0

    def positions_of(self, pair: str) -> list:
        return [p for p in self.positions if p.pair == pair]

    def avg_open_price(self, pair: str):
        ps = self.positions_of(pair)
        if not ps:
            return None
        total = sum(p.lots for p in ps)
        if total <= 0:
            return None
        return sum(p.open_price * p.lots for p in ps) / total

    # ---- 交易 ----

    def margin_for(self, market: Market, pair: str, side: int, lots: int, leverage: int) -> float:
        p = market[pair]
        price = p.ask if side > 0 else p.bid
        return lots * LOT_UNIT * price / leverage

    def max_lots(self, market: Market, pair: str, leverage: int) -> int:
        unit_cost = market[pair].ask * LOT_UNIT / leverage
        if unit_cost <= 0:
            return 0
        n = int(self.free_margin(market) // unit_cost)
        return max(0, min(MAX_LOTS, n))

    def open(self, market: Market, pair: str, side: int, lots: int, leverage: int) -> Position:
        if side not in (1, -1):
            raise ValueError("方向非法")
        if leverage not in LEVERAGES:
            raise ValueError("杠杆非法")
        if not (1 <= lots <= MAX_LOTS):
            raise ValueError("手数必须为 1–100 的整数")
        if pair not in market:
            raise ValueError("货币对非法")
        p = market[pair]
        price = p.ask if side > 0 else p.bid
        margin = lots * LOT_UNIT * price / leverage
        if margin > self.free_margin(market) + 1e-6:
            raise InsufficientMargin(
                f"可用保证金不足，最多可开 {self.max_lots(market, pair, leverage)} 手"
            )
        pos = Position(self.next_pid, pair, side, int(lots), int(leverage), price, margin, now_str())
        self.next_pid += 1
        self.positions.append(pos)
        return pos

    def close(self, market: Market, pos: Position, reason: str = "手动") -> TradeRecord:
        if pos not in self.positions:
            raise ValueError("持仓不存在")
        cp = self._mark_price(market, pos)
        pnl = (cp - pos.open_price) * LOT_UNIT * pos.lots * pos.side
        self.balance += pnl
        self.positions.remove(pos)
        rec = TradeRecord(pos.pair, pos.side, pos.lots, pos.leverage,
                          pos.open_price, cp, pnl, reason, now_str())
        self.records.append(rec)
        self._trim_records()
        return rec

    def close_all(self, market: Market, reason: str = "手动") -> list:
        out = []
        for pos in list(self.positions):
            out.append(self.close(market, pos, reason))
        return out

    def _trim_records(self) -> None:
        if len(self.records) > MAX_RECORDS:
            del self.records[:len(self.records) - MAX_RECORDS]

    def check_liquidation(self, market: Market) -> list:
        closed = []
        while self.positions:
            ratio = self.maintenance(market)
            if ratio is None or ratio > LIQ_RATIO * 100.0:
                break
            worst = min(self.positions, key=lambda p: self.position_pnl(market, p))
            closed.append(self.close(market, worst, "强制平仓"))
        if closed and not self.positions and self.equity(market) <= 0:
            self.balance = 0.0
        return closed

    # ---- 爆仓价估算 ----

    def liquidation_price(self, market: Market, pair: str, side: int, lots: int, leverage: int):
        """新开一笔时的估算爆仓价（中间价口径），无法解出返回 None。"""
        p = market[pair]
        price = p.ask if side > 0 else p.bid
        margin = lots * LOT_UNIT * price / leverage
        used = self.used_margin() + margin
        others = self.float_pnl(market)
        unit = LOT_UNIT * lots
        target = LIQ_RATIO * used
        diff = (target - self.balance - others) / (unit * side)
        mid = price + diff + (p.spread / 2.0) * side
        return self._valid_liq(mid, price, side)

    def position_liquidation_price(self, market: Market, pos: Position):
        """已持仓的估算爆仓价（中间价口径）。"""
        p = market[pos.pair]
        unit = LOT_UNIT * pos.lots
        others = self.float_pnl(market) - self.position_pnl(market, pos)
        used = self.used_margin()
        target = LIQ_RATIO * used
        diff = (target - self.balance - others) / (unit * pos.side)
        mid = pos.open_price + diff + (p.spread / 2.0) * pos.side
        return self._valid_liq(mid, pos.open_price, pos.side)

    @staticmethod
    def _valid_liq(mid: float, ref: float, side: int):
        if mid <= 0:
            return None
        if side > 0 and mid >= ref:
            return None
        if side < 0 and mid <= ref:
            return None
        return mid


# ============================================================================
# ④ 存档层
# ============================================================================

def build_state(account: Account, market: Market, settings: dict) -> dict:
    return {
        "version": SAVE_VERSION,
        "saved_at": now_str(),
        "account": {
            "initial_balance": account.initial_balance,
            "balance": account.balance,
            "currency": account.currency,
            "next_pid": account.next_pid,
        },
        "market": {
            code: {
                "price": p.price,
                "start_price": p.start_price,
                "history": [round(x, 8) for x in list(p.history)[-SAVE_HISTORY_LEN:]],
            }
            for code, p in market.pairs.items()
        },
        "positions": [asdict(x) for x in account.positions],
        "records": [asdict(x) for x in account.records],
        "settings": dict(settings),
    }


def restore_state(state: dict):
    acc_d = state.get("account") or {}
    account = Account(float(acc_d.get("initial_balance", DEFAULT_BALANCE)),
                      str(acc_d.get("currency", "JPY")))
    account.balance = float(acc_d.get("balance", account.initial_balance))
    account.next_pid = int(acc_d.get("next_pid", 1))

    positions = []
    for d in state.get("positions") or []:
        positions.append(Position(
            int(d["pid"]), str(d["pair"]), int(d["side"]), int(d["lots"]),
            int(d["leverage"]), float(d["open_price"]), float(d["margin"]),
            str(d.get("open_time", now_str())),
        ))
    account.positions = positions

    records = []
    for d in state.get("records") or []:
        records.append(TradeRecord(
            str(d["pair"]), int(d["side"]), int(d["lots"]), int(d["leverage"]),
            float(d["open_price"]), float(d["close_price"]), float(d["pnl"]),
            str(d.get("reason", "手动")), str(d.get("close_time", now_str())),
        ))
    account.records = records[-MAX_RECORDS:]

    market = Market(account.currency)
    for code, d in (state.get("market") or {}).items():
        if code not in market.pairs:
            continue
        p = market.pairs[code]
        try:
            p.price = float(d.get("price", p.base))
            p.start_price = float(d.get("start_price", p.price))
            hist = [float(x) for x in (d.get("history") or [p.price])][-CHART_LEN:]
            p.history = deque(hist, maxlen=CHART_LEN)
            p.rebuild_candles()
        except (TypeError, ValueError):
            pass

    settings = state.get("settings") or {}
    return account, market, settings


class Storage:
    def __init__(self, base_dir: str = APP_DIR, stem: str = "save"):
        self.dir = base_dir
        self.stem = stem
        self.save_path = os.path.join(base_dir, stem + ".json")
        self.bak_path = os.path.join(base_dir, stem + ".bak.json")

    def load(self):
        for path, src in ((self.save_path, "save"), (self.bak_path, "bak")):
            if not os.path.exists(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict) or data.get("version") != SAVE_VERSION:
                    raise ValueError("版本不符")
                return data, src
            except Exception:
                continue
        return None, "none"

    @staticmethod
    def _write(path: str, state: dict) -> None:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def save(self, state: dict) -> None:
        os.makedirs(self.dir, exist_ok=True)
        if os.path.exists(self.save_path):
            try:
                with open(self.save_path, "r", encoding="utf-8") as f:
                    json.load(f)
                shutil.copyfile(self.save_path, self.bak_path)
            except Exception:
                pass
        self._write(self.save_path, state)

    def backup(self, state: dict) -> str:
        os.makedirs(self.dir, exist_ok=True)
        name = self.stem + "_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json"
        self._write(os.path.join(self.dir, name), state)
        return name

    def reset(self) -> None:
        for p in (self.save_path, self.bak_path, self.save_path + ".tmp"):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass


# ============================================================================
# ⑤ 界面层
# ============================================================================

# ---------- 配色与贴图 ----------

def hex2rgb(color: str):
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def luminance(color: str) -> float:
    """WCAG 相对亮度（含 sRGB 线性化）。"""
    def lin(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = hex2rgb(color)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def draw_star(canvas, cx, cy, r, fill, outline=""):
    """四角星，用作角落装饰。"""
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.34
        pts.extend((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    return canvas.create_polygon(pts, fill=fill, outline=outline)


def draw_heart(canvas, cx, cy, r, fill):
    canvas.create_oval(cx - r, cy - r, cx, cy, fill=fill, outline="")
    canvas.create_oval(cx, cy - r, cx + r, cy, fill=fill, outline="")
    canvas.create_polygon(cx - r * 0.98, cy - r * 0.30, cx + r * 0.98, cy - r * 0.30,
                          cx, cy + r * 1.02, fill=fill, outline="")


def load_mascot_image(root, path, target_h):
    """读 assets 里的角色图并按整数倍缩小；文件不存在或读失败返回 None。
    缓存挂在各自的 Tk 根上，避免多个窗口实例之间串用图片对象。"""
    cache = getattr(root, "_mascot_cache", None)
    if cache is None:
        cache = {}
        root._mascot_cache = cache
    key = (path, int(target_h))
    if key in cache:
        return cache[key] or None
    if not os.path.exists(path):
        cache[key] = ""
        return None
    try:
        img = tk.PhotoImage(file=path, master=root)
        factor = int(round(img.height() / float(max(1, target_h))))
        if factor > 1:
            img = img.subsample(factor, factor)
    except Exception:
        cache[key] = ""
        return None
    cache[key] = img
    return img


def draw_mascot(canvas, x, y, size, path=None, anchor="nw"):
    """优先贴 assets 里的久留美立绘，没有素材时退回矢量吉祥物。"""
    img = load_mascot_image(canvas.winfo_toplevel(), path or MASCOT_BODY, size)
    if img is not None:
        canvas.create_image(x, y, image=img, anchor=anchor)
        return 1
    u = size / 100.0
    hair, hair2 = THEME["hair"], THEME["hair_dark"]
    skin, dress = THEME["skin"], THEME["dress"]
    ribbon = THEME["ribbon"]
    items = 0

    def oval(x1, y1, x2, y2, fill, outline="", width=0):
        nonlocal items
        canvas.create_oval(x + x1 * u, y + y1 * u, x + x2 * u, y + y2 * u,
                           fill=fill, outline=outline, width=width)
        items += 1

    def poly(*coords, fill, outline="", width=0):
        nonlocal items
        pts = []
        for i in range(0, len(coords), 2):
            pts.extend((x + coords[i] * u, y + coords[i + 1] * u))
        canvas.create_polygon(pts, fill=fill, outline=outline, width=width)
        items += 1

    edge = max(1, int(round(u * 0.7)))
    oval(6, 8, 94, 98, hair, hair2, edge)           # 后发
    oval(22, 26, 78, 84, skin)                       # 脸
    poly(18, 42, 26, 16, 40, 28, 50, 14, 60, 28, 74, 16, 84, 42,
         62, 36, 40, 38, fill=hair, outline=hair2, width=edge)   # 刘海
    for ex in (38, 62):
        oval(ex - 6, 50, ex + 6, 66, "#d63a6e")
        oval(ex - 3, 52, ex, 56, "#ffffff")
    for ex in (30, 70):
        oval(ex - 6, 66, ex + 6, 73, "#ffc2d6")
    canvas.create_arc(x + 45 * u, y + 64 * u, x + 55 * u, y + 74 * u,
                      start=200, extent=140, style="arc", outline="#c04a63",
                      width=edge)
    items += 1
    poly(36, 80, 64, 80, 78, 100, 22, 100, fill=dress, outline="#e6c9dd")   # 白裙
    poly(34, 80, 26, 100, 15, 100, 21, 74, fill=THEME["warn"])              # 开衫左
    poly(66, 80, 74, 100, 85, 100, 79, 74, fill=THEME["warn"])              # 开衫右
    poly(50, 82, 39, 77, 39, 88, fill=ribbon)                                # 丝带左
    poly(50, 82, 61, 77, 61, 88, fill=ribbon)                                # 丝带右
    oval(46, 79, 54, 86, ribbon)
    return items


def make_empty_state(parent, title, hint):
    """空列表占位：久留美立绘 + 两行提示，比一片空白好看。"""
    box = tk.Frame(parent, bg=PANEL)
    inner = tk.Frame(box, bg=PANEL)
    inner.place(relx=0.5, rely=0.5, anchor="center")
    h = S(126)
    cv = tk.Canvas(inner, width=int(h * 0.8), height=h, bg=PANEL,
                   highlightthickness=0)
    cv.pack(side="left")
    draw_mascot(cv, 0, 0, h, MASCOT_BODY)
    txt = tk.Frame(inner, bg=PANEL)
    txt.pack(side="left", padx=(S(12), 0))
    tk.Label(txt, text=title, bg=PANEL, fg=TEXT, font=FONT_H2).pack(anchor="w")
    tk.Label(txt, text=hint, bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL).pack(anchor="w")
    return box


def bind_tree(widget, event, handler):
    widget.bind(event, handler)
    for child in widget.winfo_children():
        bind_tree(child, event, handler)


def mk_button(parent, text, command, width=None, fg=TEXT, bg=BTN_BG, font=None, **kw):
    if font is None:
        font = FONT_BASE
    kw.setdefault("padx", S(8))
    kw.setdefault("pady", S(4))
    btn = tk.Button(parent, text=text, command=command, bg=bg, fg=fg, font=font,
                    activebackground=BTN_ACT, activeforeground=TEXT,
                    disabledforeground=TEXT_DIM, relief="flat", bd=0,
                    highlightthickness=0, takefocus=0,
                    cursor="hand2", **kw)
    if width is not None:
        btn.configure(width=width)
    return btn


class MarketCard(tk.Frame):
    def __init__(self, master, app, code: str):
        super().__init__(master, bg=PANEL, highlightbackground=BORDER,
                         highlightthickness=1, cursor="hand2")
        self.app = app
        self.code = code
        pair = app.market[code]
        pad = S(14)
        tk.Label(self, text=pair.display, bg=PANEL, fg=TEXT_DIM,
                 font=FONT_SMALL, anchor="w").pack(fill="x", padx=pad, pady=(pad, 0))
        self.lbl_price = tk.Label(self, text="—", bg=PANEL, fg=TEXT,
                                  font=FONT_PRICE_BIG, anchor="w")
        self.lbl_price.pack(fill="x", padx=pad)
        row = tk.Frame(self, bg=PANEL)
        row.pack(fill="x", padx=pad)
        self.lbl_bid = tk.Label(row, text="买 —", bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL)
        self.lbl_bid.pack(side="left")
        self.lbl_ask = tk.Label(row, text="卖 —", bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL)
        self.lbl_ask.pack(side="left", padx=(14, 0))
        self.lbl_chg = tk.Label(row, text="0.00%", bg=PANEL, fg=TEXT_DIM, font=FONT_NUM)
        self.lbl_chg.pack(side="right")
        self.canvas = tk.Canvas(self, bg=PANEL, highlightthickness=0, height=S(44))
        self.canvas.pack(fill="both", expand=True, padx=pad, pady=(10, pad))
        self.canvas.bind("<Configure>", lambda e: self.draw_spark())
        bind_tree(self, "<Button-1>", self._on_click)

    def _on_click(self, _event=None):
        self.app.open_pair(self.code)

    def refresh(self):
        p = self.app.market[self.code]
        col = trend_color(p.change_pct)
        dec = p.dec
        self.lbl_price.config(text=fmt_price(p.price, dec), fg=col)
        self.lbl_bid.config(text="买 " + fmt_price(p.bid, dec))
        self.lbl_ask.config(text="卖 " + fmt_price(p.ask, dec))
        self.lbl_chg.config(text=f"{p.change_pct:+.2f}%", fg=col)
        self.draw_spark()

    def draw_spark(self):
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 20 or h < 12:
            return
        self.canvas.delete("all")
        data = list(self.app.market[self.code].history)[-SPARK_LEN:]
        if len(data) < 2:
            return
        lo, hi = min(data), max(data)
        if hi - lo < 1e-9:
            hi = lo + 1e-9
        n = len(data)
        pts = []
        for i, v in enumerate(data):
            x = 2 + (w - 4) * i / (n - 1)
            y = (h - 3) - (h - 6) * (v - lo) / (hi - lo)
            pts.extend([x, y])
        col = trend_color(self.app.market[self.code].change_pct)
        self.canvas.create_line(*pts, fill=col, width=1.5)


class MarketView(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=BG)
        self.app = app
        grid = tk.Frame(self, bg=BG)
        grid.pack(fill="both", expand=True, padx=10, pady=10)
        codes = app.market.codes()
        self.cards = {}
        for idx, code in enumerate(codes):
            r, c = divmod(idx, 3)
            card = MarketCard(grid, app, code)
            card.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            self.cards[code] = card
            grid.grid_rowconfigure(r, weight=1)
            grid.grid_columnconfigure(c, weight=1)

    def refresh(self):
        for card in self.cards.values():
            card.refresh()


class OrderPanel(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=PANEL, width=S(336),
                         highlightbackground=BORDER, highlightthickness=1)
        self.pack_propagate(False)
        self.app = app
        self.code = None
        self.side = 1
        self.leverage = 100
        self.lots = 1
        pad = S(14)
        self.btn_open = mk_button(self, "买入开仓", self._do_open, font=FONT_TITLE,
                                  pady=S(8), fg=ON_ACCENT)
        self.btn_open.pack(side="bottom", fill="x", padx=pad, pady=(S(8), pad))
        self.lbl_hint = tk.Label(self, text="", bg=PANEL, fg=WARN, font=FONT_SMALL,
                                 anchor="w", wraplength=S(300))
        self.lbl_hint.pack(side="bottom", fill="x", padx=pad, pady=(S(4), 0))

        tk.Label(self, text="下单", bg=PANEL, fg=TEXT, font=FONT_TITLE,
                 anchor="w").pack(fill="x", padx=pad, pady=(S(12), S(2)))

        tk.Label(self, text="方向", bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL,
                 anchor="w").pack(fill="x", padx=pad, pady=(S(4), S(2)))
        srow = tk.Frame(self, bg=PANEL)
        srow.pack(fill="x", padx=pad)
        self.btn_buy = mk_button(srow, "买入", lambda: self.set_side(1), width=9)
        self.btn_buy.pack(side="left", expand=True, fill="x")
        self.btn_sell = mk_button(srow, "卖出", lambda: self.set_side(-1), width=9)
        self.btn_sell.pack(side="left", expand=True, fill="x", padx=(S(8), 0))

        tk.Label(self, text="杠杆", bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL,
                 anchor="w").pack(fill="x", padx=pad, pady=(S(8), S(2)))
        lev = tk.Frame(self, bg=PANEL)
        lev.pack(fill="x", padx=pad)
        self.lev_btns = {}
        for i, lv in enumerate(LEVERAGES):
            b = mk_button(lev, f"{lv}x", lambda v=lv: self.set_leverage(v),
                          font=FONT_SMALL)
            b.grid(row=i // 4, column=i % 4, sticky="nsew", padx=2, pady=1)
            self.lev_btns[lv] = b
        for c in range(4):
            lev.grid_columnconfigure(c, weight=1)

        lrow = tk.Frame(self, bg=PANEL)
        lrow.pack(fill="x", padx=pad, pady=(S(8), 0))
        tk.Label(lrow, text="手数", bg=PANEL, fg=TEXT_DIM,
                 font=FONT_SMALL).pack(side="left", padx=(0, S(8)))
        mk_button(lrow, "−", lambda: self.change_lots(-1), width=2).pack(side="left")
        self.var_lots = tk.StringVar(value="1")
        self.ent_lots = tk.Entry(lrow, textvariable=self.var_lots, width=6, justify="center",
                                 bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                                 relief="flat", font=FONT_NUM)
        self.ent_lots.pack(side="left", padx=S(8), ipady=3)
        self.ent_lots.bind("<Return>", self._commit_lots)
        self.ent_lots.bind("<FocusOut>", self._commit_lots)
        mk_button(lrow, "+", lambda: self.change_lots(1), width=2).pack(side="left")

        pv = tk.Frame(self, bg=PANEL)
        pv.pack(fill="x", padx=pad, pady=(S(8), 0))
        self.pv = {}
        for key, label in (("nominal", "名义金额"), ("margin", "占用保证金"),
                           ("spread", "点差成本"), ("liq", "爆仓价")):
            r = tk.Frame(pv, bg=PANEL)
            r.pack(fill="x")
            tk.Label(r, text=label, bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL,
                     anchor="w").pack(side="left")
            v = tk.Label(r, text="—", bg=PANEL, fg=TEXT, font=FONT_NUM, anchor="e")
            v.pack(side="right")
            self.pv[key] = v

        self._paint()

    # ---- 状态 ----

    def set_code(self, code):
        self.code = code
        self.refresh_preview()

    def set_side(self, side):
        self.side = 1 if side > 0 else -1
        self.refresh_preview()

    def set_leverage(self, lev):
        if lev in LEVERAGES:
            self.leverage = lev
            self.refresh_preview()

    def set_lots(self, n):
        try:
            n = int(n)
        except (TypeError, ValueError):
            return
        self.lots = max(1, min(MAX_LOTS, n))
        self.var_lots.set(str(self.lots))
        self.refresh_preview()

    def change_lots(self, delta):
        self.set_lots(self.lots + delta)

    def _commit_lots(self, _event=None):
        try:
            n = int(str(self.var_lots.get()).strip())
        except ValueError:
            n = self.lots
        self.set_lots(n)
        return "break"

    # ---- 绘制 ----

    def _paint(self):
        accent = UP if self.side > 0 else DOWN
        for btn, s in ((self.btn_buy, 1), (self.btn_sell, -1)):
            if s == self.side:
                btn.configure(bg=accent, fg=ON_ACCENT, activebackground=accent)
            else:
                btn.configure(bg=BTN_BG, fg=TEXT, activebackground=BTN_ACT)
        for lv, b in self.lev_btns.items():
            if lv == self.leverage:
                b.configure(bg=ACCENT, fg=ON_ACCENT, activebackground=ACCENT)
            else:
                b.configure(bg=BTN_BG, fg=TEXT_DIM, activebackground=BTN_ACT)
        self.btn_open.configure(text=("买入开仓" if self.side > 0 else "卖出开仓"))

    def refresh_preview(self):
        self._paint()
        if not self.code or self.code not in self.app.market:
            return
        mkt = self.app.market
        acc = self.app.account
        p = mkt[self.code]
        price = p.ask if self.side > 0 else p.bid
        nominal = self.lots * LOT_UNIT * price
        margin = nominal / self.leverage
        spread_cost = p.spread * self.lots * LOT_UNIT
        liq = acc.liquidation_price(mkt, self.code, self.side, self.lots, self.leverage)
        self.pv["nominal"].config(text=money(nominal))
        self.pv["margin"].config(text=money(margin))
        self.pv["spread"].config(text=money(spread_cost))
        self.pv["liq"].config(text=fmt_price(liq, p.dec) if liq else "无法估算")
        if margin > acc.free_margin(mkt) + 1e-6:
            maxn = acc.max_lots(mkt, self.code, self.leverage)
            self.btn_open.configure(state="disabled", bg=BTN_BG, fg=TEXT_DIM,
                                    text="保证金不足")
            self.lbl_hint.config(text=f"可用保证金不足，最多可开 {maxn} 手")
        else:
            self.btn_open.configure(state="normal",
                                    bg=UP if self.side > 0 else DOWN, fg=ON_ACCENT)
            self.lbl_hint.config(text="")

    def _do_open(self):
        if not self.code:
            return
        self.app.do_open(self.side)


class DetailView(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=BG)
        self.app = app
        self.code = None
        self._pos_sig = None
        self._row_labels = []

        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=12, pady=(8, 0))
        mk_button(head, "← 返回行情", app.show_market, width=11).pack(side="left")
        self.lbl_name = tk.Label(head, text="", bg=BG, fg=TEXT, font=FONT_TITLE)
        self.lbl_name.pack(side="left", padx=(16, 12))
        self.lbl_quote = tk.Label(head, text="", bg=BG, fg=TEXT, font=FONT_NUM_BIG)
        self.lbl_quote.pack(side="left")
        self.lbl_chg = tk.Label(head, text="", bg=BG, fg=TEXT, font=FONT_NUM)
        self.lbl_chg.pack(side="left", padx=12)
        self.lbl_spread = tk.Label(head, text="", bg=BG, fg=TEXT_DIM, font=FONT_SMALL)
        self.lbl_spread.pack(side="left")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self.chart = tk.Canvas(body, bg=PANEL, highlightthickness=1,
                               highlightbackground=BORDER)
        self.chart.pack(side="left", fill="both", expand=True, padx=(12, 6), pady=6)
        self.chart.bind("<Configure>", lambda e: self.draw_chart())
        self.panel = OrderPanel(body, app)
        self.panel.pack(side="right", fill="y", padx=(6, 12), pady=6)

        self.pairs_box = tk.Frame(self, bg=BG)
        self.pairs_box.pack(fill="x", padx=12, pady=(0, 8))

    def set_pair(self, code):
        self.code = code
        self._pos_sig = None
        self.panel.set_code(code)
        self.refresh_header()
        self.refresh_pair_positions()
        self.draw_chart()

    def clear(self):
        self.code = None
        self._pos_sig = None
        self.panel.set_code(None)

    def refresh_header(self):
        if not self.code:
            return
        p = self.app.market[self.code]
        col = trend_color(p.change_pct)
        self.lbl_name.config(text=p.display)
        self.lbl_quote.config(text=f"买 {fmt_price(p.bid, p.dec)}　卖 {fmt_price(p.ask, p.dec)}")
        self.lbl_chg.config(text=f"{p.change_pct:+.2f}%", fg=col)
        self.lbl_spread.config(text=f"点差 {p.spread:.{p.dec}f}")

    def refresh_pair_positions(self):
        if not self.code:
            return
        acc = self.app.account
        mkt = self.app.market
        ps = acc.positions_of(self.code)[:4]
        sig = tuple(p.pid for p in ps)
        if sig != self._pos_sig:
            for w in self.pairs_box.winfo_children():
                w.destroy()
            self._pos_sig = sig
            self._row_labels = []
            if not ps:
                empty = tk.Frame(self.pairs_box, bg=BG)
                empty.pack(fill="x")
                ic = tk.Canvas(empty, width=S(20), height=S(20), bg=BG,
                               highlightthickness=0)
                ic.pack(side="left", padx=(0, S(6)))
                draw_heart(ic, S(10), S(8), S(5), "#4a2c3f")
                tk.Label(empty, text="该货币对暂无持仓，去开一单试试",
                         bg=BG, fg=TEXT_DIM, font=FONT_SMALL, anchor="w").pack(
                    side="left")
            else:
                for p in ps:
                    row = tk.Frame(self.pairs_box, bg=PANEL,
                                   highlightbackground=BORDER, highlightthickness=1)
                    row.pack(fill="x", pady=2)
                    lbl = tk.Label(row, text="", bg=PANEL, fg=TEXT, font=FONT_NUM,
                                   anchor="w")
                    lbl.pack(side="left", padx=10, pady=4)
                    mk_button(row, "平仓", lambda pid=p.pid: self.app.do_close(pid),
                              width=6, font=FONT_SMALL).pack(side="right", padx=8, pady=3)
                    self._row_labels.append((p.pid, lbl))
        for pid, lbl in self._row_labels:
            pos = next((x for x in acc.positions if x.pid == pid), None)
            if pos is None:
                continue
            pnl = acc.position_pnl(mkt, pos)
            col = UP if pnl > 0 else (DOWN if pnl < 0 else TEXT)
            now = mkt[pos.pair].close_price(pos.side)
            p = mkt[pos.pair]
            lbl.config(fg=col, text=(
                f"{side_text(pos.side)}  {pos.lots} 手  {pos.leverage}x   "
                f"开仓 {fmt_price(pos.open_price, p.dec)}   现价 {fmt_price(now, p.dec)}   "
                f"盈亏 {signed_money(pnl)}"))

    def draw_chart(self):
        if not self.code:
            return
        c = self.chart
        w, h = c.winfo_width(), c.winfo_height()
        if w < 120 or h < 90:
            return
        c.delete("all")
        mkt = self.app.market
        acc = self.app.account
        p = mkt[self.code]
        pad_l, pad_r, pad_t, pad_b = S(66), S(78), S(18), S(24)
        iw, ih = w - pad_l - pad_r, h - pad_t - pad_b
        if iw < 40 or ih < 40:
            return
        candles = p.visible_candles()[-CANDLE_VISIBLE:]
        if not candles:
            candles = [(p.price, p.price, p.price, p.price)]

        avg = acc.avg_open_price(self.code)
        liqs = []
        for pos in acc.positions_of(self.code):
            lq = acc.position_liquidation_price(mkt, pos)
            if lq:
                liqs.append(lq)

        lo = min(c[2] for c in candles)
        hi = max(c[1] for c in candles)
        span0 = max(hi - lo, 0.002)
        reach = span0 * 0.25
        if avg is not None and lo - reach <= avg <= hi + reach:
            lo = min(lo, avg)
            hi = max(hi, avg)
        else:
            avg = None
        liqs = [lq for lq in liqs if lo - reach <= lq <= hi + reach]
        for lq in liqs:
            lo = min(lo, lq)
            hi = max(hi, lq)
        if hi - lo < 0.002:
            hi = lo + 0.002
        span = hi - lo
        lo -= span * 0.05
        hi += span * 0.05

        def py(v):
            return pad_t + ih * (hi - v) / (hi - lo)

        for k in range(5):
            y = pad_t + ih * k / 4.0
            c.create_line(pad_l, y, pad_l + iw, y, fill=GRID)
            c.create_text(pad_l - 8, y, text=fmt_price(hi - (hi - lo) * k / 4.0, p.dec),
                          anchor="e", fill=TEXT_DIM, font=CHART_FONT)
        for k in range(5):
            x = pad_l + iw * k / 4.0
            c.create_line(x, pad_t, x, pad_t + ih, fill=GRID)

        n = len(candles)
        slot = iw / n
        body_w = max(2, min(int(S(13)), int(slot * 0.62)))
        closes = []
        for i, (o, hi_c, lo_c, cl) in enumerate(candles):
            cx = pad_l + slot * (i + 0.5)
            col = UP if cl >= o else DOWN
            c.create_line(cx, py(hi_c), cx, py(lo_c), fill=col)
            top, bot = py(max(o, cl)), py(min(o, cl))
            if bot - top < 1:
                bot = top + 1
            c.create_rectangle(cx - body_w / 2.0, top, cx + body_w / 2.0, bot,
                               fill=col, outline=col)
            closes.append(cl)

        if len(closes) >= MA_PERIOD:
            pts = []
            for i in range(MA_PERIOD - 1, len(closes)):
                ma = sum(closes[i - MA_PERIOD + 1:i + 1]) / MA_PERIOD
                pts.extend([pad_l + slot * (i + 0.5), py(ma)])
            if len(pts) >= 4:
                c.create_line(*pts, fill=WARN, width=2)
            c.create_text(pad_l + iw - S(4), pad_t + S(10), anchor="e",
                          text=f"MA{MA_PERIOD}", fill=WARN, font=CHART_FONT)

        liq_label_ys = []
        for lq in liqs:
            y = py(lq)
            if pad_t <= y <= pad_t + ih:
                c.create_line(pad_l, y, pad_l + iw, y, fill=DANGER, dash=(6, 3))
                c.create_text(pad_l + iw + 6, y, text="爆仓", anchor="w",
                              fill=DANGER, font=FONT_SMALL)
                liq_label_ys.append(y)

        col = trend_color(p.change_pct)
        y = py(p.price)
        self._geom = (pad_l, iw, pad_t, ih, lo, hi)
        self._price_line = c.create_line(pad_l, y, pad_l + iw, y, fill=GRID_STRONG)
        self._price_text = c.create_text(pad_l + iw + 6, y, text=fmt_price(p.price, p.dec),
                                         anchor="w", fill=col, font=FONT_NUM)

        if avg:
            # 均价标签放右侧，但躲开现价与爆仓标签，避免文字叠在一起
            ty = py(avg)
            others = liq_label_ys + [y]
            for _ in range(5):
                if all(abs(ty - o) >= S(15) for o in others):
                    break
                ty -= S(16)
            ty = max(pad_t + S(8), ty)
            c.create_text(pad_l + iw + 6, ty, text="均价", anchor="w",
                          fill=ACCENT, font=FONT_SMALL)

    def update_live_price(self):
        """两帧之间只挪动右侧现价标签，避免与顶栏价格对不上。"""
        geom = getattr(self, "_geom", None)
        line = getattr(self, "_price_line", None)
        text = getattr(self, "_price_text", None)
        if not self.code or not geom or not line or not text:
            return
        pad_l, iw, pad_t, ih, lo, hi = geom
        if hi - lo < 1e-9:
            return
        p = self.app.market[self.code]
        y = pad_t + ih * (hi - p.price) / (hi - lo)
        col = trend_color(p.change_pct)
        self.chart.coords(line, pad_l, y, pad_l + iw, y)
        self.chart.coords(text, pad_l + iw + 6, y)
        self.chart.itemconfigure(text, text=fmt_price(p.price, p.dec), fill=col)


class AccountPanel(tk.Frame):
    ITEMS = (("balance", "余额"), ("initial", "初始资金"),
             ("float", "浮动盈亏"), ("equity", "净值"),
             ("used", "已用保证金"), ("free", "可用保证金"),
             ("maint", "维持率"), ("counts", "持仓 / 记录数"))

    def __init__(self, master, app):
        super().__init__(master, bg=PANEL)
        self.app = app
        self.vars = {}
        holder = tk.Frame(self, bg=PANEL)
        holder.pack(fill="both", expand=True, padx=18, pady=12)
        for idx, (key, label) in enumerate(self.ITEMS):
            r, col = divmod(idx, 4)
            cell = tk.Frame(holder, bg=PANEL)
            cell.grid(row=r, column=col, sticky="nsew", padx=(0, 20), pady=5)
            tk.Label(cell, text=label, bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL,
                     anchor="w").pack(fill="x")
            v = tk.Label(cell, text="—", bg=PANEL, fg=TEXT, font=FONT_NUM_BIG,
                         anchor="w")
            v.pack(fill="x")
            self.vars[key] = v
        for c in range(4):
            holder.grid_columnconfigure(c, weight=1)

    def refresh(self):
        acc = self.app.account
        mkt = self.app.market
        self.vars["balance"].config(text=money(acc.balance))
        self.vars["initial"].config(text=money(acc.initial_balance))
        f = acc.float_pnl(mkt)
        self.vars["float"].config(text=signed_money(f),
                                  fg=UP if f > 0 else (DOWN if f < 0 else TEXT))
        e = acc.equity(mkt)
        ec = TEXT if e >= acc.initial_balance else (UP if e > 0 else DOWN)
        self.vars["equity"].config(text=money(e), fg=ec)
        self.vars["used"].config(text=money(acc.used_margin()))
        self.vars["free"].config(text=money(acc.free_margin(mkt)))
        ratio = acc.maintenance(mkt)
        if ratio is None:
            self.vars["maint"].config(text="—", fg=TEXT_DIM)
        else:
            if ratio > 200:
                mc = TEXT
            elif ratio >= 100:
                mc = WARN
            else:
                mc = DANGER if self.app.blink else TEXT_DIM
            self.vars["maint"].config(text=f"{ratio:.1f}%", fg=mc)
        self.vars["counts"].config(text=f"{len(acc.positions)} / {len(acc.records)}")


def _make_tree(parent, cols, height=6):
    tree = ttk.Treeview(parent, columns=[c[0] for c in cols], show="headings",
                        height=height)
    for key, title, width, anchor in cols:
        tree.heading(key, text=title, anchor=anchor)
        tree.column(key, width=S(width), minwidth=S(36), anchor=anchor, stretch=False)
    vsb = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=6)
    vsb.pack(side="right", fill="y", padx=(0, 8), pady=6)
    return tree


class PositionsPanel(tk.Frame):
    COLS = (("pair", "货币对", 80, "w"), ("side", "方向", 56, "center"),
            ("lots", "手数", 52, "center"), ("leverage", "杠杆", 56, "center"),
            ("open", "开仓价", 92, "e"), ("now", "现价", 92, "e"),
            ("pnl", "浮动盈亏", 112, "e"), ("margin", "占用保证金", 112, "e"),
            ("liq", "爆仓价", 96, "e"), ("act", "操作", 66, "center"))

    def __init__(self, master, app):
        super().__init__(master, bg=PANEL)
        self.app = app
        self.body = tk.Frame(self, bg=PANEL)
        self.body.pack(fill="both", expand=True)
        self.table = tk.Frame(self.body, bg=PANEL)
        self.tree = _make_tree(self.table, self.COLS)
        self.tree.bind("<Button-1>", self._on_click)
        self.empty = make_empty_state(
            self.body, "还没有持仓",
            "点上方的货币对卡片，在详情页开一单试试")
        self._pids = ()

    def _on_click(self, event):
        if self.tree.identify("region", event.x, event.y) != "cell":
            return
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        col = self.tree.identify_column(event.x)
        if col == "#10":
            self.app.do_close(int(iid))
            return
        pos = next((p for p in self.app.account.positions if p.pid == int(iid)), None)
        if pos:
            self.app.open_pair(pos.pair)

    def refresh(self):
        acc = self.app.account
        mkt = self.app.market
        if acc.positions:
            self.empty.pack_forget()
            if not self.table.winfo_ismapped():
                self.table.pack(fill="both", expand=True)
        else:
            self.table.pack_forget()
            if not self.empty.winfo_ismapped():
                self.empty.pack(fill="both", expand=True)
        pids = tuple(p.pid for p in acc.positions)
        if pids != self._pids:
            self._pids = pids
            for iid in self.tree.get_children():
                self.tree.delete(iid)
            for p in acc.positions:
                pv = mkt[p.pair]
                self.tree.insert("", "end", iid=str(p.pid), values=(
                    pv.display, side_text(p.side), p.lots,
                    f"{p.leverage}x", fmt_price(p.open_price, pv.dec),
                    "—", "—", "—", "—", "平仓"))
        for p in acc.positions:
            iid = str(p.pid)
            if not self.tree.exists(iid):
                continue
            pv = mkt[p.pair]
            pnl = acc.position_pnl(mkt, p)
            lq = acc.position_liquidation_price(mkt, p)
            self.tree.item(iid, values=(
                pv.display, side_text(p.side), p.lots,
                f"{p.leverage}x", fmt_price(p.open_price, pv.dec),
                fmt_price(pv.close_price(p.side), pv.dec),
                fmt_signed(pnl), fmt_money(p.margin),
                fmt_price(lq, pv.dec) if lq else "—", "平仓"))


class HistoryPanel(tk.Frame):
    COLS = (("time", "时间", 150, "w"), ("pair", "货币对", 80, "w"),
            ("side", "方向", 56, "center"), ("lots", "手数", 52, "center"),
            ("leverage", "杠杆", 56, "center"), ("open", "开仓价", 92, "e"),
            ("close", "平仓价", 92, "e"), ("pnl", "盈亏", 112, "e"),
            ("reason", "类型", 80, "center"))

    def __init__(self, master, app):
        super().__init__(master, bg=PANEL)
        self.app = app
        self.body = tk.Frame(self, bg=PANEL)
        self.body.pack(fill="both", expand=True)
        self.table = tk.Frame(self.body, bg=PANEL)
        self.tree = _make_tree(self.table, self.COLS)
        self.empty = make_empty_state(
            self.body, "还没有交易记录",
            "开一单再平掉，这里就会出现盈亏明细")
        self._count = -1

    def refresh(self):
        recs = self.app.account.records
        if len(recs) == self._count:
            return
        self._count = len(recs)
        if recs:
            self.empty.pack_forget()
            if not self.table.winfo_ismapped():
                self.table.pack(fill="both", expand=True)
        else:
            self.table.pack_forget()
            if not self.empty.winfo_ismapped():
                self.empty.pack(fill="both", expand=True)
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for n, r in enumerate(reversed(recs)):
            iid = str(n)
            pv = self.app.market[r.pair]
            self.tree.insert("", "end", iid=iid, values=(
                r.close_time, pv.display, side_text(r.side),
                r.lots, f"{r.leverage}x", fmt_price(r.open_price, pv.dec),
                fmt_price(r.close_price, pv.dec), fmt_signed(r.pnl), r.reason))


class App(tk.Tk):
    def __init__(self, base_dir=None, stem="save", skip_dialogs=False):
        super().__init__()
        configure_fonts(self._compute_scale())
        self.base_dir = base_dir or APP_DIR
        self.storage = Storage(self.base_dir, stem)
        self.skip_dialogs = skip_dialogs
        self._tick_id = None
        self._auto_id = None
        self._modal_open = False
        self._tick_count = 0
        self._move_accum = 0
        self.blink = True
        self.load_source = "none"
        self.need_new_account = False

        self._restore()
        self._init_window()
        self._init_style()
        self._build_top()
        self._build_bottom()
        self._build_main()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.set_tab(self.active_tab)
        if self.view_mode == "detail":
            self.open_pair(self.selected_pair)
        self.refresh_all()

        if not self.ensure_disclaimer():
            return

        # 第一次以 exe 方式运行时，在桌面留一个久留美图标的快捷方式
        if FROZEN and not self.settings.get("shortcut_done"):
            if create_desktop_shortcut():
                self.settings["shortcut_done"] = True
                self.save_now()

        if self.need_new_account and not self.skip_dialogs:
            self.after(30, self._first_run)
        elif self.load_source == "bak" and not self.skip_dialogs:
            self.after(60, lambda: self.modal_message(
                "存档恢复", "主存档文件损坏，已自动从备份恢复。"))

        self._tick_id = self.after(TICK_MS, self.tick_loop)
        self._auto_id = self.after(AUTOSAVE_MS, self.autosave_loop)
        self.after(50, lambda: apply_dark_titlebar(self))

    # ---------- 初始化 ----------

    def _restore(self):
        state, src = self.storage.load()
        self.load_source = src
        self.settings = {}
        if state is None:
            self.market = Market("JPY")
            self.account = Account(DEFAULT_BALANCE, "JPY")
            self.need_new_account = True
        else:
            account, market, settings = restore_state(state)
            self.account = account
            self.market = market
            self.settings = settings
        set_account_currency(self.account.currency)
        st = self.settings
        try:
            self.speed = min(3, max(1, int(st.get("speed", 1))))
        except (TypeError, ValueError):
            self.speed = 1
        self.paused = bool(st.get("paused", False))
        tab = st.get("active_tab", "positions")
        self.active_tab = tab if tab in ("account", "positions", "history") else "positions"
        first_code = self.market.codes()[0]
        pair = st.get("selected_pair", first_code)
        self.selected_pair = pair if pair in self.market else first_code
        self.view_mode = "detail" if st.get("view") == "detail" else "market"

    def _compute_scale(self):
        try:
            dpi = float(self.winfo_fpixels("1i"))
        except Exception:
            dpi = 96.0
        scale = dpi / 96.0
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if sw > 0:
            scale = min(scale, (sw - 40) / float(BASE_W))
        if sh > 0:
            scale = min(scale, (sh - 90) / float(BASE_H))
        return max(0.85, scale)

    def _init_window(self):
        self.title(APP_TITLE)
        self.configure(bg=BG)
        self.geometry(f"{S(BASE_W)}x{S(BASE_H)}")
        self.minsize(S(1120), S(700))
        try:
            self.iconbitmap(default=ICON_FILE)
        except Exception:
            pass

    def _init_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                        foreground=TEXT, borderwidth=0, rowheight=S(26),
                        font=FONT_SMALL)
        style.configure("Treeview.Heading", background=BTN_BG, foreground=TEXT_DIM,
                        relief="flat", font=FONT_SMALL)
        style.map("Treeview.Heading", background=[("active", BTN_ACT)])
        style.map("Treeview", background=[("selected", BTN_ACT)],
                  foreground=[("selected", TEXT)])
        style.configure("Vertical.TScrollbar", background=BTN_BG, troughcolor=PANEL,
                        borderwidth=0, arrowcolor=TEXT_DIM)

    def _build_top(self):
        top = tk.Frame(self, bg=PANEL, height=S(TOP_H))
        top.pack(side="top", fill="x")
        top.pack_propagate(False)
        self.mascot = tk.Canvas(top, width=S(44), height=S(44), bg=PANEL,
                                highlightthickness=0)
        self.mascot.pack(side="left", padx=(12, S(8)), pady=S(1))
        draw_mascot(self.mascot, S(22), S(22), S(38), MASCOT_FACE, anchor="center")
        tk.Label(top, text=APP_TITLE, bg=PANEL, fg=TEXT, font=FONT_TITLE).pack(
            side="left", padx=(S(4), 20))
        self.lbl_status = tk.Label(top, text="● 运行中", bg=PANEL, fg=GREEN,
                                   font=FONT_BASE)
        self.lbl_status.pack(side="left")
        mk_button(top, "暂停", self.toggle_pause, width=6).pack(side="left", padx=(18, 6))
        self.speed_btns = {}
        for k in (1, 2, 3):
            b = mk_button(top, SPEED_LABELS[k], lambda v=k: self.set_speed(v), width=4)
            b.pack(side="left", padx=2)
            self.speed_btns[k] = b
        self.lbl_balance = tk.Label(top, text="", bg=PANEL, fg=TEXT, font=FONT_NUM_BIG)
        self.lbl_balance.pack(side="right", padx=(4, 16))
        tk.Label(top, text="余额", bg=PANEL, fg=TEXT_DIM, font=FONT_SMALL).pack(
            side="right")
        mk_button(top, "重新开始", self.do_reset, width=8).pack(
            side="right", padx=(10, 4))
        mk_button(top, "手动备份", self.do_backup, width=8).pack(
            side="right", padx=(10, 4))

    def _build_bottom(self):
        bar = tk.Frame(self, bg=PANEL, height=S(BOTTOM_H))
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        tabbar = tk.Frame(bar, bg=BG)
        tabbar.pack(fill="x")
        self.tab_btns = {}
        self.tab_names = {"account": "账户", "positions": "持仓", "history": "交易记录"}
        for key in ("account", "positions", "history"):
            b = tk.Button(tabbar, text=self.tab_names[key],
                          command=lambda k=key: self.set_tab(k),
                          bg=BG, fg=TEXT_DIM, font=FONT_BASE, relief="flat", bd=0,
                          highlightthickness=0, takefocus=0, padx=18, pady=5,
                          cursor="hand2", activebackground=BG, activeforeground=TEXT)
            b.pack(side="left")
            self.tab_btns[key] = b
        mk_button(tabbar, "一键全平", self.do_close_all, width=9,
                  bg="#3d1622", fg="#ff8296").pack(side="right", padx=12, pady=3)
        body = tk.Frame(bar, bg=PANEL)
        body.pack(fill="both", expand=True)
        self.account_panel = AccountPanel(body, self)
        self.positions_panel = PositionsPanel(body, self)
        self.history_panel = HistoryPanel(body, self)
        self.panels = {"account": self.account_panel,
                       "positions": self.positions_panel,
                       "history": self.history_panel}
        for panel in self.panels.values():
            panel.place(relx=0, rely=0, relwidth=1, relheight=1)

    def _build_main(self):
        self.main_area = tk.Frame(self, bg=BG)
        self.main_area.pack(side="top", fill="both", expand=True)
        self.market_view = MarketView(self.main_area, self)
        self.detail_view = DetailView(self.main_area, self)
        self.show_market()

    def _bind_keys(self):
        self.bind_all("<space>", self._key_space)
        self.bind_all("<KeyPress-1>", lambda e: self._key_speed(e, 1))
        self.bind_all("<KeyPress-2>", lambda e: self._key_speed(e, 2))
        self.bind_all("<KeyPress-3>", lambda e: self._key_speed(e, 3))
        self.bind_all("<KeyPress-b>", lambda e: self._key_buy(e))
        self.bind_all("<KeyPress-B>", lambda e: self._key_buy(e))
        self.bind_all("<KeyPress-s>", lambda e: self._key_sell(e))
        self.bind_all("<KeyPress-S>", lambda e: self._key_sell(e))

    def _typing(self):
        try:
            w = self.focus_get()
        except Exception:
            return False
        return isinstance(w, (tk.Entry, tk.Text))

    def _key_space(self, event):
        if self._typing():
            return None
        self.toggle_pause()
        return "break"

    def _key_speed(self, event, value):
        if self._typing():
            return None
        self.set_speed(value)
        return "break"

    def _key_buy(self, event):
        if self._typing():
            return None
        if self.detail_view.code:
            self.do_open(1)
        return "break"

    def _key_sell(self, event):
        if self._typing():
            return None
        if self.detail_view.code:
            self.do_open(-1)
        return "break"

    # ---------- 导航 ----------

    def show_market(self):
        self.detail_view.clear()
        self.detail_view.pack_forget()
        self.market_view.pack(fill="both", expand=True)

    def open_pair(self, code):
        if code not in self.market:
            return
        self.selected_pair = code
        self.market_view.pack_forget()
        self.detail_view.pack(fill="both", expand=True)
        self.detail_view.set_pair(code)

    def set_tab(self, key):
        if key not in self.panels:
            key = "positions"
        self.active_tab = key
        self.panels[key].lift()
        for k, b in self.tab_btns.items():
            b.configure(bg=PANEL if k == key else BG,
                        fg=ACCENT if k == key else TEXT_DIM)
        self.refresh_tables()

    def set_speed(self, value):
        self.speed = min(3, max(1, int(value)))
        self.update_top()

    def toggle_pause(self):
        self.paused = not self.paused
        self.update_top()

    # ---------- 交易 ----------

    def do_open(self, side):
        code = self.detail_view.code
        if not code:
            return
        panel = self.detail_view.panel
        try:
            open_pos = self.account.open(self.market, code, side, panel.lots,
                                         panel.leverage)
        except InsufficientMargin as exc:
            self.modal_message("保证金不足", str(exc))
            return
        except ValueError as exc:
            self.modal_message("无法开仓", str(exc))
            return
        self.settings["selected_pair"] = code
        self.save_now()
        self.refresh_all()
        return open_pos

    def do_close(self, pid):
        pos = next((p for p in self.account.positions if p.pid == pid), None)
        if pos is None:
            return
        rec = self.account.close(self.market, pos, "手动")
        self.save_now()
        self.refresh_all()
        return rec

    def do_close_all(self):
        if not self.account.positions:
            return []
        recs = self.account.close_all(self.market, "手动")
        self.save_now()
        self.refresh_all()
        return recs

    def do_backup(self):
        name = self.storage.backup(self.build_state_now())
        if not self.skip_dialogs:
            self.modal_message("备份完成", "已生成备份文件：\n" + name)
        return name

    def do_reset(self):
        picked = self.modal_ask_account(
            "重置账户",
            "重置将清空全部持仓与交易记录，余额回到初始资金。\n"
            "也可以顺便换成别的账户货币，行情会跟着切换。",
            self.account.currency, self.account.initial_balance)
        if not picked:
            return False
        cur, value = picked
        self.switch_currency(cur, value)
        self.market.reset_start()
        self.settings["selected_pair"] = self.selected_pair
        self.save_now()
        self.refresh_all()
        self.modal_message("已重置",
                           "账户已重置，初始资金 " + money(value) + "。")
        return True

    # ---------- 刷新 ----------

    def build_state_now(self):
        return build_state(self.account, self.market, {
            "speed": self.speed,
            "paused": self.paused,
            "active_tab": self.active_tab,
            "selected_pair": self.selected_pair,
            "view": "detail" if self.detail_view.code else "market",
            "disclaimer_agreed": bool(self.settings.get("disclaimer_agreed", False)),
            "shortcut_done": bool(self.settings.get("shortcut_done", False)),
        })

    def save_now(self):
        try:
            self.storage.save(self.build_state_now())
        except Exception:
            pass

    def refresh_all(self):
        self.refresh_prices()
        self.refresh_tables()
        self.update_top()

    def refresh_prices(self):
        self.market_view.refresh()
        if self.detail_view.code:
            self.detail_view.refresh_header()
            self.detail_view.panel.refresh_preview()
            if self._tick_count % 3 == 0:
                self.detail_view.draw_chart()
            else:
                self.detail_view.update_live_price()

    def refresh_tables(self):
        self.account_panel.refresh()
        self.positions_panel.refresh()
        self.history_panel.refresh()
        if self.detail_view.code:
            self.detail_view.refresh_pair_positions()
        self.tab_btns["positions"].config(
            text=f"持仓 {len(self.account.positions)}")
        self.tab_btns["history"].config(
            text=f"交易记录 {len(self.account.records)}")
        self.tab_btns["account"].config(text=self.tab_names["account"])

    def update_top(self):
        self.lbl_balance.config(text=money(self.account.balance))
        for k, b in self.speed_btns.items():
            if k == self.speed:
                b.configure(bg=ACCENT, fg=ON_ACCENT, activebackground=ACCENT)
            else:
                b.configure(bg=BTN_BG, fg=TEXT_DIM, activebackground=BTN_ACT)
        if self.paused:
            self.lbl_status.config(text="● 已暂停", fg=WARN)
        else:
            self.lbl_status.config(text="● 运行中", fg=GREEN)

    # ---------- 循环 ----------

    def advance_market(self) -> bool:
        """按界面帧节流：每 PRICE_FRAMES 帧才真正推进一次价格。返回是否推进。"""
        self._move_accum += 1
        if self._move_accum < PRICE_FRAMES:
            return False
        self._move_accum = 0
        self.market.tick(SPEEDS[self.speed])
        return True

    def tick_once(self):
        if not self.paused:
            self.advance_market()
        self._tick_count += 1
        self.blink = not self.blink
        self.refresh_prices()
        if not self.paused:
            closed = self.account.check_liquidation(self.market)
            if closed:
                self.on_liquidated(closed)
        if self._tick_count % 2 == 0:
            self.refresh_tables()

    def tick_loop(self):
        self._tick_id = None
        if not self._modal_open:
            try:
                self.tick_once()
            except Exception:
                pass
        try:
            self._tick_id = self.after(TICK_MS, self.tick_loop)
        except Exception:
            self._tick_id = None

    def autosave_loop(self):
        self._auto_id = None
        try:
            if not self._modal_open:
                self.save_now()
        except Exception:
            pass
        try:
            self._auto_id = self.after(AUTOSAVE_MS, self.autosave_loop)
        except Exception:
            self._auto_id = None

    def on_liquidated(self, closed):
        self.save_now()
        self.refresh_all()
        if self.modal_liquidated(closed):
            self.do_reset()

    # ---------- 免责声明 ----------

    def ensure_disclaimer(self):
        """第一次打开时要求读完并勾选同意；返回 False 表示用户拒绝、程序应退出。"""
        if self.settings.get("disclaimer_agreed"):
            return True
        if not self.modal_disclaimer():
            self._refused = True
            self.destroy()
            return False
        self.settings["disclaimer_agreed"] = True
        self.save_now()
        return True

    def modal_disclaimer(self):
        if self.skip_dialogs:
            return True
        result = {"ok": False}
        top = self._new_modal(DISCLAIMER_TITLE)

        def accept(checked):
            result["ok"] = bool(checked)
            top.destroy()

        try:
            self._build_disclaimer(top, accept)
            self._show_modal(top)
        finally:
            self._modal_open = False
        return result["ok"]

    def _build_disclaimer(self, parent, on_accept):
        """条款正文 + 勾选框 + 「开始使用」按钮（未勾选时按钮置灰不可点）。"""
        tk.Label(parent, text=DISCLAIMER_TITLE, bg=PANEL, fg=ACCENT,
                 font=FONT_H2, anchor="w").pack(fill="x", padx=S(24),
                                                pady=(S(18), S(8)))
        box = tk.Frame(parent, bg=PANEL)
        box.pack(fill="both", expand=True, padx=S(24))
        for idx, line in enumerate(DISCLAIMER_LINES, 1):
            row = tk.Frame(box, bg=PANEL)
            row.pack(fill="x", pady=(0, S(6)))
            tk.Label(row, text=f"{idx}.", bg=PANEL, fg=ACCENT, font=FONT_SMALL,
                     width=3, anchor="nw").pack(side="left", fill="y", anchor="n")
            tk.Label(row, text=line, bg=PANEL, fg=TEXT, font=FONT_SMALL,
                     justify="left", anchor="w", wraplength=S(470)).pack(
                         side="left", fill="x", expand=True)

        var = tk.BooleanVar(value=False)
        tk.Checkbutton(parent, text="我已阅读并同意以上条款", variable=var,
                       bg=PANEL, fg=TEXT, font=FONT_BASE,
                       activebackground=PANEL, activeforeground=TEXT,
                       selectcolor=PANEL2, bd=0, highlightthickness=0,
                       anchor="w").pack(fill="x", padx=S(24), pady=(S(6), S(10)))

        btn = mk_button(parent, "开始使用", lambda: on_accept(var.get()),
                        width=12, fg=TEXT_DIM, bg=BTN_BG)
        btn.configure(state="disabled")
        btn.pack(pady=(0, S(18)))

        def sync(*_args):
            if var.get():
                btn.configure(state="normal", bg=ACCENT, fg=ON_ACCENT)
            else:
                btn.configure(state="disabled", bg=BTN_BG, fg=TEXT_DIM)

        var.trace_add("write", sync)
        return var, btn

    # ---------- 弹窗 ----------

    def _new_modal(self, title):
        top = tk.Toplevel(self)
        top.title(title)
        top.configure(bg=PANEL)
        top.transient(self)
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", top.destroy)
        self._modal_open = True
        return top

    def _show_modal(self, top):
        top.update_idletasks()
        w = top.winfo_reqwidth()
        h = top.winfo_reqheight()
        sw = top.winfo_screenwidth()
        sh = top.winfo_screenheight()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - w) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - h) // 2)
        x = max(S(8), min(x, sw - w - S(8)))
        y = max(S(8), min(y, sh - h - S(48)))
        top.geometry(f"{w}x{h}+{x}+{y}")
        apply_dark_titlebar(top)
        top.grab_set()
        top.bind("<Escape>", lambda e: top.destroy())
        top.focus_set()
        try:
            self.wait_window(top)
        finally:
            self._modal_open = False

    def modal_liquidated(self, closed):
        """强制平仓提示：崩溃表情 + 亏损明细，按钮是「重新开始」。

        返回 True 表示玩家点了「重新开始」，调用方据此重置账户。
        """
        if self.skip_dialogs:
            return False
        total = sum(r.pnl for r in closed)
        result = {"restart": False}
        top = self._new_modal("强制平仓")
        try:
            body = tk.Frame(top, bg=PANEL)
            body.pack(fill="both", expand=True, padx=S(22), pady=(S(18), S(6)))

            cv = tk.Canvas(body, width=S(130), height=S(165), bg=PANEL,
                           highlightthickness=0)
            cv.pack(side="left", padx=(0, S(14)))
            draw_mascot(cv, S(65), S(82), S(140), MASCOT_PANIC, anchor="center")

            side = tk.Frame(body, bg=PANEL)
            side.pack(side="left", fill="both", expand=True)
            tk.Label(side, text="触发强制平仓", bg=PANEL, fg=DANGER,
                     font=FONT_H2, anchor="w").pack(fill="x", pady=(S(4), S(10)))
            tk.Label(side, text=(f"共平仓 {len(closed)} 笔\n"
                                 f"合计亏损 {money(abs(total))}\n"
                                 f"当前余额 {money(self.account.balance)}"),
                     bg=PANEL, fg=TEXT, font=FONT_BASE,
                     justify="left", anchor="w").pack(fill="x")
            tk.Label(side, text="先把这一局收掉，重新来过。", bg=PANEL,
                     fg=TEXT_DIM, font=FONT_SMALL, anchor="w").pack(fill="x",
                                                                    pady=(S(12), 0))

            def restart():
                result["restart"] = True
                top.destroy()

            mk_button(top, "重 新 开 始", restart, width=14, fg=ON_ACCENT,
                      bg=DANGER).pack(pady=(S(4), S(18)))
            self._show_modal(top)
        finally:
            self._modal_open = False
        return result["restart"]

    def modal_message(self, title, text):
        if self.skip_dialogs:
            return
        top = self._new_modal(title)
        try:
            tk.Label(top, text=text, bg=PANEL, fg=TEXT, font=FONT_BASE,
                     justify="left", wraplength=440).pack(padx=28, pady=(24, 18))
            mk_button(top, "确定", top.destroy, width=10).pack(pady=(0, 20))
            self._show_modal(top)
        finally:
            self._modal_open = False

    def modal_confirm(self, title, text):
        if self.skip_dialogs:
            return True
        result = {"ok": False}
        top = self._new_modal(title)
        try:
            tk.Label(top, text=text, bg=PANEL, fg=TEXT, font=FONT_BASE,
                     justify="left", wraplength=440).pack(padx=28, pady=(24, 18))

            def yes():
                result["ok"] = True
                top.destroy()

            row = tk.Frame(top, bg=PANEL)
            row.pack(pady=(0, 20))
            mk_button(row, "取消", top.destroy, width=10).pack(side="left", padx=6)
            mk_button(row, "确定", yes, width=10, fg=ON_ACCENT,
                      bg=ACCENT).pack(side="left", padx=6)
            self._show_modal(top)
        finally:
            self._modal_open = False
        return result["ok"]

    def modal_ask_balance(self, title, text, default):
        if self.skip_dialogs:
            return float(default)
        result = {"value": None}
        top = self._new_modal(title)
        try:
            tk.Label(top, text=text, bg=PANEL, fg=TEXT, font=FONT_BASE,
                     justify="left", wraplength=440).pack(padx=28, pady=(24, 10))
            var = tk.StringVar(value=str(int(default)))
            entry = tk.Entry(top, textvariable=var, justify="right", width=16,
                             bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                             relief="flat", font=FONT_NUM_BIG)
            entry.pack(pady=(0, 6), ipady=4)
            err = tk.Label(top, text="", bg=PANEL, fg=DANGER, font=FONT_SMALL)
            err.pack()

            def ok():
                try:
                    value = float(str(var.get()).strip())
                except ValueError:
                    err.config(text="请输入数字")
                    return
                if value <= 0:
                    err.config(text="金额必须大于 0")
                    return
                result["value"] = value
                top.destroy()

            row = tk.Frame(top, bg=PANEL)
            row.pack(pady=(6, 20))
            mk_button(row, "取消", top.destroy, width=10).pack(side="left", padx=6)
            mk_button(row, "确定", ok, width=10, fg=ON_ACCENT,
                      bg=ACCENT).pack(side="left", padx=6)
            entry.bind("<Return>", lambda e: ok())
            self._show_modal(top)
        finally:
            self._modal_open = False
        return result["value"]

    def modal_ask_account(self, title, text, default_cur="JPY", default_amount=None):
        """选择账户货币并输入初始资金，返回 (货币, 金额)；取消返回 None。"""
        if default_amount is None:
            default_amount = DEFAULT_BALANCE_BY_CUR.get(default_cur, DEFAULT_BALANCE)
        if self.skip_dialogs:
            return (default_cur, float(default_amount))
        if default_cur not in UNITS_PER_USD:
            default_cur = "JPY"
        result = {"value": None}
        top = self._new_modal(title)
        try:
            tk.Label(top, text=text, bg=PANEL, fg=TEXT, font=FONT_BASE,
                     justify="left", wraplength=440).pack(padx=28, pady=(24, 10))

            crow = tk.Frame(top, bg=PANEL)
            crow.pack(pady=(0, 8))
            tk.Label(crow, text="账户货币", bg=PANEL, fg=TEXT_DIM,
                     font=FONT_SMALL).pack(side="left", padx=(0, 10))
            cur_var = tk.StringVar(value=default_cur)
            combo = ttk.Combobox(crow, textvariable=cur_var, state="readonly",
                                 width=16, font=FONT_BASE,
                                 values=[f"{c} {CUR_NAMES[c]}" for c in CURRENCY_ORDER])
            combo.current(CURRENCY_ORDER.index(default_cur))
            combo.pack(side="left")

            var = tk.StringVar(value=str(int(default_amount)))
            entry = tk.Entry(top, textvariable=var, justify="right", width=16,
                             bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                             relief="flat", font=FONT_NUM_BIG)
            entry.pack(pady=(0, 6), ipady=4)
            err = tk.Label(top, text="", bg=PANEL, fg=DANGER, font=FONT_SMALL)
            err.pack()

            def picked_cur() -> str:
                text_ = cur_var.get().strip()
                return text_.split()[0] if text_ else default_cur

            def on_cur(_evt=None):
                old = DEFAULT_BALANCE_BY_CUR.get(default_cur, DEFAULT_BALANCE)
                try:
                    untouched = abs(float(str(var.get()).strip()) - old) < 1e-6
                except ValueError:
                    untouched = False
                if untouched:
                    amt = DEFAULT_BALANCE_BY_CUR.get(picked_cur(), DEFAULT_BALANCE)
                    var.set(str(int(amt)))

            combo.bind("<<ComboboxSelected>>", on_cur)

            def ok():
                try:
                    value = float(str(var.get()).strip())
                except ValueError:
                    err.config(text="请输入数字")
                    return
                if value <= 0:
                    err.config(text="金额必须大于 0")
                    return
                result["value"] = (picked_cur(), value)
                top.destroy()

            row = tk.Frame(top, bg=PANEL)
            row.pack(pady=(6, 20))
            mk_button(row, "取消", top.destroy, width=10).pack(side="left", padx=6)
            mk_button(row, "确定", ok, width=10, fg=ON_ACCENT,
                      bg=ACCENT).pack(side="left", padx=6)
            entry.bind("<Return>", lambda e: ok())
            self._show_modal(top)
        finally:
            self._modal_open = False
        return result["value"]

    def rebuild_views(self):
        """货币变了以后，行情页与详情页的货币对代码全都要重建。"""
        for w in list(self.main_area.winfo_children()):
            w.destroy()
        self.market_view = MarketView(self.main_area, self)
        self.detail_view = DetailView(self.main_area, self)
        self.selected_pair = self.market.codes()[0]
        self.show_market()

    def switch_currency(self, currency, amount=None):
        """把账户与行情一起切到另一种计价货币。"""
        if amount is None:
            amount = self.account.initial_balance
        if currency != self.market.currency:
            self.market = Market(currency)
            self.rebuild_views()
        self.account = Account(amount, currency)
        set_account_currency(currency)
        self.positions_panel.refresh()
        self.history_panel.refresh()
        self.account_panel.refresh()
        self.update_top()

    def _first_run(self):
        picked = self.modal_ask_account(
            "新建账户",
            "首次启动，请选择账户货币并设定初始资金。\n"
            "切换货币时，初始资金会自动换成该货币的建议金额。",
            "JPY", DEFAULT_BALANCE)
        if not picked:
            picked = ("JPY", DEFAULT_BALANCE)
        cur, amount = picked
        self.switch_currency(cur, amount)
        self.save_now()
        self.refresh_all()

    # ---------- 退出 ----------

    def on_close(self):
        try:
            self.save_now()
        except Exception:
            pass
        for attr in ("_tick_id", "_auto_id"):
            aid = getattr(self, attr, None)
            if aid:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            self.destroy()
        except Exception:
            pass


# ============================================================================
# 桌面快捷方式（只在打包成 exe 后生效）
# ============================================================================

def desktop_dir() -> str:
    """当前用户的桌面目录，兼容 OneDrive 重定向与中文桌面。"""
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    for sub in ("Desktop", os.path.join("OneDrive", "Desktop"),
                os.path.join("OneDrive", "桌面"), "桌面"):
        path = os.path.join(home, sub)
        if os.path.isdir(path):
            return path
    return os.path.join(home, "Desktop")


def _powershell_path() -> str:
    """找到 powershell.exe：PATH 里没有时退回系统目录。"""
    found = shutil.which("powershell")
    if found:
        return found
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    return os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def _debug_log(text: str):
    if not os.environ.get("FX_DEBUG"):
        return
    try:
        with open(os.path.join(APP_DIR, "_shortcut_debug.txt"), "a", encoding="utf-8") as fh:
            fh.write(datetime.now().strftime("%H:%M:%S ") + text + "\n")
    except Exception:
        pass


def create_desktop_shortcut() -> bool:
    """在桌面创建指向本 exe 的快捷方式，成功返回 True。"""
    if not FROZEN:
        _debug_log("skip: not frozen")
        return False
    try:
        exe = os.path.abspath(sys.executable)
        folder = desktop_dir()
        _debug_log(f"exe={exe} folder={folder}")
        if not os.path.isdir(folder) or not os.path.isfile(exe):
            _debug_log("skip: folder/exe missing")
            return False
        lnk = os.path.join(folder, SHORTCUT_NAME + ".lnk")
        if os.path.exists(lnk):
            return True

        def q(text):
            return text.replace("'", "''")

        script = (
            "$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');"
            "$s.TargetPath = '{exe}';"
            "$s.WorkingDirectory = '{wd}';"
            "$s.IconLocation = '{exe},0';"
            "$s.Description = '{title}';"
            "$s.Save()"
        ).format(lnk=q(lnk), exe=q(exe), wd=q(os.path.dirname(exe)),
                 title=q(APP_TITLE))
        ps = _powershell_path()
        # 通过临时 .ps1 文件执行：命令行直接传中文脚本时，父进程没有控制台会让
        # PowerShell 按 ANSI 代码页解析参数，中文路径会变成乱码导致保存失败。
        script_path = os.path.join(APP_DIR, "_make_shortcut.ps1")
        with open(script_path, "w", encoding="utf-8-sig", newline="\r\n") as fh:
            fh.write(script)
        try:
            result = subprocess.run(
                [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", script_path],
                capture_output=True, timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        finally:
            try:
                os.remove(script_path)
            except OSError:
                pass
        _debug_log(f"ps={ps} rc={result.returncode} err={result.stderr[:200]!r}")
        return os.path.exists(lnk)
    except Exception as exc:
        _debug_log(f"error: {exc!r}")
        return False


def run_gui():
    app = App()
    if getattr(app, "_refused", False):
        return
    app.mainloop()


def run_smoke() -> int:
    stem = "smoke_" + format(random.getrandbits(32), "08x")
    checks = []
    app = None
    failed = False
    try:
        app = App(base_dir=APP_DIR, stem=stem, skip_dialogs=True)
        app.update()
        checks.append("建窗")

        # 免责声明：未勾选时「开始使用」点不动，勾上之后才能点
        assert app.settings.get("disclaimer_agreed") is True, "跳过弹窗时应视为已同意"
        probe = tk.Toplevel(app)
        probe.withdraw()
        accepted = []
        dvar, dbtn = app._build_disclaimer(probe, lambda ok: accepted.append(ok))
        assert str(dbtn.cget("state")) == "disabled", dbtn.cget("state")
        dvar.set(True)
        app.update_idletasks()
        assert str(dbtn.cget("state")) == "normal", dbtn.cget("state")
        dbtn.invoke()
        assert accepted == [True], accepted
        probe.destroy()
        checks.append("免责声明门禁")

        # 空持仓时应显示吉祥物占位而不是空表格
        assert app.positions_panel.empty.winfo_ismapped(), "空持仓占位没显示出来"
        assert not app.positions_panel.table.winfo_ismapped(), "空持仓时不该显示表格"
        checks.append("空状态占位")

        # 新建账户时可以选账户货币，行情随之切换
        app.modal_ask_account = lambda *a, **k: ("USD", 3000.0)
        app._first_run()
        app.update()
        assert app.account.currency == "USD", app.account.currency
        assert abs(app.account.balance - 3000.0) < 1e-9, app.account.balance
        assert all(c.endswith("USD") for c in app.market.codes()), app.market.codes()
        assert app.lbl_balance.cget("text").endswith("USD"), app.lbl_balance.cget("text")
        # 行情卡片也要跟着货币重建，并按美元计价显示 5 位小数
        card = app.market_view.cards["EURUSD"]
        assert card.lbl_price.cget("text").count(".") == 1, card.lbl_price.cget("text")
        assert len(card.lbl_price.cget("text").split(".")[1]) == 5, \
            card.lbl_price.cget("text")
        checks.append("新建账户选货币")

        # 切回日元，后续检查都基于 30 万日元账户
        app.modal_ask_account = lambda *a, **k: ("JPY", 300000.0)
        app._first_run()
        app.update()
        assert app.account.currency == "JPY", app.account.currency
        assert abs(app.account.balance - 300000.0) < 1e-9, app.account.balance
        assert all(c.endswith("JPY") for c in app.market.codes()), app.market.codes()

        for _ in range(20):
            app.tick_once()
            app.update()
        checks.append("行情推进")

        app._move_accum = 0
        hold = app.market["USDJPY"].price
        for _ in range(PRICE_FRAMES - 1):
            app.tick_once()
        assert app.market["USDJPY"].price == hold, "节流帧内价格不应跳动"
        app.tick_once()
        assert app.market["USDJPY"].price != hold, f"{PRICE_FRAMES} 帧后价格应该变化"
        checks.append("行情节奏")

        # 连续跑 2 个周期，应该恰好只走 2 步（间隔严格等于 PRICE_FRAMES 帧）
        app._move_accum = 0
        prev = app.market["USDJPY"].price
        moves = 0
        for _ in range(PRICE_FRAMES * 2):
            app.tick_once()
            if app.market["USDJPY"].price != prev:
                moves += 1
                prev = app.market["USDJPY"].price
        assert moves == 2, f"2 个周期内应恰好变价 2 次，实际 {moves} 次"
        checks.append("推进间隔")

        app.open_pair("USDJPY")
        app.update()
        assert app.detail_view.code == "USDJPY", "无法进入详情页"
        checks.append("详情页")

        # 主题贴图：顶栏吉祥物必须有内容
        assert len(app.mascot.find_all()) >= 1, "顶栏吉祥物没画出来"
        checks.append("吉祥物贴图")

        # 详情页的走势图必须真的画出蜡烛（实体是矩形，影线是线段）
        chart = app.detail_view.chart
        app.detail_view.draw_chart()
        app.update()
        bodies = [i for i in chart.find_all() if chart.type(i) == "rectangle"]
        wicks = [i for i in chart.find_all() if chart.type(i) == "line"]
        assert len(bodies) >= 5, f"K 线实体太少（{len(bodies)}），图上没画出蜡烛"
        assert len(wicks) >= len(bodies), "每根蜡烛都该有影线"
        colors = {chart.itemcget(i, "fill") for i in bodies}
        assert colors <= {UP, DOWN}, f"蜡烛颜色只能是红/蓝，实际 {colors}"
        checks.append("K线蜡烛")

        panel = app.detail_view.panel
        panel.set_side(1)
        panel.set_leverage(100)
        panel.set_lots(3)
        app.update()
        app.do_open(1)
        app.update()
        assert len(app.account.positions) == 1, "下单面板开仓失败"
        assert app.positions_panel.table.winfo_ismapped(), "有持仓时应显示表格"
        checks.append("下单")

        pid = app.account.positions[0].pid
        app.do_close(pid)
        app.update()
        assert not app.account.positions, "平仓失败"
        checks.append("平仓")

        app.set_tab("account")
        app.update()
        app.set_tab("history")
        app.update()
        assert len(app.history_panel.tree.get_children()) == 1, "交易记录页签未刷新"
        app.set_tab("positions")
        app.update()
        checks.append("页签")

        app.do_backup()
        checks.append("备份")

        app.toggle_pause()
        app.update()
        app.toggle_pause()
        app.set_speed(3)
        app.update()
        checks.append("暂停/速度")

        app.show_market()
        app.update()
        checks.append("返回行情")

        panel.set_lots(500)
        assert panel.lots == MAX_LOTS, "手数未封顶"
        checks.append("手数封顶")

        app.do_close_all()
        checks.append("一键全平")

        app.save_now()
        state, src = Storage(APP_DIR, stem).load()
        assert state is not None and src == "save", "冒烟存档未落盘"
        checks.append("存档")

        # 强制平仓的界面路径（弹窗由 skip_dialogs 跳过）
        app.open_pair("USDJPY")
        app.update()
        panel.set_lots(10)
        app.do_open(1)
        app.update()
        assert app.account.positions, "强平用例开仓失败"
        op = app.account.positions[0].open_price
        app.market["USDJPY"].price = round(op * 0.90, 3)
        app.tick_once()
        app.update()
        assert not app.account.positions, "强制平仓未触发"
        assert app.account.records[-1].reason == "强制平仓", "强平记录类型错误"
        checks.append("强制平仓")

        # 强平弹窗点「重新开始」会真的重置账户
        reset_calls = []
        app.do_reset = lambda: reset_calls.append(1)
        app.modal_liquidated = lambda closed: True
        app.on_liquidated([])
        assert reset_calls == [1], "强平弹窗没有触发重新开始"
        del app.do_reset
        del app.modal_liquidated
        checks.append("强平弹窗重新开始")

        # 重置账户时可以换成别的货币，行情页与详情页跟着重建
        app.modal_ask_account = lambda *a, **k: ("EUR", 3000.0)
        assert app.do_reset() is True
        app.update()
        assert app.account.currency == "EUR", app.account.currency
        assert abs(app.account.balance - 3000.0) < 1e-9, app.account.balance
        assert all(c.endswith("EUR") for c in app.market.codes()), app.market.codes()
        assert len(app.market_view.cards) == 6, list(app.market_view.cards)
        assert app.lbl_balance.cget("text").endswith("EUR"), app.lbl_balance.cget("text")
        assert not app.account.positions
        checks.append("重置并切换货币")

        app.modal_ask_account = lambda *a, **k: ("JPY", 300000.0)
        assert app.do_reset() is True
        assert app.account.currency == "JPY"
        assert not app.account.positions
        checks.append("重置")
    except Exception:
        traceback.print_exc()
        failed = True
    finally:
        if app is not None:
            try:
                app.on_close()
            except Exception:
                pass
        st = Storage(APP_DIR, stem)
        for path in (st.save_path, st.bak_path, st.save_path + ".tmp"):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass
        try:
            for name in os.listdir(APP_DIR):
                if name.startswith(stem + "_"):
                    os.remove(os.path.join(APP_DIR, name))
        except Exception:
            pass
    if failed:
        print("SMOKE FAIL")
        return 1
    print("SMOKE PASS: " + " / ".join(checks))
    return 0


# ============================================================================
# ⑥ 自测（--selftest）
# ============================================================================

def run_selftest() -> int:
    results = []

    def check(name, fn):
        try:
            fn()
            results.append((name, True, ""))
        except AssertionError as e:
            results.append((name, False, str(e) or "断言失败"))
        except Exception as e:
            results.append((name, False, f"{type(e).__name__}: {e}"))

    # S1 初始状态
    def s1():
        m = Market()
        assert len(m.pairs) == 6, "货币对数量应为 6"
        for p in m.pairs.values():
            assert abs(p.price - p.base) < 1e-9, f"{p.code} 初始价错误"
            # 启动时用填充出来的历史当开盘价，所以涨跌幅通常不是 0，但应在合理范围
            assert abs(p.change_pct) < 3.0, f"{p.code} 初始涨跌幅异常：{p.change_pct}"
            assert p.code.endswith("JPY"), f"{p.code} 应以账户货币结尾"
    check("S1 初始状态", s1)

    # S2 随机游走边界
    def s2():
        m = Market()
        first = m["USDJPY"].price
        m.tick(1000)
        for p in m.pairs.values():
            assert p.base * 0.5 - 1e-9 <= p.price <= p.base * 2.0 + 1e-9, \
                f"{p.code} 价格越界 {p.price}"
        assert abs(m["USDJPY"].price - first) > 1e-9, "推进后价格未变化"
    check("S2 随机游走边界", s2)

    # S3 浮动盈亏
    def s3():
        m = Market()
        a = Account(300000)
        pos = a.open(m, "USDJPY", 1, 1, 100)
        m["USDJPY"].price = 151.100
        expected = (m["USDJPY"].bid - pos.open_price) * LOT_UNIT * 1 * 1
        assert abs(a.position_pnl(m, pos) - expected) < 1e-6, "多头浮盈公式错误"
        assert abs(a.float_pnl(m) - expected) < 1e-6, "总浮盈错误"
        assert abs(a.equity(m) - (a.balance + expected)) < 1e-6, "净值错误"
        # 空头
        a2 = Account(300000)
        pos2 = a2.open(m, "EURJPY", -1, 2, 50)
        m["EURJPY"].price = 163.400
        exp2 = (pos2.open_price - m["EURJPY"].ask) * LOT_UNIT * 2
        assert abs(a2.position_pnl(m, pos2) - exp2) < 1e-6, "空头浮盈公式错误"
    check("S3 浮动盈亏", s3)

    # S4 开平仓与余额
    def s4():
        m = Market()
        a = Account(300000)
        pos = a.open(m, "USDJPY", 1, 2, 100)
        m["USDJPY"].price = 151.500
        bal0 = a.balance
        rec = a.close(m, pos)
        assert not a.positions, "平仓后持仓未移除"
        assert len(a.records) == 1, "记录数错误"
        assert abs(a.balance - (bal0 + rec.pnl)) < 1e-6, "余额未按盈亏变动"
        assert abs(rec.pnl - (m["USDJPY"].bid - rec.open_price) * LOT_UNIT * 2) < 1e-6, "记录盈亏错误"
        assert rec.reason == "手动", "平仓原因错误"
        # 全平
        a.open(m, "USDJPY", 1, 1, 50)
        a.open(m, "EURJPY", -1, 1, 50)
        a.close_all(m)
        assert not a.positions, "一键全平后仍有持仓"
        assert len(a.records) == 3, "全平记录数错误"
    check("S4 开平仓与余额", s4)

    # S5 最大手数
    def s5():
        m = Market()
        a = Account(300000)
        n = a.max_lots(m, "USDJPY", 100)
        unit_cost = m["USDJPY"].ask * LOT_UNIT / 100
        assert n == min(MAX_LOTS, int(300000 // unit_cost)), f"max_lots 错误 {n}"
        assert n == 19, f"期望 19 手，实际 {n}"
        assert a.max_lots(m, "USDJPY", 10) == 1, "10 倍杠杆最大手数错误"
    check("S5 最大手数", s5)

    # S6 保证金不足
    def s6():
        m = Market()
        a = Account(300000)
        try:
            a.open(m, "USDJPY", 1, 100, 10)
        except InsufficientMargin:
            pass
        else:
            raise AssertionError("应抛出 InsufficientMargin")
        assert not a.positions, "失败的开仓不应留下持仓"
        assert "最多可开" in str(InsufficientMargin("最多可开 3 手"))
    check("S6 保证金不足", s6)

    # S7 爆仓价
    def s7():
        m = Market()
        a = Account(300000)
        liq = a.liquidation_price(m, "USDJPY", 1, 3, 100)
        assert liq is not None, "应能解出多头爆仓价"
        assert liq < m["USDJPY"].ask, "多头爆仓价应低于开仓价"
        margin = a.margin_for(m, "USDJPY", 1, 3, 100)
        open_price = m["USDJPY"].ask
        p = m["USDJPY"]
        p.price = liq
        pnl = (p.bid - open_price) * LOT_UNIT * 3
        ratio = (300000 + pnl) / margin * 100
        assert abs(ratio - 50.0) < 0.05, f"爆仓价代回后维持率 {ratio:.3f}% 偏离 50%"
        # 空头
        a2 = Account(300000)
        liq2 = a2.liquidation_price(m, "USDJPY", -1, 2, 50)
        assert liq2 is not None and liq2 > m["USDJPY"].bid, "空头爆仓价应高于开仓价"
    check("S7 爆仓价", s7)

    # S8 强制平仓
    def s8():
        m = Market()
        a = Account(300000)
        a.open(m, "USDJPY", 1, 20, 500)
        m["USDJPY"].price = 148.000
        assert a.maintenance(m) is not None and a.maintenance(m) < 50, "场景应已爆仓"
        closed = a.check_liquidation(m)
        assert closed, "应触发强制平仓"
        assert closed[0].reason == "强制平仓", "记录原因错误"
        if a.positions:
            assert a.maintenance(m) > 50, "强平后维持率应恢复"
    check("S8 强制平仓", s8)

    # S9 状态往返
    def s9():
        m = Market()
        a = Account(300000)
        a.open(m, "USDJPY", 1, 3, 100)
        a.open(m, "EURJPY", -1, 2, 50)
        m["USDJPY"].price = 151.3
        a.open(m, "GBPJPY", 1, 1, 20)
        a.close(m, a.positions[0])
        st = build_state(a, m, {"speed": 2, "paused": True,
                                "active_tab": "history", "selected_pair": "GBPJPY"})
        a2, m2, s2dict = restore_state(st)
        assert abs(a2.balance - a.balance) < 1e-6, "余额未还原"
        assert a2.initial_balance == a.initial_balance, "初始资金未还原"
        assert a2.next_pid == a.next_pid, "next_pid 未还原"
        assert len(a2.positions) == len(a.positions), "持仓数量未还原"
        assert len(a2.records) == len(a.records), "记录数量未还原"
        for p1, p2 in zip(a.positions, a2.positions):
            assert asdict(p1) == asdict(p2), "持仓字段未还原"
        for r1, r2 in zip(a.records, a2.records):
            assert asdict(r1) == asdict(r2), "记录字段未还原"
        assert abs(m2["USDJPY"].price - m["USDJPY"].price) < 1e-9, "价格未还原"
        assert s2dict.get("speed") == 2 and s2dict.get("paused") is True, "设置未还原"
        assert s2dict.get("selected_pair") == "GBPJPY", "选中货币对未还原"
    check("S9 状态往返", s9)

    # S10 坏档回落
    def s10():
        stem = "test_t10_" + format(random.getrandbits(32), "08x")
        st = Storage(APP_DIR, stem)
        try:
            m = Market()
            a = Account(300000)
            st.save(build_state(a, m, {}))
            a.open(m, "USDJPY", 1, 1, 100)
            st.save(build_state(a, m, {}))
            assert os.path.exists(st.bak_path), "未生成自动备份"
            with open(st.save_path, "w", encoding="utf-8") as f:
                f.write("{{{ 损坏的存档")
            data, src = st.load()
            assert data is not None and src == "bak", f"应从备份恢复，实际 {src}"
            assert len(data.get("positions") or []) == 0, "备份内容应为上一个状态"
            os.remove(st.save_path)
            os.remove(st.bak_path)
            data2, src2 = st.load()
            assert data2 is None and src2 == "none", "无档时应返回 none"
        finally:
            for p in (st.save_path, st.bak_path, st.save_path + ".tmp"):
                if os.path.exists(p):
                    os.remove(p)
    check("S10 坏档回落", s10)

    # S11 记录裁剪
    def s11():
        m = Market()
        a = Account(300000)
        for i in range(MAX_RECORDS + 20):
            pos = a.open(m, "USDJPY", 1, 1, 10)
            a.close(m, pos)
        assert len(a.records) == MAX_RECORDS, f"记录应裁剪到 {MAX_RECORDS}，实际 {len(a.records)}"
    check("S11 记录裁剪", s11)

    # S12 格式化
    def s12():
        assert fmt_money(1234567) == "1,234,567", fmt_money(1234567)
        assert fmt_money(-1234) == "-1,234", fmt_money(-1234)
        assert fmt_price(151.2) == "151.200", fmt_price(151.2)
        assert fmt_price(151.2567) == "151.257", fmt_price(151.2567)
        assert fmt_signed(1234) == "+1,234", fmt_signed(1234)
        assert fmt_signed(-1234) == "-1,234", fmt_signed(-1234)
    check("S12 格式化", s12)

    # S13 手动备份
    def s13():
        stem = "test_t13_" + format(random.getrandbits(32), "08x")
        st = Storage(APP_DIR, stem)
        path = None
        try:
            m = Market()
            a = Account(300000)
            a.open(m, "USDJPY", 1, 2, 50)
            name = st.backup(build_state(a, m, {}))
            assert name.startswith(stem + "_") and name.endswith(".json"), name
            path = os.path.join(APP_DIR, name)
            assert os.path.exists(path), "备份文件不存在"
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert len(data["positions"]) == 1, "备份内容不完整"
            assert st.load()[0] is None, "备份文件不应被当作主存档读取"
        finally:
            for p in (st.save_path, st.bak_path, st.save_path + ".tmp", path):
                if p and os.path.exists(p):
                    os.remove(p)
    check("S13 手动备份", s13)

    # S14 维持率为空
    def s14():
        m = Market()
        a = Account(300000)
        assert a.maintenance(m) is None, "无持仓时维持率应为 None"
        rich = Account(10_000_000)
        assert rich.max_lots(m, "USDJPY", 500) == MAX_LOTS, "高杠杆下最大手数应封顶"
    check("S14 维持率为空", s14)

    # S15 行情节奏（不跳太快、不呆板）
    def s15():
        steps_30s = 30 * 1000 // TICK_MS // PRICE_FRAMES   # 1x 下 30 秒推进的步数
        moves = []
        biggest = 0.0
        for _ in range(30):
            m = Market()
            p = m["USDJPY"]
            start = p.price
            prev = start
            for _ in range(steps_30s):
                p.tick(1)
                biggest = max(biggest, abs(p.price / prev - 1.0))
                prev = p.price
            moves.append(abs(p.price / start - 1.0))
        mean_move = sum(moves) / len(moves)
        assert 0.0004 < mean_move < 0.010, f"30 秒平均波动 {mean_move*100:.2f}% 不在合理区间"
        assert biggest < 0.004, f"单步最大波动 {biggest*100:.3f}% 过大，画面会抖"
    check("S15 行情节奏", s15)

    # S16 K 线数据（分组与 OHLC 自洽）
    def s16():
        m = Market()
        p = m["EURJPY"]
        p.candles.clear()
        p.cur_candle = None
        prices = []
        for _ in range(CANDLE_STEPS * 2 + 1):
            prices.append(p.step_once())
            p.history.append(prices[-1])
            p.record_candle(prices[-1])
        assert len(p.candles) == 2, f"应有 2 根完成的 K 线，实际 {len(p.candles)}"
        assert len(p.visible_candles()) == 3, "未走完的 K 线也应出现在图上"
        for i, (o, hi, lo, cl) in enumerate(p.candles):
            chunk = prices[i * CANDLE_STEPS:(i + 1) * CANDLE_STEPS]
            assert o == chunk[0], "开盘价应为区间第一个价"
            assert cl == chunk[-1], "收盘价应为区间最后一个价"
            assert abs(hi - max(chunk)) < 1e-9, "最高价不对"
            assert abs(lo - min(chunk)) < 1e-9, "最低价不对"
            assert hi >= max(o, cl) and lo <= min(o, cl), "影线应包住实体"
        cur = p.visible_candles()[-1]
        assert cur[1] >= cur[2], "未完成 K 线高低价颠倒"
        assert len(p.candles) <= CANDLE_MAX, "K 线数量应封顶"
    check("S16 K 线数据", s16)

    # S17 汇率推导与默认金额
    def s17():
        assert abs(rate("USD", "JPY") - 150.0) < 1e-9, "USD/JPY 应为 150"
        assert abs(rate("EUR", "JPY") - 150.0 / 0.92) < 1e-9, "EUR/JPY 交叉汇率错误"
        assert abs(rate("JPY", "USD") - 1.0 / 150.0) < 1e-9, "反向汇率错误"
        # 任意两种货币都应自洽：rate(a,b) * rate(b,a) == 1
        for a in CURRENCY_ORDER:
            for b in CURRENCY_ORDER:
                assert abs(rate(a, b) * rate(b, a) - 1.0) < 1e-9, f"{a}/{b} 汇率不对称"
        assert price_decimals(150.0) == 3, "日元计价应保留 3 位小数"
        assert price_decimals(1.087) == 5, "美元计价应保留 5 位小数"
        assert price_decimals(0.006667) == 7, "小价格应保留更多小数位"
        for c in CURRENCY_ORDER:
            assert c in DEFAULT_BALANCE_BY_CUR, f"{c} 缺少默认金额"
            assert DEFAULT_BALANCE_BY_CUR[c] > 0, f"{c} 默认金额应为正"
            assert c in CUR_NAMES, f"{c} 缺少中文名"
        assert DEFAULT_BALANCE_BY_CUR["JPY"] == 300000, "日元默认金额应仍为 30 万"
        # 默认金额大致等值（换算回美元后在 2000–4000 之间）
        for c, v in DEFAULT_BALANCE_BY_CUR.items():
            usd = v / UNITS_PER_USD[c]
            assert 2000 <= usd <= 5000, f"{c} 默认金额 {v} 折算 {usd:.0f} 美元不合理"
    check("S17 汇率与默认金额", s17)

    # S18 每种账户货币都能生成 6 个对应货币对
    def s18():
        for cur in CURRENCY_ORDER:
            m = Market(cur)
            assert m.currency == cur
            assert len(m.pairs) == 6, f"{cur} 应有 6 个货币对"
            assert len(set(m.codes())) == 6, f"{cur} 货币对代码重复"
            for code, p in m.pairs.items():
                base_cur = code[:3]
                assert base_cur != cur, f"{cur} 账户不该出现 {code} 这种同币对"
                assert code.endswith(cur), f"{code} 应以 {cur} 结尾"
                assert p.display == base_cur + "/" + cur, f"{code} 显示名错误"
                expect = rate(base_cur, cur)
                assert abs(p.base - expect) < 1e-9, f"{code} 基准价 {p.base} 应为 {expect}"
                assert p.dec == price_decimals(expect), f"{code} 小数位错误"
                assert p.spread > 0, f"{code} 点差应为正"
                assert p.bid < p.ask, f"{code} 买价应低于卖价"
    check("S18 各货币的货币对", s18)

    # S19 账户货币存档往返
    def s19():
        a = Account(3000, "USD")
        m = Market("USD")
        a.open(m, "EURUSD", 1, 1, 100)
        state = build_state(a, m, {"speed": 1})
        assert state["account"]["currency"] == "USD", "存档未记录货币"
        acc, mkt, _ = restore_state(state)
        assert acc.currency == "USD", "读档后货币丢失"
        assert mkt.currency == "USD", "读档后行情货币不对"
        assert all(c.endswith("USD") for c in mkt.codes()), "读档后货币对未跟随货币"
        assert acc.positions[0].pair == "EURUSD", "持仓货币对丢失"
        # 金额格式化跟随账户货币
        set_account_currency("USD")
        assert money(1234) == "1,234 USD", money(1234)
        assert money(0.4) == "0.40 USD", money(0.4)
        assert signed_money(-50) == "-50 USD", signed_money(-50)
        set_account_currency("JPY")
        assert money(300000) == "300,000 円", money(300000)
    check("S19 账户货币存档", s19)

    # S20 价格小数位
    def s20():
        assert fmt_price(1.0874, 5) == "1.08740", fmt_price(1.0874, 5)
        assert fmt_price(1.0874, 3) == "1.087", fmt_price(1.0874, 3)
        usd = Market("USD")
        assert usd["EURUSD"].dec == 5, usd["EURUSD"].dec
        assert usd["JPYUSD"].dec == 7, usd["JPYUSD"].dec
        txt = fmt_price(usd["EURUSD"].price, usd["EURUSD"].dec)
        assert len(txt.split(".")[1]) == 5, txt
        jpy = Market("JPY")
        assert jpy["USDJPY"].dec == 3, jpy["USDJPY"].dec
    check("S20 价格小数位", s20)

    # S21 主题配色
    def s21():
        for key, value in THEME.items():
            assert re.fullmatch(r"#[0-9a-fA-F]{6}", value), f"{key}={value} 不是 #rrggbb"
        assert contrast_ratio(TEXT, BG) >= 7.0, "正文对比度不足"
        assert contrast_ratio(TEXT_DIM, PANEL) >= 3.0, "次要文字对比度不足"
        assert contrast_ratio(TEXT, PANEL) >= 7.0, "面板上的正文对比度不足"
        ur, ug, ub = hex2rgb(UP)
        dr, dg, db = hex2rgb(DOWN)
        assert ur > ub and ur > ug, "涨色应偏红"
        assert db > dr and db > dg, "跌色应偏蓝"
        assert UP != ACCENT and DOWN != ACCENT, "涨跌色不能和高亮色混淆"
        assert luminance(BG) < 0.10, "背景应足够暗"
        assert luminance(ACCENT) > 0.45, "高亮色应足够亮"
    check("S21 主题配色", s21)

    for name, ok, msg in results:
        print(("PASS" if ok else "FAIL"), name, ("" if ok else "-> " + msg))
    fails = [r for r in results if not r[1]]
    print("")
    print(f"{len(results) - len(fails)}/{len(results)} passed")
    return 0 if not fails else 1


# ============================================================================
# ⑦ 入口
# ============================================================================

def _excepthook(exc_type, exc_value, exc_tb):
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(now_str() + "\n" + text + "\n")
    except Exception:
        pass
    try:
        from tkinter import messagebox
        messagebox.showerror("程序出错", text[-1500:])
    except Exception:
        sys.stderr.write(text)


def _log_start(text: str):
    """启动日志：写不进也不影响运行，用来排查「双击没反应」。"""
    try:
        if os.path.exists(START_LOG) and os.path.getsize(START_LOG) > 200_000:
            with open(START_LOG, "r", encoding="utf-8", errors="replace") as fh:
                tail = fh.read()[-50_000:]
            with open(START_LOG, "w", encoding="utf-8") as fh:
                fh.write(tail)
        with open(START_LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{now_str()} {text}\n")
    except Exception:
        pass


def main(argv) -> int:
    sys.excepthook = _excepthook
    _log_start(f"启动 frozen={FROZEN} exe={sys.executable} cwd={os.getcwd()} argv={argv}")
    try:
        return _main(argv)
    except Exception:
        text = traceback.format_exc()
        _log_start("启动失败\n" + text)
        try:
            from tkinter import messagebox
            messagebox.showerror(
                "FX久留美 启动失败",
                text[-1200:] + "\n\n详细信息已写入程序目录的「启动日志.txt」")
        except Exception:
            pass
        return 1


def _main(argv) -> int:
    if "--selftest" in argv:
        return run_selftest()
    enable_dpi_awareness()
    if "--smoke" in argv:
        return run_smoke()
    run_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
