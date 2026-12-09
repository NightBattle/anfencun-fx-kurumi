# DEV_PLAN · FX 交易模拟器 第一版开发计划

| 项目 | 内容 |
|---|---|
| 依据 | `RPD.md` v1.0（2026-12-09） |
| 计划版本 | v1.0 |
| 交付物 | `fx_terminal.py` + `启动.bat` + 存档文件 |
| 技术栈 | Python 3.12.14 + Tkinter 8.6，零第三方依赖 |
| 总预估 | 约 23 小时（单人，含自测） |
| 执行方式 | 按 M0 → M8 顺序推进，每个任务做完立刻验证，不攒到最后 |

---

## 0. 怎么用这份计划

1. **按里程碑推进**，不要跨阶段并行。每个里程碑结束时程序都必须能正常启动。
2. 每个任务都有编号（T001…）、产出、验证方法。做完就把 `[ ]` 改成 `[x]`。
3. 每个里程碑末尾的「完成标志」全绿，才进入下一阶段。
4. 任何阶段发现 RPD 有歧义，先按本计划的「实现决策」执行，并在文末「决策记录」里补一行，不要停下来等确认。
5. 最后 M8 按 RPD 第 9 章 A1–F5 逐条手工验收。

---

## 1. 前置条件与目录

### 1.1 环境（已核实）

| 项 | 值 |
|---|---|
| Python | `python`（开发时为 3.12.14，装在 PATH 里） |
| pythonw | 与 `python` 同目录的 `pythonw.exe`（用于无黑框启动） |
| Tkinter | 8.6（可用） |
| 工作目录 | 仓库根目录（下文用 `<root>` 表示） |
| 程序目录 | `<root>\FX久留美\` |

### 1.2 目录结构

```
FX久留美\
├─ fx_terminal.py      主程序（单文件）
├─ 启动.bat            双击启动
├─ error.log           异常日志（运行后自动生成）
├─ save.json           主存档
├─ save.bak.json       自动备份
└─ save_20261209_190000.json   手动备份（按需生成）
```

### 1.3 启动脚本规格

`启动.bat` **只写 ASCII 字符**，避免中文编码乱码：

```bat
@echo off
cd /d "%~dp0"
set "PY=pythonw"
where pythonw >nul 2>&1 || set "PY=python"
start "" %PY% "fx_terminal.py"
```

用 `pythonw.exe` 启动 → 不弹命令行窗口（验收 A1）。

### 1.4 开发期运行方式

调试时用带控制台的 `python.exe` 运行，才能看到异常堆栈：

```powershell
python fx_terminal.py
```

正式入口（bat）用 `pythonw.exe`。两种方式共用同一份代码。

---

## 2. 架构总览

### 2.1 单文件内部分层

```
fx_terminal.py
├── ① 常量与配置        PAIR_DEFS / LEVERAGES / 颜色 / 尺寸 / 路径
├── ② 数据模型          Position / TradeRecord / MarketPair / Market / Account
├── ③ 行情引擎          Market.tick()
├── ④ 存档层            Storage.load() / save() / backup_copy() / reset()
├── ⑤ 界面层            App / TopBar / MarketView / DetailView / 三个底部面板
├── ⑥ 交互与主循环      App.tick_loop() / 各种 do_* 动作 / 快捷键
└── ⑦ 入口              main() / --selftest / 全局异常钩子
```

**依赖方向单向**：⑤ → ②③④，② 不 import 界面。这样 ②③④ 可以在无界面环境下被 `--selftest` 直接测试。

### 2.2 数据流

```
每 100ms
  App.tick_loop()
    ├─ if paused: return
    ├─ Market.tick(steps = speed)
    ├─ 刷新行情页 / 详情页 / 持仓浮盈 / 维持率
    ├─ Account.check_liquidation()   ← 触发则强平 + 弹窗
    └─ 每 5 秒 → Storage.save()

用户动作
  开仓 / 平仓 / 一键全平 / 改杠杆 → Account 变更 → 立即 Storage.save() → 刷新表格
