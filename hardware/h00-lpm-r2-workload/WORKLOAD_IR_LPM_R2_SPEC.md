# PROJECT Ω-H / A05 — `Ω-LPM-R2` 真实计算负载剖析与版本化工作负载 IR 规范 (`omega_h_workload_ir_lpm_r2_v6`)

- **机器可读 IR**: `data/omega_h_workload_ir_lpm_r2_v6.json`
- **锁定研究对象**: `rounds/gen21-r2/src/omega_lpm_r2.py` 与 `rounds/gen21-r2/src/resource_guard_r2.py`（`rounds/gen21-r2/SHA256SUMS` 27/27 逐字节校验通过；仅剖析已锁定 `R2` 基线，`Gen-21-R3` 增量待审核锁定后再更新）。
- **锁定执行基线**: `main` `ce279d2560811275d3dceede29020d95a53fccff`（历史科研归档基线 `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`）。
- **门禁与硬件中立声明**: `H01` 严格保持 **`HOLD`**；不预设任何硬件形态（CPU/GPU/NPU/FPGA/ASIC）；CPU 硬件 PMU（Cache Miss / DRAM 带宽）标记 **`UNMEASURED`**（`perf` 未安装且 `perf_event_paranoid=2`）；物理功耗与能耗标记 **`UNMEASURED`**（WSL2 无 RAPL `/sys/class/powercap` 传感器）；凡涉及 `resource_guard_r2.py` 路径均显式标注 **`[PRE-A02-GUARD]`**。

---

## 1. 对象边界与接口演化连续性（继承 Gen-20 v4 → Gen-21 v5 → Delta R1/R2 → v6）

### 1.1 与 `Gen-18 / H00-03-R3` C++ 引擎的非等价声明
静态 AST 盘点（`data/channel_a_static_ast_inventory.json`）确认：
1. **`rounds/gen21-r2/src/omega_lpm_r2.py` 完全未导入、未实例化、未执行** `Gen-18` / `Gen-20` 字节级语言模型（`FastStrongPPMD`、`CASM`、`CoherentPhaseMix`）。当前 `hardware/h00-03-r3/` C++ 引擎仅覆盖旧 `Gen-18` 路径（与 `Ω-LPM-R2` 仅有非数值图推理 `CycleSafeBoundedATQR2` 的概念重叠），**绝不可将 `H00-03-R3` 性能等同于 `Ω-LPM-R2` 真实性能**。
2. **`omega_lpm_r2.py` 热路径 0% 使用 NumPy**：整个 `OmegaLPMR2` 推理与学习热路径（除 `resource_guard_r2.py` 导入 `numpy` 导致进程常驻基线约 38 MB 外）100% 运行在纯 CPython 标量、元组、字典、`re` 与 slotted `dataclass` 上。

### 1.2 接口字段继承与增量对照表
本规范 `omega_h_workload_ir_lpm_r2_v6` 显式继承 `rounds/gen20/OMEGA_H_INTERFACE_GEN20.md`（`v4`）、`rounds/gen21/OMEGA_H_INTERFACE_GEN21.md`（`v5`）、`rounds/gen21-r1/interface/OMEGA_H_INTERFACE_DELTA_R1.md` 与 `rounds/gen21-r2/interface/OMEGA_H_INTERFACE_DELTA_R2.md`：

