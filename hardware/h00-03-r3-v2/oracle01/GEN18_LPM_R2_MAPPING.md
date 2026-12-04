# PROJECT Ω-H / H00-ORACLE-01 — Gen-18 引擎静态解构与 Ω-LPM-R2 联合语义映射报告

- **任务编号 / 执行窗口**：`H00-ORACLE-01` / `A04`（V3.1-PRE 静态分析与接口语义专项）
- **锁定工程基线**：
  - `main`：`ce279d2560811275d3dceede29020d95a53fccff`
  - `A04`（`H00-03-R3-V2` 继承证据）：`e38dfcbe48e7edb36e8de497900fd8751f248ca9`（`hardware/h00-03-r3-v2/`）
  - `A05`（`Ω-LPM-R2` Workload IR V6 只读输入）：`e986c67268ee62e1ea1143fc205fdc3fee3c7051`（`hardware/h00-lpm-r2-workload/`）
- **本轮执行边界声明**：仅执行源码静态分析、文档提取、接口语义定义与轻量确定性核查；**未重跑完整 Oracle 回归、未重新编译工程、未开展任何性能计时**（性能计时资源由 `A03` 独占）。严守 `H01 HOLD`、`G5 HOLD`、物理能效 `UNMEASURED`、正式计算体系结构未冻结；**严禁将 Gen-18 C++ 引擎已有性能数据视为 `Ω-LPM-R2` 性能**。

---

## 1. T01：继承的有效工程成果清单（`H00-03-R3-V2` @ `e38dfcbe`）

本报告直接继承 `hardware/h00-03-r3-v2/` 已交付并完成 `25/25 SHA256SUMS` 自核的原始证据，**不重复已通过的完整等价性或性能实验**。以下记录仅为 `A04` 已有交付证据，**不能替代 GPT 最终独立验收**：

| 继承证据类别 | 原始归档路径（Commit `e38dfcbe`） | 关键可追溯量化结果 | 提取的工程能力 |
| :--- | :--- | :--- | :--- |
| 锁定原件与语料指纹 | `hardware/h00-03-r3-v2/logs/step1_env_sha256_and_import.log`<br>`hardware/h00-03-r3-v2/data/v2_provenance_lock_manifest.json` | Gen-18 两源码 `2/2`、锁定公共语料 `5/5 + 3/3`、R3 `17/17`、V1 `16/16` 全匹配；实时导入 `omega_uqm_gen18.py` | 不可绕过的 SHA256 原件锁定门禁（缺件/篡改即退出码 `2` `BLOCKED`） |
| 29,978 步概率与状态轨迹 | `hardware/h00-03-r3-v2/data/state_trajectories_r3_320x4.csv`<br>`hardware/h00-03-r3-v2/data/state_trajectories_bilingual_summary.json` | R3 `1,280` 步 + 双语 `21,032` 步 + 紧容量 LRU/CASM `7,666` 步（26,756 驱逐）；最大 `|Δp_out| = 7.327e-15`、`|Δα| = 7.772e-16`、`|ΔBPC| ≤ 2.220e-16`；`mech/slot` 100% 匹配 | 非侵入式逐步内部状态追踪、FP64 舍入底噪与机制偏差区分方法 |
| 1,370 次实时离散推演 | `hardware/h00-03-r3-v2/data/discrete_rollouts_1370_full.csv`<br>`hardware/h00-03-r3-v2/data/discrete_rollouts_1370_summary.json` | `685 × 2` 模式输出 `1,370/1,370` 逐字节一致（含 `OOD_6_Mod11` 相同 `2/20` 失败）；`13,618/13,618` 生成步 `mech/slot/ambig` 精确一致 | 全量逐例（非摘要采样）跨语言离散输出与内部路由步对步验证 |
| 16×256 维分布与检查点 | `hardware/h00-03-r3-v2/data/probability_vectors_256d.json`<br>`hardware/h00-03-r3-v2/data/probability_vectors_16x256_summary.csv` | 最大 `L1 = 8.468e-15`、`<1e-4` 尾部最大相对误差 `5.270e-15`；`.omgr2` 检查点重载 `L1 = 0.0` | 全分布误差、低概率尾部稳定性与二进制检查点无损往返验证 |
| 严格编译、安全与工程测试 | `hardware/h00-03-r3-v2/logs/step2_run_all_strict.log`<br>`hardware/h00-03-r3-v2/logs/step2_probe_fp32_negctrl.log` | GCC 13.3.0 `-Wall -Wextra -Werror` 零告警；ASan/UBSan 畸形检查点 `10/10 PASS`；G3 套件 `7/7 PASS`；FP32 负对照第 `9` 步检出 `|Δp| = 4.207e-10` | 有效校验和下的反序列化边界防护测试与负对照灵敏度证明 |
| 同语义独占性能基准（**仅限 Gen-18**） | `hardware/h00-03-r3-v2/data/perf_exclusive_raw_runs.csv`<br>`hardware/h00-03-r3-v2/data/perf_exclusive_summary.json` | 结构化 `r3_scaled_4x`（n=9）训练 `18.08x`；真实双语 `locked_bilingual_doc`（n=7）训练 `6.04x`、评估 `6.55x–10.51x` | 揭示高基数桶下 `OrderedCounts` 线性扫描退化规律（仅用于数据结构复盘，**绝不外推至 `Ω-LPM-R2`**） |

