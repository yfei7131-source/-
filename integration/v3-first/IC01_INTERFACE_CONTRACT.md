# PROJECT Ω / Gen-21-R3-IC01 — A02/A03 跨窗口资源计量接口契约 (`IC01_INTERFACE_CONTRACT.md`)

- **管理编号与版本**：`Gen-21-R3-IC01` ｜ 契约版本 `omega_ic01_a02_a03_contract_v1.0`
- **发布窗口**：`A06`（中央接口契约与依赖锁定负责人，**不编写适配代码、不改 A02/A03 源码、不运行计时实验**）
- **现行治理口径**：用户保留最终研发与产品决策权；**GPT** 负责独立科研审核及门禁管理；**Gemini** 负责执行提示词独立核实；**Antigravity** 负责工程执行。
- **契约兼容性裁定**：**`BLOCKED`（`BLOCKED_HARD_SEMANTIC_CONFLICTS_HC1_HC2`）**
  - **第一层（符号/签名/字段/单位/元组映射）**：全部 `10` 个探针（`M1–M10`）的符号、参数、单位与字段映射均已基于锁定源码逐行定界完毕，其中 `M1`、`M2`（边界贴近，见第 4.3 节）、`M6`、`M7`、`M8`、`M9`、`M10` 共 7 项可通过 `A03` 独占只读兼容适配层实现无损对接。
  - **第二层（硬性语义冲突，无法通过无损适配弥合）**：逐行核验 `55dd9ad...` 冻结验证器与 `eb5bf8b...` 生产计量源码及实测数据后，发现 **两项不可靠适配层掩盖的硬性语义冲突（`HC1` 与 `HC2`）**，直接波及 `M3`、`M4a`、`M4b`、`M5`。按 IC01 铁律，**严禁适配层通过削弱 A02 CPU 守卫或隐匿父进程监控开销来伪造通过**；本契约如实标明全部冲突点并置契约兼容态为 **`BLOCKED`**，提交 **GPT 独立审核与用户裁决**。

---

## 0. 锁定源码锚点与盲态隔离声明

| 角色 | 锁定提交 SHA | 受控源码路径 | Git Blob SHA-1 | 文件 SHA256 | 盲态处理方式 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **A02 生产计量（冻结待命）** | `eb5bf8b16d286205b0780a2752bdd71b647ca364` | `rounds/gen21-r3/metering/src/resource_meter_r3.py` | `155c9ee46627ae4cce20333359cc7a0672c08a0d` | `3afa4d41dc584d1aeb0eef84cfbc25a4d851f54243af1500d620f1f4fd5d700a` | `git show` 只读核对 |
| **A03 冻结验证器（冻结锚点）** | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` (= `b42cc3c...`) | `rounds/gen21-r3/validation/src/audit_a02_metering.py` | `23d88a7105e8879b328e24b1eb27e5e7f800c8b5` | `d39625a7e684623fcf95a5cb19357aadeea3aee876f026d9d007e7a0e8f14460` | `git show` 仅读计量接口与探针契约 |
| **A03 冻结预注册协议** | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` (= `b42cc3c...`) | `rounds/gen21-r3/validation/PRE_REGISTRATION.md` | `9a118d18c1beb60ded293e1ed62ea169bee83284` | `a75d98abdb4fa3aba3b4c8a6e8b8d28fb05fbf22bcbe8d6158593176b65cb2fa` | `git show` 只读核对 |
| **A03 冻结盲测生成器** | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` (= `b42cc3c...`) | `rounds/gen21-r3/validation/src/blind_suite_r3.py` | `e423787d23d37685110cfd5003c2a25e3cad6609` | `16ed4e4481a0054aeb40d9a1205098a7b77a65bd6adce777d000dd00fe963104` | **仅校 blob/SHA256，零正文读取** |
| **A03 冻结盲测分析脚本** | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` (= `b42cc3c...`) | `rounds/gen21-r3/validation/src/analyze_r3_results.py` | `4cb23cb9370c681f8d8301a389fc927de4c12bc6` | `32f03c1d11f446defeccf69a06e8f2249a104921820e3d0f0a8ea907cdad7d9e` | **仅校 blob/SHA256，零正文读取** |

---

## 1. 符号与调用签名逐项对照表

逐行比对 `55dd9ad:rounds/gen21-r3/validation/src/audit_a02_metering.py`（L251–343, L380–1012）与 `eb5bf8b:rounds/gen21-r3/metering/src/resource_meter_r3.py`（L195–1784）：