| IR 算子标识 (`v6`) | 相对 `Gen-20 v4` 状态 | 源契约映射 | 七大核心环节归属 | 核心语义变更说明 |
| :--- | :--- | :--- | :--- | :--- |
| `STRATIFIED_DUAL_BANK_FRONTIER_SELECT` | **`ADDED_IN_R2`** | `DELTA_R2 #1` | 环节 1：分层双 bank 前沿选择 | 将 OE `bank` 拆分为 `elem_bank`（纯基元 Depth-0/1）与全量 `bank`，以不相交并 $\text{Top}_{W_{\text{elem}}}(\text{elem\_bank}) \sqcup \text{Top}_{W_{\text{lib}}}(\text{bank} \setminus \mathcal{F}_{\text{elem}})$ 保证子集完备性 |
| `INCREMENTAL_R2_VOC_GATE` | **`ADDED_IN_R2`** | `DELTA_R2 #2`（替代 `DELTA_R1 #2`） | 环节 2：增量 VOC 门控 | 基于 Stage-1 签名计算 $\Delta R^2_\ell = R^2_\ell - R^2_{\text{elem1}}$、模运算检测、`theta >= 0.30` 后验过滤及余量自适应二元宽度 $W_{\text{bin}}(B_{\text{rem}}) \in \{0,8,12,16\}$ |
| `OBS_SIGNATURE_EVAL_AND_DEDUP` | **`MODIFIED`** | `Gen-20 v4` + `DELTA_R1 #1` | 环节 3：观测签名计算与比对 | `int64[m]` 向量运算 + 扁平寄存器字节码宏 VM + `bank` 去重剪枝 + slotted `KNode`（Python 路径仍含递归 `canonicalize_comm`/`.pretty()` 开销） |
| `LIBRARY_LOOKUP_AND_MITM_RETRIEVAL` | **`MODIFIED`** | `Gen-20 v4` + `Gen-21 v5` | 环节 4：知识库检索与逆向查表 | 5 路群逆 MITM（`add`/`sub1`/`sub2`/`mul`/`xor`）、欧几里得 GCD 模同余、素数 `mod_banks[p]` 检索及 Sleep 期 Plotkin 反合一模板重写 |
| `COMPOSITIONAL_PROGRAM_SEARCH_AND_ATQ` | **`MODIFIED`** | `Gen-20 v4` + `Gen-21 v5` | 环节 5：程序组合与候选搜索 | 两阶段/三深度组合搜索、MDL 准入早停（`best_sol_cost <= null_bits - 4.5`）、Top-16 唯一性验证与 `CycleSafeBoundedATQR2` |
| `ZERO_WHITELIST_CHUNKED_MDL_SEPARATOR_AND_SPAN` | **`MODIFIED`** | `DELTA_R1 #4` + `omega_lpm_r2.py` | 环节 6：解析、状态构建与数据搬运 | 1024-char 分块 C-regex Unicode 分词、1–3 token 边界分隔符挖掘、2-part MDL 评分与可中断 `SpanProgramR2` |
| `UNIFIED_OUTPUT_BYTE_GUARD` | **`INHERITED`** | `Gen-20 v4` | 环节 7：资源守卫与异常终止 `[PRE-A02-GUARD]` | 全出口强制 UTF-8 安全字节截断与 EOS 判定 |
| `DUAL_CLOCK_AND_SUBPROCESS_WATCHDOG` | **`ADDED_IN_R2` `[PRE-A02-GUARD]`** | `DELTA_R2 #3` | 环节 7：资源守卫与异常终止 `[PRE-A02-GUARD]` | CPU/墙钟双时钟 16-tick 步长协作中断 + GC 挂起 + 可选持久 `fork` 子进程 `RLIMIT_AS`/`SIGKILL` 看门狗（保留 `REVIEW.md` 已审 G4 局限标注） |
| `FAST_PPMD_AND_SPARSE_COHERENT_LM` | **`DECOUPLED_NOT_EXECUTED_IN_LPM_R2`** | `Gen-20 v4` / `Gen-21 v5` | 独立模块（未在 `omega_lpm_r2.py` 中运行） | 字节级语言模型仍与 `Ω-LPM-R2` 情景合成器分离，不在本轮 R2 软件执行路径中 |

---

## 2. 代表性负载原型矩阵（7 类推理 + 2 类学习，共 12 冻结轨迹）

全部原型取自锁定 `rounds/gen21-r2` 测试套件与校准检查点（`data/prototype_matrix.json`），零人工篡改：

