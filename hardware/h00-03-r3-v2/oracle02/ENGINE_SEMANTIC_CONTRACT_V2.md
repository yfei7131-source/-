# PROJECT Ω-H｜H00-ORACLE-02 自主计算引擎语义与确定性验证契约 V2（联合审核候选）

- **文档编号**：`H00-ORACLE-02 / ENGINE_SEMANTIC_CONTRACT_V2`
- **责任窗口**：`A04`（语义、正确性契约与确定性 Oracle 适配）
- **接口状态**：**`JOINT_AUDIT_CANDIDATE_NOT_FROZEN`**（仅作为 A04/A05/A06/A02/A03 联合审核与 GPT 独立审计候选，**不自行冻结**）
- **治理门禁（严格保持）**：`H01 HOLD`｜`G5 HOLD`｜物理能效 `UNMEASURED`｜正式计算体系结构 `NOT_FROZEN`
- **前置继承**：完整继承 `H00-ORACLE-01`（`1e887d6067ce15e8c1e779c22e7234fdf363579f`，27 项组件复用矩阵 `ENGINE_REUSE_MATRIX.csv` 与 `EQ0–EQ7` 验收框架）；不重跑 Gen-18 历史全量复验，不启动 `H00-03-R4`，不开发完整编译型引擎，不执行性能压测。

---

## 1. 固定跨窗口基线与依赖指纹

| 基线对象 | 所属窗口 | 锁定 Commit / 路径 | SHA256 |
|---|---|---|---|
| A04 ORACLE-01 契约基线 | A04 | `1e887d6067ce15e8c1e779c22e7234fdf363579f` (`hardware/h00-03-r3-v2/oracle01/`) | 见 `oracle01/SHA256SUMS` (5/5 OK) |
| A05 ABI v0 头文件 | A05 | `b7180967b8f5fb022560109bff050d69041d5249` (`hardware/h00-lpm-r2-workload/pre02/include/omega_lpm_r2_cpu_abi_v0.h`) | `98ac07d708996f54a2dfb357a04cdac5e34b39ce06bd497a7a820faf9cc04bab` |
| A02 计量协议 v1.1 (IC01-C) | A02 | `3af4d9027465843081bcf205e14ac95c87e32b86` (`rounds/gen21-r3/metering/src/resource_meter_r3.py`) | `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5` |
| A06 联合契约 (IC01 / IC01-B) | A06 | `7994c5777958af55c405fd904ca4a206ad605a8f` (`IC01_INTERFACE_CONTRACT.md`, `IC01_B_CONTRACT_ADDENDUM.md`) | 见 `_omega_v3_coord/SHA256SUMS` |
| Ω-LPM-R2 原始 Python Oracle | 冻结源码（只读） | `rounds/gen21-r2/src/omega_lpm_r2.py` | `3aee2c725da18ee15fd92df1d23eba7ce5e85aac7b54d8a3778b320b7145e193` |
| Ω-LPM-R2 资源守卫源码 | 冻结源码（只读） | `rounds/gen21-r2/src/resource_guard_r2.py` | `9c3a2a1ade020cb272034465e5cb9f8ad6e10820aa8dfa68bd37aea72162e304` |
| Ω-LPM-R2 校准宏库快照 | 冻结证据（只读） | `rounds/gen21-r2/checkpoints/omega_lpm_r2_calibrated_library.json` | `bc22081413f29614393945c4f59dd8e719391f3c725a4e6499950e17fe58e53f` |

> **硬约束（EQ0）**：所有验证工具加载 `omega_lpm_r2.py`、`resource_guard_r2.py` 及校准宏库前必须执行 SHA256 强制校验，缺失或任意字节篡改必须 Fail-Closed 退出（退出码 `2`）。本轮新增适配器 `hardware/h00-03-r3-v2/oracle02/src/deterministic_oracle_adapter.py` 已严格实现只读挂载与退出码 `2` 阻断（`T01` 实证通过）。

---

