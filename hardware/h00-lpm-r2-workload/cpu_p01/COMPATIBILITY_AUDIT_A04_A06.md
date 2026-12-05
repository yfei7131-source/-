# PROJECT Ω-H｜H00-CPU-P01 跨窗口接口兼容性核查报告（A04 / A06 / A02）

- **执行窗口**：`A05`
- **核查时间（UTC）**：`2026-12-05`
- **本轮目录**：`hardware/h00-lpm-r2-workload/cpu_p01/`
- **核查原则**：只读检视上游/同行已提交契约，不修改任何 `A04`、`A06`、`A02` 或正式 `rounds/gen21-r2/` 文件；凡未完全对齐或上游未决语义，均作为显式缺陷与阻塞项登记。

---

## 1. 核查输入锚点（只读验证）

| 窗口 | 检出 Commit | 核查对象 | 状态 |
| :--- | :--- | :--- | :--- |
| `A05 (base)` | `b7180967b8f5fb022560109bff050d69041d5249` | `hardware/h00-lpm-r2-workload/pre02/include/omega_lpm_r2_cpu_abi_v0.h` | 已锁定（只读继承，未修改） |
| `A04` | `1e887d6067ce15e8c1e779c22e7234fdf363579f` | `hardware/h00-03-r3-v2/oracle01/ENGINE_SEMANTIC_CONTRACT.md`, `EQUIVALENCE_ACCEPTANCE_PLAN.json`, `ENGINE_REUSE_MATRIX.csv` | `V1_DRAFT`（只读） |
| `A06` | `4e6cda4af0e1e6074045d4b11a3e61d4a0e14da5` | `integration/v3-first/v32_ic01/UNIFIED_INTERFACE_CANDIDATE.json`, `CROSS_WINDOW_DEFECT_MATRIX.csv`, `RESOURCE_SCHEDULE.md` | `CANDIDATE_DRAFT_NOT_FROZEN`（只读） |
| `A02` | `3af4d9027465843081bcf205e14ac95c87e32b86` | `rounds/gen21-r3/metering/src/resource_meter_r3.py` (`omega_metering_r3_v1.1`) | 生产基线（只读，等待 A03 最终闭环） |

---

## 2. 对 A06 缺陷矩阵（`CWD-001`..`CWD-024`）的逐项关闭与留存核查

