/**
 * FX久留美 · 交易终端（移动版）界面层
 */

const SAVE_KEY = "fxkurumi.save";
const BAK_KEY = "fxkurumi.save.bak";
const SET_KEY = "fxkurumi.settings";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const DEFAULT_SETTINGS = {
  speed: 1, paused: false, disclaimerAgreed: false,
  view: "market", pair: null, side: 1, leverage: 100, lots: 1,
};

/* ------------------------------------------------------------ 存档读写 */

function readJSON(key) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch (e) {
    return null;
  }
}

function writeJSON(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch (e) {
    return false;
  }
}

let settings = { ...DEFAULT_SETTINGS, ...(readJSON(SET_KEY) || {}) };

let account;
let market;
try {
  const saved = readJSON(SAVE_KEY) || readJSON(BAK_KEY);
  if (saved) {
    const restored = restoreState(saved);
    account = restored.account;
    market = restored.market;
    settings = { ...settings, ...(restored.settings || {}) };
  }
} catch (e) {
  console.warn("存档读取失败，重新开始", e);
}

if (!account) {
  account = new Account(DEFAULT_BALANCE_BY_CUR[settings.currency || "JPY"] || 300000, "JPY");
  market = new Market(account.currency);
}
if (!settings.pair || !market.has(settings.pair)) settings.pair = market.codes()[0];

const ui = {
  paused: !!settings.paused,
  speed: settings.speed || 1,
  tradeLocked: false,
  frames: 0,
};

/* ------------------------------------------------------------ 小工具 */

let toastTimer = null;
function toast(text, ms = 2200) {
  const el = $("#toast");
  el.textContent = text;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), ms);
}

function unitLabel() { return CUR_NAMES[account.currency] === "日元" ? "円" : account.currency; }
function moneyText(x) { return `${fmtMoney(x)} ${unitLabel()}`; }

function saveNow(quiet = true) {
  const state = buildState(account, market, {
    speed: ui.speed, paused: ui.paused, disclaimerAgreed: settings.disclaimerAgreed,
    view: currentView, pair: settings.pair, side: settings.side,
    leverage: settings.leverage, lots: settings.lots, currency: account.currency,
  });
  const prev = readJSON(SAVE_KEY);
  if (prev) writeJSON(BAK_KEY, prev);
  const ok = writeJSON(SAVE_KEY, state);
  if (!ok && !quiet) toast("存档失败：浏览器不允许写入本地存储");
  return ok;
}

function saveSettings() {
  settings.speed = ui.speed;
  settings.paused = ui.paused;
  settings.view = currentView;
  writeJSON(SET_KEY, settings);
}

/* ------------------------------------------------------------ 视图切换 */

let currentView = settings.view || "market";

const VIEWS = {
  market: "#viewMarket",
  detail: "#viewDetail",
  account: "#viewAccount",
  positions: "#viewPositions",
  records: "#viewRecords",
};

function showView(name) {
  currentView = name;
  for (const [key, sel] of Object.entries(VIEWS)) {
    $(sel).classList.toggle("hidden", key !== name);
  }
  $("#bottomNav").classList.toggle("hidden", name === "detail");
  $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  saveSettings();
  renderAll();
}

/* ------------------------------------------------------------ 行情卡片 */