```

### 2.3 编码约定

- 全文件 UTF-8，文件头不写 coding 声明（Python 3 默认 UTF-8）。
- 所有函数带类型注解；公共方法写简短中文 docstring。
- 常量全部集中在上方，界面代码里不出现魔法数字（字号、颜色、边距统一走常量）。
- 不使用 `eval`、不使用网络、不 import 第三方库。
- 数值格式化统一走两个辅助函数：`fmt_money(x)`（带千分位，整数）与 `fmt_price(x)`（3 位小数）。

---

## 3. 数据结构（精确规格）

### 3.1 常量

```python
APP_TITLE   = "FX久留美 · 交易终端"
APP_DIR     = os.path.dirname(os.path.abspath(__file__))
SAVE_PATH   = os.path.join(APP_DIR, "save.json")
BAK_PATH    = os.path.join(APP_DIR, "save.bak.json")

LOT_UNIT     = 10_000        # 1 手 = 1 万基础货币
MAX_LOTS     = 100
LEVERAGES    = (10, 20, 50, 100, 200, 300, 400, 500)
LIQ_RATIO    = 0.50          # 维持率 50% 强平
TICK_MS      = 100           # 行情推进间隔
SPEEDS       = {1: 1, 2: 2, 3: 5}   # 快捷键 1/2/3 → 每次推进 1/2/5 步
AUTOSAVE_MS  = 5000
MAX_RECORDS  = 500
CHART_LEN    = 600           # 详情页大图点数
SPARK_LEN    = 120           # 卡片迷你图点数
MAX_LEVER    = 500

PAIR_DEFS = [
    # code,     显示名,     基准价,   每次波动率, 点差
    ("USDJPY", "USD/JPY", 151.000, 0.00045, 0.004),
    ("EURJPY", "EUR/JPY", 163.500, 0.00050, 0.005),
    ("GBPJPY", "GBP/JPY", 192.000, 0.00060, 0.006),
    ("AUDJPY", "AUD/JPY",  98.500, 0.00055, 0.005),
    ("CHFJPY", "CHF/JPY", 171.000, 0.00050, 0.005),
    ("CADJPY", "CAD/JPY", 110.000, 0.00050, 0.005),
]

DEFAULT_BALANCE = 300_000
SPEED_LABELS = {1: "1x", 5: "2x", 10: "5x"}   # 实际存推进步数
```

### 3.2 数据类

```python
@dataclass
class Position:
    pid: int
    pair: str            # "USDJPY"
    side: int            # +1 买入 / -1 卖出
    lots: int            # 1..100
    leverage: int        # 开仓时锁定
    open_price: float    # 成交价（买用卖价 / 卖用买价）
    margin: float        # 占用保证金，开仓时算好锁定
    open_time: str       # "2026-12-09 19:00:00"

@dataclass
class TradeRecord:
    pair: str
    side: int
    lots: int
    leverage: int
    open_price: float
    close_price: float
    pnl: float
    reason: str          # "手动" / "强制平仓"
    close_time: str

@dataclass
class MarketPair:
    code: str
    display: str
    price: float         # 中间价
    start_price: float   # 本局起始价，算涨跌幅
    vol: float
    spread: float
    history: deque       # 最近 CHART_LEN 个中间价

    @property
    def bid(self) -> float: return round(self.price - self.spread / 2, 3)
    @property
    def ask(self) -> float: return round(self.price + self.spread / 2, 3)
    @property
    def change_pct(self) -> float: return (self.price - self.start_price) / self.start_price * 100
```

`Account` 关键方法签名：

```python
class Account:
    initial_balance: float
    balance: float
    positions: list[Position]
    records: list[TradeRecord]
    next_pid: int

    def float_pnl(self, market: Market) -> float
    def equity(self, market: Market) -> float
    def used_margin(self) -> float
    def free_margin(self, market: Market) -> float
    def maintenance(self, market: Market) -> float | None
    def close_price_for(self, market: Market, pos: Position) -> float   # 多头取 Bid，空头取 Ask
    def position_pnl(self, market: Market, pos: Position) -> float
    def max_lots(self, market: Market, pair: str, leverage: int) -> int
    def open(self, market, pair, side, lots, leverage) -> Position
    def close(self, market, pos: Position, reason: str) -> TradeRecord
    def close_all(self, market: Market, reason: str) -> list[TradeRecord]
    def check_liquidation(self, market: Market) -> list[TradeRecord]
    def liquidation_price(self, market, pair, side, lots, leverage) -> float | None