| 原型 ID | 类别 | 阶段 | 来源（套件 / 种子 / 规则） | 通道 C 真实预算 | 通道 A 确定性预算 | 覆盖核心特征 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `P1_SIMPLE_KNOWN` | 1. 简单已知 | 推理 | `wp01_stress[0]` (`normal_math_4ms`) | `12ms / 28ms` | `500k evals` | Stage-1 快路径（7 evals，MITM 命中，零 VOC） |
| `P2_MULTIARG_H2_ARITY5` | 2. 五参数 `H2` | 推理 | `R2 s505 H2[6]` (`h2_arity5_3v0_sum4`) | `12ms / 28ms` | `500k evals` | 5 参数 $O(k^2)$ `elem_bank=143` 膨胀、VOC 准入、`LIB_1` 命中、978 evals 收敛 |
| `P3_LIB_HIT_MOD_COMP` | 3. 知识库命中 | 推理 | `R1 s42 B2[4]` (`comp_sq0_plus_3v1_mod19`) | `12ms / 28ms` | `500k evals` | `mod_regime=True`、`LIB_1`+`LIB_2` 命中、GCD + `mod_banks` MITM |
| `P4_N3_NEG_TRANSFER` | 4. `N3` 负迁移 | 推理 | `R1 s42 N3[5]` (`new_neg_xp1_xor_y_plus_2`) | `12ms / 28ms` | `500k evals` | 增量 VOC **拦截**（$\Delta R^2=-0.546$, `b_cap=0`）、分层 `elem_cap=32` 求解 |
| `P5a_TIGHT_2MS_MATH` | 5a. `2ms` 紧预算 | 推理 | `R2 s505 H2[6]` `@2ms` | **`2.0ms / 8.0ms`** | `120 evals` | `[PRE-A02-GUARD]` 2ms 协作中断（解析占预算 ~40%） |
| `P5b_TIGHT_4MS_MATH` | 5b. `4ms` 紧预算 | 推理 | `R2 s505 H2[6]` `@4ms` | **`4.0ms / 8.0ms`** | `360 evals` | `[PRE-A02-GUARD]` 4ms 协作中断 + VOC 放行后搜索截断 |
| `P5c_TIGHT_4MS_SPAN_5K` | 5c. `4ms` 长输入 | 推理 | `wp01_stress[1]` (`5000`-char `\|NEXT\|`) | **`4.0ms / 8.0ms`** | `500k evals` | 15,069 B 提示词、1024-char 分块分词 + `SpanProgramR2` 归纳执行 |
| `P6a_ACTIVE_REFUSAL_LOW_MDL` | 6a. 主动拒绝 (MDL) | 推理 | `R2 s505 H3[1]` (`h3_app_2sqx_p_3y_mod13`) | `12ms / 28ms` | `500k evals` | 非超时走完 3 深度（487 evals, 418 宏调用），因 `gain=3.252 < 4.5` 主动拒识 |
| `P6b_ACTIVE_REFUSAL_ATQ_CYCLE` | 6b. 主动拒绝 (ATQ) | 推理 | `R1 s42 B7[3]` (`unid_graph_cycle`) | `12ms / 28ms` | `500k evals` | 非数值图环路触发 `ATQ_CYCLE_DETECTED_ABSTAIN` |
| `P7_B7_UNIDENTIFIABLE_NOISE` | 7. `B7` 不可辨识 | 推理 | `R1 s42 B7[0]` (`unid_random_noise`) | `12ms / 28ms` | `1800 evals` | `[PRE-A02-GUARD]` 最重单任务；揭示 R2 汇总剔除 `B7` 掩盖了满预算最坏负载 |
| `L1_LEARN_WAKE_SLEEP` | 学习：Wake-Sleep | 学习 | `build_wake_tasks_r1(2026)` (10 任务) | 无时间上限 | `1800 evals` | 10 次 Model-A Wake 合成 + Sleep Plotkin 反合一与 MDL 压缩（录用 `LIB_0..2`） |
| `L2_LEARN_VAL_CALIB` | 学习：反事实校准 | 学习 | `build_validation_tasks_r1(9001)` (15×2) | `12ms/ep` | `1800 evals` | 15 轮 Model-A 基线 + 15 轮 Model-D 求解 + 可交换 Beta-Bernoulli 后验更新 |

---

## 3. 通道 A：确定性算子次数、形状、分支率、DAG 并行度与逻辑数据搬运（零计时）

完整原始数据见 `data/channel_a_deterministic_counts.csv` 与 `data/channel_a_deterministic_counts.json`。所有 12 项原型均经未插桩基线逐位一致校验（`bit_exact_parity = True`），脚本未导入 `time`。