function sparkPath(points, w, h) {
  if (points.length < 2) return "";
  let lo = Math.min(...points), hi = Math.max(...points);
  if (hi - lo < 1e-9) { hi = lo + 1e-9; }
  const step = w / (points.length - 1);
  return points.map((v, i) => {
    const x = i * step;
    const y = h - ((v - lo) / (hi - lo)) * h;
    return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
}

function drawSpark(canvas, pair) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  if (canvas.width !== Math.round(w * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const pts = pair.history.slice(-60);
  ctx.strokeStyle = trendColor(pair.changePct);
  ctx.lineWidth = 1.6;
  ctx.lineJoin = "round";
  ctx.stroke(new Path2D(sparkPath(pts, w, h - 4)));
}

function buildCards() {
  const wrap = $("#cards");
  wrap.innerHTML = "";
  for (const code of market.codes()) {
    const p = market.get(code);
    const card = document.createElement("div");
    card.className = "card";
    card.dataset.pair = code;
    card.innerHTML = `
      <div class="card-name">${p.display}</div>
      <div class="card-price"></div>
      <div class="card-quote"><span class="card-bid"></span><span class="card-ask"></span></div>
      <canvas class="card-spark"></canvas>
      <div class="card-pct"></div>`;
    card.addEventListener("click", () => openDetail(code));
    wrap.appendChild(card);
  }
}

function renderCards() {
  for (const card of $$(".card")) {
    const p = market.get(card.dataset.pair);
    card.querySelector(".card-price").textContent = fmtPrice(p.price, p.dec);
    card.querySelector(".card-price").style.color = trendColor(p.changePct);
    card.querySelector(".card-bid").textContent = "买 " + fmtPrice(p.bid, p.dec);
    card.querySelector(".card-ask").textContent = "卖 " + fmtPrice(p.ask, p.dec);
    const pct = card.querySelector(".card-pct");
    pct.textContent = pctText(p.changePct);
    pct.style.color = trendColor(p.changePct);
    drawSpark(card.querySelector(".card-spark"), p);
  }
}

/* ------------------------------------------------------------ 详情页 */

function openDetail(code) {
  settings.pair = code;
  showView("detail");
}

function currentPair() { return market.get(settings.pair); }

function drawChart() {
  const canvas = $("#chart");
  const p = currentPair();
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  if (canvas.width !== Math.round(w * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const padL = 6, padR = 62, padT = 12, padB = 16;
  const iw = w - padL - padR, ih = h - padT - padB;

  const candles = p.visibleCandles().slice(-CANDLE_VISIBLE);
  if (!candles.length) return;

  let lo = Math.min(...candles.map((c) => c[2]));
  let hi = Math.max(...candles.map((c) => c[1]));
  const pad = (hi - lo) * 0.08 || p.base * 0.001;
  lo -= pad; hi += pad;

  const liqs = account.positionsOf(p.code)
    .map((pos) => account.positionLiquidationPrice(market, pos))
    .filter((v) => v !== null && v > lo && v < hi);
  for (const v of liqs) { lo = Math.min(lo, v * 0.998); hi = Math.max(hi, v * 1.002); }
  const avg = account.avgOpenPrice(p.code);

  const yOf = (v) => padT + ih - ((v - lo) / (hi - lo)) * ih;
  const stepX = iw / Math.max(candles.length, 1);
  const bw = Math.max(2, stepX * 0.62);

  // 网格 + 价格刻度
  ctx.font = "10px ui-monospace, Consolas, monospace";
  ctx.textBaseline = "middle";
  for (let i = 0; i <= 4; i++) {
    const v = lo + (hi - lo) * (i / 4);
    const y = yOf(v);
    ctx.strokeStyle = PALETTE.grid;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + iw, y); ctx.stroke();
    ctx.fillStyle = PALETTE.textDim;
    ctx.fillText(fmtPrice(v, p.dec), padL + iw + 6, y);
  }

  // K 线
  candles.forEach((c, i) => {
    const [o, hh, ll, cl] = c;
    const x = padL + stepX * i + stepX / 2;
    const up = cl >= o;
    ctx.strokeStyle = up ? PALETTE.up : PALETTE.down;
    ctx.fillStyle = up ? PALETTE.up : PALETTE.down;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, yOf(hh)); ctx.lineTo(x, yOf(ll)); ctx.stroke();
    const y1 = yOf(Math.max(o, cl)), y2 = yOf(Math.min(o, cl));
    ctx.fillRect(x - bw / 2, y1, bw, Math.max(1.5, y2 - y1));
  });

  // MA
  if (candles.length >= MA_PERIOD) {
    ctx.strokeStyle = PALETTE.warn;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    for (let i = MA_PERIOD - 1; i < candles.length; i++) {
      let sum = 0;
      for (let k = 0; k < MA_PERIOD; k++) sum += candles[i - k][3];
      const x = padL + stepX * i + stepX / 2;
      const y = yOf(sum / MA_PERIOD);
      i === MA_PERIOD - 1 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    }
    ctx.stroke();
    ctx.fillStyle = PALETTE.warn;
    ctx.fillText("MA5", padL + iw - 26, padT + 4);
  }

  // 均价线（先画虚线，标签最后画，免得盖住现价）
  if (avg !== null) {
    const ay = yOf(avg);
    ctx.strokeStyle = PALETTE.accent;
    ctx.setLineDash([4, 3]);
    ctx.beginPath(); ctx.moveTo(padL, ay); ctx.lineTo(padL + iw, ay); ctx.stroke();
    ctx.setLineDash([]);
  }

  // 爆仓线
  const labelYs = [];
  for (const v of liqs) {
    const y = yOf(v);
    ctx.strokeStyle = PALETTE.danger;
    ctx.setLineDash([6, 4]);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + iw, y); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = PALETTE.danger;
    ctx.fillText("爆仓", padL + iw + 6, y);
    labelYs.push(y);
  }

  // 当前价
  const y = yOf(p.price);
  ctx.strokeStyle = PALETTE.gridStrong;
  ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + iw, y); ctx.stroke();
  ctx.fillStyle = trendColor(p.changePct);
  ctx.fillText(fmtPrice(p.price, p.dec), padL + iw + 6, y);
  labelYs.push(y);

  // 均价标签：躲开现价/爆仓，避免文字压在一起
  if (avg !== null) {
    ctx.fillStyle = PALETTE.accent;
    let ty = yOf(avg);
    for (let k = 0; k < 5 && labelYs.some((o) => Math.abs(o - ty) < 15); k++) ty -= 15;
    ctx.fillText("均价", padL + iw + 6, Math.max(padT + 10, ty));
  }
}

function renderDetail() {
  const p = currentPair();
  $("#detailPair").textContent = p.display;
  $("#detailBid").textContent = "买 " + fmtPrice(p.bid, p.dec);
  $("#detailAsk").textContent = "卖 " + fmtPrice(p.ask, p.dec);
  const pct = $("#detailPct");
  pct.textContent = pctText(p.changePct);
  pct.style.color = trendColor(p.changePct);
  drawChart();
  renderDetailPositions();
  renderOrder();
}

function renderDetailPositions() {
  const wrap = $("#detailPositions");
  const list = account.positionsOf(settings.pair);
  wrap.innerHTML = "";
  if (!list.length) {
    wrap.innerHTML = `<div class="row-empty">该货币对暂无持仓，去开一单试试</div>`;
    return;
  }
  for (const pos of list) {
    const pnl = account.positionPnl(market, pos);
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `
      <div class="row-main">
        <span class="pair">${sideText(pos.side)} ${pos.lots} 手</span>
        <span style="color:var(--dim)">${pos.leverage}x</span>
        <span class="pnl" style="color:${trendColor(pnl)}">${signedMoney(pnl)} ${unitLabel()}</span>
      </div>
      <div class="row-sub">开仓 ${fmtPrice(pos.openPrice, market.get(pos.pair).dec)} · 现价 ${fmtPrice(market.get(pos.pair).closePrice(pos.side), market.get(pos.pair).dec)}</div>
      <button class="close-btn">平仓</button>`;
    row.querySelector(".close-btn").addEventListener("click", () => {
      account.close(market, pos, "手动");
      saveNow();
      toast("已平仓");
      renderAll();
    });
    wrap.appendChild(row);
  }
}

/* ------------------------------------------------------------ 下单面板 */

function buildLevers() {
  const wrap = $("#levers");
  wrap.innerHTML = "";
  for (const lev of LEVERAGES) {
    const b = document.createElement("button");
    b.className = "lever";
    b.dataset.lev = lev;
    b.textContent = lev + "x";
    b.addEventListener("click", () => { settings.leverage = lev; renderOrder(); });
    wrap.appendChild(b);
  }
  $$(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => { settings.side = Number(btn.dataset.side); renderOrder(); });
  });
}