## 2. 三类执行模式边界与反冒充红线（RAW / E1 / E2）

为消除“把确定性适配改写后的行为冒充原版时间受限 Oracle 语义”或“把实时超限时提前中止误判为语义 bug”两类工程混淆，本契约明确建立三模式严格隔离边界：

| 维度 | `RAW_ORACLE`（原始未修改 Python Oracle） | `E1_DETERMINISTIC_ORACLE`（固定逻辑预算确定性 Oracle） | `E2_REALTIME_BUDGET_MODE`（实时资源受限模式） |
|---|---|---|---|
| **源码挂载** | 原封不动调用 `OmegaLPMR2` | 只读调用未修改的 R2 组件，仅注入 `LogicalBudgetClock` 与可选 Sleep 规范排序 | 原封不动调用 `OmegaLPMR2` + 外部独立 OS/纳秒计量（A02 v1.1） |
| **时间裁剪 (`clock.ok`/`hard_exceeded`)** | 依配置启用；当 `max_e2e_cpu_ms=None, max_e2e_wall_ms=None` 时禁用，有界时 16-tick 协作检查 | **强制禁用**（`ok()->True, hard_exceeded()->None`），仅受 `max_synth_evals` 与结构边界约束 | **强制启用**（进程内协作裁剪 + A02 v1.1 cgroup v2/wait4 外部硬看门狗，`watchdog_headroom_ms=0.0`） |
| **Depth-3 二元宏宽度 `b_cap` (`L1219-L1220`)** | 动态：`16 if rem>=5.5 else (12 if rem>=2.5 else 8)`；无时间上限时恒为 `16` | **显式固定参数** `fixed_depth3_bin_cap ∈ {8, 12, 16}`（默认 `16` 对齐无界 `RAW_ORACLE`） | 动态（随实际主机速度与剩余时间变化） |
| **Sleep 候选遍历 (`L616/L663`)** | 无序 `Set[KNode]`，精确 MDL 平局依赖 `PYTHONHASHSEED` | 按 `(size, op_count, pretty)` 规范排序，完全消除 `PYTHONHASHSEED` 敏感性 | 离线阶段不计入在线单 episode，计入批量分摊 `learn_calib_cpu_ns` |
| **GC 控制 (`L1732/L1857`)** | `gc.disable()/enable()`（仅影响计时，不影响语义） | 默认保留宿主 GC（`E1_GC_PRESERVED_NON_SEMANTIC`），可选切换 | 遵循实现自身内存模型（C++ 无 tracing GC） |
| **输出元数据硬标** | `is_raw_oracle_unmodified=true`, `semantic_diff_flags=()` | `is_raw_oracle_unmodified=false`, 强制携带 `E1_TIME_CUTOFF_DISABLED`、`E1_FIXED_DEPTH3_BIN_CAP_<N>` 等差异标记 | `is_raw_oracle_unmodified=true`, 携带 `E2_ACTIVE_REALTIME_BUDGET_ENVELOPE` 与两档超限审计字段 |
| **可证等价层级** | 黄金参考源 | **Tier 1 + Tier 2**（逐例结果与全部 8 项逻辑计数器精确一致） | **Tier 1 + Tier 3**（实时行为合规与资源不掩盖审计） |

### 2.1 明确语义变化界定（严禁 E1 冒充有界 RAW_ORACLE）

