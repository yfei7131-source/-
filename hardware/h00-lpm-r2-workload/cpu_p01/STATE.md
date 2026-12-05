# PROJECT Ω-H｜H00-CPU-P01 状态文档（A05）

- **任务代号**：`H00-CPU-P01`（自主编译型计算引擎最小工程实现 — WP01 / WP02 与 ABI v1）
- **最终交付目标**：自主 AI 算力服务器（本轮仅完成面向编译型 CPU 基线的底层计算模块，不进行硬件选型或 ASIC/FPGA/RTL 设计）
- **执行窗口**：`A05`
- **专属分支**：`agy/v3-a05-workload`
- **新增写入目录（唯一）**：`hardware/h00-lpm-r2-workload/cpu_p01/`
- **当前状态**：`WP01_WP02_IMPL_AND_DIFF_VERIFIED_STOP`（完成当前授权范围并停止，不自动启动 WP03–WP06 或 H01）

---

## 1. 固定输入基线与只读继承核验

| 锚点 | Commit SHA | 核验状态 |
| :--- | :--- | :--- |
| `main` | `ce279d2560811275d3dceede29020d95a53fccff` | 只读验证，未修改 |
| `A05 (HEAD at start)` | `b7180967b8f5fb022560109bff050d69041d5249` | 继承 `Workload IR V6`、`Channel A/B/C` 与 `pre02/` 六项工作包，`pre02/` 9/9 SHA256 零修改 |
| `A05 (initial workload)` | `e986c67268ee62e1ea1143fc205fdc3fee3c7051` | `hardware/h00-lpm-r2-workload/SHA256SUMS` 27/27 零修改 |
| `rounds/gen21-r2/` | 锁定于 `main` | `rounds/gen21-r2/SHA256SUMS` 27/27 零修改（未改动正式 `Ω-LPM-R2`） |
| `A04` | `1e887d6067ce15e8c1e779c22e7234fdf363579f` | 只读检视 `ENGINE_SEMANTIC_CONTRACT.md`、`EQUIVALENCE_ACCEPTANCE_PLAN.json`、`ENGINE_REUSE_MATRIX.csv` |
| `A02` | `3af4d9027465843081bcf205e14ac95c87e32b86` | 只读检视 `resource_meter_r3.py`（`omega_metering_r3_v1.1`），未修改 |
| `A06` | `4e6cda4af0e1e6074045d4b11a3e61d4a0e14da5` | 只读检视 `v32_ic01/UNIFIED_INTERFACE_CANDIDATE.json`、`CROSS_WINDOW_DEFECT_MATRIX.csv`、`RESOURCE_SCHEDULE.md` |

---

## 2. 本轮已完成工程交付

1. **版本化 ABI v1 候选头文件（`include/omega_lpm_r2_cpu_abi_v1.h` + `ABI_FIELD_MAPPING.csv`）**：
   - 修复 `pre02` ABI v0 中过时的 `omega_metering_r3_v1.0` 标记，升级为运行时可查询的 `omega_metering_r3_v1.1`（`omega_lpm_abi_version()`，返回 `1.1.0`、`feature_flags=0x3f`、`struct_size_meter_record`、`workload_ir_ref`）。
   - 完整映射 `A02 3af4d90` 全部 v1.0/v1.1 资源计量字段至 `OmegaLpmMeterRecordV1_1`，并引入 18 位 `validity_mask`（含 bit 16 `HW_PMU` 与 bit 17 `PHYSICAL_ENERGY` 强制置 0 标注 `UNMEASURED`），杜绝静默 0 值死字段。
   - 纳入对象生命周期枚举 `OmegaLpmLifecycleState`、与 `A04 §6.1` `-1..-8` 1-to-1 对齐的 `OmegaLpmStatus`（附加 `-9..-11`、`-100 DEFERRED`、`-101 BLOCKED`）、结构化 `OmegaLpmRefusalCode`、精确 `int64_t` 纳秒预算与 `-1` 无界哨兵（收口 `A06 CWD-001/002/003/005/007/009/010`）。
2. **WP01 整数计算与基础数据结构（`src/lpm_r2_wp01_int_compute.cpp`）**：
   - 真实实现 FNV-1a64 哈希 `OmegaLpmSig`、`__int128` 零有符号溢出 UB 算术（`add/sub/mul/max`）、非负 `xor`、Python 欧几里得非负取模 `mod (divisor > 1)`、带精确 `prim_ops` 计数的 `_eval_binary_on_sigs`、防溢出 `abs-diff GCD`（`g==1` 提前退出）、`is_prime` 及严格 `-fno-fast-math` IEEE-754 FP64 `r2_determination`。