| A06 Defect ID | 原问题摘要 | `cpu_p01` 处置结果 | 证据位置（`cpu_p01`） |
| :--- | :--- | :--- | :--- |
| `CWD-001` | 预算时间单位不一致（A04 `int64 ns` vs A05 v0 `double ms`） | **已在本轮 ABI v1 候选收口**：`OmegaLpmEngineConfig` 改用精确 `int64_t` 纳秒（`default_max_cpu_ns`, `default_max_wall_ns`, `cpu_tolerance_ns=200000`, `wall_tolerance_ns=500000`, `watchdog_headroom_ns=0`） | `include/omega_lpm_r2_cpu_abi_v1.h:L50-55,L217-223`, `src/lpm_r2_abi_common.cpp:L105-156` |
| `CWD-002` | 无界预算哨兵三方冲突（`NaN/-1` vs `<=0` vs `None`） | **已在本轮 ABI v1 候选收口**：定义 `OMEGA_LPM_BUDGET_UNBOUNDED = -1LL`；`omega_lpm_validate_config` 接受 `-1` 或 `>0`，严格拒绝 `0` 和 `<-1`（返回 `OMEGA_ERR_INVALID_CONFIG`） | `include/omega_lpm_r2_cpu_abi_v1.h:L51`, `src/lpm_r2_abi_common.cpp:L146-152`, `tests/test_wp01_wp02_unit.cpp:L79-85` |
| `CWD-003` | ABI v0 预算结构缺少 `rlimit_as_bytes`, `watchdog_headroom_ns`, `deterministic_logical_mode`, `fixed_depth3_bin_cap` | **已在本轮 ABI v1 候选收口**：全部纳入 `OmegaLpmEngineConfig` 并在 `omega_lpm_validate_config` 执行 Mode E1 `{8,12,16}` 与 headroom 范围校验 | `include/omega_lpm_r2_cpu_abi_v1.h:L201-224`, `src/lpm_r2_abi_common.cpp:L92-158` |
| `CWD-004` | ABI v0 缺少结构化 `OmegaStatus (-8..0)`、枚举结果及 `uint8_t*` 二进制安全缓冲 | **已在本轮 ABI v1 候选收口（类型与延迟声明层）**：实现 `-1..-8` 1-to-1 对齐 `A04 §6.1`、`OmegaLpmOutcomeKind`、`OmegaLpmChannelId`、`OmegaLpmRefusalCode`、`OmegaLpmEpisodeResultV1` 与 `uint8_t*` 缓冲签名；端到端 `solve_episode` 按任务 7 保持 `DEFERRED` | `include/omega_lpm_r2_cpu_abi_v1.h:L86-136,L590-628` |
| `CWD-005` | ABI v0 统计结构使用 `double ms`，缺少 `e2e_cpu_ns/wall_ns`, `validity_mask`, 真实 arena 字节统计 | **已在本轮 ABI v1 候选收口**：`OmegaLpmSynthStatsV1` 使用 `validity_mask` + `int64_t e2e/decision/search_cpu_ns` + `arena_allocated_bytes/arena_peak_bytes`；`OmegaLpmAstArena` 已真实实现 `omega_lpm_arena_allocated_bytes()` 与 `omega_lpm_arena_peak_bytes()` | `include/omega_lpm_r2_cpu_abi_v1.h:L469-470,L565-592`, `src/lpm_r2_wp02_ast_canon.cpp:L376-420` |
| `CWD-006` | ABI v0 缺少版本查询、状态机创建、并发保护、批量只读、学习/校准/Checkpoint API 及宏统计字段 | **部分收口，其余按任务 7 显式延迟**：已实现 `omega_lpm_abi_version`, `omega_lpm_default_config`, `omega_lpm_validate_config`, `OmegaLpmLifecycleState` 及 `OmegaLpmAstArena` 生命周期；`solve_batch_readonly` / `synthesize_numeric` / `wake_sleep_compress` / `calibrate_counterfactual` / `save/load_checkpoint` 及 `OmegaLpmMacroCode` 统计字段属于 WP04–WP06，已记为 `A05-COMPAT-03` | `include/omega_lpm_r2_cpu_abi_v1.h:L74-80,L170-185,L606-630`；见下节 `A05-COMPAT-03` |
| `CWD-007` | C++ 标准漂移（A04 `-std=c++17` vs A05 pre02 `-std=c++20`） | **已在本轮消除编译阻塞**：公共头文件经 `C11`、`C++17`、`C++20` 三模式 `-Wall -Wextra -Werror` 零告警验证；实现库主构建采用 `-std=c++17` 并同步做 `-std=c++20` 语法校验，双标准完全兼容 | `scripts/build_and_test.sh:L58-82`, `logs/build_and_cpp_unit.log` |
| `CWD-008` | A04 合同保留过时 `[PRE-A02-GUARD]` 占位符 | **上游 A04 缺陷（未修改 A04）**：登记为 `A05-COMPAT-04`，等待 A04 修订 | 见下节 `A05-COMPAT-04` |
| `CWD-009` | A05 pre02 误标 A02 `3af4d90` 为 `omega_metering_r3_v1.0` | **已在本轮彻底修复**：`OMEGA_LPM_METERING_CONTRACT_STR = "omega_metering_r3_v1.1"`，运行时由 `omega_lpm_abi_version()` 返回并经 C++ 与 Python 单元测试断言 | `include/omega_lpm_r2_cpu_abi_v1.h:L44`, `ABI_FIELD_MAPPING.csv:L2`, `logs/python_diff_verify.log` |
| `CWD-010` | A05 pre02 `OmegaLpmMeterRecord` 遗漏 `parent_monitor_cpu_ns`, `combined_cpu_ns`, cgroup v2 及触发快照等 v1.1 字段 | **已在本轮完整映射**：`OmegaLpmMeterRecordV1_1` 完整覆盖 `A02 3af4d90` 全部数值/枚举/布尔字段，配合 18 位 `validity_mask`（含 bit 16/17 标注 `HW_PMU` 与 `PHYSICAL_ENERGY` 为 `UNMEASURED`）及逐字段 `ABI_FIELD_MAPPING.csv`；结构体打包风格差异见 `A05-COMPAT-07` | `include/omega_lpm_r2_cpu_abi_v1.h:L228-360`, `ABI_FIELD_MAPPING.csv` |
| `CWD-011`, `CWD-014..019` | A02 v1.1 子进程 2 ms 下限、kill-tail、调度片饥饿、A03 D05.3 适配器缺陷 | **上游 A02/A03 运行时阻塞（超出 A05 权限）**：登记为 `A05-COMPAT-05`，A05 不修改 `A02 3af4d90` 也不启动替代运行时实验 | 见下节 `A05-COMPAT-05` |
| `CWD-012` | 引擎内部 UTF-8 截断与 A02 外部 `enforce_output_cap=False` 审计边界 | **已对齐契约语义**：`OmegaLpmMeterRecordV1_1` 同时保留 `output_bytes_len`、`raw_output_bytes_len`、`output_truncated`、`output_byte_overrun`，明确引擎侧与外部审计侧分工（实际 UTF-8 截断实现在 WP06） | `include/omega_lpm_r2_cpu_abi_v1.h:L313-317`, `ABI_FIELD_MAPPING.csv:L49-52` |
| `CWD-013` | A02 文档 `IN_PROCESS_SELF_CPU_NS` 与代码 `IN_PROCESS_EXTERNAL_CLOCK` 字符串漂移 | **已按代码实测值映射并登记缺陷**：`OmegaLpmLiveControlBasis` 对齐 `resource_meter_r3.py:L1302` 实际输出 `IN_PROCESS_EXTERNAL_CLOCK`，同时记录 A02 文档漂移 `A05-COMPAT-05` | `include/omega_lpm_r2_cpu_abi_v1.h:L163-168`, `ABI_FIELD_MAPPING.csv:L70` |
| `CWD-020`, `CWD-024` | Sleep `set[KNode]` tie-break、Depth-3 动态 `b_cap`、Unicode UCD `\w+` 策略未决 | **已按任务 4 显式标记 `BLOCKED/TODO`**：`cpu_p01` 仅实现语义完全确定的 WP01/WP02，未私自裁定未决规则 | `IMPLEMENTATION_COVERAGE_MATRIX.csv`, 见下节 `A05-COMPAT-06` |
| `CWD-021` | `H01 HOLD` / `G5 HOLD` 前置条件未满足 | **保持不变**：`cpu_p01` 未执行性能测试、未测量物理能耗/PMU，明确不将单测通过宣称为完整引擎或硬件加速收益 | `STATE.md`, `SERVER_REQUIREMENTS_TRACEABILITY_P01.csv` |
| `CWD-022`, `CWD-023` | A01 `M3` 原型与 A02 替代运行时隔离边界 | **严格隔离**：`cpu_p01` 不依赖 `M3`、不将 `M3` 视为冻结架构、不修改 `rounds/gen21-r2/` 或 `A02 3af4d90` | `STATE.md` |