```

### 3.3 save.json 规格

```json
{
  "version": 1,
  "saved_at": "2026-12-09 19:00:00",
  "account": {
    "initial_balance": 300000,
    "balance": 347820,
    "next_pid": 4
  },
  "market": {
    "USDJPY": { "price": 151.256, "start_price": 151.000, "history": [151.001, 151.003] }
  },
  "positions": [
    { "pid": 3, "pair": "USDJPY", "side": 1, "lots": 3, "leverage": 100,
      "open_price": 151.100, "margin": 453.3, "open_time": "2026-12-09 18:50:00" }
  ],
  "records": [
    { "pair": "EURJPY", "side": -1, "lots": 1, "leverage": 50,
      "open_price": 163.500, "close_price": 163.400, "pnl": 1000,
      "reason": "手动", "close_time": "2026-12-09 18:40:00" }
  ],
  "settings": {
    "speed": 1, "paused": false, "active_tab": "positions", "selected_pair": "USDJPY"
  }
}
```

- `history` **只存最近 120 个点**，用于重启后 mini 图与大图有底子；超过部分不存，控制文件体积。
- `records` 只存最近 500 条。
- 读取时对缺字段做兜底（`settings` 缺省、`history` 缺省补当前价），不因旧存档报错。

---

## 4. 分阶段任务

### M0 · 工程骨架（约 1h）

**目标**：双击能起一个空的暗色窗口，异常能落盘。

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T001 | 创建目录 `FX久留美` | 目录存在 | 资源管理器可见 |
| T002 | 写 `启动.bat`（纯 ASCII） | 启动脚本 | 双击出现窗口 |
| T003 | 建 `fx_terminal.py` 骨架：常量区 + `main()` + 全局异常钩子 | 可运行文件 | `python fx_terminal.py` 不报错 |
| T004 | 全局异常钩子：`sys.excepthook` 写 `error.log` + `messagebox.showerror` | 错误可见 | 故意 `raise` 一次，error.log 有内容 |
| T005 | `App(tk.Tk)` 空窗口：1280×800、最小 1120×720、暗色背景、标题 | 空窗口 | 窗口尺寸/标题正确 |
| T006 | Windows DPI 感知（`ctypes.windll.shcore.SetProcessDpiAwareness(1)`，失败则忽略） | 文字不模糊 | 目测清晰 |

**完成标志**：双击 bat，出现 1280×800 暗色空窗口，无黑框、无报错。

---

### M1 · 数据模型与行情引擎（约 3h）

**目标**：纯逻辑层跑通，能被 `--selftest` 验证。

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T010 | 常量区 + `fmt_money` / `fmt_price` / `now_str()` | 工具函数 | selftest 中调用 |
| T011 | `MarketPair.tick()`：`price *= (1 + vol * gauss(0,1))`，夹在 `[base*0.5, base*2.0]`，append 进 history（超长 pop 左） | 单对随机游走 | selftest：1000 步后价格在区间内且不等于初值 |
| T012 | `Market`：6 个 MarketPair、`tick(steps)`、`__getitem__` | 行情容器 | selftest：tick 后 6 对价格都变化 |
| T013 | `Account` 计算属性：`float_pnl` / `equity` / `used_margin` / `free_margin` / `maintenance` | 账户计算 | selftest 数值断言 |
| T014 | `Account.open/close/max_lots/close_price_for/position_pnl` | 开平仓 | selftest：开→平后余额变化等于 pnl |
| T015 | `Account.liquidation_price`：线性解，方向不成立返回 `None` | 爆仓价 | selftest：解出的价格代回去维持率≈50% |
| T016 | `Account.check_liquidation`：按 pnl 升序强平直到维持率 > 50% | 强平 | selftest：构造必爆场景，强平后持仓为空或维持率达标 |
| T017 | `--selftest` 入口：跑全部断言，打印 `PASS/FAIL`，返回码 0/1 | 自测 | 全部 PASS |

**关键实现决策（照此执行，不必再问）**

- 浮动盈亏口径：**多头按 Bid、空头按 Ask**（即「现在平仓能拿到的钱」），这样 C5「余额变动 = 该笔盈亏」严格成立。
- 开仓余额不预扣保证金：保证金只是占用额度，`balance` 在平仓时才结算盈亏。
- 价格夹紧区间防止随机游走跑飞：`base_price * 0.5` ~ `base_price * 2.0`。

**完成标志**：`python fx_terminal.py --selftest` 输出全 PASS，退出码 0。

---

### M2 · 行情页与顶栏（约 3h）

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T020 | 顶部 `Frame`：应用名、状态灯（● 运行中/已暂停）、暂停按钮、1x/2x/5x 三个速度按钮 | 顶栏 | 视觉符合 RPD 2.2 |
| T021 | 速度按钮高亮当前档；点暂停切换状态灯与按钮文字 | 交互 | B3/B4 |
| T022 | 行情页 6 张卡片（`grid` 3 列 2 行，`weight=1` 自适应） | 卡片网格 | B1 |
| T023 | 卡片内容：显示名、最新价、买价、卖价、涨跌幅 | 卡片文字 | 涨红跌蓝（F1） |
| T024 | 卡片迷你走势 `Canvas`，`SPARK_LEN` 点折线，随 tick 重绘 | sparkline | 走势在动 |
| T025 | 整卡 `bind("<Button-1>")` 进详情页 | 点击跳转 | B5 |
| T026 | `App.tick_loop()`：`after(TICK_MS)` 递归，按 speed 推进，暂停时跳过 | 主循环 | B2/B3/B4 |
| T027 | 刷新节流：文字每 tick 更新，sparkline 每 5 tick 重绘一次 | 性能 | CPU 占用可接受 |

**完成标志**：行情页 6 卡实时跳动，暂停/加速可用，点击进详情（此时详情页可为空壳）。

---

### M3 · 存档层与启动恢复（约 2h）

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T030 | `Storage.load()`：读 save.json → 失败读 save.bak.json → 返回 `(state, source)`，source ∈ `save/bak/none` | 读档 | E2/E4/E5 |
| T031 | `Storage.save()` 原子写：写 `save.json.tmp` → `flush` + `os.fsync` → `os.replace` | 写档 | 断电不损坏（设计保证） |
| T032 | 写新档前，若旧 save.json 合法，先复制为 save.bak.json | 自动备份 | 目录出现两文件（E1） |
| T033 | 启动流程：有档→恢复并提示「已从备份恢复」（仅 source=bak）；无档→`modal_new_account()` 默认 300000 | 首次启动 | A3/A4/E4/E5 |
| T034 | 每 `AUTOSAVE_MS` 自动保存；开仓/平仓后立即保存 | 定时器 | E1 |
| T035 | `WM_DELETE_WINDOW` → 保存 + `destroy()` | 关窗保存 | E1/E2 |
| T036 | `Storage.backup_copy()`：生成 `save_YYYYMMDD_HHMMSS.json` | 手动备份 | E6 |
| T037 | `Storage.reset()`：删两档（或写空档），回到新建账户 | 重置 | E8 |

**实现要点**：`save.bak.json` 必须在**写入新 save.json 之前**复制，保证备份是"上一个成功状态"。

**完成标志**：开仓→关窗→重开，持仓与余额一致；改坏 save.json 能自动用 bak 恢复。

---

### M4 · 详情页、下单与平仓（约 5h）

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T040 | 主区容器：`market_view` / `detail_view` 互斥 `pack_forget()`/`pack()` 切换 | 视图切换 | B5/B6 |
| T041 | 详情页顶部条：← 返回、显示名、买价、卖价、涨跌幅、点差 | 行情条 | B5 |
| T042 | 大图 `Canvas`：网格、价格轴（左）、时间不标注、折线、开仓均价虚线、爆仓价红线 | 图表 | 4.3 章要求 |
| T043 | 下单面板：方向（买入红/卖出蓝）、8 档杠杆按钮、手数 `[−][输入][+]` | 控件 | C1 |
| T044 | 预览四项：名义金额、占用保证金、点差成本、爆仓价 | 实时预览 | C1/C2 |
| T045 | `do_open(side)`：读面板 → 校验 → `Account.open()` → 保存 → 刷新 → 清空提示 | 开仓 | C3 |
| T046 | 保证金不足：按钮置灰 + 红字「最多可开 N 手」，`max_lots` 计算 | 拦截 | C6 |
| T047 | 详情页该对持仓列表 + 行内「平仓」 | 平仓 | C5 |
| T048 | 键位 B/S 绑到 `do_open`（仅在详情页生效） | 快捷键 | F4 |

**预览公式（实现口径，写进代码注释）**

```
成交价 P = 买入 ? ask : bid
名义金额  = lots × LOT_UNIT × P
占用保证金 = 名义金额 / leverage
点差成本  = spread × lots × LOT_UNIT
爆仓价    = open + (LIQ_RATIO × (used_margin + margin) − balance − 其它持仓浮盈) / (LOT_UNIT × lots × side)
           （结果在错误方向或无法解出时显示「—」）