function renderOrder() {
  const p = currentPair();
  $$(".seg-btn").forEach((b) => b.classList.toggle("active", Number(b.dataset.side) === settings.side));
  $$(".lever").forEach((b) => b.classList.toggle("active", Number(b.dataset.lev) === settings.leverage));
  $("#lotValue").textContent = settings.lots;

  const lots = settings.lots;
  const lev = settings.leverage;
  const price = settings.side > 0 ? p.ask : p.bid;
  const notional = lots * LOT_UNIT * price;
  const margin = notional / lev;
  const spreadCost = lots * LOT_UNIT * p.spread;
  const liq = account.liquidationPrice(market, p.code, settings.side, lots, lev);

  $("#pvNotional").textContent = moneyText(notional);
  $("#pvMargin").textContent = moneyText(margin);
  $("#pvSpread").textContent = moneyText(spreadCost);
  $("#pvLiq").textContent = liq === null ? "—" : fmtPrice(liq, p.dec);

  const btn = $("#btnOrder");
  btn.textContent = `${sideText(settings.side)}开仓`;
  btn.className = "trade-btn " + (settings.side > 0 ? "buy" : "sell");
}

function placeOrder() {
  if (ui.tradeLocked) { toast("已强制平仓，请先点「重新开始」"); return; }
  const p = currentPair();
  try {
    account.open(market, p.code, settings.side, settings.lots, settings.leverage);
    saveNow();
    toast(`${sideText(settings.side)} ${settings.lots} 手 ${p.display} 已开仓`);
    renderAll();
  } catch (e) {
    toast(e.message || "下单失败");
  }
}