---

## 3. 仍未消除的跨窗口兼容性缺陷与收敛清单（未擅自修改对方契约）

| 缺陷编号 | 严重度 | 涉及窗口 | 冲突证据（精确引用） | 影响分析 | 建议收敛动作（下一轮联审） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`A05-COMPAT-01`** | HIGH | `A05`, `A04`, `A06` | **符号前缀与握手签名分歧**：`A04 (1e887d6)` `ENGINE_SEMANTIC_CONTRACT.md:L22-26` 与 `A06 (4e6cda4)` `UNIFIED_INTERFACE_CANDIDATE.json:§1,§6` 提议 `omega_eng_abi_version(int32_t*, int32_t*, uint64_t*)`（版本 `0.2`）、`OmegaStatus`、`OmegaEngineConfig`、`OmegaUnifiedBudgetSpec`；`A05 cpu_p01` 采用 `omega_lpm_*` 命名空间与结构体握手 `omega_lpm_abi_version(OmegaLpmAbiVersionInfo*)`（版本 `1.1.0`，同时携带 `struct_size_meter_record`, `metering_contract_version`, `workload_ir_ref`）。 | 在进入 WP03–WP06 跨窗口联编前，若不统一公共符号前缀与版本号语义，Python/C 绑定层将出现双套符号别名。 | 在 WP03 冻结前由 A04+A05+A06 一次性裁定唯一公共前缀（`omega_eng_*` 或 `omega_lpm_*`）及版本号策略；可保留薄兼容包装函数过渡。 |
| **`A05-COMPAT-02`** | MEDIUM | `A05`, `A06`, `A04` | **Feature Flags 位分配不一致**：`A06 (4e6cda4)` `UNIFIED_INTERFACE_CANDIDATE.json:§1` 将 `BIT_0..BIT_6` 分配给引擎级能力（`MITM_5WAY`, `GCD_MOD_BANKS`, `BATCH_READONLY_MT`, `WAKE_SLEEP_CALIB`, `OMGLPMCKP_V1`, `BIGINT_AST_EXT`, `M3_PROTOTYPE_ISOLATED_FORBIDDEN_IN_R2`）；`A05 cpu_p01` `omega_lpm_r2_cpu_abi_v1.h:L57-68` 将 `BIT_0..BIT_11` 按 WP01–WP06 渐进交付粒度分配。 | 跨窗口调用方若按位检测 `feature_flags`，会误读能力标志。 | 合并为单一规范位表（例如低 16 位对应 A06/A04 引擎特性，高 16 位对应 WP 增量模块就绪态），经三方联签后冻结。 |
| **`A05-COMPAT-03`** | MEDIUM | `A05`, `A04`, `A06` | **WP04–WP06 扩展生命周期与宏统计字段延后**：`A06 (4e6cda4)` `UNIFIED_INTERFACE_CANDIDATE.json:§6` 列出 `omega_eng_solve_batch_readonly`、`omega_eng_synthesize_numeric`、`omega_eng_wake_sleep_compress`、`omega_eng_calibrate_counterfactual`、`omega_eng_save_checkpoint`/`load_checkpoint`（`OMGLPMCKP v1`）以及 `OmegaLpmMacroCode` 上的 `invocations`/`wins`/`marginal_val_wins` 字段；`cpu_p01` 按任务 7 仅保留 WP03/WP04–WP06 最小延迟存根，未提前扩写 WP04–WP06 头文件与结构体。 | 不影响当前 WP01/WP02 独立编译与正确性验证，但在进入 WP04/WP05/WP06 前必须补齐这些公开声明。 | 将上述全部符号纳入 WP04/WP05/WP06 进入前置条件（已登记于 `IMPLEMENTATION_COVERAGE_MATRIX.csv`）。 |
| **`A05-COMPAT-04`** | HIGH | `A04`, `A05`, `A02` | **A04 上游契约残留过时占位符（对应 A06 `CWD-008`）**：`A04 (1e887d6)` `ENGINE_SEMANTIC_CONTRACT.md:L5,L22,L141,L160` 及 `EQUIVALENCE_ACCEPTANCE_PLAN.json:L22,L78,L257` 仍引用 `[PRE-A02-GUARD]`、`resource_guard_r2.py` 与旧版 `A05 e986c67`，尚未更新至 `A02 3af4d90 (v1.1)` 与 `A05 pre02/cpu_p01`。 | 若未来 WP06 等价性验收脚本直接读取 A04 旧引用，会与 `omega_metering_r3_v1.1` 脱节。 | 由 `A04` 在其专属分支更新契约锚点；`A05` 本轮严格不修改任何 A04 文件。 |
| **`A05-COMPAT-05`** | CRITICAL (for WP06/E2E) | `A02`, `A03`, `A05`, `A06` | **A02 文档漂移（`CWD-013`）及运行时子进程开销下限（`CWD-011/014/015/016`）**：(1) `A02 METERING_INTERFACE.md:L222` 写 `IN_PROCESS_SELF_CPU_NS`，但 `resource_meter_r3.py:L1302` 实际输出 `IN_PROCESS_EXTERNAL_CLOCK`；(2) 锁定 `A02 v1.1` 每 episode fork+cgroup 在 WSL2 6.18 下存在 `2.18–4.37 ms` 空载下限，与 C 引擎持久化 arena 复用生命周期存在架构错配。 | 不影响 WP01/WP02 确定性单测，但直接阻塞未来 WP06 的 2 ms/4 ms 等预算实测与 G4 放行。 | 等待 `A02` 对齐文档字符串并完成独立隔离替代运行时评审，且等待 `A03` 独立验收与 GPT/用户裁决。 |
| **`A05-COMPAT-06`** | HIGH | `A04`, `A05`, `A01` | **未决算法/语义契约阻塞项（A04 `C22–C27` + `CWD-020` + `CWD-024`）**：包括 BigInt 无界 AST（`C23`）、Gen-21-R3 动态 `elem_cap`/VOC 规则（`C24`）、CPython UCD Unicode `\w+` 等价策略（`C25`/`CWD-024`）、多租户 `online_feedback=True` 状态隔离（`C26`）、热搜索阶段非 `.pretty()` 快速交换律哈希序等价性证明（`A04 §5.2`）、Sleep `set[KNode]` tie-break（`CWD-020`）。 | `cpu_p01` 已对可触发入口（如 `value_abs_bound==0`）显式返回 `OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS (-101)`，未私自裁定任何规则。 | 等待 `A04` 正式语义契约定稿与最新 Ω 架构冻结后再解锁 WP03–WP06 对应代码路径。 |
| **`A05-COMPAT-07`** | LOW | `A05`, `A06`, `A02` | **`OmegaLpmMeterRecordV1_1` 结构体字段展开方式差异**：`A05 cpu_p01` 采用逐字段显式 `bool`/`int64_t`/`double` + 18 位 `validity_mask`（完整无损投影 `A02 3af4d90` 全部数值/枚举/布尔字段，便于 Python `ctypes` 逐项映射）；`A06 (4e6cda4)` `UNIFIED_INTERFACE_CANDIDATE.json:§5` 提议将 13 个布尔压缩为 `uint32_t flags_bitmask` 并省去派生 `_ms` 镜像及 `child_utime_ns`/`child_stime_ns`/`vm_rss_*`。 | 两者在所有守恒不变量（`combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns`、`measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns`、`cpu_is_estimated == false`）上 100% 无损一致，仅二进制布局不同。 | 下一轮接口冻结会确认最终 C 结构体采用“显式字段 + `validity_mask`”还是“`flags_bitmask` 紧凑布局”。 |

---

## 4. 核查结论

1. **`H00-CPU-P01` 已完全闭环 `A05` 在 `pre02` ABI v0 中的核心计量与类型缺陷**（关闭 `CWD-001/002/003/005/007/009/010`，并对 `CWD-004/006/012/013` 完成 P01 范围内对齐）。
2. **WP01 与 WP02 语义与 `A04 (1e887d6)` 及锁定 `omega_lpm_r2.py` 100% 一致**：无符号溢出 UB（`__int128` 保护）、Python 欧几里得非负取模、非负 `xor`、IEEE-754 FP64 (`-fno-fast-math`) `R^2` 误差 `0.000e+00 <= 1e-12`、精确 `.pretty()` 词典序 `canonicalize_comm` 与 `alpha_canonicalize_params` 全部通过 C++ 单元测试、ASan+UBSan 及 Python 差分对照。
3. **跨窗口未决项（`A05-COMPAT-01..07`）均已显式留痕且严格不越权修改同行契约**；WP03–WP06 仅保留接口与依赖存根，未提前扩大范围。
