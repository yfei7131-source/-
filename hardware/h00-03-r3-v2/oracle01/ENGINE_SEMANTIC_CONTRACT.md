# PROJECT Ω-H / H00-ORACLE-01 — 自主计算引擎最小工程接口与语义契约（草案 V1）

- **契约标识**：`OMEGA_ENGINE_SEMANTIC_CONTRACT_V1_DRAFT`
- **制定窗口 / 职责边界**：`A04`（仅负责计算语义、正确性、确定性、生命周期与等价验收契约；工作负载剖析、成本模型与优化 CPU 基线规划由 `A05` 负责，本契约不重复 `A05` 任务）
- **硬件中立与门禁声明**：本契约严格**硬件无关**，不预设 CPU/SIMD/GPU/NPU/FPGA/ASIC 形态；**不冻结正式计算体系结构**；`H01` 与 `G5` 维持 **`HOLD`**；物理能效维持 **`UNMEASURED`**；与 `resource_guard_r2.py` 相关的外部计量细则保留 `[PRE-A02-GUARD]` 占位以承接 `A02` 最终审核锁定版本。

---

## 1. 契约设计原则（继承自 Gen-18 ABI V2.2 经验并修正其缺口）

1. **纯 C ABI 边界 + 不透明句柄**：沿用 `omega_engine_abi_v2_r2.h` 的 `extern "C"`、显式 `(major, minor)` 版本查询、`default_config`、不透明句柄及负错误码返回约定，**严禁 C++ 异常跨越 ABI 边界**。
2. **禁止死字段（修正 Gen-18 缺口）**：`OmegaR2RunStats` 中 `ppmd_ms..gate_mix_ms` 声明但恒为 `0.0` 的问题不得重演；本契约要求所有声明的统计字段要么按定义精确填充，要么配套显式 `validity_mask` / `UNMEASURED` 哨兵标记。
3. **语义正确性与实时性能完全解耦**：任何编译型后端必须先在**确定性逻辑预算模式（Mode E1）**与 Python Oracle 逐例等价通过，并在**实时预算模式（Mode E2）**通过安全/拒识合规检验后，才允许进入独立性能计时。

---

## 2. 运算输入输出契约

引擎对外暴露 5 类最小逻辑原语（C ABI / 宿主绑定均可一对一映射）：

### 2.1 版本握手与配置初始化
- `omega_eng_abi_version(int32_t *major, int32_t *minor, uint64_t *feature_flags)`
- `omega_eng_default_config(OmegaEngineConfig *cfg)`
- `omega_eng_create(const OmegaEngineConfig *cfg, OmegaEngine **out_eng) -> OmegaStatus`
- `omega_eng_destroy(OmegaEngine *eng)`
- 配置项必须包含合法范围校验（模仿 `omega_engine_v2_r2.cpp:L1488-L1500`）：`max_synth_evals > 0`、`max_output_bytes >= 0`、`max_memory_bytes > 0`、`atq_max_window > 0`、`atq_max_edges > 0`、`value_abs_bound > 0`（`Ω-LPM-R2` 默认 `100_000_000`）、浮点预算参数必须 `std::isfinite()` 且 `> 0`（或显式 `NaN`/负值禁用哨兵 `-1.0` 并在文档中无歧义定义）。

### 2.2 情景级统一求解接口（`solve_episode`）
对应 `omega_lpm_r2.py:L1716-L1858`：
- **输入**：
  - `const uint8_t *prompt_utf8, size_t prompt_len`（UTF-8 编码，显式长度，不依赖 NUL 终止符）
  - `const OmegaEpisodeBudget *budget`（包含 `max_evals`、`max_cpu_ns`、`max_wall_ns`、`max_output_bytes`、`budget_mode`）
  - `OmegaSolveFlags flags`（`online_feedback`、`enable_span`、`enable_oe_synth`、`enable_atq`、`enable_mitm`、`enable_gcd_mod`、`deterministic_logical_mode`）