/* ------------------------------------------------------------ 账户 / 持仓 / 记录 */

function renderAccount() {
  const float = account.floatPnl(market);
  const equity = account.equity(market);
  const used = account.usedMargin();
  const free = account.freeMargin(market);
  const ratio = account.maintenance(market);
  const cells = [
    ["余额", moneyText(account.balance), PALETTE.text],
    ["初始资金", moneyText(account.initialBalance), PALETTE.text],
    ["浮动盈亏", `${signedMoney(float)} ${unitLabel()}`, trendColor(float)],
    ["净值", moneyText(equity), trendColor(equity - account.initialBalance)],
    ["已用保证金", moneyText(used), PALETTE.text],
    ["可用保证金", moneyText(free), PALETTE.text],
    ["维持率", ratio === null ? "—" : ratio.toFixed(1) + "%", ratio === null ? PALETTE.text : ratioColor(ratio)],
    ["持仓 / 记录", `${account.positions.length} / ${account.records.length}`, PALETTE.text],
  ];
  const wrap = $("#accountGrid");
  wrap.innerHTML = cells.map(([k, v, c]) =>
    `<div class="cell"><div class="cell-k">${k}</div><div class="cell-v" style="color:${c}">${v}</div></div>`).join("");
}

function ratioColor(ratio) {
  if (ratio > 200) return PALETTE.text;
  if (ratio > 100) return PALETTE.warn;
  return PALETTE.danger;
}