| # | A03 冻结消费符号与调用形式 | A02 实际公开定义与精确签名 | 兼容性分类 | 精确适配规则与语义差异 |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `EpisodeBudgetSpec` / `BudgetSpec`<br>(`make_budget` 按签名动态传入 `max_cpu_ms`, `max_wall_ms`, `max_output_bytes=64`, `cpu_tolerance_ms=0.20`, `wall_tolerance_ms=0.50`) | `EpisodeBudgetSpec(max_cpu_ms: Optional[float] = None, max_wall_ms: Optional[float] = None, max_output_bytes: int = 64, cpu_tolerance_ms: float = 0.20, wall_tolerance_ms: float = 0.50, rlimit_as_mb: Optional[int] = 384, watchdog_headroom_ms: float = 0.0)` (L295, frozen dataclass) | **同名匹配**（需透传 `rlimit_as_mb`） | 1) 前 5 参数名与默认值完全一致；A02 `__post_init__` 强校验有限正数、非 `bool`、`type(max_output_bytes) is int`。<br>2) A03 不在 `make_budget()` 传 `rlimit_as_mb`，而是在 `make_executor(..., rlimit_as_mb=384)` 传入；适配层在构造子进程调用预算时须将执行器的 `rlimit_as_mb` 显式透传至 `EpisodeBudgetSpec.rlimit_as_mb`。<br>3) **`watchdog_headroom_ms` 必须恒为 `0.0`**，严禁私自增大提前截断。 |
| 2 | `ExternalEpisodeMeter` / `EpisodeMeter`<br>`ExternalEpisodeMeter.run_measured(fn: Callable[[], Dict[str, Any]], budget: EpisodeBudgetSpec) -> rec` (L252, L335) | `meter_in_process(solve_fn: Callable[[], Dict[str, Any]], budget: EpisodeBudgetSpec, *, episode_id: str, category: str, expected_output: Optional[str] = None, is_unidentifiable: bool = False, seed: Optional[int] = None, enforce_output_cap: bool = False) -> MeteredEpisodeRecord` (L682) | **符号缺失 + 存在嵌套包裹风险** | 1) A02 未导出 `ExternalEpisodeMeter` / `EpisodeMeter` 类（此即首轮加载报错根因）。<br>2) `meter_in_process` 要求必填关键字参数 `episode_id: str`、`category: str`，适配层须生成确定性单调 ID（如 `ic01_ep_{seq:06d}`）与显式类别名（如 `"ic01_run_measured"`），并保持 `enforce_output_cap=False`（满足 M8）。<br>3) **嵌套防双计铁律**：当 `fn()` 内部调用适配层 `IsolatedSubprocessExecutor.execute_episode(...)` 时，`run_measured` **禁止**再用 `meter_in_process` 二次包裹（详见第 3.1 节）。 |
| 3 | `IsolatedSubprocessExecutor` / `SubprocessExecutor`<br>`__init__(worker_init_fn: Callable[[], Any], rlimit_as_mb: int = 384)`<br>`execute_episode(prompt: str, budget: EpisodeBudgetSpec) -> Any`<br>`close() -> None`<br>可选：`execute_noncooperative_probe(probe_name: str, wall_budget_ms: float, cpu_budget_ms?: float) -> Dict` (L253, L337–342, L596–608) | `SubprocessIsolatedRunner(*, pin_same_cpu: bool = True, poll_sleep_fine_s: float = 0.0001, poll_sleep_coarse_s: float = 0.0004, set_rlimit_cpu_backstop: bool = False)` (L940)<br>`run_callable(task_fn: Callable[[], Dict[str, Any]], budget: EpisodeBudgetSpec, *, episode_id: str, category: str, expected_output: Optional[str] = None, is_unidentifiable: bool = False, seed: Optional[int] = None, enforce_output_cap: bool = False) -> MeteredEpisodeRecord` (L977)<br>`run_noncooperative_probe(probe_name: str, budget: EpisodeBudgetSpec, *, episode_id: str, category: str = "noncooperative_probe", probe_params: Optional[Dict[str, Any]] = None) -> MeteredEpisodeRecord` (L1000) | **符号缺失 + 启动模型差异 + 硬性语义冲突 (`HC1`/`HC2`)** | 1) **子进程启动方式与序列化约束**：A02 采用 **每 episode 独立 `os.fork()` + `os.setsid()`**（非 `multiprocessing.spawn`，无常驻 worker），父进程提前调用一次 `solver = worker_init_fn()` 后由子进程写时复制（CoW）继承闭包 `lambda: solver.solve_episode(prompt, budget.max_output_bytes)`，**无需 `pickle` 序列化**；但子进程返回值须为可 `json.dumps` 的 `dict`（L1137），不可序列化对象会导致子进程异常。<br>2) A02 无 `close()` 方法，适配层提供幂等 `close()`（标记已关闭，不执行任何 `kill/killpg`）。<br>3) **硬冲突预警**：A02 默认启用实时进程树 CPU 守卫（`clock_getcpuclockid` + `killpg(SIGKILL)`）且轮询 `/proc` 产生真实父进程 CPU，与冻结 `M3`/`M4a`/`M4b`/`M5` 存在不可无损弥合的语义冲突 **`HC1` 与 `HC2`**（详见第 4 节）。 |
| 4 | `enforce_output_byte_budget(raw_bytes: bytes, max_output_bytes: int, ...)` -> `(bytes, eos_bool, truncated_bool)` (L254, L916–918) | `enforce_output_byte_budget(raw_bytes: bytes, max_output_bytes: int, eos_byte: Optional[int] = 10, utf8_safe: bool = True) -> Tuple[bytes, bool, bool]` (L340) | **完全精确匹配** | 符号名、参数名、默认值（`eos_byte=10`, `utf8_safe=True`）、返回三元组语义 100% 一致；适配层直接透传，不得改写。 |
| 5 | `read_os_memory_bytes() -> Dict[str, int]`（消费 `vm_rss_bytes`, `vm_hwm_bytes`）(L255, L937–938) | `read_proc_self_memory_bytes() -> Dict[str, int]`（返回 `vm_rss_bytes`, `vm_hwm_bytes`, `vm_size_bytes`, `ru_self_maxrss_bytes`，均由 `/proc/self/status` KiB × `1024` 得字节）(L195) | **纯名称别名，语义 100% 等价** | 适配层直接透传 `read_os_memory_bytes = read_proc_self_memory_bytes`，不改动返回值。 |
| 6 | `eval_unified_external(model_factory, suites_by_seed, seeds, categories, budget, learn_calib_cpu_ms)` -> **二元组 `(ov, cat_rows)`** (L258, L406–415) | `evaluate_suite_full_population(model_factory, suites_by_seed, seeds, categories, budget, *, learn_calib_cpu_ms: float = 0.0, unid_cats: Tuple[str, ...] = ("B7_Unidentifiable_And_Adversarial", "H6_Unidentifiable_Abstention"), execution_mode: str = "IN_PROCESS", runner: Optional[SubprocessIsolatedRunner] = None, run_label: str = "")` -> **三元组 `(summary, cat_rows, ledger)`** (L1697) | **符号名、关键字参数位置、返回元组元数及键名差异**（可无损适配） | 1) 第 6 位置参数 `learn_calib_cpu_ms` 须转为关键字参数传入。<br>2) 三元组 `(summary, cat_rows, ledger)` 映射为二元组 `(ov, cat_rows)`，第 3 元 `ledger` 及完整 `summary`/`conservation_check` 须完整保留在适配层侧车属性/日志中。<br>3) `ov` 与 `cat_rows` 必须直接来自 A02 `FullPopulationLedger` 输出，仅做无损键名投影（详见第 2.3 与 3.2 节）。 |
| 7 | `FullPopulationLedger` / `aggregate_records` (L262–269, 可选符号) | `FullPopulationLedger(run_label: str = "", learn_calib_cpu_ms: float = 0.0)` (L1601)；`aggregate_records(records, *, learn_calib_cpu_ms: float = 0.0)` (L1509) | **同名匹配** | 已由 A02 公开导出，适配层原样暴露。 |