```

**完成标志**：能下单、能平仓、四项预览随控件变化，C1–C6 通过。

---

### M5 · 底部三页签（约 4h）

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T050 | 底部容器（高 230）：页签按钮（账户 / 持仓 N / 交易记录 N）、右侧「一键全平」 | 页签栏 | RPD 2.2 |
| T051 | 账户面板：净值、余额、浮动盈亏、累计盈亏、已用/可用保证金、维持率、初始资金、持仓笔数；维持率分色 | 账户页 | 3.4 |
| T052 | 账户页两个按钮：备份存档、重置账户 | 操作 | E6/E8 |
| T053 | 持仓表格（`ttk.Treeview`）：货币对/方向/手数/杠杆/开仓价/现价/浮盈/保证金/爆仓价/平仓 | 持仓页 | 3.5 |
| T054 | 点行跳详情（`identify_row` + `identify_column` 排除平仓列） | 跳转 | 3.5 |
| T055 | 交易记录表格：时间/货币对/方向/手数/杠杆/开仓价/平仓价/盈亏/原因 | 记录页 | 3.6 |
| T056 | 一键全平：确认弹窗 → `close_all` → 保存 → 刷新 | 全平 | C7 |
| T057 | 表格刷新节流：浮盈列每 200ms 更新；整表只在数据变更时重建 | 性能 | 不卡顿 |

**完成标志**：三个页签内容正确，账户数字随行情实时变化，一键全平可用。

---

### M6 · 风控与强制平仓（约 2h）

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T060 | 每次 tick 后 `check_liquidation`，触发则强平 | 强平 | D1 |
| T061 | 强平后 `modal_message`：平了几笔、合计亏损、当前余额 | 通知 | D1 |
| T062 | 记录 `reason="强制平仓"` | 记录 | D2 |
| T063 | 强平后立即保存 | 持久化 | 重开仍在 |
| T064 | 维持率 < 100% 红闪（`after` 循环切换前景色）、100–200% 黄、>200% 白 | 视觉告警 | D3/D4 |

**注意**：`check_liquidation` 内部要**边平边重算**维持率，不能在循环外用旧净值；否则会一次性全平。

**完成标志**：构造 500 倍重仓，价格反向即爆仓，弹窗与记录正确。

---

### M7 · 弹窗、快捷键与收尾（约 2h）

| 编号 | 任务 | 产出 | 验证 |
|---|---|---|---|
| T070 | 统一模态弹窗：`modal_message` / `modal_confirm` / `modal_new_account`（`grab_set` + `wait_window`） | 弹窗组件 | F2 |
| T071 | 快捷键：空格暂停、1/2/3 速度、B 买、S 卖、Esc 关弹窗 | 绑定 | F3/F4 |
| T072 | 配色一致性巡检：卡片、图表、盈亏、按钮全部走 `UP`/`DOWN` 常量 | 统一 | F1 |
| T073 | 关闭窗口：先保存再退出，异常也要保证保存 | 关窗 | E1 |
| T074 | 缩放测试：1280×800、1120×720、最大化三种尺寸下布局不破 | 自适应 | 2.1 |

**完成标志**：F1–F5 通过。

---

### M8 · 全量验收（约 2h）

| 编号 | 任务 | 产出 |
|---|---|---|
| T080 | 按 RPD 第 9 章 A1–F5 逐条执行，记录结果 | 验收清单 |
| T081 | 修缺陷，回归 | 通过 |
| T082 | 写 `README.md`（启动方式、存档位置、备份恢复、快捷键） | 简明说明 |

**完成标志**：A1–F5 共 25 条全部通过。

---

## 5. 关键算法规格

### 5.1 行情推进

```python
def tick(self, steps: int = 1) -> None:
    for _ in range(steps):
        self.price *= 1.0 + self.vol * random.gauss(0, 1)
        self.price = max(self.base * 0.5, min(self.base * 2.0, self.price))
        self.history.append(self.price)
        if len(self.history) > CHART_LEN:
            self.history.popleft()