3. **WP02 AST Arena 与精确规范化最小模块（`src/lpm_r2_wp02_ast_canon.cpp`）**：
   - 真实实现 `static_assert(sizeof == 16)` 紧凑节点 `OmegaLpmAstNode`、`OmegaLpmAstArena` 生命周期与 O(1) 重置、真实 `arena_allocated_bytes` / `arena_peak_bytes` 字节统计、O(1) 缓存 `size`/`op_count`、精确 `pretty()`（含 `OMEGA_ERR_OUTPUT_BUF_TOO_SMALL`）、64 位位掩码收集器、严格等价 Python `.pretty()` 词典序的 `canonicalize_comm()`、`alpha_canonicalize_params()`，以及基础算子 `eval_ast_single()`（遇 `OMEGA_OP_MACRO` 显式返回 `OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED`）。
4. **严格边界与未决语义保护（`src/lpm_r2_abi_common.cpp` + `IMPLEMENTATION_COVERAGE_MATRIX.csv`）**：
   - WP03（哈希库/MITM）与 WP04–WP06（搜索/学习/端到端）仅保留显式 `_deferred` 声明与存根（统一返回 `-100 OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED`），不提前扩写范围。
   - 未决语义（`A04 C23` BigInt `value_abs_bound==0`、`A04 §5.2` 热搜索非 `.pretty()` 快速哈希序、`A04 C24/C25/C26`、`A06 CWD-020/024`）均以 `-101 OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS` 或显式 `TODO/BLOCKED` 锁死，未私自裁定规则。
5. **跨窗口兼容性核查与服务器需求追踪更新**：
   - `COMPATIBILITY_AUDIT_A04_A06.md` 逐项核对 `A04 (1e887d6)`、`A06 (4e6cda4)`（`CWD-001..024`）及 `A02 (3af4d90)`，记录 7 项跨窗口待收敛/上游阻塞缺陷（`A05-COMPAT-01..07`），不修改任何对方契约。
   - `SERVER_REQUIREMENTS_TRACEABILITY_P01.csv` 继承 13 项追踪条目，说明 `cpu_p01` 为后续真实计算成本/内存/能耗测量奠定的精确算术、零死字段计量映射与真实 arena 字节统计基础。

---

## 3. 确定性验证结果（零性能基准、零压力测试）

在遵守 `A06 LOCK_PROTOCOL.md`（`/tmp/omega_v3_shared/heavy_bench.lock`）及全单线程环境变量下，执行 `scripts/build_and_test.sh`（全部中间构建产物落盘 `/tmp/omega_v3_scratch/A05/cpu_p01_build/`，不污染仓库）：

| 验证阶段 | 结果 | 原始日志 |
| :--- | :--- | :--- |
| 1. 头文件三标准语法检查（`C11`, `C++17`, `C++20`, `-Wall -Wextra -Werror`） | **PASS**（零告警） | `logs/build_and_cpp_unit.log` |
| 2. 共享库构建（`-std=c++17 -O2 -fno-fast-math -Wall -Wextra -Werror` + `-std=c++20` 语法校验） | **PASS**（双标准兼容） | `logs/build_and_cpp_unit.log` |
| 3. C++ 确定性单元测试（标准构建） | **5/5 PASS** | `logs/build_and_cpp_unit.log` |
| 4. C++ 确定性单元测试（ASan + UBSan，`detect_leaks=1`） | **5/5 PASS**（零内存泄漏、零 UB） | `logs/build_and_cpp_unit.log` |
| 5. Python 参考差分验证（`ctypes` 对照未修改 `rounds/gen21-r2/src/omega_lpm_r2.py`） | **6/6 PASS**（500/500 签名算术、`prim_ops=2875`；200/200 `R^2` 最大绝对误差 `0.000e+00 <= 1e-12`；100/100 GCD；506/506 素数；123/123 AST 与 244/244 单点求值全一致；全部负对照探针通过） | `logs/python_diff_verify.log` |

---

## 4. 治理门禁与声明约束（保持不变）

- **`G5 HOLD`、`H01 HOLD` 保持不变**；硬件 PMU 与物理能耗仍为 **`UNMEASURED`**（`OMEGA_METER_VALID_HW_PMU=0`, `OMEGA_METER_VALID_PHYSICAL_ENERGY=0`）。
- **严正声明**：WP01/WP02 单元测试与差分验证通过**仅证明**基础整数算术、FP64 `R^2`、16B AST Arena 及精确规范化模块与锁定 `omega_lpm_r2.py` 语义等价且无 UB，**绝不能宣称为完整计算引擎实现、端到端性能基线或任何硬件加速收益**。
- 未重复 Channel A/B/C 画像，未运行端到端性能/压测，未修改正式 `Ω-LPM-R2`，未重写 Gen-18 Oracle，未将 `M3` 视为冻结架构，未启动 H01/RTL/FPGA/PCB/ASIC 或服务器采购。
- **停止条件已满足**：本轮完成后立即停止，等待跨窗口 ABI 命名/位图联审（`A05-COMPAT-01..07`）、A03 计量验收与后续 WP03 授权。