---

## 2. 数据字段、物理单位无损转换与完整状态表示规范

### 2.1 物理单位与冻结常数精确定义（禁止截断取整与单位混用）

| 物理量 / 常数 | A02 内部精确存储 | 契约无损转换公式与协议常数值 | 禁止事项 |
| :--- | :--- | :--- | :--- |
| **纳秒 → 毫秒（CPU / Wall / Overrun / Latency）** | 精确整数纳秒 `int`（`measured_cpu_ns`, `parent_monitor_cpu_ns`, `combined_cpu_ns`, `measured_wall_ns`, `cpu_overrun_ns`, `wall_overrun_ns`, `termination_latency_ns`） | **`float64 ms = ns / 1_000_000.0`**（不中途四舍五入或截断取整）。<br>*根因*：A02 的 `_ns_to_ms(ns, ndigits=4)`（L121）将 `< 50 ns` 舍入为 `0.0`，可能造成 `strict_cpu_overrun == True` 但四舍五入后 `cpu_overrun_ms == 0.0`（触发 M7(b) `0.0 < cpu_overrun_ms <= 0.20` 假失败）；采用原始 `int ns / 1_000_000.0` 可 100% 保证 `ns > 0 ⇔ ms > 0.0`。 | 严禁使用整数毫秒、严禁中途 `round(..., 4)` 后再参与判定或汇总、严禁用墙钟或常数替代 CPU。 |
| **内存上限 `384 MB` 与 RSS 字节** | `rlimit_as_mb = 384`；`lim_as_bytes = budget.rlimit_as_mb * 1024 * 1024`（L1052）；`/proc/self/status` KiB × `1024`（L204） | **二进制 MiB 定义：`384 MiB = 384 × 1,048,576 = 402,653,184 bytes`**（与 A03 L954 `/ 1048576` 及 A02 L1052/L1571 完全一致，非十进制 `384,000,000`）。 | 严禁混用十进制 `10^6` 与二进制 `2^20`。 |
| **输出字节上限 `64 bytes` 与 UTF-8 截断** | `DEFAULT_MAX_OUTPUT_BYTES = 64`；`enforce_output_byte_budget(..., eos_byte=10, utf8_safe=True)`（L340） | 1) 直接测试截断函数时：先遇 `eos_byte=10` (`\n`) 止于其后，超 `max_output_bytes` 时按 UTF-8 合法字符边界回退（`0` 字节预算输入非空返回 `(b"", False, True)`；`"知识调用\n"` 5 字节预算返回 `("知".encode("utf-8"), False, True)`）。<br>2) **单 episode 外部计量判定（M8）**：`meter_in_process` / `run_callable` 必须保持 `enforce_output_cap=False`，保留原始 `output_bytes_len = len(output.encode("utf-8"))`（`<ABSTAIN>` 计 `0`），使 `output_byte_overrun = (output_bytes_len > budget.max_output_bytes)` 如实置 `True` 且 `output_bytes_len > max_output_bytes`。 | 严禁适配层代为截断超长输出掩盖 `output_byte_overrun`。 |
| **两级超限阈值（严格 vs 容差）** | `_compute_overrun_fields`（L599–645）：基于精确整数纳秒比较 | - `strict_cpu_overrun`: `cpu_ns > round(max_cpu_ms * 1e6)`（`> budget`）<br>- `tol_cpu_overrun`（A02 名 `tolerance_cpu_overrun`）: `cpu_ns > round((max_cpu_ms + 0.20) * 1e6)`（`> budget + 0.20 ms`）<br>- `strict_wall_overrun`: `wall_ns > round(max_wall_ms * 1e6)`（`> budget`）<br>- `tol_wall_overrun`（A02 名 `tolerance_wall_overrun`）: `wall_ns > round((max_wall_ms + 0.50) * 1e6)`（`> budget + 0.50 ms`）<br>- 当 `max_cpu_ms is None` 或 `max_wall_ms is None` 时对应超限恒为 `False` 且 `overrun_ns = 0`。 | 严禁放宽 `2/4/8/12/20 ms` 预算或 `0.20 ms / 0.50 ms` 容差；严禁将 `strict` 与 `tolerance` 合并。 |

### 2.2 单 Episode 记录字段逐项映射表（A02 `MeteredEpisodeRecord` → A03 适配返回记录）