- **输出**：
  - `uint8_t *out_buf, size_t out_cap, size_t *out_len`（非拒识时写入经 UTF-8 安全字节预算截断的输出字节）
  - `OmegaEpisodeResult *out_res`：必须包含：
    - `OmegaOutcomeKind outcome`：`OUTCOME_SOLVED` / `OUTCOME_ABSTAIN`
    - `OmegaChannelId channel`：`CH_SPAN_PROG` / `CH_OE_SYNTH` / `CH_ATQ_GRAPH` / `CH_NONE`
    - `OmegaRefusalCode refusal_code`（见第 6 节枚举）
    - `double mdl_gain_bits`, `double confidence`
    - `uint32_t winning_ast_size`, `uint8_t eos_reached`, `uint8_t output_truncated`, `uint8_t budget_exceeded`
    - `uint32_t trip_stage_id`
    - 可选 `OmegaSynthStats *out_stats`（`evals`, `prim_ops`, `mitm_lookups`, `canon_pruned`, `bank_size`, `elem_bank_size`, `macros_invoked`, `stage_solved`, `delta_r2_bin`, `e2e_cpu_ns`, `e2e_wall_ns`）与可选 `OmegaAstTrace *out_trace`（供等价验证导出 `winning_ast` 规范序列）。
- **多通道仲裁顺序**（严格对齐 `omega_lpm_r2.py:L1739-L1841`）：
  1. 解析器先运行 `parse_fewshot_mdl`；若 `AMBIGUOUS_SEPARATOR` 或预算超限则立即返回 `OUTCOME_ABSTAIN`。
  2. `len(demos) >= 2` 尝试 `SpanProgram`；若全部 demo 与 query 可解析为等元整数元组（`len(demos) >= 1`, `len(q_n) >= 1`）标记 `numeric_episode = true` 并运行组合合成器（要求 `len(samples) >= 4`）。
  3. 仅当 `not numeric_episode && candidates.empty()` 时尝试 `CycleSafeBoundedATQ`。
  4. 多候选竞争按 `mdl_gain_bits` 降序稳定排序（`SpanProgram` 与 `OE_SYNTH` 平局时先插入者胜）。

### 2.3 独立数值合成与只读批处理接口
- `omega_eng_synthesize_numeric(eng, samples, n_samples, arity, query_inputs, budget, out_pred, out_res, out_stats)`：跳过文本解析直接验证 `OP_L1–OP_L5` 语义，便于隔离测试整数签名与 MITM 等价性。
- `omega_eng_solve_batch_readonly(const OmegaEngine *base_eng, prompts[], lens[], batch_size, num_threads, budget, out_results[])`：继承 `omega_r2_eval_batch_mt` 模式，要求 `base_eng` 处于只读冻结库状态（`online_feedback == 0`），每个工作线程独占局部情景竞技场（arena）与 `ATQ`/银行缓冲，保证与单线程逐例结果**比特级一致**。

### 2.4 离线知识库学习与校准接口
- `omega_eng_wake_sleep_compress(eng, wake_tasks, n_tasks, max_macros, out_admitted_stats)`：对应 `omega_lpm_r2.py:L1576-L1619`，在无时间预算或显式离线预算下提取并编译 `LearnedSubroutine`，同时重建扁平寄存器字节码表。
- `omega_eng_calibrate_counterfactual(eng, val_prompts, n_val, out_calib_stats)`：对应 `omega_lpm_r2.py:L1621-L1695`，基于纯基元基线执行可交换经验贝叶斯（Empirical Bayes）后验更新。

---

## 3. 数据类型与溢出语义契约（核心防失配条款）

针对 `omega_lpm_r2.py` 与 C++17 的底层算术差异，本契约强制规定：