| 原型 ID | 形状 `(m, k)` | `evals` | 标量 `prim_ops` | `MITM` 查表 | `bank / elem` | 签名冲突剪枝率 | VOC 准入 (`dr2`) | 双 bank 切换 | `canon_comm` / `.pretty()` / `.size()` | Python `<genexpr>` / 总帧数 | 串行 DAG 深度 / 最大波候选并行度 | 逻辑搬运量 (KB) |
| :--- | :---: | ---: | ---: | ---: | :---: | ---: | :---: | ---: | :---: | :---: | :---: | ---: |
| `P1_SIMPLE_KNOWN` | `(5, 2)` | 7 | 175 | 29 | `7 / 7` | 0.0% | 未触发 | 0 | `11 / 15 / 15` | `1,185 / 1,618` | `6 / 95` | 3.8 |
| `P2_MULTIARG_H2_ARITY5` | `(6, 5)` | 978 | 25,230 | 2,424 | `621 / 143` | 34.4% | 准入 (`+0.112`) | 2 | `3,557 / 2,915 / 1,952` | `53,776 / 69,413` | `10 / 5,111` | 274.9 |
| `P3_LIB_HIT_MOD_COMP` | `(6, 2)` | 109 | 4,986 | 602 | `84 / 35` | 19.3% | 准入 (`+0.050`) | 0 | `118 / 79 / 346` | `11,882 / 13,961` | `8 / 95` | 72.8 |
| `P4_N3_NEG_TRANSFER` | `(6, 2)` | 312 | 11,046 | 1,324 | `189 / 49` | 36.9% | **拦截** (`-0.546`) | 2 | `1,276 / 1,067 / 295` | `24,781 / 29,827` | `10 / 4,097` | 150.4 |
| `P5a_TIGHT_2MS_MATH` | `(6, 5)` | 120 | 3,570 | 385 | `100 / 100` | 16.5% | 未达 Stage-2 | 0 | `339 / 172 / 8` | `7,353 / 8,964` | `4 / 236` | 42.2 |
| `P5b_TIGHT_4MS_MATH` | `(6, 5)` | 360 | 10,188 | 946 | `226 / 143` | 31.6% | 准入 (`+0.112`) | 2 | `721 / 388 / 1,934` | `26,147 / 33,042` | `8 / 5,111` | 145.1 |
| `P5c_TIGHT_4MS_SPAN_5K` | `15,069 B` | 0 | 0 | 0 | `0 / 0` | — | — | 0 | `0 / 0 / 0` | `432 / 773` | `4 / 0` | 250.2 |
| `P6a_ACTIVE_REFUSAL_LOW_MDL` | `(6, 2)` | 487 | 22,830 | 2,338 | `324 / 49` | 30.8% | 准入 (`+0.050`) | 4 | `231 / 124 / 3,548` | `51,269 / 68,086` | `11 / 5,111` | 297.9 |
| `P6b_ACTIVE_REFUSAL_ATQ_CYCLE` | `14 B` | 0 | 0 | 0 | `0 / 0` | — | — | 0 | `0 / 0 / 0` | `104 / 248` | `2 / 0` | 0.1 |
| `P7_B7_UNIDENTIFIABLE_NOISE` | `(6, 2)` | 1,800 | 45,654 | 4,400 | `1,178 / 53` | 33.7% | 准入* (`-0.170`) | 2 | `9,582 / 9,410 / 1,021` | `92,121 / 123,210` | `8 / 5,111` | 416.8 |
| `L1_LEARN_WAKE_SLEEP` | `(6, 2)×10` | 165 | 5,838 | 733 | `29 / 29` | 6.1% | — | 0 | `1,524 / 1,027 / 3,066` | `21,070 / 41,681` | `32 / 95` | 79.5 |
| `L2_LEARN_VAL_CALIB` | `(6, 1..3)×30` | 2,688 | 94,686 | 10,078 | `377 / 51` | 25.7% | 57.1% (4/7) | 12 | `6,540 / 5,073 / 8,375` | `221,566 / 283,448` | `201 / 5,111` | 1,149.3 |

*\*注（`P7` 门控机制发现）*：`P7` 的二元宏 $\Delta R^2_{\text{bin}} = -0.1699 < -0.12$，但因 `omega_lpm_r2.py:1207` 采用跨所有宏的 `any(delta_r2 >= -0.12)`，单个一元宏偶然过线即连带放行了二元宏扩展（`b_cap=8`）。

### 算子数据依赖图（DAG）与并行度结构
```
[PARSE_MDL (L6)] ──► [SPAN_INDUCE/EXEC (L5/L6)] (若成功则入候选集)
       │
       ├──► (非数值图) [ATQ_ROLLOUT (L5)] ──► [OUTPUT_GUARD (L7)]
       │
       └──► (数值) [SYNTH_INIT] ──► [ELEM_EXPAND_D1 (L3/L4/L5)] ──(Barrier 1)──► [VOC_GATE (L2)]
                                                                                       │
        ┌──────────────────────────────────────────────────────────────────────────────┘
        ▼
  [UNARY_MACRO_D1] ─► [FRONTIER_SORT (L1)] ─► [MACRO_D2 (L3/L4)] ─► [STRATIFIED_FRONTIER (L1)]
                                                                               │
        ┌──────────────────────────────────────────────────────────────────────┘
        ▼
  [ELEM_EXPAND_D2 (L3/L4)] ──(Barrier 2)──► [DEPTH_3_ADAPTIVE_MACRO & STRAT_ELEM] ──► [VERIFY_TOP16] ──► [OUTPUT_GUARD (L7)]
```
- **数据级并行度 ($P_{\text{data}}$)**：每个签名向量为 $m \in \{5, 6\}$ 个 `int64` 通道，天然适配单核 256-bit AVX2（2 条指令）或 512-bit 向量；标量算术密度极低（最重 `P7` 全周期仅 45,654 次 `int64` 运算）。
- **候选级并行度 ($P_{\text{cand}}$)**：Depth-1 仅 `95–236` 候选，Depth-2 分层前沿（宽度 `34–38`）单波理论并行候选高达 **`4,097–5,111`**，可按波次批量计算后再归约入 `bank`；但受 `solved_ok()` 提前终止语义约束，粗粒度并行会引入一定的投机冗余。
- **串行依赖链深度**：单轮推理包含 `4–11` 个全局同步屏障（解析 → Depth-1 排序/填充 → VOC 门控 → Depth-2/3 排序与搜索 → 唯一性校验）。