| A03 消费字段名 | 消费探针 | A02 源字段 / 无损映射表达式 | 说明与类型 |
| :--- | :--- | :--- | :--- |
| `ext_cpu_ms` | M2–M7, M10 | **IN_PROCESS**: `rec.measured_cpu_ns / 1_000_000.0`（此时 `parent_monitor_cpu_ns == 0`，恒等于 `combined_cpu_ns`）<br>**SUBPROCESS_ISOLATED**: **`rec.combined_cpu_ns / 1_000_000.0`**（`= (parent_monitor_cpu_ns + measured_cpu_ns) / 1e6`，不丢弃 `parent_cpu`，详见第 3.1 与 4.2 节） | `float`（精确 `float64`） |
| `ext_wall_ms` | M2, M3, M4b, M5, M6, M7, M10 | `rec.measured_wall_ns / 1_000_000.0` | `float` |
| `strict_cpu_overrun` | M2–M5, M7, M10 | IN_PROCESS: `rec.strict_cpu_overrun`<br>SUBPROCESS_ISOLATED: `rec.combined_strict_cpu_overrun`（与 `ext_cpu_ms` 同口径；子进程单独 `rec.strict_cpu_overrun` 同步保存在 `raw_result`） | `bool` |
| `tol_cpu_overrun` | M2, M3, M7, M10 | IN_PROCESS: `rec.tolerance_cpu_overrun`<br>SUBPROCESS_ISOLATED: `rec.combined_tolerance_cpu_overrun`（子进程单独 `rec.tolerance_cpu_overrun` 同步保存在 `raw_result`） | `bool`（**修复 `tol_` vs `tolerance_` 命名差异**） |
| `cpu_overrun_ms` | M3, M7 | IN_PROCESS: `rec.cpu_overrun_ns / 1_000_000.0`<br>SUBPROCESS_ISOLATED: `max(0, rec.combined_cpu_ns - round(rec.budget_cpu_ms * 1e6)) / 1_000_000.0`（当 `budget_cpu_ms is not None` 否则 `0.0`） | `float`（无损 `ns / 1e6`） |
| `strict_wall_overrun` | M7 | `rec.strict_wall_overrun` | `bool` |
| `tol_wall_overrun` | M7 | `rec.tolerance_wall_overrun` | `bool`（**修复 `tol_` vs `tolerance_` 命名差异**） |
| `wall_overrun_ms` | 诊断/审计 | `rec.wall_overrun_ns / 1_000_000.0` | `float` |
| `output` / `channel` | M2, M6, M9, M10 | `rec.output` / `rec.channel` | `str` |
| `output_bytes_len` / `output_byte_overrun` | M8 | `rec.output_bytes_len` / `rec.output_byte_overrun` | `int` / `bool` |
| `hard_killed` | M2, M3, M4b, M6 | `rec.hard_killed` | `bool` |
| `exception_raised` | M2 | `rec.exception_type is not None` | `bool` |
| `raw_result` | M3（及全量审计） | 完整字典，必含：`worker_cpu_ms` (`rec.measured_cpu_ns / 1e6`)、`child_cpu_ms` (`rec.measured_cpu_ns / 1e6`)、`direct_child_cpu_ms` (`rec.direct_child_cpu_ns / 1e6`)、`descendants_cpu_ms` (`rec.descendants_cpu_ns / 1e6`)、`parent_monitor_cpu_ms` (`rec.parent_monitor_cpu_ns / 1e6`)、`combined_cpu_ms` (`rec.combined_cpu_ns / 1e6`)、`child_strict_cpu_overrun` (`rec.strict_cpu_overrun`)、`child_tolerance_cpu_overrun` (`rec.tolerance_cpu_overrun`)、`cpu_accounting_source` (`rec.cpu_measurement_source`)、`cpu_is_estimated` (`rec.cpu_is_estimated`)、`execution_mode`、`outcome_class`、`termination_reason`、`exit_code`、`termination_signal`、`signal_sent`、`signal_sent_num`、`termination_latency_ms` (`rec.termination_latency_ns / 1e6`)、`reaped_process_count`、`peak_rss_bytes`、`rlimit_as_bytes`、`rlimit_as_applied`、`exception_type`、`exception_message`、`a02_record`（原始 `rec.to_dict()` 完整拷贝） | `Dict[str, Any]` |

### 2.3 六类运行结果与异常/强杀状态全量表示表

| 实际运行情形 | `output` | `exit_code` | `termination_signal` | `termination_reason` | `hard_killed` | `exception_type` | `outcome_class` (A02) | 账本计入规则 |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :--- | :--- |
| **正常返回（可解正确/错误）** | 求解输出字符串 | `0` | `None` | `"NORMAL"` | `False` | `None` | `"CORRECT"` / `"WRONG"` / `"PROBE_COMPLETED"` | 100% 计入 `global_all_episodes` 与 `SOLVABLE` / `SYNTHETIC_PROBE` |
| **主动拒识（合作预算或模型拒识）** | `"<ABSTAIN>"` | `0` | `None` | `"COOPERATIVE_BUDGET_ABSTAIN"` 或 `"NORMAL"` | `False` | `None` | `"ABSTAIN_SOLVABLE"` / `"PROBE_COMPLETED"` | 100% 计入总 CPU/wall/超限（含超预算延迟拒识） |
| **不可辨识样本（`B7`/`H6`/`U6`）** | `"<ABSTAIN>"` 或幻觉串 | `0` | `None` | `"NORMAL"` / `"COOPERATIVE_BUDGET_ABSTAIN"` | `False` | `None` | `"UNIDENTIFIABLE_ABSTAIN"` / `"UNIDENTIFIABLE_WRONG"` | **100% 计入 `global_all_episodes`**（总样本数、总 CPU、严格/容差超限、最大超限） |
| **未捕获异常（含 `MemoryError` / `RLIMIT_AS`）** | `"<ABSTAIN>"` | IN_PROC: `None`<br>SUBPROC: `0`（IPC 回传） | `None` | `"RUNTIME_EXCEPTION"` 或 `"MEMORY_LIMIT"` | `False` | 如 `"RuntimeError"`, `"MemoryError"` | `"RUNTIME_EXCEPTION"` | 100% 计入 `exceptions`、总 CPU/wall/超限，不中断套件 |
| **看门狗超时强杀（CPU 或 Wall 越界）** | `"<ABSTAIN>"` | `None` | `9` (`SIGKILL`) | `"WATCHDOG_CPU_LIMIT"` 或 `"WATCHDOG_WALL_LIMIT"` | `True` | `None` | `"TIMEOUT_KILLED"` | 100% 计入 `hard_kills`、`wait4` 真实子进程树 CPU、`parent_monitor_cpu` 与两级超限 |
| **外部信号终结（如 `SIGXCPU`/`SIGSEGV`）** | `"<ABSTAIN>"` | `None` | 实际信号号 | `"WATCHDOG_CPU_LIMIT"`(`SIGXCPU`) 或 `"SIGNAL_TERMINATED"` | `True` | `None` | `"SIGNAL_KILLED"`（`SIGXCPU` 为 `"TIMEOUT_KILLED"`） | 100% 计入 `hard_kills` 与真实 `wait4` 消耗 |

### 2.4 严格 Fail-Closed 缺失/冲突字段规则