function renderPositions() {
  const wrap = $("#positions");
  $("#posCount").textContent = `持仓 ${account.positions.length}`;
  if (!account.positions.length) {
    wrap.innerHTML = `<div class="row-empty">还没有持仓</div>`;
    return;
  }
  wrap.innerHTML = "";
  for (const pos of account.positions) {
    const p = market.get(pos.pair);
    const pnl = account.positionPnl(market, pos);
    const liq = account.positionLiquidationPrice(market, pos);
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `
      <div class="row-main">
        <span class="pair">${p.display}</span>
        <span style="color:${pos.side > 0 ? "var(--up)" : "var(--down)"}">${sideText(pos.side)} ${pos.lots} 手</span>
        <span style="color:var(--dim)">${pos.leverage}x</span>
        <span class="pnl" style="color:${trendColor(pnl)}">${signedMoney(pnl)}</span>
      </div>
      <div class="row-sub">
        <span>开仓 ${fmtPrice(pos.openPrice, p.dec)}</span>
        <span>现价 ${fmtPrice(p.closePrice(pos.side), p.dec)}</span>
        <span>保证金 ${fmtMoney(pos.margin)}</span>
        <span>爆仓 ${liq === null ? "—" : fmtPrice(liq, p.dec)}</span>
      </div>
      <button class="close-btn">平仓</button>`;
    row.querySelector(".close-btn").addEventListener("click", () => {
      account.close(market, pos, "手动");
      saveNow();
      toast("已平仓");
      renderAll();
    });
    wrap.appendChild(row);
  }
}

function renderRecords() {
  const wrap = $("#records");
  $("#recCount").textContent = `交易记录 ${account.records.length}`;
  if (!account.records.length) {
    wrap.innerHTML = `<div class="row-empty">还没有平仓记录</div>`;
    return;
  }
  wrap.innerHTML = "";
  for (const rec of account.records.slice().reverse()) {
    const row = document.createElement("div");
    row.className = "row";
    const color = rec.pnl >= 0 ? PALETTE.up : PALETTE.down;
    row.innerHTML = `
      <div class="row-main">
        <span class="pair">${rec.pair}</span>
        <span style="color:${rec.side > 0 ? "var(--up)" : "var(--down)"}">${sideText(rec.side)} ${rec.lots} 手</span>
        <span style="color:var(--dim)">${rec.leverage}x</span>
        <span class="pnl" style="color:${color}">${signedMoney(rec.pnl)}</span>
      </div>
      <div class="row-sub">
        <span>${rec.closeTime}</span>
        <span>开 ${fmtPrice(rec.openPrice, market.get(rec.pair).dec)}</span>
        <span>平 ${fmtPrice(rec.closePrice, market.get(rec.pair).dec)}</span>
        <span>${rec.reason}</span>
      </div>`;
    wrap.appendChild(row);
  }
}

/* ------------------------------------------------------------ 顶部状态 */

function renderTop() {
  $("#statusDot").classList.toggle("paused", ui.paused);
  $("#statusText").textContent = ui.paused ? "已暂停" : "运行中";
  $("#btnPause").textContent = ui.paused ? "继续" : "暂停";
  $$(".chip.speed").forEach((b) => b.classList.toggle("active", Number(b.dataset.speed) === ui.speed));
  $("#balanceValue").textContent = moneyText(account.balance);
  $("#navPosCount").textContent = account.positions.length;
  $("#navRecCount").textContent = account.records.length;
}

function renderAll() {
  renderTop();
  if (currentView === "market") renderCards();
  if (currentView === "detail") renderDetail();
  if (currentView === "account") renderAccount();
  if (currentView === "positions") renderPositions();
  if (currentView === "records") renderRecords();
}

/* ------------------------------------------------------------ 行情循环 */

let timer = null;

function stepMarket() {
  if (ui.paused || ui.tradeLocked) return;
  market.tick(SPEEDS[ui.speed] || 1);
  const closed = account.checkLiquidation(market);
  if (closed.length) onLiquidated(closed);
  renderAll();
}

function startLoop() {
  stopLoop();
  timer = window.setInterval(() => {
    ui.frames += 1;
    if (ui.frames >= PRICE_FRAMES) {
      ui.frames = 0;
      stepMarket();
    }
  }, TICK_MS);
}

function stopLoop() {
  if (timer) window.clearInterval(timer);
  timer = null;
}

/* ------------------------------------------------------------ 强平 */