---

## 2. T02：Gen-18 Python 与 C++17 V2.2 计算引擎静态工程解构

分析锁定源码：
- `rounds/gen18/src/omega_uqm_gen18.py`（955 行，SHA256 `78567c15...f639`）
- `rounds/gen18/src/resource_guard_gen18.py`（264 行，SHA256 `6e8a4d52...b8db`）
- `hardware/h00-03-r3/include/omega_engine_abi_v2_r2.h`（194 行，SHA256 `9f4cf4ee...2592`）
- `hardware/h00-03-r3/src/omega_engine_v2_r2.cpp`（2,215 行，SHA256 `cbf10b54...4649`）
- `hardware/h00-03-r3/tests/test_ckpt_security_asan.cpp`（243 行，SHA256 `f136702a...2600`）

### 2.1 模块与调用关系（Python vs C++17）

```
外部调用方 (C ABI / Python)
 ├─ 生命周期与配置: omega_r2_abi_version / default_config / create / destroy / reset_stream (cpp:L1465-L1512)
 ├─ 训练路径: omega_r2_train (cpp:L1514-L1580) <-> OmegaUQMGen18.train_bytes (py:L784-L804)
 │    ├─ extract_roles (cpp:L833-L863) <-> extract_stabilizer_roles (py:L40-L68)
 │    ├─ ppmd_predict_prob / ppmd_update (cpp:L557-L627) <-> FastStrongPPMD (py:L71-L201)
 │    ├─ pointer_predict (cpp:L884-L1079) <-> _pointer_predict (py:L574-L683)
 │    │    └─ 严格短路优先级: [0] CASM -> [1] ATQ (可置 ambig) -> [2] 高置信 RoleTrans(L>=6 & slot_odds>0.8) -> [3] ExactAnchor(4/3/2) -> [4] RoleTrans 回退
 │    ├─ update_bayesian_evidence (cpp:L1128-L1156) & learn_roles (cpp:L1159-L1197)
 │    └─ 流状态推进: index_stream_pos + atq.step + casm_step(learn=true) + history.push_back
 ├─ 评估路径: omega_r2_eval_bpc (cpp:L1582-L1723) / eval_batch_mt (cpp:L1754-L1813) <-> eval_bpc (py:L806-L845)
 │    ├─ 冻结路径: eval_frozen_on_stream (const 引擎 + 局部 StreamState, cpp:L1316-L1458)
 │    └─ 门控混合: compute_alpha (cpp:L1082-L1125) -> sparse_coherent_prob / coherent_full_dist 或线性混合 (cpp:L1200-L1313)
 ├─ 分布/推演路径: predict_dist_after_prompt (cpp:L1725-L1752) / rollout (cpp:L1815-L1879) <-> predict_dist / generate (py:L847-L909)
 ├─ 持久化路径: save_checkpoint / load_checkpoint (cpp:L1881-L2078) <-> save_checkpoint / load_checkpoint JSON (py:L911-L955)
 └─ 遗留独立算子: omega_r2_wide_int_fwht_contract (cpp:L2081-L2213，未与 OmegaR2Engine 交互)
```