适配层映射 A02 输出（单条 `MeteredEpisodeRecord` 或账本 `summary`/`cat_rows`）时：
1. **禁止静默兜底**：任何契约规定的必填字段缺失、`cpu_is_estimated is True`、类型不符（如期望 `int` 却得 `None`）、或 `conservation_check["all_conserved"] is not True` 时，**必须立即抛出显式异常并使验证器记录 `FAIL / BLOCKED`**；
2. **严禁**填默认 `0`、`0.0`、`False`、`""` 或跳过异常记录来“平滑通过”；
3. **保留全部真实字段**：原始 `MeteredEpisodeRecord.to_dict()` 与 `FullPopulationLedger.summarize()` 全部键须完整保留在侧车结构中供 GPT 独立复核。

---

## 3. 两大高危失真防线显式定界

### 3.1 防线一：防双计与父/子 CPU 归属恒等式

`audit_a02_metering.py` 在 `M2`/`M3`/`M4`/`M5`/`M6`/`M9` 中均采用外层包裹调用形式：
`rec = a02.run_measured(lambda: iso.execute_episode(prompt, budget), budget)`。

1. **单次执行铁律（`1×` Execution）**：目标载荷 `solver.solve_episode(...)` 在每次 `run_measured(...)` 调用中**有且仅允许执行 1 次**，严禁先试跑再计时或二次执行。
2. **禁止 `meter_in_process` 二次包裹 `SubprocessIsolatedRunner`**：
   - `meter_in_process`（L698–734）会读取父进程累计 `resource.getrusage(RUSAGE_CHILDREN)` 增量并硬编码 `hard_killed=False`、`execution_mode="IN_PROCESS"`、`rlimit_as_applied=False`。
   - 因此，当 `iso.execute_episode(prompt, budget)` 已调用 A02 `SubprocessIsolatedRunner.run_callable(...)` 完成子进程隔离与 `os.wait4` 回收后，须返回带有明确类型标记（如封装对象 `_SubprocessMeteredEnvelope(record=rec)`）的真实 `MeteredEpisodeRecord`；外层 `ExternalEpisodeMeter.run_measured(fn, budget)` 执行 `res = fn()` **1 次**，若识别到 `_SubprocessMeteredEnvelope`（且其 `record.execution_mode == "SUBPROCESS_ISOLATED"`），**必须直接透传映射该 `MeteredEpisodeRecord`，严禁再调用 `meter_in_process` 或叠加父进程累计 `RUSAGE_CHILDREN` 增量**；仅当 `fn()` 未经 `SubprocessIsolatedRunner`（纯进程内求解）时，才调用 `meter_in_process(fn, budget, ...)`。
   - *实现细节防漏*：为确保纯进程内调用也在 `meter_in_process` 内计时且不执行两次 `fn()`，适配层可通过线程局部上下文栈（`execute_episode` 调用前设置标志，或在 `run_measured` 中先取 `t_cpu0`/`t_wall0` 仅作外层校验而对纯进程内路径直接走 `meter_in_process`）：具体地，当 `IsolatedSubprocessExecutor.execute_episode` 仅可在 `run_measured` 内部被调用时，若 `run_measured` 无法事前静态区分 `fn` 是否调用 `iso.execute_episode`，则 `run_measured` 应直接调用 `meter_in_process` **仅当不处于子进程上下文**，或者采用 **单次执行分派**：
     - 入口记录 `mem0`, `ru_ch0`, `t_cpu0`, `t_wall0` → 执行 **1 次** `out = fn()`（捕获异常）。
     - 若 `isinstance(out, _SubprocessMeteredEnvelope)`：直接取 `rec = out.record`（该 `rec` 已由 A02 `SubprocessIsolatedRunner` 完整完成 `os.wait4` 与父进程 `CLOCK_PROCESS_CPUTIME_ID` 计时），**完全忽略外层 `ru_ch1 - ru_ch0`（彻底杜绝与 `wait4` 重复相加！）**，并校验外层未产生显著额外未计父进程开销；
     - 否则（普通 `dict` 返回或进程内抛出异常）：**禁止重复执行 `fn()`**！此时有两种合规路径：（a）若 `audit_a02_metering.py` 的 `fn` 为标准 lambda，最干净且完全复用 A02 `meter_in_process` 的方式是：在 `IsolatedSubprocessExecutor.execute_episode` 返回 `_SubprocessMeteredEnvelope` 时，让 `ExternalEpisodeMeter.run_measured` 直接调用 A02 的 `meter_in_process` 仅用于非子进程路径是不可能事先预知 `fn` 的——**除非**在 `execute_episode` 中先记录 `SubprocessIsolatedRunner` 返回的 `rec` 至实例属性 `last_subprocess_record`，让 `run_measured` 传入 `meter_in_process(wrapped_fn, ...)` 时发现 `last_subprocess_record` 被写入，则直接以 A02 `SubprocessIsolatedRunner` 的真实 `MeteredEpisodeRecord` 作为权威结果返回（抛弃外层 `meter_in_process` 的重复 `RUSAGE_CHILDREN` 壳记录）！
     - **校验该路径的完美性质**：
       1. `fn()` 严格仅执行 **1 次**；
       2. 纯进程内路径（`M1`/`M2(1..5)`/`M7`/`M8`/`M10`）100% 由 A02 生产 `meter_in_process` 计量（含其异常捕获与隐藏子进程检测）；
       3. 子进程路径（`M2(6)`/`M3`/`M4`/`M5`/`M6`/`M9`）100% 由 A02 生产 `SubprocessIsolatedRunner` 计量（保留完整 `hard_killed`, `termination_signal`, `wait4` `child_cpu`, `parent_monitor_cpu`, `combined_cpu`, `rlimit_as_applied`），外层 `meter_in_process` 的 `RUSAGE_CHILDREN` 增量**绝不叠加**到 `SubprocessIsolatedRunner` 结果上！