function onLiquidated(closed) {
  ui.tradeLocked = true;
  const loss = closed.reduce((s, r) => s + r.pnl, 0);
  $("#liqInfo").innerHTML =
    `共平仓 ${closed.length} 笔<br>合计亏损 ${fmtMoney(Math.abs(loss))} ${unitLabel()}<br>当前余额 ${moneyText(account.balance)}`;
  $("#liqModal").classList.remove("hidden");
  // 立刻落盘，避免刷新后状态不一致
  saveNow();
}

function restart() {
  account = new Account(DEFAULT_BALANCE_BY_CUR[account.currency] || 300000, account.currency);
  market.resetStart();
  ui.tradeLocked = false;
  settings.lots = 1;
  $("#liqModal").classList.add("hidden");
  saveNow();
  toast("已重新开始");
  showView("market");
}

/* ------------------------------------------------------------ 免责声明 */

function setupDisclaimer() {
  const list = $("#disclaimerList");
  DISCLAIMER_LINES.forEach((line) => {
    const li = document.createElement("li");
    li.textContent = line;
    list.appendChild(li);
  });
  $("#agreeBox").addEventListener("change", (e) => {
    $("#btnAgree").disabled = !e.target.checked;
  });
  $("#btnAgree").addEventListener("click", () => {
    if (!$("#agreeBox").checked) return;
    settings.disclaimerAgreed = true;
    writeJSON(SET_KEY, settings);
    $("#disclaimer").classList.add("hidden");
    saveNow();
  });
  if (!settings.disclaimerAgreed) $("#disclaimer").classList.remove("hidden");
}

/* ------------------------------------------------------------ 事件绑定 */

function bindEvents() {
  $("#btnPause").addEventListener("click", () => {
    ui.paused = !ui.paused;
    saveSettings();
    renderTop();
  });

  $$(".chip.speed").forEach((b) => {
    b.addEventListener("click", () => {
      ui.speed = Number(b.dataset.speed);
      saveSettings();
      renderTop();
    });
  });

  $("#btnBack").addEventListener("click", () => showView("market"));
  $("#btnOrder").addEventListener("click", placeOrder);

  $("#lotMinus").addEventListener("click", () => {
    settings.lots = clamp(settings.lots - 1, 1, MAX_LOTS);
    renderOrder();
  });
  $("#lotPlus").addEventListener("click", () => {
    settings.lots = clamp(settings.lots + 1, 1, MAX_LOTS);
    renderOrder();
  });

  $$(".nav-btn").forEach((b) => {
    b.addEventListener("click", () => showView(b.dataset.view));
  });

  $("#btnCloseAll").addEventListener("click", () => {
    if (!account.positions.length) { toast("当前没有持仓"); return; }
    const n = account.positions.length;
    account.closeAll(market, "手动");
    saveNow();
    toast(`已全部平仓（${n} 笔）`);
    renderAll();
  });

  $("#btnBackup").addEventListener("click", () => {
    if (saveNow(false)) toast("已备份到浏览器本地");
  });

  $("#btnReset").addEventListener("click", () => {
    if (!window.confirm("确定清空当前账户与持仓，重新开始吗？")) return;
    restart();
    toast("已重新开始");
  });

  $("#btnRestart").addEventListener("click", restart);

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { saveNow(); }
  });
  window.addEventListener("pagehide", () => saveNow());
  window.setInterval(() => saveNow(), 5000);
}

/* ------------------------------------------------------------ 启动 */

function boot() {
  buildCards();
  buildLevers();
  setupDisclaimer();
  bindEvents();
  renderAll();
  if (settings.disclaimerAgreed) $("#disclaimer").classList.add("hidden");
  showView(currentView === "detail" ? "detail" : currentView);
  startLoop();
  saveNow();
}

boot();

// 给自动化测试用的把手
window.__fx = {
  get account() { return account; },
  get market() { return market; },
  get settings() { return settings; },
  get ui() { return ui; },
  showView, openDetail, placeOrder, restart, saveNow, renderAll, stepMarket,
  setPaused(v) { ui.paused = v; renderTop(); },
  isTradeLocked() { return ui.tradeLocked; },
};