> **静态核查发现 1（死源码/未接线模块）**：`omega_uqm_gen18.py` 文件头部注释（`L16-L19`）提及 `ModularArithmeticChannel`，但 `OmegaUQMGen18` 类内部及 `omega_engine_v2_r2.cpp` 均**未包含或调用任何模算术/代数规则搜索器**——这直接解释了 `H00-03-R3-V2` 中 `OOD_6_Mod11_Historical20` 在 Python 与 C++ 两侧一致仅为 `2/20 (10%)` 的根本原因。

### 2.2 状态表示与更新语义
引擎状态在 C++ 实现中清晰拆分为**持久化学习参数**与**流式临时状态（`StreamState`）**两层——这一架构分层本身具备极高复用价值：
- **持久化状态**（`OmegaR2Engine`, `cpp:L483-L495`）：`ppmd_tables[0..max_order]`（每阶上限 `max_contexts=16384` 的 `ExactLRU`）、`unigram[256]`、`casm_span_bind`/`casm_span_term`（上限 `2048`）、`role_trans`（上限 `12288`）、`mech_log_odds[7]`、`slot_log_odds`（上限 `8192`，无 LRU 仅满拒插 `cpp:L1151`）。
- **流式临时状态**（`StreamState`, `cpp:L398-L406`）：`exact_anchor_idx`（上限 `8192`，每键 `deque` 上限 `8`）、`atq`（`max_window=512`, `max_edges=256`，仅遇 `\n` 清空）、`casm_ep`（`max_spans=64` 环缓 + `ep_by_anchor` 哈希表）、`history`（当前流全字节向量）、`online_mech_odds[7]`（每次 `reset_stream` 从 `mech_log_odds` 深拷贝，`cpp:L533`）。
- **关键更新语义差异**：`frozen` 评估不修改持久化表，但**仍在流内推进** `exact_anchor_idx`、`atq` 与 `casm_ep(learn=false)`（`cpp:L1407-L1449`）；`online` 评估额外更新 `online_mech_odds`（`online_only=true`，`+0.08*log_diff`）并永久修改 `ppmd_tables`、`role_trans`、`slot_log_odds` 与 `casm_span_bind/term`（`cpp:L1697-L1707`）。

### 2.3 数据布局与数值精度约束
- **容器布局**：`ExactLRU<K, V, Hash>`（`cpp:L99-L184`）采用 `std::list<Node>` + `std::unordered_map<K, list::iterator>`，保证严格 O(1) 访问/驱逐与深拷贝迭代器重建；`OrderedCounts<K>`（`cpp:L187-L204`）采用 `std::vector<std::pair<K, uint32_t>>` 线性扫描以严格复现 Python `dict` 的插入序 `max()` 平局裁决——但实证（`H00-03-R3-V2` 双语基准 `18.08x -> 6.04x`）表明其在高基数桶下带来显著扫描成本。
- **固定栈缓冲**：`PtrResult`（`cpp:L408-L418`）以 `std::array<uint8_t/double, 256>` 存储全 256 符号支持集（消除 R1 的 16 符号截断）；`RolePat`（`cpp:L206-L219`）为定长 `uint8_t len` + `std::array<int16_t, 12>`。
- **浮点与整数精度**：全部概率、熵、对数几率与混合运算均要求 IEEE-754 `double`（FP64）；`ppmd_predict_prob` 逃逸截断 `1e-15`（`cpp:L599`），`ppmd_predict_dist` 截断 `1e-12`（`cpp:L657`），`log2` 下限保护 `1e-12`（`cpp:L1694`）；`quantize_prec`（`cpp:L53-L65`）仅用于 FP32/BF16 精度退化研究与负对照探针；`omega_r2_wide_int_fwht_contract`（`cpp:L2081-L2213`）提供 `__int128` 溢出检测快速路径 + `base-2^64` 任意精度回退。