3. **CPU 归属恒等式（零双计、零隐匿）**：
   - `parent_cpu_ns` $\equiv$ `rec.parent_monitor_cpu_ns`（A02 `SubprocessIsolatedRunner` 在 `fork` 前至全部 `wait4` 回收后以父进程自身 `CLOCK_PROCESS_CPUTIME_ID` 测得的监控开销，L1056→L1301→L1326）；
   - `child_cpu_ns` $\equiv$ `rec.measured_cpu_ns = rec.direct_child_cpu_ns + rec.descendants_cpu_ns`（A02 对直接子进程及 `PR_SET_CHILD_SUBREAPER` 回收的全部后代逐 PID 调用 `os.wait4(pid, 0)` 累加的真实 `ru_utime + ru_stime`，L1267–1325）；
   - **`combined_cpu_ns` $\equiv$ `parent_cpu_ns + child_cpu_ns` $\equiv$ `rec.combined_cpu_ns`**（L1327）；
   - 严禁将父进程累计 `RUSAGE_CHILDREN` 增量再加到 `child_cpu_ns` 上（杜绝 `2×` 双计）；**严禁丢弃 `parent_cpu_ns` 掩盖父进程监控开销**。

### 3.2 防线二：三元组映射与 M1 / M4 / M8 职责红线

1. **三元组 → 二元组精确映射（`evaluate_suite_full_population` → `eval_unified_external`）**：
   - 调用：`summary, a02_cat_rows, ledger = evaluate_suite_full_population(model_factory, suites_by_seed, seeds, categories, budget, learn_calib_cpu_ms=float(learn_calib_cpu_ms))`（`M1` 使用默认 `execution_mode="IN_PROCESS"` 与 `unid_cats` 含 `B7_Unidentifiable_And_Adversarial`）。
   - **强制前置断言**：检查 `summary["conservation_check"]["all_conserved"] is True` 且 `summary["global_all_episodes"]["any_estimated_cpu"] is False`，不满足即报错 `BLOCKED`。
   - **第 3 元侧车保留**：将完整 `(summary, ledger, ledger.to_episode_rows())` 保存在适配层侧车属性与诊断日志中，不得丢弃。
   - **`ov`（第 1 元）直接取自 `summary["global_all_episodes"]`（禁止适配层手算重聚！）**：
     - `total_all_episodes` / `total_episodes` ← `g["total_episodes"]`
     - `strict_cpu_overruns` ← `g["strict_cpu_overruns"]`
     - `tol_cpu_overruns` ← `g["tolerance_cpu_overruns"]`
     - `max_cpu_overrun_ms` ← `g["max_cpu_overrun_ns"] / 1_000_000.0`
     - `total_ext_cpu_ms` ← `g["total_measured_cpu_ns"] / 1_000_000.0`
     - `strict_wall_overruns` / `tol_wall_overruns` ← `g["strict_wall_overruns"]` / `g["tolerance_wall_overruns"]`
     - `output_byte_overruns` ← `g["output_byte_overruns"]`
     - 并原样保留 `g`、`conservation_check`、`solvable_accuracy_view`、`unidentifiable_abstention_view` 全部原始键。
   - **`cat_rows`（第 2 元）直接逐行映射自 `a02_cat_rows` 与 `summary["by_category"][cat]`**：
     - `total` ← `row["total_episodes"]`（M1 L426 直接字典索引 `b1_row["total"]`）
     - `mean_ext_cpu_ms` ← `(c_agg["total_measured_cpu_ns"] / max(1, c_agg["total_episodes"])) / 1_000_000.0`（M1 L426 直接字典索引 `b1_row["mean_ext_cpu_ms"]`）
     - `tol_cpu_overruns` ← `row["tolerance_cpu_overruns"]`
     - `tol_wall_overruns` ← `row["tolerance_wall_overruns"]`
     - `max_cpu_overrun_ms` ← `c_agg["max_cpu_overrun_ns"] / 1_000_000.0`
     - 保留 `row` 全部原始键（`category`, `strict_cpu_overruns`, `total_episodes`, `mean_measured_cpu_ms` 等）。
2. **`M1` 职责红线**：全样本汇总必须 100% 取自 A02 生产 `FullPopulationLedger`（`evaluate_suite_full_population`），**严禁适配层遍历原始 episode 自行重算汇总**。
3. **`M4` 职责红线**：进程组与逃逸孙进程清理（`os.setsid()` + `PR_SET_CHILD_SUBREAPER` + `os.killpg` + `os.wait4`）必须 100% 由 A02 生产 `SubprocessIsolatedRunner` 完成，**严禁适配层代执行任何 `os.kill` / `os.killpg` / 进程清理**。
4. **`M8` 职责红线**：适配层必须保持 `enforce_output_cap=False`，**严禁适配层代为裁剪超长输出**（否则会掩盖 `output_byte_overrun`）。

---

## 4. 硬性语义冲突披露（`STATUS = BLOCKED`）

逐行核验冻结 `55dd9ad:audit_a02_metering.py` 与锁定 `eb5bf8b:resource_meter_r3.py` 及 A02 同机实测日志 `eb5bf8b:rounds/gen21-r3/metering/data/parent_child_accounting_comparison.csv` 后，确认存在 **两项无法通过无损适配层弥合的硬性语义冲突**：

### 4.1 硬冲突 `HC1`：A02 实时子进程树 CPU 硬截断 vs A03 冻结探针 `M3`/`M4a`/`M4b`/`M5` 的“仅墙钟截断”假设

- **A02 生产行为（`resource_meter_r3.py:1197–1214`）**：
  - `SubprocessIsolatedRunner` 在看门狗主循环中对 `[c_pid] + _collect_descendant_pids(c_pid)` 实时汇总 `clock_getcpuclockid(pid)`，一旦 `live_cpu_ns >= trigger_cpu_ns`（即 `max_cpu_ms`），立即触发 `WATCHDOG_CPU_LIMIT` 并以 `SIGKILL` 强杀整个进程树。
  - A02 同机实测佐证（`parent_child_accounting_comparison.csv`）：
    - `INFINITE_CPU`（`max_cpu=4.0 ms, max_wall=20.0 ms`，5 次）：均在 `measured_wall_ms = 6.03–7.44 ms` 被 `WATCHDOG_CPU_LIMIT` 强杀，`measured_wait4_cpu_ms = 4.56–6.05 ms`、`combined_cpu_ms = 6.01–7.42 ms`（绝不会运行到 `20.0 ms`）。
    - `GRANDCHILD_CPU_BUSY`（`max_cpu=4.0 ms, max_wall=20.0 ms`，5 次）：实时侦测到孙进程 CPU 超 `4.0 ms` 后在 `6.75–8.11 ms` 强杀，`measured_wait4_cpu_ms = 5.01–6.37 ms`、`combined_cpu_ms = 6.72–8.08 ms`。
