/**
 * FX久留美 · 交易终端（移动版）引擎
 * 纯逻辑，不碰 DOM，方便直接跑测试。
 * 规则与桌面版 fx_terminal.py 保持一致：杠杆、点差、保证金、维持率、强平。
 */

const SAVE_VERSION = 1;
const LOT_UNIT = 10000;
const MAX_LOTS = 100;
const LEVERAGES = [10, 20, 50, 100, 200, 300, 400, 500];
const LIQ_RATIO = 0.5;          // 维持率低于 50% 触发强平
const SPEEDS = { 1: 1, 2: 2, 3: 5 };
const SPEED_LABELS = { 1: "1x", 2: "2x", 3: "5x" };
const TICK_MS = 100;            // 逻辑 tick 间隔
const PRICE_FRAMES = 6;         // 每 6 帧推进一次价格
const MOMENTUM = 0.62;
const MEAN_REV = 0.004;
const MAX_RECORDS = 500;
const CHART_LEN = 600;
const SPARK_LEN = 120;
const CANDLE_STEPS = 6;
const CANDLE_MAX = 240;
const CANDLE_VISIBLE = 90;
const MA_PERIOD = 5;
const DEFAULT_BALANCE = 300000;

const CURRENCY_ORDER = ["USD", "EUR", "GBP", "AUD", "CHF", "CAD", "JPY"];
const UNITS_PER_USD = { USD: 1.0, JPY: 150.0, EUR: 0.92, GBP: 0.79, AUD: 1.52, CHF: 0.88, CAD: 1.36 };
const CUR_NAMES = { JPY: "日元", USD: "美元", EUR: "欧元", GBP: "英镑", AUD: "澳元", CHF: "瑞郎", CAD: "加元" };
const CUR_VOL = { USD: 0.00013, EUR: 0.00014, GBP: 0.00017, AUD: 0.00015, CHF: 0.00014, CAD: 0.00014, JPY: 0.00014 };
const DEFAULT_BALANCE_BY_CUR = { JPY: 300000, USD: 3000, EUR: 3000, GBP: 2500, AUD: 4500, CHF: 2700, CAD: 4000 };

const DISCLAIMER_TITLE = "使用前须知";
const DISCLAIMER_LINES = [
  "本程序是单机模拟游戏，所有行情由随机数生成，与任何真实外汇市场无关；价格、盈亏、强平结果都不反映真实行情。",
  "本程序不构成任何投资建议，不能作为真实交易决策的依据。据此进行实盘操作产生的任何后果，由使用者自行承担。",
  "程序按「现状」提供，对运行中断、数据丢失、计算误差不作任何明示或默示担保。",
  "存档保存在浏览器的 localStorage 里，清除浏览器数据会一并清掉，建议定期手动备份。",
  "角色形象与素材版权归 ©でむにゃん・炭酸だいすき／KADOKAWA／「FX戦士くるみちゃん」製作委員会 所有，本程序仅供个人学习与非商业用途。",
  "若你不同意以上条款，请不要继续使用本程序。",
];

const PALETTE = {
  bg: "#150f18", panel: "#1f1622", panel2: "#291c2b", border: "#432e42",
  text: "#f9eff6", textDim: "#b9a3b6",
  up: "#ff5470", down: "#56a8ff", warn: "#f3c64f", danger: "#ff3355",
  accent: "#ff9ecb", accentDim: "#c96b96", green: "#7ad7a0",
  grid: "#382838", gridStrong: "#4d374c",
};

/* ---------------------------------------------------------------- 基础工具 */

let rand = Math.random;
/** 测试用：替换随机源，便于复现。 */
function setRandom(fn) { rand = fn || Math.random; }