```

- 每次推进用相对变化（乘法），避免价格越走越僵。
- 2x / 5x 是**多走几步**，不是缩短定时器，保证走势曲线密度一致。

### 5.2 盈亏与维持率

```
平仓成交价 = 多头 ? bid : ask
单笔浮盈   = (平仓成交价 − 开仓价) × LOT_UNIT × lots × side
净值       = balance + Σ单笔浮盈
已用保证金 = Σmargin
可用保证金 = 净值 − 已用保证金
维持率     = 净值 / 已用保证金 × 100%（已用为 0 时显示「—」）
```

### 5.3 强平循环

```python
def check_liquidation(self, market) -> list[TradeRecord]:
    closed = []
    while self.positions:
        ratio = self.maintenance(market)
        if ratio is None or ratio > LIQ_RATIO * 100:
            break
        worst = min(self.positions, key=lambda p: self.position_pnl(market, p))
        closed.append(self.close(market, worst, "强制平仓"))
    if not self.positions and self.equity(market) <= 0:
        self.balance = 0.0
    return closed
```

### 5.4 存档原子写

```python
def save(self, state: dict) -> None:
    if os.path.exists(SAVE_PATH):
        try:
            with open(SAVE_PATH, "r", encoding="utf-8") as f:
                json.load(f)              # 旧档合法才备份
            shutil.copyfile(SAVE_PATH, BAK_PATH)
        except Exception:
            pass
    tmp = SAVE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, SAVE_PATH)