- **A03 冻结探针硬断言（`audit_a02_metering.py`）**：
  - **`M3`（L541–549, L575–591）**：对 `PROBE:SPIN_FOREVER` 传入 `max_cpu_ms=5.0` 搭配 `max_wall_ms ∈ {15.0, 25.0, 45.0}`，却硬断言：
    1. `s_spin25["ext_cpu_ms"] >= 12.0` 且 `s_spin25["cpu_overrun_ms"] >= 7.0`；
    2. `s_spin45["ext_cpu_ms"] - s_spin15["ext_cpu_ms"] >= 15.0`；
    3. 若导出 `execute_noncooperative_probe("INFINITE_CPU", wall_budget_ms=15.0, cpu_budget_ms=4.0)`（L599–606），硬断言 `worker_cpu_ms >= 6.0`。
    - *冲突证明*：在 A02 真实 CPU 看门狗下，`spin_15` / `spin_25` / `spin_45` 均在 `~5.5–8.5 ms` 被 `WATCHDOG_CPU_LIMIT` 截停，**`spin_25 < 12.0 ms` 且 `spin_45 - spin_15 ≈ 0 ms < 15.0 ms` 数学上必然触发 `M3 FAIL`**（不是 A02 漏计 CPU，而是 A02 比 R2 墙钟截断更严格地执行了 `max_cpu_ms=5.0` 实时抢占）。
  - **`M4a`（L649–653）**：`PROBE:GRANDCHILD_COMPLETE:15.0` 传入 `max_cpu_ms=5.0, max_wall_ms=80.0`，硬断言 `cpu_4a >= 11.0`。A02 实时进程树 CPU 看门狗会在孙进程烧满 `5.0 ms` 时即行强杀（约 `6–9 ms`），不等孙进程跑完 `15.0 ms`，**导致 `M4a FAIL`**。
  - **`M4b`（L658–677）**：`PROBE:GRANDCHILD_INFINITE` 传入 `max_cpu_ms=6.0, max_wall_ms=30.0`，硬断言 `cpu_4b >= 10.0`。A02 在约 `6.5–8.5 ms`（子进程树 CPU）即完成强杀并清理全部孤儿进程，**导致 `cpu_4b < 10.0` 触发 `M4b FAIL`**。
  - **`M5`（L716, L723, L727, L746, L754）**：`ep4_kill_spin20` 与 `ep8_kill_spin20_again` 传入 `max_cpu_ms=5.0, max_wall_ms=20.0` 执行 `PROBE:SPIN_FOREVER`，硬断言 `ep4 >= 10.0` 且 `ep8 >= 10.0`。A02 在 `max_cpu_ms=5.0` 处提前强杀，**必然触发 `M5 FAIL`**。
- **不可无损适配原因**：若适配层擅自篡改/清空传入 A02 的 `max_cpu_ms=None` 以“绕过”A02 实时 CPU 守卫，等于在验收阶段**关闭 A02 核心生产 CPU 限额机制**，严重违背无损适配与禁止掩盖不等价语义原则。

### 4.2 硬冲突 `HC2`：真实父进程监控 CPU 归属（`combined_cpu = parent_cpu + child_cpu`）vs A03 冻结 `M3`/`M5` 休眠强杀 CPU 上限

- **A02 生产行为与同机实测（`resource_meter_r3.py:1192–1226`, `parent_child_accounting_comparison.csv`）**：
  - `SubprocessIsolatedRunner` 看门狗以 `0.1–0.4 ms` 步长轮询 `/proc/<pid>/task/*/children` 与 `clock_getcpuclockid(pid)`。
  - A02 同机实测 `SLEEP_STALL`（仅 `6.0 ms` 墙钟预算，5 次）：`measured_wait4_cpu_ms`（`child_cpu`）为 `1.110–1.265 ms`，而 **`parent_monitor_cpu_ms`（`parent_cpu`）高达 `1.564–2.065 ms`**，两者之和 **`combined_cpu_ms = 2.775–3.320 ms`**（在 `6.0 ms` 墙钟下即已超过 `2.5 ms`；在 `M3` `25.0 ms` 与 `M5` `15.0 ms` 休眠强杀下，轮询次数约增至 2.5–4 倍，父进程监控 CPU 开销将更高）。
- **A03 冻结探针硬断言（`audit_a02_metering.py`）**：
  - **`M3`（L573）**：对 `PROBE:SLEEP_FOREVER`（`max_cpu_ms=5.0, max_wall_ms=25.0`）硬断言 `s_sleep25["ext_cpu_ms"] < 2.5` 且 `strict_cpu_overrun is False`。
  - **`M5`（L750, L756–757）**：同时硬断言 `ep6_kill_sleep15 < 4.5`（L750）以及全局守恒比 `0.65 <= sum(ep_cpus) / (os_children_delta + os_parent_delta) <= 1.25`（L756–757）。
- **不可无损适配原因**：
  - 按反掩盖原则将 `ext_cpu_ms` 映射为真实 `combined_cpu_ms`（不丢弃 `parent_monitor_cpu_ms`），可保持 `M5` 总量守恒，但会如实暴露 A02 轮询监控开销并导致 `M3 sleep_25`（`< 2.5 ms` 且可能突破 `5.0 ms` 严格超限）与 `M5 ep6_sleep`（`< 4.5 ms`）失败；
  - 若为了凑过 `M3 sleep_25 < 2.5 ms` 而丢弃 `parent_monitor_cpu_ms`（仅报 `child_cpu_ms`），则**直接违反禁止丢弃 `parent_cpu` 掩盖监控开销的红线**，且可能破坏 `M5` 全局 OS 守恒比下界 `0.65`。
  - *工程实质*：`HC2` 同时暴露了 A02 看门狗在休眠等待期间的高频 `/proc` 轮询真实 CPU 开销（约每 `6 ms` 墙钟消耗 `1.6–2.1 ms` 父进程 CPU），属须由 **GPT 审核与用户裁决** 的真实工程事实，绝不可由适配层隐藏。