| 语义项 | 契约规定 | 溯源依据 |
| :--- | :--- | :--- |
| **基本签名整数类型** | 签名通道为定长有符号 `int64_t[m]`（`m = n_samples`，当前观察 `m ∈ [4, 64]`），中间值域硬约束 `\|v\| <= value_abs_bound`（`Ω-LPM-R2` 为 `100_000_000`）。 | `omega_lpm_r2.py:L510, L587, L781`; A05 `OP_L3` |
| **防 C++17 有符号溢出 UB** | 所有 `add`、`sub`、`mul` 中间运算**严禁在原生 `int64_t` 上直接执行后才判断**（防止提示词大整数引发有符号溢出 UB）。必须使用 `__int128` 提升或 `__builtin_{add,sub,mul}_overflow` 检测，溢出或 `\|res\| > value_abs_bound` 一律返回 `INVALID_SIG (None)`。 | `omega_engine_v2_r2.cpp:L2109-L2115` 复用范式；`omega_lpm_r2.py:L1780-L1788` |
| **提示词整数解析边界** | `_INT_RE` 解析出的十进制字符串若超出 `int64_t` 可表示范围，实现必须在解析阶段显式返回 `OUTCOME_ABSTAIN`（或进入可选扩展 BigInt 路径），严禁静默截断或回绕。 | `omega_lpm_r2.py:L1780-L1788` |
| **欧氏非负取模（`mod` 与 `mod_banks`）** | 对 `a mod p`（要求 `p >= 2`），必须采用**Python 欧氏非负余数语义**：`r = a % p; if (r < 0) r += p;`（使 `0 <= r < p`），严禁直接使用 C++ 向零截断 `%`。当 `p <= 1` 时返回 `INVALID_SIG`。 | `omega_lpm_r2.py:L504-L507, L1009, L1052-L1053` |
| **MITM 精确整除（`mul` 逆元）** | 仅在所有样本通道满足 `s != 0 && (t % s == 0)` 且排除 `t == INT64_MIN && s == -1` 溢出边界时计算 `t / s`（整除成立时 C++ 商与 Python `//` 精确一致）。 | `omega_lpm_r2.py:L1033-L1034` |
| **按位异或（`xor`）** | 仅允许所有操作数非负（`a >= 0 && b >= 0`）；出现任意负值立即返回 `INVALID_SIG (None)`。 | `omega_lpm_r2.py:L500-L503, L581-L584, L775-L778, L1041` |
| **欧几里得 GCD** | 使用无符号非负绝对差 `gcd(g, \|sv - tz\|)`，防 `INT64_MIN` 取绝对值溢出（通过 `__int128` 或 `uint64_t` 差值计算）；仅接受 `target_max < g <= 256` 及对应素因子。 | `omega_lpm_r2.py:L994-L1012` |
| **浮点评分与门控精度** | 所有 MDL 比特成本（`null_bits`, `cost_bits`, `mdl_gain`）、增量判定系数 `_r2_determination`（`da <= 1e-12 \|\| db <= 1e-12 -> 0.0`）及 Beta 后验效用 `theta` 统一使用 **IEEE-754 FP64（`double`）**，禁用 `-ffast-math` / 破坏结合律的浮点重排优化。 | `omega_lpm_r2.py:L263-L271, L358-L359, L724-L736, L957-L958, L1081` |
| **BigInt 扩展钩子** | 本契约暂不强制 `base-2^64` BigInt 求值（当前 `\|v\| <= 10^8` 无需），但保留 `FEATURE_BIGINT_AST` 能力位以便未来无界代数任务扩展。 | `ENGINE_REUSE_MATRIX.csv` `C23` |

---

## 4. 状态、内存与知识库生命周期契约

### 4.1 持久化知识库 vs 情景临时竞技场（双层状态隔离）
继承 Gen-18 `OmegaR2Engine` 与 `StreamState` 的隔离设计，契约强制划分：
1. **持久化知识库状态（Library State）**：
   - `LearnedSubroutine` 列表（按插入/编号顺序固定存储：`name`, `arity ∈ {1, 2}`, 不可变 `KNode` AST 节点数组, 预编译扁平寄存器字节码 `FlatMacroCode`, `prior_bits`, `compression_gain_bits`, `body_prim_ops`, `support_count`, `beta_alpha`, `beta_beta`, `invocations`, `wins`, `marginal_val_wins`）。
   - **只读与可变切换**：当 `online_feedback == 0` 时，知识库在 `solve_episode` 期间**严格只读（`const`）**，可被多线程安全共享；当 `online_feedback == 1` 时，仅在情景结束且未超预算时按 `L1290-L1294` / `L1320-L1343` 更新被调用宏的 `invocations/wins/beta_alpha/beta_beta`，**严禁并发写入同一实例**。