### 2.4 内存管理与检查点机制
- **内存边界**：C++ 通过各表容量上限（`max_contexts`、`max_casm_bindings`、`12288`、`8192`、`max_edges`）控制结构增长，并在 `train`/`online eval` 每 64 字节调用 `recompute_mem()`（`cpp:L536-L554`）。
- **静态核查发现 2（启发式内存估算局限）**：`estimate_mem_bytes()`（`cpp:L536-L549`）仅按节点数乘以经验常数（`*96`、`*112`、`*64`）估算内存，**未统计 `OrderedCounts::items` 堆向量、字符串长负载、哈希桶数组或真实 OS RSS**；而 Python 侧 `resource_guard_gen18.py:L64-L103` 提供了递归对象字节核算与 `/proc/self/status` `VmRSS`/`VmHWM` 读取。
- **检查点安全机制（可复用典范）**：`OMGR2CKP` v2 二进制格式（`cpp:L1881-L2078`）先校验全载荷 `FNV-1a 64-bit` 校验和，再逐段执行：`magic`/`version` 校验、`omega_r2_create` 配置合法性复核、所有计数字段硬上界校验（如 `cnt <= max_contexts`、`n_it <= 256`、`rp.len <= 12`、`n_rt <= 12288`、`n_sl <= 8192`）、`BinReader::str(max_len)` 溢出防护、`std::isfinite()` 拒绝 `NaN`/`Inf`、以及结尾精确消费校验 `r.off == r.n`（拒绝截断或尾随垃圾）。配套 `test_ckpt_security_asan.cpp` 构造**校验和合法但字段畸形**的 9 类攻击样本在 ASan/UBSan 下验证 `10/10 PASS`。

### 2.5 输入输出接口、确定性与异常处理
- **C ABI 契约**（`omega_engine_abi_v2_r2.h`）：纯 `extern "C"`，版本查询 `omega_r2_abi_version`（2.2），零异常穿透，空指针/非法预算返回负枚举 `OmegaR2Status`。
- **静态核查发现 3（ABI 未填充计时字段）**：`OmegaR2RunStats`（`h:L71-L76`）声明了 `ppmd_ms`、`casm_ms`、`atq_ms`、`stabilizer_ms`、`anchor_ms`、`gate_mix_ms` 六个分项耗时字段，但在 `omega_engine_v2_r2.cpp` 中**从未被赋值（恒为 `0.0`）**。
- **确定性约束**：
  - 单流全确定性（无随机数）；`eval_batch_mt` 通过 `const OmegaR2Engine*` + 线程局部 `StreamState` 实现多线程与单线程比特级一致（`test_3` 验证）。
  - C++ 为匹配 `omega_uqm_gen18.py:L627` 的 `rt:{hash(pat)&0xFFFF:x}`，硬编码复刻了 CPython 3.11 64-bit `tuplehash`（`cpp:L68-L84`，含 `-1 -> -2` 特例）。
  - **静态核查发现 4（纯墙钟超时与采样步长）**：C++ 仅使用 `std::chrono::steady_clock` 每 64 字节（rollout 每 16 步）检查 `max_wall_ms`（`cpp:L1527, L1619, L1845`），**完全没有进程/线程 CPU 时钟计量**，在 CPU 争用下墙钟超时会导致提前中断非确定性。
- **错误与异常处理**：C++ 通过 `OmegaR2Status`（`-1..-7`）返回参数/预算/IO/检查点/缓冲区/超时错误，通过 `out_abstained` + `"<ABSTAIN>"` 表达 ATQ 歧义或低置信拒识（注意 `cpp:L1864` 若 `max_rollout_len < 9` 会截断 `"<ABSTAIN>"` 标记本身）。