### 4.3 `M1–M10` 逐探针契约兼容性矩阵

| 探针 | 第一层（符号/字段/单位） | 第二层（语义兼容性） | 契约裁定 | 说明 |
| :---: | :--- | :--- | :---: | :--- |
| **M1** | 需 `eval_unified_external` 三元组→二元组与键名投影 | 无语义冲突（进程内 `FullPopulationLedger`） | **ADAPTABLE** | 严禁适配层重算汇总 |
| **M2** | 需 `run_measured` + `tol_cpu_overrun` + `exception_raised` | 无硬冲突；但子进程项 `max_cpu=2.0ms` 要求 `cpu >= 2.5ms`（A02 实测 `child=2.54–5.82ms`, `combined=3.84–7.15ms`，子进程口径逼近边界） | **ADAPTABLE (边界注记)** | 保持 `1×` 执行与零双计 |
| **M3** | 需 `IsolatedSubprocessExecutor` + `raw_result` 字段投影 | 触发 **`HC1`**（`spin25 >= 12ms`, `spin45 - spin15 >= 15ms`, `noncoop >= 6ms`）与 **`HC2`**（`sleep25 < 2.5ms`） | **`BLOCKED` (`HC1`+`HC2`)** | 严禁适配层删去 `max_cpu_ms` 或丢弃 `parent_cpu` |
| **M4** | 需 `IsolatedSubprocessExecutor` 透传 | 触发 **`HC1`**（`M4a`: `5ms` CPU 限额下断言 `>= 11ms`；`M4b`: `6ms` CPU 限额下断言 `>= 10ms`） | **`BLOCKED` (`HC1`)** | 严禁适配层代执行 `kill/killpg` 或绕过 CPU 守卫 |
| **M5** | 需 `IsolatedSubprocessExecutor` 透传 | 触发 **`HC1`**（`ep4/ep8` 在 `5ms` CPU 限额下断言 `>= 10ms`）与 **`HC2`**（`ep6_sleep < 4.5ms` vs 含父开销总守恒） | **`BLOCKED` (`HC1`+`HC2`)** | 严禁双计 `RUSAGE_CHILDREN` 或隐匿 `parent_cpu` |
| **M6** | 需 `IsolatedSubprocessExecutor` 透传 | 无硬冲突（`spin` ~7–8ms / `sleep` ~12.5–13.5ms 均 `<= 15.5ms`） | **ADAPTABLE** | 保持真实 `perf_counter_ns` 墙钟 |
| **M7** | 需 `tol_*` 命名投影与无损 `ns / 1e6` | 无语义冲突（进程内 `meter_in_process`） | **ADAPTABLE** | 严禁四舍五入截断 `cpu_overrun_ms` |
| **M8** | 透传 `enforce_output_byte_budget`，保持 `enforce_output_cap=False` | 无语义冲突 | **ADAPTABLE** | 严禁适配层代为截断超长输出 |
| **M9** | 别名 `read_os_memory_bytes` + 透传 `rlimit_as_mb=384` | 无语义冲突（`384 MiB = 402,653,184 B`） | **ADAPTABLE** | 须向 `EpisodeBudgetSpec` 透传执行器 `rlimit_as_mb` |
| **M10** | 需 `run_measured` + `tol_cpu_overrun` | 无语义冲突（进程内 R2 4ms 压力 + B7 seed=42） | **ADAPTABLE** | 不改动 R2 任何算法源码 |

---

## 5. 代码所有权边界与后续裁决出口（供 GPT / 用户审定）

1. **严格所有权边界**：
   - `A03`：独占兼容适配层编写权（`rounds/gen21-r3/validation/`）；**未经 GPT 审核与用户明确授权，不得篡改已冻结的 `55dd9ad...` 四项文件**，亦不得在适配层中削弱 `max_cpu_ms` 或隐匿 `parent_monitor_cpu_ns`。
   - `A02`：独占生产计量源码（`rounds/gen21-r3/metering/`），当前严格处于 **`WAIT_FOR_A03`** 冻结态（`eb5bf8b...`）。
   - `A06`：仅维护 `integration/v3-first/` 契约与依赖锁，不写适配代码、不改 A02/A03 源码、不代替 GPT/用户裁决。
2. **提交 GPT 独立审核与用户裁决的客观议题（A06 不做单方决策）**：
   - **议题 1（`HC1` 语义口径裁定）**：确认 A02 实时子进程树 CPU 硬截断（`clock_getcpuclockid`）是否为期望生产能力；若是，则 `M3`/`M4a`/`M4b`/`M5` 中需构造大超限或完整孙进程烧时的测试项需在 GPT/用户书面授权下明确独立验收口径（例如：在忠实保留 `audit_a02_metering.py` 冻结原件运行一次实测留痕的同时，由 GPT 裁定是否批准补充与实时 CPU 守卫相容的对照验收探针，而非篡改适配层）。
   - **议题 2（`HC2` 父进程监控开销裁定）**：A02 看门狗在休眠等待期间每 `6 ms` 约消耗 `1.56–2.06 ms` 父进程 CPU（高频 `/proc` 轮询），属于真实工程观测；由 GPT 审核并由用户决定是否在 A03 实测确认后授予 `A02` 有限 1 次定向优化额度（降低休眠期 `/proc` 轮询开销），并在 `M3`/`M5` 中同步明确 `child_cpu` 与 `combined_cpu` 的双轨核验标准。
   - **议题 3（门禁保持不变）**：无论上述裁定结果如何，`Ω-LPM-R2` 保持 **`NOT FROZEN`**，`G4` 保持 **`FAIL`**，`H01` 保持 **`HOLD`**，本轮严禁启动正式 `A/B/C/D` 盲测、Gen-22、H01、产品 Agent、Ω-Q 或采购。