2. **情景临时状态（Episode Scratch Arena）**：
   - 包含分词缓冲、`SpanProgram` 候选、`bank`、`elem_bank`、`mod_banks[p]`、`solutions`、`pure_elem_solutions` 及 `CycleSafeBoundedATQ`（窗口 `512`、边数上限 `256`）。
   - 每次 `solve_episode` 入口**必须逻辑清零**（可复用预分配竞技场内存以消除堆分配抖动，但不得残留上一情景任何状态）。
   - 严格受 `max_memory_bytes` 约束，且内存会计必须报告**真实竞技场/容器已分配字节与峰值字节**（禁用 Gen-18 `estimate_mem_bytes()` 固定乘数猜估）。

### 4.2 知识库安全持久化与往返契约
- **双格式支持**：
  - 紧凑安全二进制检查点（`OMGLPMCKP` v1）：复用 `BinWriter`/`BinReader` + `FNV-1a64`（或 SHA256）尾部校验和；反序列化必须强制校验：`magic`/`version`、宏数量上限、每个宏 `arity ∈ {1, 2}`、AST 节点数与深度上限、**宏引用图严格无环（DAG 校验，防止自递归或互递归导致栈溢出）**、所有浮点字段 `std::isfinite()` 且 `beta_alpha > 0, beta_beta > 0`、以及精确字节消费 `off == payload_len`。
  - 规范 JSON 互操作格式：兼容 `omega_lpm_r2_calibrated_library.json`（`version: "omega_lpm_gen21_r2_library_v1"`），用于与 Python Oracle 零损交换已校准宏库。
- **往返不变性**：`save -> load` 后重新编译的扁平宏字节码与任意情景执行输出必须达到 **0 差异**。

---

## 5. 确定性与可复现性契约

1. **双模式确定性分离（解决跨语言速度差导致的前沿分歧）**：
   - **Mode E1（确定性逻辑预算模式，`deterministic_logical_mode = 1`）**：禁用时间触发截断（`max_cpu_ns = UNBOUNDED`, `max_wall_ns = UNBOUNDED`），仅以确定性 `max_evals` 控制停止，且将 `omega_lpm_r2.py:L1219-L1220` 中依赖剩余时间的 `b_cap` 规则替换为显式固定配置参数 `fixed_depth3_bin_cap ∈ {8, 12, 16}`。在 Mode E1 下，给定相同输入与知识库，Python Oracle 与任何编译型实现必须产生**100% 确定且可跨平台复现**的搜索统计与最终输出。
   - **Mode E2（实时预算受限模式）**：启用真实 CPU/墙钟预算时，搜索截断受硬件速度影响；契约要求的是**单实现内同输入安全合规性**（绝不输出未验证错误答案、绝不漏报超限、严格遵守输出字节上限）。