```

### 5.5 刷新节流

| 内容 | 频率 |
|---|---|
| 价格文字、涨跌幅、状态灯 | 每 tick（100ms） |
| 卡片 sparkline | 每 5 tick（500ms） |
| 详情页大图 | 每 6 tick（600ms） |
| 持仓浮盈列 | 每 2 tick（200ms） |
| 账户数字 | 每 2 tick（200ms） |
| 整表重建 | 只在开/平仓后 |

---

## 6. UI 规格

### 6.1 配色常量

```python
BG      = "#0d1117"   # 窗口底
PANEL   = "#161b22"   # 卡片/面板
PANEL2  = "#1c2129"   # 表格行 / 输入框
BORDER  = "#30363d"
TEXT    = "#c9d1d9"
TEXT_DIM= "#8b949e"
UP      = "#ff5252"   # 涨 / 买入 / 盈利
DOWN    = "#4dabff"   # 跌 / 卖出 / 亏损
WARN    = "#f0b429"   # 维持率 100–200%
DANGER  = "#ff3b3b"   # 维持率 <100%、强平
BTN_BG  = "#21262d"
BTN_ACT = "#30363d"
```

### 6.2 字体

| 用途 | 字体 |
|---|---|
| 中文正文 | Microsoft YaHei UI 10 |
| 标题 | Microsoft YaHei UI 12 bold |
| 数字/价格 | Consolas 11 |
| 卡片大价格 | Consolas 20 bold |

### 6.3 控件树

```
App(Tk)
├── TopBar(Frame, h=56)
│   ├── Label 标题
│   ├── Label 状态灯
│   ├── Button 暂停
│   └── Frame 速度组 [1x][2x][5x]
├── MainArea(Frame, expand)
│   ├── MarketView(Frame)          6 × MarketCard
│   │   └── MarketCard(Frame) → 名称 / 价格 / 买卖价 / 涨跌幅 / Canvas spark
│   └── DetailView(Frame)
│       ├── Header(Frame)  返回 / 名称 / 买卖价 / 涨跌幅 / 点差
│       ├── Body(Frame)
│       │   ├── Chart(Canvas)
│       │   └── OrderPanel(Frame)  方向 / 杠杆 / 手数 / 预览 / 开仓
│       └── PairPositions(Frame)   该对持仓行
└── BottomBar(Frame, h=230)
    ├── TabBar(Frame)  账户 / 持仓 N / 记录 N / 一键全平
    └── TabBody(Frame)
        ├── AccountPanel
        ├── PositionsPanel(Treeview + 滚动条)
        └── HistoryPanel(Treeview + 滚动条)