完整 16 项对照见 [ORACLE_SEMANTIC_DIFF.csv](file:///D:/ai新架构及算力硬件开发/OMEGA_A04/hardware/h00-03-r3-v2/oracle02/ORACLE_SEMANTIC_DIFF.csv)，其中明确属于 **语义变化（`SEMANTIC_CHANGE`）** 或 **潜在语义变化** 的核心项包括：

1. **`SD01`（`SEMANTIC_CHANGE`）Depth-3 `b_cap` 固定化（`omega_lpm_r2.py:L1219-L1220`）**：
   - 在有时间上限（如 2/4/8 ms）的 `RAW_ORACLE` 下，`b_cap` 随剩余有效时间退化为 `12` 或 `8`；`E1` 将其固定为 `fixed_depth3_bin_cap ∈ {8, 12, 16}`。
   - **实证（`T05`）**：在 `max_synth_evals=6000` 探测样本上，`E1(b_cap=16)` 与 `E1(b_cap=8)` 均触发 `L1219` 分支，但实测产生明确分歧：`synth_prim_ops = 110,960` vs `106,755`、`synth_bank_size = 3,168` vs `3,105`。仅当 `RAW_ORACLE` 自身处于无时间上限配置（`max_e2e_cpu_ms=None, max_e2e_wall_ms=None`）且 `E1` 取 `fixed_depth3_bin_cap=16` 时，二者完全同语义（`T05` 6/6 全渠道一致）。
2. **`SD02`（`SEMANTIC_CHANGE`）禁用时间裁剪（`resource_guard_r2.py:L294-L319`）**：
   - 相对有时间上限的 `RAW_ORACLE`，禁用 `clock.ok()`/`hard_exceeded()` 允许搜索跑满 `max_synth_evals`，改变中止点与可达解集（`T05` 实证 `0.05 ms` 有界 `RAW_ORACLE` 于 `evals=0` 返回 `ABSTAIN_E2E_CPU_BUDGET_EXCEEDED`，而 `E1` 完成 `6000` evals）。
3. **`SD03`（`NONDETERMINISM_FIX`，精确 MDL 平局时构成 `SEMANTIC_CHANGE`）Sleep 候选 `Set[KNode]` 排序（`omega_lpm_r2.py:L616, L663, L680`）**：
   - **实证（`T06`）**：在对称语料上（`add($0, $0)` 与 `mul($0, $0)` 具有精确相同 `delta_mdl = 5.0 bits`），原版 `RAW_ORACLE` 随 `PYTHONHASHSEED` 在两种宏之间随机翻转（`seed ∈ {0,2,7,19,42,99991}` 选 `mul($0,$0)`，`seed ∈ {1,3}` 选 `add($0,$0)`）；`E1` 规范排序后全部 8 个种子 100% 一致选出 `add($0, $0)` 并标记 `E1_SLEEP_EXACT_MDL_TIE_RESOLVED_CANONICALLY`。
4. **`SD04`（`NON_SEMANTIC_CONTROL`）GC 暂停（`L1732-L1734, L1857-L1858`）**：纯计时优化，不影响任何语义输出或逻辑计数器。

---

## 3. 三层等价与合规判定体系

为给 A05 编译型 CPU 基线提供无歧义的正确性准绳，验收体系按以下三层严格区分，禁止跨层混用指标：

| 等价层级 | 适用范围 | 判定标准（PASS 条件） | 允许/禁止事项 |
|---|---|---|---|
| **Tier 1：`TIER1_UNCONDITIONAL_SEMANTIC_EQUIV`**（无条件语义等价） | 所有基础内核与纯函数：整数算子与 `±10^8` 域截断、欧氏非负模、`xor` 负值拒识、6 算子 vs 5 算子不对称表、AST `.pretty()` 规范化、双去重阈值、UTF-8 字节截断、ATQ 环/矛盾/滑窗驱逐、`_r2_determination` | **输入→输出逐例 100% 精确一致**（浮点 `_r2_determination` `|err| ≤ 1e-12` 且门控符号一致），独立于执行模式、CPU 速度与内存规模 | **零容忍**：任何单样本偏差直接判 FAIL（4/4 负对照已验证可捕获，见 `T08`） |
| **Tier 2：`TIER2_FIXED_LOGICAL_BUDGET_E1`**（固定逻辑预算确定性等价） | 端到端单 episode 及批量求解，在 `E1_DETERMINISTIC_ORACLE` 下固定 `(mode, max_synth_evals, fixed_depth3_bin_cap, online_feedback=false)` 与同一宏库快照（或 `online_feedback=true` 且完全相同的 episode 序列） | `output`、`bytes_len`、`eos`、`truncated`、`outcome_kind`、`refusal_code`、`channel`（含 `OE_R2(ast.pretty())`）、`mdl_gain_bits`、`confidence`、`winning_ast_size`、`used_macros` 及 **全部 8 项 `SynthStatsR2` 逻辑计数器**（`evals`, `prim_ops`, `dedup_hits`, `mitm_hits`, `voc_evals`, `bank_size`, `elem_bank_size`, `stage_solved`）精确一致；跨重复运行与跨 `PYTHONHASHSEED` 100% 可复现 | **禁止**把 Tier 2 结果称为“时间受限 RAW_ORACLE 逐例等价”；时间字段仅作诊断遥测，不参与等价比较 |
| **Tier 3：`TIER3_REALTIME_BEHAVIORAL_COMPLIANCE_E2`**（实时资源受限行为合规） | 启用真实 `max_cpu_ms` / `max_wall_ms` / `max_output_bytes` / `RLIMIT_AS=384 MiB` 与 A02 v1.1 外部计量时的 Python/C++ 运行 | 不要求编译型 C++ 与 Python 在同一 `max_cpu_ms` 下输出相同搜索轨迹（更快的 C++ 在预算内可合法探索更深搜索空间）。要求满足全部安全与合规不变量：① 任意非 `<ABSTAIN>` 答案必须满足精确验证且 `mdl_gain ≥ 4.5`（OE_R2）或 `≥ 6.0`（SPAN_PROG）且 Top-16 预测唯一；② `output_bytes_len ≤ max_output_bytes` 且 UTF-8 合法（除非 `enforce_output_cap=false` 用于 M8 观测）；③ 全样本（含 `<ABSTAIN>`）完整上报 `combined_cpu_ns` 与两档超限，**绝不掩盖**；④ 正确映射 `OmegaTerminationReason` 与 A02 9 类 `OUTCOME_CLASSES` | **禁止**用 Tier 3 合规替代 Tier 1/Tier 2 正确性证明；**禁止**在缺少 A03 独立复验的情况下宣称生产预算 PASS |

---

## 4. 核心计算语义规范（逐项可追溯）

### 4.1 整数类型、溢出、`±10^8` 域界与三类求值器不对称性

1. **中间运算精度与防溢出（`omega_lpm_r2.py:L510-L511, L587-L588, L781-L782, L1780-L1788`）**：
   - Python Oracle 解析原始 prompt 整数进入任意精度 `PyLong`，完成算术后检查 `abs(res) > 100_000_000` 返回 `None`。
   - **C++ 编译型强制规范**：所有 `add`/`sub`/`mul` 必须在 `__int128`（或 `__builtin_add/sub/mul_overflow`）中求值后再判定 `res < -100000000LL || res > 100000000LL`；严禁 64 位有符号整数未定义行为（UB）。
   - **超宽原始输入整数策略（`T02` 实证）**：`T02` 验证了原版 Python Oracle 能对 `10^20 + 42` 与 `10^20` 做精确减法输出 `42\n`。若 C++ 签名槽采用 `int64_t` 且 `OmegaLpmAstNode.val` 采用 `int32_t`（A05 ABI v0 `L66, L92`），则解析原始 prompt 时如遇 `|x| > INT64_MAX`（或 AST 常量 `|c| > INT32_MAX`），**严禁静默截断或回绕**，必须走大整数回退或显式返回 `OMEGA_REFUSAL_INTEGER_WIDTH_EXCEEDED`。
2. **欧氏非负取模（`omega_lpm_r2.py:L504-L507, L1050-L1066`）**：
   - `p <= 1` 必须返回无效（`None` / `OVERFLOW_OR_DOMAIN_ERR`）。
   - 对任意 `a ∈ Z, p > 1`，结果满足 `0 <= r < p`：`int64_t r = a % p; if (r < 0) r += p;`。严禁直接使用 C/C++ 向零截断 `%`（`(-13) % 7 == -6` 属严重错误，`T02` 与 `T08:NC1` 已实证）。
3. **位异或负值拒识（`L500-L503, L581-L584, L775-L778`）**：
   - 只要 `a < 0 || b < 0`，`xor` 立即返回无效，避免补码位宽差异。
4. **【关键发现】三类求值器的 `mod` 算子不对称支持（`T02` 实证，`SD06`）**：
   - `eval_knode_single`（`L492-L509`）支持 **6** 种二元算子：`add`, `sub`, `mul`, `max`, `xor`, **`mod`**。
   - `_eval_binary_on_sigs`（`L767-L780`）与 `compile_macro_sig_fn`（`L573-L586`）仅支持 **5** 种二元算子（`add`, `sub`, `mul`, `max`, `xor`），对 **`mod` 显式返回 `None`**！
   - `mod` 节点仅由 MITM `mod_banks[p]`（`L1049-L1072`）合成，并在 Top-16 验证期由 `eval_knode_single`（`L1310`）求值。
   - **对 A05 的强制约束**：在 R2 等价模式下，C++ 签名枚举与宏字节码执行器**不得**主动展开 `OMEGA_OP_MOD`，仅在 MITM 模表与标量 `eval_knode_single` 中启用。
5. **MITM 乘法精确逆除（`L994-L1020`）**：
   - 仅当 `s != 0 && t % s == 0` 时成立；C++ 必须防 `INT64_MIN / -1` 硬件陷阱，并同步检验商满足 `|q| <= 100_000_000`。

### 4.2 浮点精度、VOC 门控与双去重阈值

1. **FP64 决定系数 `_r2_determination`（`L724-L736`）**：
   - 使用 IEEE-754 `double` 计算；当 `var_a < 1e-12 || var_b < 1e-12` 时直接返回 `0.0`；C++ 与 Python 绝对误差要求 `≤ 1e-12`，且在门控阈值 `-0.12` 附近保持一致比较结果。
2. **VOC 门控“一元宏解锁二元宏”语义（`L1207-L1227`，`SD12`）**：
   - `lib_applicable = mod_regime or any(delta_r2_map.get(m.name, -1.0) >= -0.12 for m in eligible)`。只要任意一个合规一元宏通过 `≥ -0.12`，即会解锁 Depth-2 二元宏（`b_cap = 8`），即使二元宏自身 `delta_r2 < -0.12`。R2 等价模式必须忠实保留该逻辑。
3. **【关键细节】双去重改善阈值不对称性（`L1065` vs `L1081, L1088`，`T03` 实证，`SD05`）**：
   - `bank`（`L1081`）与 `elem_bank`（`L1088`）：仅当 `cost_bits < prev_cost - 1e-9` 时覆盖已有条目。
   - `mod_banks[p]`（`L1065`）：采用严格不等式 **`cost_bits < prev_m[0]`（无 `- 1e-9` 容差）**。
   - 因此 `omega_lpm_bank_upsert_if_better` 必须显式接收 `double improve_eps`（主表传 `1e-9`，模表传 `0.0`）。

### 4.3 AST 规范化、哈希与稳定排序

1. **交换律规范化的精确 ASCII 规则（`L310-L317, L362-L369`，`T03` / `T06` 实证，`SD10`）**：
   - 仅对交换律算子 `add`, `mul`, `max`, `xor` 交换左右子节点，当且仅当 `c_args[1].pretty() < c_args[0].pretty()`。
   - `.pretty()` 采用前缀函数格式：`v{idx}`、`{const}`、`${param}`、`{op}({a0}, {a1})`；ASCII 字典序为 **`'$'(36) < '0'..'9'(48..57) < 'a'..'z'(97..122)`**（其中 `'v'=118`）。
   - **对 A05 `canon_hashes`（ABI v0 `L99`）的红线**：64 位结构哈希的数值顺序不等于 `.pretty()` ASCII 字典序，且该顺序直接影响 `OE_R2(...)` 渠道名与 Sleep 阶段模板位置匹配（`T06` 中已验证 `'$' < '2' < 'v'` 行为）。`canon_hashes` 仅可用作内部去重加速，胜出 AST 输出前与 Sleep 输入前**必须**执行精确 `.pretty()` 规范化。
2. **哈希表插入序与稳定排序（`L949, L1107, L1297, L1319`，`SD11`）**：
   - Python `dict` 维持精确插入序；`_sorted_frontier` 与 `solutions.sort(key=lambda t: (t[0], t[1].size()))` 依赖 Timsort 稳定性，等代价平局时先插入者胜出并决定 `top[0]`。
   - C++ `OmegaLpmBankTable` 禁止按哈希桶下标直接遍历前沿，必须维护 `insert_seq` 与稠密 `order_slots[]` 数组并使用 `std::stable_sort`。

### 4.4 学习、Sleep 压缩、校准与在线反馈状态语义

1. **Sleep 阶段确定性（`L647-L701`，`T06` 实证，`SD03`）**：
   - 宏命名从 `LIB_0` 起始（`f"LIB_{len(self.macros)}"`）；`prior_bits = 1.8`（一元）或 `2.2`（二元）；`delta_mdl > best_gain + 1e-9`。
   - 为消除 `Set[KNode]` `PYTHONHASHSEED` 敏感性，E1 与编译型离线压缩必须在贪心选择前按 `(size, op_count, pretty)` 排序候选模板。
2. **【关键发现】反事实校准文档注释与可执行代码偏差（`L1626-L1628` vs `L1666-L1681`，`SD13`）**：
   - 源码 docstring（`L1626-L1628`）误写为 `l_sz <= b_sz - 2` 及 `+1.0 / +0.65`；**实际可执行代码（`L1666-L1681`）为唯一权威语义**：
     - 压缩胜出条件为严格 `lsz < bsz`（非 `<= bsz - 2`）；
     - 宏归因使用 1-hop 直接体闭包（`L1666-L1669`）；
     - 采用可交换经验贝叶斯更新：`beta_alpha = 1.5 + 1.15 * marginal_val_wins`、`beta_beta = 1.5 + 0.55 * failures`（已与冻结快照 `bc220814...` 中 `LIB_0: 4.95 = 1.5+1.15*3, 3.7 = 1.5+0.55*4` 逐位核验吻合）。
   - 此外原版校准继承 `self.max_e2e_cpu_ms`（`L1635-L1636`）；E1 校准必须禁用时间预算并向 A02 批量账本上报 `learn_calib_cpu_ns`。
3. **在线反馈状态边界（`L1290-L1294, L1320-L1343`，`T07` 实证，`SD14`）**：
   - `online_feedback=False`：宏库严格只读，episode 间无状态耦合，允许多线程并发求解（每线程独立 arena）。
   - `online_feedback=True`：在解出或 Stage-2 拒识时原地修改 `invocations`/`wins`/`beta_alpha`/`beta_beta`（Mode D：仅当 `nm in used_ops and winning_ast.size() < best_elem_size` 时 `beta_alpha += 1.0`，否则 `beta_beta += 0.65`）。调用方必须串行执行，并发调用返回 `OMEGA_STATUS_STATE_CONFLICT`。

### 4.5 输出截断、ATQ 与拒识语义

1. **UTF-8 安全字节截断与 M8 不掩盖边界（`resource_guard_r2.py:L66-L97`，`T04`/`T07`/`T08:NC3`，`SD15`）**：
   - 先截断至首个 EOS（`0x0A` 含本身），再按 `max_output_bytes` 截断；若截断点落在 UTF-8 多字节字符中间，逐字节回退直至合法 UTF-8（如 `"知识调用\n"` 在 5 字节上限下安全回退至 `"知"` 3 字节，`eos=false, truncated=true`）。
   - 当 `enforce_output_cap=false`（供 A02/A03 M8 外部超限测试）时，仍必须同时上报 `raw_output_bytes_len`、`output_bytes_len`、`output_truncated`、`eos_reached`，防止内外口径冲突。
2. **有界无环 ATQ（`omega_lpm_r2.py:L1445-L1525`，`T04`/`T08:NC4`）**：
   - 单字节分隔符 `sep` 索引 `(sep, token)` 边表，滑窗 `max_window=512`、边数上限 `max_edges=256`，换行符 `0x0A` 清空状态；前向展开至多 64 跳，检测矛盾返回 `ATQ_AMBIGUOUS_CONTRADICTION`，检测环路返回 `ATQ_CYCLE_DETECTED_ABSTAIN`，正常返回 `sep.join(parts) + b"\n"` 与 `ATQ_CYCLE_SAFE_EOS`。
3. **结构化拒识枚举（`SD16`）**：
   - 所有 `<ABSTAIN>` 必须置 `bytes_len=0`、映射至 `ABI_SEMANTIC_FIELDS.json` 中 11 个标准 `OmegaRefusalCode` 之一，并与 `OmegaTerminationReason` 严格正交（语义拒识为 `NORMAL`，协作超时为 `COOPERATIVE_BUDGET_ABSTAIN`，外部硬杀为 `WATCHDOG_CPU_LIMIT` / `WATCHDOG_WALL_LIMIT` / `MEMORY_LIMIT`）。

---

## 5. 与 A05 ABI v0（`b7180967`）逐字段比对与修订建议摘要

完整逐字段机器可读清单见 [ABI_SEMANTIC_FIELDS.json](file:///D:/ai新架构及算力硬件开发/OMEGA_A04/hardware/h00-03-r3-v2/oracle02/ABI_SEMANTIC_FIELDS.json)（目标联合审核候选版本：`0.2-candidate`），核心修订摘要如下：

| ABI v0 模块（行号） | 判定 | 关键修订建议 |
|---|---|---|
| 版本宏 (`L26-L27`) | `MODIFY` | 升级至 `0.2-candidate`，新增运行时握手 `omega_lpm_abi_version(major*, minor*, feature_flags*)` |
| `OmegaLpmPrimOp` / `OmegaLpmSig` (`L41-L67`) | `KEEP` | 保留布局；明确 `OMEGA_OP_MOD` 欧氏非负及 6-op vs 5-op 不对称规则；`lanes` 计算用 `__int128` 防溢出 |
| `omega_lpm_eval_binary_sig` (`L70-L75`) | `MODIFY` | 返回 `OmegaStatus` 并增加 `allow_mod_op`；补齐标量 `eval_knode_single` 与 `eval_macro_sig` 接口 |
| `OmegaLpmAstArena` (`L97-L114`) | `MODIFY` | 明确 `canon_hashes` 仅作去重加速，新增 `.pretty()` 精确 ASCII 规范化输出接口 |
| `OmegaLpmBankSlot` / `BankTable` (`L120-L153`) | `MODIFY` | **零字节扩容**将 `BankSlot._pad`（`L126`）改为 `insert_seq`；`BankTable` 新增 `order_slots[]`；`upsert_if_better` 增加 `double improve_eps` 并返回四态 `OmegaUpsertResult` |
| `OmegaLpmMacroCode` (`L167-L180`) | `MODIFY` | 补充 `name[32]`、`invocations`、`wins`、`marginal_val_wins`、`mean_exec_us`、无环 DAG 校验及 JSON 检查点读写接口 |
| `OmegaLpmSynthStats` (`L182-L195`) | `MODIFY` | `double *_ms` 改为精确整数 `int64_t *_ns`；`bool` 改为 `uint8_t`；补齐 `dedup_hits`、`voc_evals`、`mitm_hits`、`trip_stage_id`、`validity_mask` |
| `OmegaLpmBudgetSpec` (`L201-L208`) | `MODIFY` | 新增 `exec_mode`（RAW/E1/E2）、`fixed_depth3_bin_cap`、`enforce_output_cap`、`rlimit_as_bytes`（`402,653,184` = 384 MiB）、`watchdog_headroom_ns = 0` |
| `OmegaLpmMeterRecord` (`L211-L224`) | `MODIFY` | 从 A02 v1.0 子集升级至完整 **A02 v1.1 (`3af4d902`)** 正交纳秒结构（见第 6 节） |
| `engine_create` / `solve_episode` (`L229-L255`) | `MODIFY` | 返回结构化 `OmegaStatus` + `OmegaLpmSolveResult`（含 `outcome_kind`, `refusal_code`, `termination_reason`, `mdl_gain_bits`, `used_macros_mask` 等）；分离只读 `solve_episode_const` 与有状态 `solve_episode` |

---

## 6. A02 v1.1 与 A06 联合契约对接：有效性标记、终止原因与生命周期

1. **A02 v1.1 (`omega_metering_r3_v1.1`, `3af4d902`) 正交计量对齐**：
   - `OmegaLpmMeterRecord` 完整纳入 `direct_child_cpu_ns`、`descendants_cpu_ns`、`parent_monitor_cpu_ns`、`combined_cpu_ns`（严禁隐藏父监控进程 CPU）、`combined_strict_cpu_overrun`、`combined_tolerance_cpu_overrun`、`cpu_overrun_ns`、`combined_cpu_overrun_ns`、`wall_overrun_ns`、`termination_latency_ns`、`raw_output_bytes_len`、`output_truncated`、`eos_reached`、`cpu_measurement_source`、`live_control_basis`、`cgroup_v2_used`、`cgroup_cpu_stat_usage_ns`、`child_pre_cgroup_cpu_ns`、`cgroup_procs_remaining_after_cleanup`、`reaped_process_count`、`conservation_verified` 及 A02 9 类 `OUTCOME_CLASSES`。
   - 批量账本同步记录 `learn_calib_cpu_ns`、`n_all` 与 `amortization_valid`（空批 `n_all == 0` 强制 `false`，禁止除零或伪造均值）。
2. **A06 有效性位掩码（`OmegaValidityMaskBits`）**：
   - 严格区分 `MEASURED`（bit 0–4: OS CPU / Wall / RSS / cgroup v2 / 组合 CPU 守恒）、`EXACT_LOGICAL`（bit 5: 确定性逻辑计数）、`DERIVED`（bit 6: 批量分摊均值）与 `UNMEASURED`（bit 7: 物理能效位 **强制为 `0`**，未经认证物理遥测不得置位）。
3. **引擎生命周期状态机**：
   - `UNINITIALIZED → READY_EMPTY / READY_LOADED ↔ CALIBRATING_OFFLINE / SOLVING_READONLY / SOLVING_STATEFUL_ONLINE → DESTROYED`；任何 OS 看门狗 `SIGKILL` / `RLIMIT_AS` 触发 `FAULTED_OR_TERMINATED`，调用方必须销毁并重建干净 worker，严禁复用污染状态。

---

## 7. 轻量实证与治理边界声明

- 本契约对应的轻量测试套件 [test_oracle02_equivalence.py](file:///D:/ai新架构及算力硬件开发/OMEGA_A04/hardware/h00-03-r3-v2/oracle02/tests/test_oracle02_equivalence.py) 已在 `omega-rd` 单线程环境中完成执行：**`8/8 PASS`（总耗时 `2989.96 ms`，4/4 负对照全部捕获）**，原始日志见 [test_oracle02_equivalence.log](file:///D:/ai新架构及算力硬件开发/OMEGA_A04/hardware/h00-03-r3-v2/oracle02/logs/test_oracle02_equivalence.log)。
- 本契约**不代表**新编译型引擎已通过完整正确性或性能验收，**不解除** `H01 HOLD`、`G5 HOLD`、`UNMEASURED` 物理能效状态或 `A03` 独立验证前置条件，所有接口均为**联合审核候选**。