2. **消除隐式哈希与排序非确定性**：
   - **插入序保留**：`bank`、`elem_bank`、`mod_banks[p]` 必须维护确定的插入顺序，确保前沿排序（`key = (cost_bits, ast.size())`）与 `solutions` 排序在平局时采用**稳定排序（Stable Sort）**且与参考实现一致。
   - **修复 Sleep 期 `set` 迭代隐患**：静态分析发现 `omega_lpm_r2.py:L616, L663` 使用 `set[KNode]` 迭代模板候选，在 `delta_mdl` 相等（`<= 1e-9`）时受 `PYTHONHASHSEED` 影响。本契约规定：任何编译型 Sleep 压缩器在评估候选模板前必须先按规范键（如 `(size, op_count, canonical_preorder_code)`）确定性排序，且等价测试应在锁定 `PYTHONHASHSEED=0` 或无平局测试集下进行并显式记录平局边界。
   - **交换律规范化顺序一致**：`canonicalize_comm`（`L362-L369`）在 R2 Python Oracle 中以 `.pretty()` 字典序定序。若编译型引擎在内部使用无字符串的结构化比较器或哈希标签加速，必须证明：(a) 对最终求解等价性，其规范化后的 `KNode` 结构在所有交换律同构类内唯一且不改变去重结果与成本；(b) 若需与 Python Oracle 逐字符串比对 `winning_ast.pretty()`，则仅需在最终输出阶段对单个胜出 AST 按 `.pretty()` 序做一次 `O(|AST|)` 规范化，零影响热路径性能！
   - **分块分词边界无关性**：`tokenize_spans_unicode_interruptible`（`L56-L80`）在不同 `chunk_chars` 下因 `L75-L78` 相邻同类 token 拼接规则必须保持分词结果完全一致。

---

## 6. 错误、拒识（`ABSTAIN`/`REJECT`）与中止行为契约

严格区分两类非成功返回，禁止混淆：

### 6.1 ABI / 系统级错误码（`OmegaStatus < 0`，调用契约或基础设施故障）
- `OMEGA_OK = 0`
- `OMEGA_ERR_NULL_ARG = -1`
- `OMEGA_ERR_INVALID_CONFIG = -2`
- `OMEGA_ERR_MEM_LIMIT = -3`（硬内存/竞技场上限触发）
- `OMEGA_ERR_IO = -4`
- `OMEGA_ERR_CORRUPT_CKPT = -5`（校验和失败、越界、宏环路、NaN/Inf、截断）
- `OMEGA_ERR_OUTPUT_BUF_TOO_SMALL = -6`（调用方缓冲区 `< min(max_output_bytes, needed)`）
- `OMEGA_ERR_INVALID_UTF8 = -7`
- `OMEGA_ERR_INTERNAL_CONCURRENCY = -8`（如对 `online_feedback=1` 引擎并发调用）

### 6.2 算法级拒识与预算中止（`OmegaStatus == OMEGA_OK` 且 `outcome == OUTCOME_ABSTAIN`）
与 `omega_lpm_r2.py` 一一对应的结构化 `OmegaRefusalCode`：
- **预算中止类**（必须同时置 `budget_exceeded = 1` 且外部计量器**必须计入超限统计，严禁按 `<ABSTAIN>` 过滤隐藏**）：
  - `REFUSE_CPU_BUDGET_EXCEEDED`（对应 `ABSTAIN_E2E_CPU_BUDGET_EXCEEDED`）
  - `REFUSE_WALL_BUDGET_EXCEEDED`（对应 `ABSTAIN_E2E_WALL_BUDGET_EXCEEDED`）
  - `REFUSE_EVAL_BUDGET_EXCEEDED`（对应 `ABSTAIN_BUDGET_OR_NO_MATCH` 当 `evals >= max_evals`）
  - `REFUSE_WORKER_MEM_LIMIT` / `REFUSE_HARD_SUBPROCESS_KILLED`（`[PRE-A02-GUARD]` 外部进程隔离路径）
- **可辨识性 / 逻辑拒识类**（`budget_exceeded = 0`）：
  - `REFUSE_NO_PARSE` / `REFUSE_AMBIGUOUS_SEPARATOR`（`parse_fewshot_mdl` 最高与次高分差 `< 2.0` 且次高 `> 4.0`）
  - `REFUSE_FEW_SAMPLES`（`< 4` 样本） / `REFUSE_ARITY_MISMATCH`
  - `REFUSE_NO_MATCH` / `REFUSE_LOW_MDL_GAIN`（`mdl_gain < 4.5`）
  - `REFUSE_AMBIGUOUS_ASTS`（Top-16 近似最优 AST 在 `query_inputs` 上给出 `>= 2` 个不同预测值）
  - `REFUSE_ATQ_AMBIGUOUS_CONTRADICTION` / `REFUSE_ATQ_CYCLE_DETECTED`
  - `REFUSE_NO_MDL_WINNER`