---

## 4. 通道 B：内存分配热点、对象头膨胀与学习库驻留曲线（独立子进程，零计时）

完整数据见 `data/channel_b_memory_footprint.csv` 与 `data/channel_b_memory_footprint.json`。每类原型在独立子进程中运行，单独采集 `tracemalloc` 与 `/proc/self/status`（`VmPeak`/`VmHWM`/`VmRSS`）及 `ru_maxrss`。

### 4.1 进程与堆峰值足迹
- **实际算法工作集极小**：所有 10 项推理原型的 `tracemalloc` 峰值堆内存为 **`12.0 KB`（`P6b`）至 `793.0 KB`（`P7`）**，对应逻辑有效载荷仅 **`0.1 KB` 至 `99.6 KB`**（`ESTIMATED_FROM_LOGICAL_WORKING_SET`：远小于单核 1.25 MiB L2 与 12 MiB L3 缓存）。学习阶段 `L1` 峰值 **`253.7 KB`**，`L2`（30 轮完整校准）峰值 **`679.3 KB`**。
- **进程级 `VmHWM` / `ru_maxrss`**：各原型稳定在 **`38.48–44.73 MB`**，其中 ~38 MB 为 CPython 3.11 解释器及 `resource_guard_r2.py` 导入的 `NumPy` 共享库常驻开销，而非 `Ω-LPM-R2` 算法状态。

### 4.2 高频小对象分配热点与对象头膨胀比
在最重负载 `P7`（1,800 evals）退出 `synthesize()` 瞬间，在途堆内存 `826.5 KB` 分散于 **`12,952` 个小对象（均值仅 `65.3 B`/块）**，前三大分配热点直指纯 Python 实现：
1. `omega_lpm_r2.py:369`（`canonicalize_comm` 重建 `KNode`）：`156.8 KB` / `2,799` 块（`56.0 B`/块）；
2. `omega_lpm_r2.py:365`（`canonicalize_comm` 重建 `c_args` 元组）：`136.3 KB` / `2,487` 块（`54.8 B`/块）——仅 `canonicalize_comm` 两行即占在途堆内存 **`34.6%`**；
3. `omega_lpm_r2.py:1082`（`bank[sig] = (cost, node)`）：`102.9 KB` / `1,179` 块（`87.2 B`/块）；
4. 另有 ~210 KB 为 `L770/772/1015/1022/1023/1042` 频繁构造的 6 元素装箱整数签名元组。

| 数据结构实测对象 | Python 堆字节 (`MEASURED`) | 紧凑算法有效载荷 (`C struct / int64`) | 实测膨胀比 | 膨胀根因 |
| :--- | ---: | ---: | ---: | :--- |
| 6 元素签名元组 `sig6` | `256 B` | `48 B` (`int64[6]`) | **`5.33×`** | `PyTupleObject` (88 B) + 6×装箱 `PyLongObject` (28 B) |
| 7 节点 `KNode` 树 | `910 B` | `112 B` (7×16 B 节点池) | **`8.12×`** | Slotted `KNode` 对象头 + `args` 元组 + 字符串/整数引用 |
| 1,000 项 OE `bank` 字典 | `625,306 B` (`625.3 B`/项) | `104,000 B` (`104.0 B`/项) | **`6.01×`** | 哈希桶稀疏表 + 装箱元组键 + `(float, KNode)` 值元组 |
| 全量在途堆 vs 逻辑 `bank` (`P2`/`P7`) | `514.4` / `826.5 KB` | `59.7` / `96.2 KB` | **`8.04×` / `8.25×`** | 含 `canonicalize_comm` 重复树克隆与挂起 GC 期间的 `<genexpr>` 循环帧垃圾 |