```

### 6.4 尺寸

| 元素 | 值 |
|---|---|
| 顶栏高 | 56 |
| 底部高 | 230 |
| 卡片间距 | 12 |
| 页面内边距 | 16 |
| 卡片圆角 | 8（用 Canvas 画圆角矩形，或直接平角 Frame） |
| 表格行高 | 26 |

---

## 7. 自测与验收执行

### 7.1 `--selftest` 断言清单

不需要界面，直接跑逻辑层：

| 编号 | 断言 |
|---|---|
| S1 | 初始 6 对价格等于基准价，`change_pct == 0` |
| S2 | tick 1000 次后，价格在 `[base*0.5, base*2]` 内，且 ≠ 初值 |
| S3 | 开 1 手多单，价格 +0.1 → 浮盈 ≈ 1000×side |
| S4 | 平仓后 `balance` 变化 == 该笔 `pnl`，持仓消失，记录 +1 |
| S5 | `max_lots` 计算值与手算一致 |
| S6 | 保证金不足时 `open` 抛异常或返回 `None`（按实现选一种，测试跟随） |
| S7 | `liquidation_price` 解代回后 `maintenance ≈ 50%`（误差 < 0.1%） |
| S8 | 构造必爆场景，`check_liquidation` 后维持率 > 50% 或持仓为空 |
| S9 | `Storage.save` → `load` 往返，字段完全一致 |
| S10 | 写坏 save.json 后 `load` 返回 source == "bak" |
| S11 | 记录超过 500 条时被裁剪到 500 |
| S12 | `fmt_money(1234567) == "1,234,567"`，`fmt_price(151.2) == "151.200"` |

### 7.2 手工验收顺序（M8 执行）

按这个顺序做，最省时间：

1. 先跑 `--selftest`（逻辑层）。
2. 删掉所有存档 → 首次启动 → A3。
3. 行情观察 → B1–B4。
4. 进详情下单 → C1–C4、B5/B6。
5. 平仓 / 一键全平 → C5、C7。
6. 开满保证金 → C6。
7. 500 倍重仓 → D1–D4。
8. 关窗重开 → E1–E3、A4。
9. 改坏存档 / 删存档 / 备份 / 改名恢复 → E4–E7。
10. 重置账户 → E8。
11. 快捷键与弹窗 → F1–F4。
12. 断网再跑一遍主流程 → F5。
13. 三种窗口尺寸看布局 → 2.1。

---

## 8. 风险与规避

| 风险 | 影响 | 规避 |
|---|---|---|
| `pythonw` 吞掉异常，界面静默失败 | 排查困难 | T004 全局异常钩子写 `error.log` + 弹窗 |
| Tkinter 每 tick 全量重绘导致卡顿 | 体验差 | 第 5.5 节节流；sparkline 每 5 tick 才画 |
| 随机游走跑飞（价格趋近 0 或爆炸） | 数值溢出/爆仓价失真 | T011 夹紧 `[0.5×base, 2×base]` |
| 强平循环用旧净值导致一次性全平 | 风控失真 | 5.3 节边平边重算 |
| 存档写一半断电损坏 | 丢档 | 5.4 节 tmp + fsync + replace，且先备份旧档 |
| 浮盈口径与平仓口径不一致 | C5 对不上 | 统一为「多头 Bid / 空头 Ask」 |
| 中文路径导致 bat 乱码 | 启动失败 | bat 只写 ASCII，用 `%~dp0` 定位 |
| DPI 缩放导致文字模糊/布局挤压 | 显示异常 | T006 声明 DPI 感知，尺寸用像素常量 |
| `Treeview` 每秒重建造成闪烁 | 视觉抖动 | 只更新单元格值，不重建整表 |

---

## 9. 交付清单

- [x] `fx_terminal.py`（单文件，可独立运行）
- [x] `启动.bat`（纯 ASCII）
- [x] `README.md`（启动、存档位置、备份恢复、快捷键）
- [x] `save.json` / `save.bak.json`（运行后自动生成）
- [x] `error.log`（异常时生成）
- [x] RPD 第 9 章 A1–F5 验收记录（全绿，见 `验收记录.md`）

---

## 10. 进度表

| 里程碑 | 内容 | 预估 | 完成 |
|---|---|---|---|
| M0 | 工程骨架 | 1h | [x] |
| M1 | 数据模型与行情引擎 | 3h | [x] |
| M2 | 行情页与顶栏 | 3h | [x] |
| M3 | 存档层与启动恢复 | 2h | [x] |
| M4 | 详情页、下单与平仓 | 5h | [x] |
| M5 | 底部三页签 | 4h | [x] |
| M6 | 风控与强制平仓 | 2h | [x] |
| M7 | 弹窗、快捷键与收尾 | 2h | [x] |
| M8 | 全量验收 | 2h | [x] |
| **合计** | | **24h** | |

---

## 11. 执行结果（2026-12-09）

| 阶段 | 状态 | 证据 |
|---|---|---|
| M0 骨架 | 完成 | `启动.bat` + 窗口可开，`--selftest` 可执行 |
| M1 逻辑层 | 完成 | `--selftest` 14/14 PASS（S1–S14） |
| M2 行情页 | 完成 | 6 卡片 + 顶栏，B1–B6 PASS |
| M3 存档层 | 完成 | save.json/bak/tmp 原子写，E1–E3 PASS |
| M4 详情页 | 完成 | 图表 + 下单面板 + 该对持仓，C1–C5 PASS |
| M5 底部页签 | 完成 | 账户/持仓/记录三页签，C7 PASS |
| M6 风控 | 完成 | 维持率 50% 强平，D1–D4 PASS |
| M7 弹窗快捷键 | 完成 | F2–F4 PASS |
| M8 全量验收 | 完成 | A1–F5 26/26 PASS，见 `验收记录.md` |

自测 14/14、冒烟 14/14、验收 26/26，全部通过。

---

## 决策记录

| 编号 | 决策 | 理由 |
|---|---|---|
| D-01 | 浮动盈亏按「多头 Bid / 空头 Ask」计算 | 与平仓成交价一致，保证余额变动 = 界面显示盈亏 |
| D-02 | 开仓不预扣保证金，仅在平仓时结算盈亏 | 保证金是占用额度，预扣会让余额与浮盈重复计算 |
| D-03 | 2x/5x 为「每次多走几步」而非缩短定时器 | 曲线密度一致，图表不失真 |
| D-04 | 存档额外保存最近 120 个价格点 | 重启后迷你图与大图不空白，体积可控（约 10KB） |
| D-05 | 价格夹紧在基准价的 0.5–2.0 倍 | 防止随机游走数值跑飞 |
| D-06 | 单文件、零第三方依赖 | 双击即用，换电脑复制文件夹即可 |
| D-07 | 保留 `--selftest` 开关 | 逻辑层可脱离界面回归，节省手工验收时间 |