### 6.3 双时钟协作中断、UTF-8 输出截断与外部计量边界（`[PRE-A02-GUARD]`）
- **协作中断**：内部控制器必须同时监测 `CLOCK_PROCESS_CPUTIME_ID`（多线程下 `CLOCK_THREAD_CPUTIME_ID`）与 `CLOCK_MONOTONIC`，每步或每 16 次检查点采样，结合退栈余量（unwind headroom）在越界前干净退栈返回 `REFUSE_*_BUDGET_EXCEEDED`。
- **UTF-8 安全输出预算**：所有 `OUTCOME_SOLVED` 输出在返回前必须执行等价于 `enforce_output_byte_budget`（`resource_guard_r2.py:L66-L97`）的 EOS 截断与 UTF-8 多字节字符边界回退，确保 `out_len <= max_output_bytes` 且绝不产生非法半截 UTF-8 字节序列。
- **非协作隔离与全样本审计**：遵循 `GATE_MATRIX.md` 与 `A02` 计量修复方向，外部调用方必须使用 OS 真实 CPU 时间计量（禁止以墙钟或常量估算被杀子进程 CPU），并在全部样本（含 `B7`/`H6` 不可辨识与所有 `<ABSTAIN>` 样本）上分别报告严格超限与容差超限。

---

## 7. Python Oracle 与编译型实现逐例等价验证契约

详细机器可读验收规范见同目录 `EQUIVALENCE_ACCEPTANCE_PLAN.json`，核心强制规则：
1. **原件 SHA256 硬锁**：运行验证前必须核验 `rounds/gen21-r2/src/omega_lpm_r2.py`（`3aee2c72...`）与 `resource_guard_r2.py`（`9c3a2a1a...`）（或后续经审核锁定的 `Gen-21-R3` 原件）SHA256；缺失或 1 字节不符即刻标记 `BLOCKED` 并以退出码 `2` 终止，严禁模拟或重写 Oracle。
2. **先等价、后性能**：仅当 `EQ_0` 至 `EQ_7` 全部通过且无首差异时，才允许进入 `A05` 规划的 CPU 性能基线实测。
3. **强制负对照探针**：验收套件必须内置至少 4 类受控故障注入负对照（C++ 截断取模替代欧氏取模、破坏 `\|v\| <= 10^8` 溢出检查、关闭 `elem_bank` 分层、关闭 ATQ 环检测），证明验证器能够立即捕获首差异而非恒真通过。
4. **首差异最小复现协议**：检出任意超阈差异时立即停止，导出首差异用例 ID、输入提示词、知识库快照、Python 与编译侧完整状态/统计对照及最小复现脚本提交审核。

---

## 8. 版本化工作负载接口（与 A05 Workload IR V6 对接边界）

本契约通过版本化元数据块与 `A05` 的 `omega_h_workload_ir_lpm_r2_v6`（提交 `e986c67268ee62e1ea1143fc205fdc3fee3c7051`）对接：
- **A04 消费的 A05 接口字段**：`schema_version == "omega_h_workload_ir_lpm_r2_v6"`、`operators_v6` 中的 7 个算子标识（`OP_L1`–`OP_L7`）及其输入输出形状/数据类型/精度契约，以及 12 个代表性原型索引（`P1`–`P7`, `L1`–`L2`）作为等价验收的最小必测覆盖集合。
- **职责边界（不重复 A05）**：本契约**不包含**微核成本模型、缓存驻留估算、PMU 采样方案或优化 CPU/SIMD 架构选型路线（全部由 `A05` `OPT_CPU_BASELINE_PLAN.md` 归口负责）。未来若 `Gen-21-R3` 更新算子集合（升级至 Workload IR `v7`），仅需通过 `OmegaEngineConfig` 能力位与 `schema_version` 协商增量扩展。