### 4.3 学习库驻留内存增长曲线与 50 轮稳定性
- **线性驻留斜率**：`L=0` (`2.80 KB`) → `L=1` (`3.90 KB`) → `L=2` (`5.40 KB`) → `L=3` 校准库 (`6.23 KB`, JSON 磁盘 `2,287 B`) → `L=8` 污染库 (`11.55 KB`) → `L=16` (`20.45 KB`) → `L=32` (`38.36 KB`)，增量斜率稳定在 **`~1.11 KB/macro`**（Python 侧），几乎不构成容量压力。
- **50 轮连续推理稳定性**（`online_feedback=True`）：`VmRSS` 维持 `44.59 MB → 44.66 MB`（+76 KB），`tracemalloc` 峰值锁定 `996.8 KB`，回收后常驻稳定在 `~30 KB`，无内存泄漏。

---

## 5. 通道 C：锁内零插桩计时与 Python 解释器开销 vs 本征计算拆解

执行环境：持有排他锁 `/tmp/omega_v3_shared/heavy_bench.lock`，固定 `OMP/OPENBLAS/MKL/NUMEXPR_NUM_THREADS=1`，于 ext4 `/tmp/omega_v3_scratch/A05/` 执行，关闭一切细粒度探针，仅用 `perf_counter_ns` / `process_time_ns` 每原型重复 5 次取中位数（全部 60 条原始重复值见 `data/channel_c_timing_raw.csv`）。

### 5.1 端到端真实耗时与粗粒度阶段占比（`data/channel_c_timing_summary.csv`）

| 原型 ID | 预算 | CPU 中位数 `[min..max]` (ms) | Wall 中位数 (ms) | 实测 `evals` | 超限 (`/5`) | Parse % | Span % | VOC/Sleep % | Synth+MITM % | ATQ % | Guard/Disp % | 粗计时扰动 vs 零插桩 |
| :--- | :---: | :---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `P1_SIMPLE_KNOWN` | `12ms` | `0.5402 [0.4788..0.7097]` | `0.5386` | 7 | `0` | **72.3%** | 4.5% | 0.0% | 15.9% | 0.0% | 7.3% | +13.5% |
| `P2_MULTIARG_H2_ARITY5` | `12ms` | `8.1212 [7.4073..9.2244]` | `8.0895` | 978 | `0` | 10.9% | 0.6% | 5.8% | **81.3%** | 0.0% | 1.4% | -4.9% |
| `P3_LIB_HIT_MOD_COMP` | `12ms` | `1.9045 [1.6248..2.9744]` | `1.8974` | 109 | `0` | 29.7% | 1.7% | 8.9% | **57.1%** | 0.0% | 2.7% | -7.2% |
| `P4_N3_NEG_TRANSFER` | `12ms` | `3.4117 [3.1673..4.5103]` | `3.4049` | 312 | `0` | 15.8% | 0.9% | 4.8% | **75.2%** | 0.0% | 3.3% | -0.2% |
| `P5a_TIGHT_2MS_MATH` | `2ms` | `1.7141 [1.6691..1.7224]` | `1.7077` | 175 | `0` | **40.1%** | 2.2% | 0.0% | **55.8%** | 0.0% | 1.9% | -0.7% |
| `P5b_TIGHT_4MS_MATH` | `4ms` | `3.7538 [3.6935..3.8011]` | `3.7393` | 401 | `0` | 18.2% | 1.0% | 11.4% | **68.4%** | 0.0% | 1.1% | -0.6% |
| `P5c_TIGHT_4MS_SPAN_5K` | `4ms` | `0.9428 [0.7641..1.3023]` | `0.9445` | 0 | `0` | **84.0%** | 13.8% | 0.0% | 0.0% | 0.0% | 2.2% | -15.9% |
| `P6a_ACTIVE_REFUSAL_LOW_MDL` | `12ms` | `6.4390 [5.9686..6.8469]` | `6.4139` | 487 | `0` | 8.1% | 0.5% | 2.6% | **88.2%** | 0.0% | 0.7% | +0.5% |
| `P6b_ACTIVE_REFUSAL_ATQ_CYCLE` | `12ms` | `0.1141 [0.0990..0.2306]` | `0.1140` | 0 | `0` | **77.1%** | 0.0% | 0.0% | 0.0% | 13.2% | 9.7% | +1.0% |
| `P7_B7_UNIDENTIFIABLE_NOISE` | `12ms` | `11.3854 [11.3303..11.4389]` | `11.3472` | 1,446 | `0` | 4.7% | 0.3% | 1.5% | **93.1%** | 0.0% | 0.5% | +0.8% |
| `L1_LEARN_WAKE_SLEEP` | 无上限 | `8.0644 [7.7977..9.1322]` | `8.0388` | 165 | `0` | 0.0% | 0.0% | **77.2%** *(Sleep)* | 22.8% *(Wake)* | 0.0% | 0.0% | 0.0% |
| `L2_LEARN_VAL_CALIB` | `12ms/ep` | `40.7349 [38.7807..41.9887]` | `40.5945` | — | `0` | 0.0% | 0.0% | 0.0% | **100.0%** *(30 eps)* | 0.0% | 0.0% | 0.0% |