### 2.6 Gen-18 数学模型绑定组件 vs 通用工程组件划分
- **强绑定 Gen-18 数学模型（不可直接迁入 `Ω-LPM-R2`）**：`FastStrongPPMD`、`CausalSpanMemory`、`StabilizerRoleQuotient`、`ExactSuffixAnchor`、`_compute_alpha` + `_update_bayesian_evidence`、`CoherentPhaseMix`、`cpython311_tuple_hash`、`OMGR2CKP` 表结构、`omega_r2_train/eval_bpc/predict_dist_after_prompt`、`omega_r2_wide_int_fwht_contract`（FWHT 算法本身）。
- **独立通用工程组件（可直接复用或低成本适配）**：版本化不透明句柄 C ABI 骨架、`ExactLRU` 容器、`BinWriter/BinReader + FNV-1a64` 安全编解码框架与有效校验和畸形输入 ASan 测试法、`const Engine + thread-local State` 并行批处理模式、`__int128` 溢出检测快速路径范式、SHA256 锁定非侵入式等价验证与负对照探针框架、严格编译与 sanitizer CI 门禁。

---

## 3. T03：与最新 `Ω-LPM-R2` 及 A05 Workload IR V6 的联合语义映射

只读分析对象：
- `rounds/gen21-r2/src/omega_lpm_r2.py`（1,898 行，SHA256 `3aee2c72...5e193`）
- `rounds/gen21-r2/src/resource_guard_r2.py`（638 行，SHA256 `9c3a2a1a...2e304`）
- `rounds/gen21-r2/interface/OMEGA_H_INTERFACE_DELTA_R2.md`
- `A05` 锁定提交 `e986c67268ee62e1ea1143fc205fdc3fee3c7051` 下的 `hardware/h00-lpm-r2-workload/WORKLOAD_IR_LPM_R2_SPEC.md` 与 `data/omega_h_workload_ir_lpm_r2_v6.json`（SHA256 `e4047946...5619`）

### 3.1 根本范式差异（严禁性能混用）
`Ω-LPM-R2` 与 `Gen-18` 属于截然不同的计算范式：
- `Gen-18` 是**连续字节流上的 256 维概率预测引擎**（核心为 PPMD + 字节指针 + FP64 分布混合）。
- `Ω-LPM-R2` 是**情景级（episodic）程序归纳与组合搜索引擎**（核心为 Unicode 分块解析 + `SpanProgram` + 观测等价 `int64[m]` 签名合成 + 分层双 bank 前沿 + 增量 $R^2$ VOC 门控 + 5 路群逆 MITM + GCD/素数模银行 + Plotkin 反合一 Wake-Sleep + 反事实 Beta 校准 + 环安全 `ATQ`）。
- 如 A05 `channel_a_static_ast_inventory.json` 与本窗口静态分析共同证实：`omega_lpm_r2.py` **零导入、零调用** `FastStrongPPMD`、`CASM`、`CoherentPhaseMix` 或 `NumPy`。因此，`H00-03-R3-V2` 测得的 Gen-18 C++ 加速比（结构化 `18.08x` / 双语 `6.04x`）**与 `Ω-LPM-R2` 性能无任何等价或折算关系**。

### 3.2 核心计算语义逐项映射（AST / 整数签名 / 哈希查找 / 程序搜索 / 知识库 / 学习更新）