/** Box–Muller 标准正态。 */
function gauss() {
  let u = 0, v = 0;
  while (u === 0) u = rand();
  while (v === 0) v = rand();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

function clamp(x, lo, hi) { return Math.min(hi, Math.max(lo, x)); }

/** 1 单位 base 货币值多少 quote（经美元中转，保证两两换算自洽）。 */
function rate(base, quote) {
  return UNITS_PER_USD[quote] / UNITS_PER_USD[base];
}

/** 价格显示几位小数：>=100 三位，>=1 五位，再小七位。 */
function priceDecimals(price) {
  if (price >= 100) return 3;
  if (price >= 1) return 5;
  return 7;
}

function fmtPrice(x, dec) {
  return Number(x).toFixed(dec);
}

function fmtMoney(x) {
  return Number(x).toLocaleString("zh-CN", { maximumFractionDigits: 0 });
}

function signedMoney(x) {
  const v = Math.round(x);
  return (v > 0 ? "+" : v < 0 ? "-" : "") + Math.abs(v).toLocaleString("zh-CN");
}

function pctText(p) {
  return (p > 0 ? "+" : p < 0 ? "" : "+") + p.toFixed(2) + "%";
}

function sideText(side) { return side > 0 ? "买入" : "卖出"; }

/** 红涨蓝跌；持平用正文色。 */
function trendColor(pct) {
  if (pct > 0) return PALETTE.up;
  if (pct < 0) return PALETTE.down;
  return PALETTE.text;
}

function nowStr(d = new Date()) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

/* ------------------------------------------------------------------ 行情 */

class MarketPair {
  constructor(code, display, base, vol, spread, dec) {
    this.code = code;
    this.display = display;
    this.base = base;
    this.vol = vol;
    this.spread = spread;
    this.dec = dec;
    this.price = base;
    this.startPrice = base;
    this.momentum = 0;
    this.history = [base];
    this.candles = [];
    this.curCandle = null;
  }

  get bid() { return roundTo(this.price - this.spread / 2, this.dec); }
  get ask() { return roundTo(this.price + this.spread / 2, this.dec); }

  get changePct() {
    if (this.startPrice <= 0) return 0;
    return (this.price - this.startPrice) / this.startPrice * 100;
  }

  /** 平仓成交价：多头用买价，空头用卖价。 */
  closePrice(side) { return side > 0 ? this.bid : this.ask; }

  stepOnce() {
    const drift = gauss() * this.vol;
    const pull = this.price > 0 ? MEAN_REV * Math.log(this.base / this.price) : 0;
    this.momentum = MOMENTUM * this.momentum + drift + pull;
    this.price *= Math.exp(this.momentum);
    const lo = this.base * 0.5, hi = this.base * 2.0;
    if (this.price < lo) { this.price = lo; this.momentum = 0; }
    else if (this.price > hi) { this.price = hi; this.momentum = 0; }
    return this.price;
  }

  recordCandle(price) {
    const cur = this.curCandle;
    if (!cur) { this.curCandle = [price, price, price, price, 1]; return; }
    cur[1] = Math.max(cur[1], price);
    cur[2] = Math.min(cur[2], price);
    cur[3] = price;
    cur[4] += 1;
    if (cur[4] >= CANDLE_STEPS) {
      this.candles.push([cur[0], cur[1], cur[2], cur[3]]);
      if (this.candles.length > CANDLE_MAX) this.candles.shift();
      this.curCandle = null;
    }
  }

  rebuildCandles() {
    this.candles = [];
    this.curCandle = null;
    for (const v of this.history) this.recordCandle(v);
  }

  /** 已完成的 K 线 + 正在走的那根。 */
  visibleCandles() {
    const out = this.candles.slice();
    if (this.curCandle) out.push([this.curCandle[0], this.curCandle[1], this.curCandle[2], this.curCandle[3]]);
    return out;
  }

  tick(steps = 1) {
    for (let i = 0; i < steps; i++) {
      const price = this.stepOnce();
      this.history.push(price);
      if (this.history.length > CHART_LEN) this.history.shift();
      this.recordCandle(price);
    }
  }

  resetStart() { this.startPrice = this.price; }

  /** 用一段随机游走把历史填满，打开时迷你图不会几乎是空的。 */
  prefill(n = CANDLE_VISIBLE * CANDLE_STEPS) {
    const savedMomentum = this.momentum;
    const start = this.price;
    const back = [start];
    for (let i = 0; i < Math.max(0, n - 1); i++) back.push(this.stepOnce());
    back.reverse();
    this.price = start;
    this.momentum = savedMomentum;
    this.history = back.slice(-CHART_LEN);
    this.candles = [];
    this.curCandle = null;
    for (const v of back) this.recordCandle(v);
    this.startPrice = back[0];
  }
}

function roundTo(x, dec) { return Number(x.toFixed(dec)); }

class Market {
  constructor(currency = "JPY") {
    this.currency = UNITS_PER_USD[currency] ? currency : "JPY";
    this.pairs = {};
    for (const baseCur of CURRENCY_ORDER) {
      if (baseCur === this.currency) continue;
      const code = baseCur + this.currency;
      const display = baseCur + "/" + this.currency;
      const price = rate(baseCur, this.currency);
      const dec = priceDecimals(price);
      const spread = roundTo(Math.pow(10, -dec) * 4, dec);
      this.pairs[code] = new MarketPair(code, display, price, CUR_VOL[baseCur], spread, dec);
    }
    for (const p of Object.values(this.pairs)) p.prefill();
  }

  codes() { return Object.keys(this.pairs); }
  has(code) { return Object.prototype.hasOwnProperty.call(this.pairs, code); }
  get(code) { return this.pairs[code]; }
  tick(steps = 1) { for (const p of Object.values(this.pairs)) p.tick(steps); }
  resetStart() { for (const p of Object.values(this.pairs)) p.resetStart(); }
}

/* ------------------------------------------------------------------ 账户 */

class InsufficientMargin extends Error {}

class Account {
  constructor(initialBalance = DEFAULT_BALANCE, currency = "JPY") {
    this.initialBalance = Number(initialBalance);
    this.balance = Number(initialBalance);
    this.currency = UNITS_PER_USD[currency] ? currency : "JPY";
    this.positions = [];
    this.records = [];
    this.nextPid = 1;
  }

  markPrice(market, pos) { return market.get(pos.pair).closePrice(pos.side); }

  positionPnl(market, pos) {
    return (this.markPrice(market, pos) - pos.openPrice) * LOT_UNIT * pos.lots * pos.side;
  }

  floatPnl(market) { return this.positions.reduce((s, p) => s + this.positionPnl(market, p), 0); }
  equity(market) { return this.balance + this.floatPnl(market); }
  usedMargin() { return this.positions.reduce((s, p) => s + p.margin, 0); }
  freeMargin(market) { return this.equity(market) - this.usedMargin(); }

  maintenance(market) {
    const used = this.usedMargin();
    if (used <= 0) return null;
    return this.equity(market) / used * 100;
  }

  positionsOf(pair) { return this.positions.filter((p) => p.pair === pair); }

  avgOpenPrice(pair) {
    const ps = this.positionsOf(pair);
    if (!ps.length) return null;
    const total = ps.reduce((s, p) => s + p.lots, 0);
    if (total <= 0) return null;
    return ps.reduce((s, p) => s + p.openPrice * p.lots, 0) / total;
  }

  marginFor(market, pair, side, lots, leverage) {
    const p = market.get(pair);
    const price = side > 0 ? p.ask : p.bid;
    return lots * LOT_UNIT * price / leverage;
  }

  maxLots(market, pair, leverage) {
    const unitCost = market.get(pair).ask * LOT_UNIT / leverage;
    if (unitCost <= 0) return 0;
    return Math.max(0, Math.min(MAX_LOTS, Math.floor(this.freeMargin(market) / unitCost)));
  }

  open(market, pair, side, lots, leverage) {
    if (side !== 1 && side !== -1) throw new Error("方向非法");
    if (!LEVERAGES.includes(leverage)) throw new Error("杠杆非法");
    if (!(Number.isInteger(lots) && lots >= 1 && lots <= MAX_LOTS)) throw new Error("手数必须为 1–100 的整数");
    if (!market.has(pair)) throw new Error("货币对非法");
    const p = market.get(pair);
    const price = side > 0 ? p.ask : p.bid;
    const margin = lots * LOT_UNIT * price / leverage;
    if (margin > this.freeMargin(market) + 1e-6) {
      throw new InsufficientMargin(`可用保证金不足，最多可开 ${this.maxLots(market, pair, leverage)} 手`);
    }
    const pos = {
      pid: this.nextPid++, pair, side, lots: Math.trunc(lots), leverage: Math.trunc(leverage),
      openPrice: price, margin, openTime: nowStr(),
    };
    this.positions.push(pos);
    return pos;
  }

  close(market, pos, reason = "手动") {
    const idx = this.positions.indexOf(pos);
    if (idx < 0) throw new Error("持仓不存在");
    const cp = this.markPrice(market, pos);
    const pnl = (cp - pos.openPrice) * LOT_UNIT * pos.lots * pos.side;
    this.balance += pnl;
    this.positions.splice(idx, 1);
    const rec = {
      pair: pos.pair, side: pos.side, lots: pos.lots, leverage: pos.leverage,
      openPrice: pos.openPrice, closePrice: cp, pnl, reason, closeTime: nowStr(),
    };
    this.records.push(rec);
    this.trimRecords();
    return rec;
  }

  closeAll(market, reason = "手动") {
    return this.positions.slice().map((p) => this.close(market, p, reason));
  }

  trimRecords() {
    if (this.records.length > MAX_RECORDS) this.records.splice(0, this.records.length - MAX_RECORDS);
  }

  /** 维持率跌破 50% 时，优先平掉浮亏最多的仓位。 */
  checkLiquidation(market) {
    const closed = [];
    while (this.positions.length) {
      const ratio = this.maintenance(market);
      if (ratio === null || ratio > LIQ_RATIO * 100) break;
      const worst = this.positions.reduce((a, b) =>
        this.positionPnl(market, a) <= this.positionPnl(market, b) ? a : b);
      closed.push(this.close(market, worst, "强制平仓"));
    }
    if (closed.length && !this.positions.length && this.equity(market) <= 0) this.balance = 0;
    return closed;
  }

  /** 新开一笔时的估算爆仓价（中间价口径），解不出返回 null。 */
  liquidationPrice(market, pair, side, lots, leverage) {
    const p = market.get(pair);
    const price = side > 0 ? p.ask : p.bid;
    const margin = lots * LOT_UNIT * price / leverage;
    const used = this.usedMargin() + margin;
    const others = this.floatPnl(market);
    const unit = LOT_UNIT * lots;
    const target = LIQ_RATIO * used;
    const diff = (target - this.balance - others) / (unit * side);
    const mid = price + diff + (p.spread / 2) * side;
    return validLiq(mid, price, side);
  }

  positionLiquidationPrice(market, pos) {
    const p = market.get(pos.pair);
    const unit = LOT_UNIT * pos.lots;
    const others = this.floatPnl(market) - this.positionPnl(market, pos);
    const used = this.usedMargin();
    const target = LIQ_RATIO * used;
    const diff = (target - this.balance - others) / (unit * pos.side);
    const mid = pos.openPrice + diff + (p.spread / 2) * pos.side;
    return validLiq(mid, pos.openPrice, pos.side);
  }
}

function validLiq(mid, ref, side) {
  if (!Number.isFinite(mid) || mid <= 0) return null;
  if (side > 0 && mid >= ref) return null;
  if (side < 0 && mid <= ref) return null;
  return mid;
}

/* -------------------------------------------------------------- 存档（序列化） */

function buildState(account, market, settings) {
  return {
    version: SAVE_VERSION,
    savedAt: nowStr(),
    account: {
      initialBalance: account.initialBalance,
      balance: account.balance,
      currency: account.currency,
      nextPid: account.nextPid,
      positions: account.positions.map((p) => ({ ...p })),
      records: account.records.slice(),
    },
    market: {
      currency: market.currency,
      pairs: market.codes().map((code) => {
        const p = market.get(code);
        return {
          code, display: p.display, base: p.base, vol: p.vol, spread: p.spread, dec: p.dec,
          price: p.price, startPrice: p.startPrice, momentum: p.momentum,
          history: p.history.slice(-SPARK_LEN * 2),
        };
      }),
    },
    settings: { ...settings },
  };
}

/** 返回 { account, market, settings }。 */
function restoreState(state) {
  if (!state || state.version !== SAVE_VERSION) throw new Error("存档版本不匹配");
  const m = state.market;
  const market = new Market(m.currency);
  const acc = new Account(state.account.initialBalance, state.account.currency);
  acc.balance = state.account.balance;
  acc.nextPid = state.account.nextPid || 1;
  acc.positions = (state.account.positions || []).map((p) => ({ ...p }));
  acc.records = state.account.records || [];

  for (const saved of m.pairs) {
    const p = market.pairs[saved.code];
    if (!p) continue;
    p.price = saved.price;
    p.startPrice = saved.startPrice;
    p.momentum = saved.momentum;
    p.history = saved.history.slice();
    p.rebuildCandles();
  }
  return { account: acc, market, settings: { ...state.settings } };
}

window.FXEngine = {
  SAVE_VERSION, LOT_UNIT, MAX_LOTS, LEVERAGES, LIQ_RATIO, SPEEDS, SPEED_LABELS, TICK_MS, PRICE_FRAMES, MOMENTUM, MEAN_REV, MAX_RECORDS, CHART_LEN, SPARK_LEN, CANDLE_STEPS, CANDLE_MAX, CANDLE_VISIBLE, MA_PERIOD, DEFAULT_BALANCE, CURRENCY_ORDER, UNITS_PER_USD, CUR_NAMES, CUR_VOL, DEFAULT_BALANCE_BY_CUR, DISCLAIMER_TITLE, DISCLAIMER_LINES, PALETTE, setRandom, clamp, rate, priceDecimals, fmtPrice, fmtMoney, signedMoney, pctText, sideText, trendColor, nowStr, MarketPair, Market, InsufficientMargin, Account, buildState, restoreState,
};