**关键阶段结构洞察**：
1. **短任务与紧预算的隐藏瓶颈在解析器**：`P1` 的 `72.3%`、`P6b` 的 `77.1%` 与 `P5a`（2ms 预算）的 **`40.1%`**（~0.69 ms）消耗在 `parse_fewshot_mdl_r2` 反复对 56–109 B 短字符串按数十个候选分隔符重复分词上；
2. **中重负载的核心时间在合成与 MITM**：`P2`/`P4`/`P6a`/`P7` 的 **`75.2%–93.1%`** 落在 `CompositionalSynthesizerR2`；
3. **学习阶段热点与推理阶段显著分化**：`L1` Wake-Sleep 训练中 **`77.2%`** 耗时在 Sleep 期 Plotkin 反合一与贪心模板重写（`match_template` 2,292 次），而非 Wake 合成（22.8%）。

### 5.2 `[PRE-A02-GUARD]` 资源守卫与子进程看门狗开销
- **协作式守卫 (`EndToEndBudgetController.ok`)**：16-tick 步长微基准实测 **`72.63 ns/call`**；在 `P2`（1,656 次）与 `P7`（2,050 次缩放后）合计约 `120–149 us`（占总耗时 `~1.3%–1.5%`，小于单核频率抖动）。
- **子进程隔离 (`IsolatedSubprocessExecutor`)**：初始 `fork` 派生耗时 **`11.08 ms`**；稳态管道 IPC 往返使 `P1` 从 `0.54 ms` 升至 **`0.69 ms`**（约 `+150 us` 固定 IPC 开销）；非协作 `INFINITE_CPU` / `SLEEP_STALL`（6ms 预算）`SIGKILL` 终止墙钟为 **`5.21 ms` / `5.25 ms`**。
- **已知审计局限（必保留至 A02/A03 验收替换）**：`run_gen21_r2_experiments.py` 汇总漏计 `B7/H6` 不可辨识样本；子进程被杀 CPU 以墙钟/常量估算而非 OS `rusage`；非协作探针硬编码 `strict_cpu_overrun=False`。

### 5.3 Python 解释器开销 vs 单核 C-O3 本征计算复杂度拆解表（核心防误判证据）

在同机 Intel Core 5 210H 单核上分别实测了 `omega_lpm_r2.py` 关键 Python 原语耗时与等价 `gcc 13.3.0 -O3 -march=native` 微核耗时（`data/channel_c_timing_full.json`）：

| 原语操作 | Python 实测中位数 (`ns/call`) | 单核 C-O3 本征微核 (`ns/op`) | 单算子放大倍数 | Python 侧主导开销根因 |
| :--- | ---: | ---: | ---: | :--- |
| 6 通道二元签名运算 + 溢出检查 | `983.19` | `2.28` | **`431.7×`** | `<genexpr>` 堆帧分配 + `zip` 迭代器 + `PyLong` 装箱与 `tuple` 分配 |
| 3 步二元宏求值 (`LIB_1`) | `2,314.45` | `3.75` | **`617.7×`** | Python 寄存器 VM 循环分发 + 3 次临时 `tuple` 构造 |
| `int64[6]` 哈希查找 (800/2048 槽) | `60.64` | `4.71` | **`12.9×`** | Python `dict` 通用哈希与元组逐元素对象比对 |
| 5 路 MITM 逆键构造 + 查表 + GCD | `2,037.58` | `34.87` | **`58.4×`** | 5 次 `<genexpr>` 逆键元组分配 + 装箱运算 + 5 次 `dict.get` |
| 6 通道 FP64 $R^2$ 判定系数 | `1,879.57` | `6.43` | **`292.1×`** | 纯 Python `sum`/`zip`/`**2` 标量浮点循环 |
| 前沿排序（按项均摊） | `484.23` | `33.60` | **`14.4×`** | `lambda` 键回调中递归调用 `KNode.size()` |
| 交换律 AST 规范化 (Depth-2) | `3,250.68` | `1.75` *(uint64 hash tag)* | **`1,861.8×`** | 递归整树克隆 + `.pretty()` 临时字符串拼接（33.7% 随即被去重丢弃！） |