| Ω-LPM-R2 语义维度 | `omega_lpm_r2.py` 源码行号 | A05 Workload IR V6 算子 | 与 Gen-18 C++17 V2.2 对应关系 | 复用分类与关键语义约束 |
| :--- | :--- | :--- | :--- | :--- |
| **k-ary AST 表示与规范化** | `KNode` (`L296-L340`), `canonicalize_comm` (`L362-L369`), `alpha_canonicalize_params` (`L372-L385`) | `OP_L3_OBS_SIGNATURE_EVAL_AND_DEDUP` | Gen-18 无 AST 结构（仅 `RolePat` 定长字节模式 `cpp:L206`） | **`NOT_APPLICABLE`（RolePat 不可复用）**：需新建紧凑定长/池化 AST 节点（如 16B `struct` + `size`/`ops_mask` 缓存字段，避免 Python `L302` 递归 `size()` 与 `L367` `.pretty()` 拼接） |
| **整数签名求值与溢出语义** | `eval_knode_single` (`L452-L512`), `compile_macro_sig_fn` (`L541-L592`), `_eval_binary_on_sigs` (`L759-L783`) | `OP_L3_OBS_SIGNATURE_EVAL_AND_DEDUP` | 仅 `omega_r2_wide_int_fwht_contract`（`cpp:L2103-L2115`）含 `__int128` 溢出检测范式 | **`MUST_READAPT`**：提取 `__int128` 溢出保护用于 `{add, sub, mul, max, xor, mod}` 后校验 `\|v\| <= 10^8`；**必须实现 Python 欧氏取模** `((x%p)+p)%p`（防负值 C++ 截断取模失配）与 `xor` 非负检查 |
| **签名银行与 5 路 MITM + 模银行哈希查找** | `bank`/`elem_bank` (`L959-L960`), `mod_banks[p]` (`L955`), `check_solution_and_mitm` (`L990-L1066`), `register_sig` (`L1068-L1090`) | `OP_L4_LIBRARY_LOOKUP_AND_MITM_RETRIEVAL` | `ExactLRU` (`cpp:L99`) 与 `OrderedCounts` (`cpp:L187`)；`cpython311_tuple_hash` (`cpp:L68`) | **`MUST_READAPT`**：`bank` 需要 `int64[m]` 扁平键 O(1) 开放寻址查表（A05 指出占 `P7` C-O3 本征下界 `66.4%`）**并保留插入序**以维持稳定排序平局语义；无需 `cpython311_tuple_hash` |
| **分层前沿、VOC 门控与候选程序搜索** | `_sorted_frontier`/`_stratified_frontier` (`L1102-L1117`), `_compute_r2_incremental_voc` (`L834-L912`), `synthesize` (`L914-L1345`) | `OP_L1_STRATIFIED_DUAL_BANK_FRONTIER_SELECT`, `OP_L2_INCREMENTAL_R2_VOC_GATE`, `OP_L5_COMPOSITIONAL_PROGRAM_SEARCH_AND_ATQ` | Gen-18 无组合程序搜索；仅 `eval_batch_mt`（`cpp:L1754`）的只读并发框架可复用 | **`NOT_APPLICABLE`（Gen-18 搜索/门控无对应） / `DIRECT_REUSE`（只读批处理框架）**：需全新实现两阶段三深度搜索、FP64 $R^2$ 门控、MDL 阈值 `>= 4.5` 与 Top-16 唯一性验证；注意 `L1207` `any(delta_r2 >= -0.12)` 精确语义与 `L1219` 时间相关 `b_cap` 分支 |
| **知识库（子程序库）与持久化** | `LearnedSubroutine` (`L342-L360`), `MultiParamLibraryLearnerR2` (`L604-L701`), `save/load_library_checkpoint` (`L1860-L1898`) | `OP_L4_LIBRARY_LOOKUP_AND_MITM_RETRIEVAL`, `OP_L6_PARSE_STATE_BUILD_AND_SPAN` | `BinWriter/BinReader + fnv1a_64` (`cpp:L421-L476`) + `test_ckpt_security_asan.cpp`；`OMGR2CKP` 载荷绑定 Gen-18 | **`DIRECT_REUSE`（编解码安全框架）+ `MUST_READAPT`（载荷 Schema）**：将安全二进制校验与 ASan 畸形载荷测试迁移至 `LearnedSubroutine` 宏库，新增宏依赖无环性校验 |
| **学习与状态更新（Wake-Sleep / 反事实校准 / 在线反馈）** | `plotkin_anti_unify` (`L388-L408`), `rewrite_ast_with_macro` (`L437-L449`), `wake_sleep_train_library` (`L1576-L1619`), `calibrate_on_validation_counterfactual` (`L1621-L1695`), 在线 Beta 更新 (`L1290-L1294, L1320-L1343`) | `OP_L4`, `OP_L5` | Gen-18 在线更新为字节级 `ppmd_update`/`update_bayesian_evidence` (`cpp:L1697-L1707`) | **`NOT_APPLICABLE`（字节更新内核） / `INSUFFICIENT_EVIDENCE`（在线反馈并发策略）**：发现静态隐患 `L616/L663` `cands: Set[KNode]` 在 `PYTHONHASHSEED` 下迭代无序，新契约要求按规范顺序遍历 |
| **解析、SpanProgram 与环安全 ATQ** | `tokenize_spans_unicode_interruptible` (`L56-L80`), `parse_fewshot_mdl_r2` (`L141-L285`), `SpanProgramInducerR2` (`L1351-L1438`), `CycleSafeBoundedATQR2` (`L1445-L1526`) | `OP_L6_PARSE_STATE_BUILD_AND_SPAN`, `OP_L5_COMPOSITIONAL_PROGRAM_SEARCH_AND_ATQ` | Gen-18 `BoundedATQState` (`cpp:L256-L379`) 边表语义高度一致；CASM (`cpp:L728`) 不适用 | **`MUST_READAPT`（ATQ 增加 `visited` 环检测、64 跳上限与预算检查） / `NOT_APPLICABLE`（CASM） / `INSUFFICIENT_EVIDENCE`（全 Unicode UCD `\w+` 范围）** |
| **资源守卫、拒识与异常中止** | `EpisodeBudgetSpec` / `EndToEndBudgetController` / `enforce_output_byte_budget` / `ExternalEpisodeMeter` / `IsolatedSubprocessExecutor` (`resource_guard_r2.py:L47-L588`) | `OP_L7_RESOURCE_GUARD_AND_ABORT_PRE_A02` `[PRE-A02-GUARD]` | Gen-18 `OmegaR2Status` 枚举、墙钟+操作数检查、`estimate_mem_bytes()` | **`DIRECT_REUSE`（ABI 状态码框架）+ `MUST_READAPT`（双时钟/UTF-8 截断/全样本拒识）+ `INSUFFICIENT_EVIDENCE`（待 A02 最终 OS 子进程 CPU 计量锁定）** |