按通道 A 精确次数缩放至通道 C 实测 `evals`，合成各原型的 **Python 实测 CPU vs 单核 C-O3 本征计算下界**（下界显式标注 `DERIVED_FROM_MEASURED_C_O3_MICROKERNELS_NOT_FULL_E2E_CPP`，**绝不等同于已验证的端到端 C++ 整机实测**）：

| 原型 ID | 实测 Python CPU (`us`) | 重构 `canon+pretty` (`us`) | 重构 `MITM` (`us`) | Python `<genexpr>` 次数 | 单核 C-O3 本征下界 (`us`) | Python/本征放大倍 | 解释器/结构开销占比 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `P1_SIMPLE_KNOWN` | `540.2` | `5.1` | `11.8` | 1,185 | `0.75` | `723.0×` | `99.86%` |
| `P2_MULTIARG_H2_ARITY5` | `8,121.2` | `1,651.8` | `987.8` | 53,776 | `50.36` | `161.3×` | `99.38%` |
| `P3_LIB_HIT_MOD_COMP` | `1,904.5` | `54.8` | `245.3` | 11,882 | `9.71` | `196.1×` | `99.49%` |
| `P4_N3_NEG_TRANSFER` | `3,411.7` | `592.5` | `539.5` | 24,781 | `16.28` | `209.6×` | `99.52%` |
| `P5a_TIGHT_2MS_MATH` | `1,714.1` | `229.4` | `228.6` | 10,723 | `6.46` | `265.3×` | `99.62%` |
| `P5b_TIGHT_4MS_MATH` | `3,753.8` | `372.9` | `429.5` | 29,125 | `38.47` | `97.6×` | `98.98%` |
| `P5c_TIGHT_4MS_SPAN_5K` | `942.8` | `0.0` | `0.0` | 432 | `90.41` | `10.4×` | `90.41%` |
| `P6a_ACTIVE_REFUSAL_LOW_MDL` | `6,439.0` | `107.3` | `952.8` | 51,269 | `54.13` | `119.0×` | `99.16%` |
| `P6b_ACTIVE_REFUSAL_ATQ_CYCLE` | `114.1` | `0.0` | `0.0` | 104 | `0.50` | `226.4×` | `99.56%` |
| `P7_B7_UNIDENTIFIABLE_NOISE` | `11,385.4` | `3,574.8` | `1,440.6` | 74,004 | `47.37` | `240.4×` | `99.58%` |
| `L1_LEARN_WAKE_SLEEP` | `8,064.4` | `707.7` | `298.7` | 21,070 | `9.71` | `830.4×` | `99.88%` |
| `L2_LEARN_VAL_CALIB` | `40,734.9` | `3,037.1` | `4,106.9` | 221,566 | `177.05` | `230.1×` | `99.57%` |

---

## 6. 对 Ω-H 的硬件中立结论（严格维持 `H01 HOLD`）

1. **当前 `Ω-LPM-R2` 负载绝非专用硬件算力瓶颈**：在 `12 ms` 最重任务 `P7` 上，Python 解释器/对象装箱/递归 `.pretty()` 字符串开销占 `>99%`，本征算法逻辑工作集 `<100 KB`（可完全驻留单核 L2 缓存），单核 C-O3 本征下界仅 `~50 us`。**在完成公平的优化编译型 CPU（C++/SIMD）端到端基线对照前，严禁宣称需要专用硬件加速器（FPGA/ASIC/NPU）**。
2. **本征算法热点分布（在剥离 Python 开销后）**：观察 C-O3 本征下界列，剥离解释器开销后真正占大头的是：
   - **随机哈希探测与 5 路 MITM + 模银行查找**（在 `P7` 中占本征下界 **`66.4%`**，`31.46 us / 47.37 us`）；
   - **前沿排序与 $O(k^2)$ VOC 扫描**（在 `P2` 5 参数任务中占 **`51.1%`**，`25.71 us / 50.36 us`）；
   - **长文本分隔符扫描与分词**（在 `P5c` 15 KB 提示词中占主导）；
   - 纯整数签名算术本身仅占本征下界的 `5%–8%`。
3. **硬件门禁建议**：维持 **`H01 HOLD`**；待 `Ω-LPM` 架构通过 `Gen-21-R3` 计量与机制门禁并趋于冻结后，严格按 `OPT_CPU_BASELINE_PLAN.md` 先行验证端到端等价 C++/SIMD CPU 引擎及真实物理能耗。