### 3.3 四类复用结论汇总（完整 27 项见 `ENGINE_REUSE_MATRIX.csv`）
1. **可直接复用（`DIRECT_REUSE`，6 项：`C01–C06`）**：版本化不透明句柄 C ABI 骨架、`BinWriter/BinReader + FNV-1a64` 与 ASan 有效校验和畸形测试法、只读共享引擎 + 线程局部状态批处理模式、SHA256 锁定非侵入式等价验证与负对照探针框架、`ExactLRU` 通用有界容器、GCC `-Werror` + ASan/UBSan 构建门禁。
2. **必须重新适配（`MUST_READAPT`，8 项：`C07–C14`）**：`BoundedATQState -> CycleSafeBoundedATQR2`、双时钟/UTF-8 输出/全样本预算守卫、`__int128` 溢出检测提取与欧氏取模、`OMGR2CKP -> LearnedSubroutine` 宏库检查点载荷、结构化拒识/通道结果协议、无死字段的 LPM 统计/追踪结构体、`OrderedCounts ->` 保留插入序的 O(1) 扁平签名银行、去除 CPython 内部 `tuplehash` 依赖的确定性签名哈希。
3. **不适用于 `Ω-LPM-R2`（`NOT_APPLICABLE`，7 项：`C15–C21`）**：`FastStrongPPMD`、`CausalSpanMemory`、`StabilizerRoleQuotient`、`ExactSuffixAnchor`、字节级 `MDL-Bayes Pointer Gate` 与 `CoherentPhaseMix`、字节流 `train/eval_bpc/predict_dist` 及 FP32/BF16 概率量化接口、FWHT 缩并 API 本体。
4. **尚无足够证据判断（`INSUFFICIENT_EVIDENCE`，6 项：`C22–C27`）**：未来长远架构是否重新统一字节级 LM 与 LPM、未来是否需要超出 `int64/__int128` 的 `base-2^64` BigInt AST 求值、`Gen-21-R3` 动态 `elem_cap(k, B_rem)` 与 A02 最终子进程 OS CPU 计量定稿、多语种场景下完整 CPython UCD Unicode `\w+` 实现策略、`online_feedback=True` 在生产中的并发/批更新定位、以及 `G5/H01` 物理能效与后 CPU 硬件必要性（**严格维持 `HOLD`**）。
