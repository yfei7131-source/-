# PROJECT Ω / Ω-H｜V3.2 六窗口联合任务、依赖与隔离边界矩阵 (`V32_TASK_MATRIX.md`)

- **任务编号 / 执行窗口**：`V3.2-IC01` / `A06`（中央工程集成与跨窗口协调）
- **专属分支与写入目录**：`agy/v3-a06-integration` → `integration/v3-first/v32_ic01/`（历史 `integration/v3-first/` 文件保持 0 字节不变）
- **远端仓库**：`https://github.com/yfei7131-source/-`
- **路线与治理口径**：路线 `V2.0` 不变；用户保留最终研发与产品决策权，GPT 负责独立科研审核及门禁管理，Antigravity 六窗口并行工程执行。**本文件仅构成跨窗口联合契约与管理候选，绝不擅自冻结接口、不更改 `G1`–`G5` 裁决、不启动 `H01` 或正式集成。**
- **审计快照时间（UTC）**：`2026-12-05T06:40:00Z`

---

## 1. 继承固定基线与共享基础设施（零重建、零重复同步）

本轮直接继承已完成并经 `V3.1-PRE-SYNC` 逐文件 Git Blob (`192/192`) 与 `SHA256SUMS` (`192/192`) 核验的六工作区、文件所有权与排他锁体系，**不重搭环境、不重做全量同步、不重跑历史实验**：

| 窗口 | 分支 | 唯一授权写入前缀 | 锁定 V3.1-PRE 基线 `HEAD` | 基线核验 | V3.2 新提交状态（快照时点） |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `main` | `main`（只读禁止直推） | 公共管理文件（仅 GPT/批准者更新） | `ce279d2560811275d3dceede29020d95a53fccff` | MATCH | LOCKED（历史归档锚点 `d487f1d1...`） |
| `A01` | `agy/v3-a01-mechanism` | `rounds/gen21-r3/mechanism/` | `eb46feccbac7dcef551060aa72bdd08a3b2da8d7` | MATCH | `PENDING_INPUT`（工作区观测到未提交 `gen22_p01/src/*` 草稿，按精确提交铁律未消费） |
| `A02` | `agy/v3-a02-metering` | `rounds/gen21-r3/metering/` | `3af4d9027465843081bcf205e14ac95c87e32b86` | MATCH | `PENDING_INPUT`（工作区观测到未提交 `rt_p01/*.md` 草稿，按精确提交铁律未消费） |
| `A03` | `agy/v3-a03-validation` | `rounds/gen21-r3/validation/` | `3c967bc13f3d00d35163eed3142502be16b03d48` | MATCH | `PENDING_INPUT`（工作区观测到未提交 `ic01_d/r1/src/*` 草稿，按精确提交铁律未消费） |
| `A04` | `agy/v3-a04-oracle` | `hardware/h00-03-r3-v2/` | `1e887d6067ce15e8c1e779c22e7234fdf363579f` | MATCH | `PENDING_INPUT`（工作区 `CLEAN`，待消费 `V3.2-IC01` 联合契约） |
| `A05` | `agy/v3-a05-workload` | `hardware/h00-lpm-r2-workload/` | `b7180967b8f5fb022560109bff050d69041d5249` | MATCH | `PENDING_INPUT`（工作区 `CLEAN`，待消费 `V3.2-IC01` 联合契约） |
| `A06` | `agy/v3-a06-integration` | `integration/v3-first/` | `7994c5777958af55c405fd904ca4a206ad605a8f` | MATCH | **ACTIVE (`V3.2-IC01`)** → 本轮提交 `v32_ic01/` 后即停 |

- **继承共享协调与锁路径**（规范见 `7994c57:integration/v3-first/LOCK_PROTOCOL.md`）：
  - 排他重负载锁：`/tmp/omega_v3_shared/heavy_bench.lock` + `heavy_bench.holder`（WSL2 ext4；因宿主机重启重置 `/tmp`，本轮由 `A06` 幂等恢复空锁文件，绝不删除已有锁 inode）。
  - 共享协调发布区：`/tmp/omega_v3_shared/coord/v32_ic01/`（ext4）及 Worktree 外持久化镜像 `/mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/v32_ic01/`（零盲测内容）。
  - 隔离计时运行区：`/tmp/omega_v3_scratch/{A01..A06}/`（ext4；严禁在 `/mnt/d` 9P 盘做毫秒级计时）。

---

## 2. V3.2 六窗口实际任务与跨工程依赖矩阵

| 窗口 | V3.2 实际任务定位 | 锁定输入依赖（精确 SHA） | 需对齐/产出的接口与核心交付 | 性能实验权限 | 下游消费者 | 严禁越界红线 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`A01`** | **M3 (`LM-EGBS`) 算法机制原型设计与隔离实现**（承接 `gen22_pre01` 理论方案 `eb46fec`，在独立子目录如 `gen22_p01/` 构建非正式原型并可复现反证 `FP1–FP5`） | `main:ce279d2` (`rounds/gen21-r2/` 只读)、`A01:eb46fec` (`NEXT_EXPERIMENT.json`)、`A02:3af4d90` (v1.1 求解器适配器契约)、`A06:v32_ic01` | 1. 隔离原型代码与 `solve_episode(prompt, max_output_bytes=64) -> dict` 标准接口；<br>2. 与未修改 `A0_NoLib_R2` / `D_Omega_LPM_R2` 同口径对照边界声明；<br>3. `SHA256SUMS` 与失败/反证日志。 | **非优先（轻量/逻辑验证）**；任何毫秒级计时必须等 `A03` 释放 `heavy_bench.lock` 后单持锁串行 | `A03`（未来授权对照）、`A06`（接口合规核对） | 严禁修改 `rounds/gen21-r2/` 或 `omega_lpm_r2.py`；严禁重启已撤回候选 E；严禁读取 `A03` 盲测种子/标签；严禁将原型计作 `Ω-LPM-R2` 冻结或 `G1–G4 PASS` |
| **`A02`** | **替代运行时架构方案设计（隔离版 `v2_draft` / `rt_p01`）与 v1.1 已知缺陷梳理**（针对 `2 ms` fork+cgroup 底噪、`pin_same_cpu=True` 4 ms 调度片饥饿、`headroom=0.0` 终止尾部与 `METERING_INTERFACE.md:222` 字符串漂移，形成严格版本隔离的替代运行时设计与契约草案） | `A02:3af4d90` (`resource_meter_r3.py` v1.1 锁定生产参考)、`A03:3c967bc` (`IC01_D_REPORT.md` 实测缺陷)、`A06:v32_ic01` (`UNIFIED_INTERFACE_CANDIDATE.json`) | 1. 独立命名空间（如 `rt_p01/`）内的替代运行时架构设计、隔离契约草案与 v1.1 字段无损映射；<br>2. 明确不破坏 `3af4d90` v1.1 生产模块与旧日志；<br>3. 标注 `D01` 文档字符串修正项与 `test_04/test_05` 口径冲突清单。 | **非优先（设计/静态核查）**；若授权最小验证，须等 `A03` 释放 `heavy_bench.lock` | `A03`（未来独立计量验收）、`A04`/`A05`（计量 ABI 对齐）、`A06` | **严禁破坏或覆盖 `3af4d90` 版 `omega_metering_r3_v1.1` 语义与历史数据**；严禁隐藏 `parent_monitor_cpu_ns` 或 `combined_cpu_ns`；严禁擅自放宽 `2/4/8/12/20 ms` 预算或自判 `G4 PASS` |
| **`A03`** | **本轮优先性能实验与独立验证闭环**（优先修复并独立执行 `IC01-D` 中因 `A03` 自身 `ADAPTER_DEFECT` 阻塞的 `D05.3` 实时 `2×6` Ledger + `N=0` + 负向控制，并在 GPT/用户明确授权范围内承接后续计量/原型独立评测） | `A02:3af4d90` (v1.1 锁定模块)、`A03:3c967bc` (`IC01_D` 报告及冻结 `55dd9ad` 四文件)、`A06:v32_ic01` (`RESOURCE_SCHEDULE.md`) | 1. 隔离目录（如 `ic01_d/r1/`）下的最小 `D05.3` 适配器修复补丁、增量预注册与独占持锁实测日志/JSON；<br>2. 保持原 `55dd9ad` 四冻结文件及 `3c967bc` 原始 `ic01_d/` 历史日志 0 字节不变；<br>3. 严格五类归因与三轨独立状态输出。 | **第一顺位（本轮优先独占性能实验权限）**；须通过 `flock /tmp/omega_v3_shared/heavy_bench.lock` 在 ext4 `/tmp/omega_v3_scratch/A03/` 执行 | `A02`（缺陷闭环反馈）、`A06`（准入审计）、GPT 审核 | 严禁修改 `55dd9ad` 冻结文件或覆写 `3c967bc` 原始失败记录；严禁泄漏盲测种子/标签至协调区或其他窗口；严禁未经授权提前跑 `A/B/C/D` 正式盲测；严禁以轨二替代轨一 `G4` |
| **`A04`** | **语义契约升级与编译等价验收对齐（`oracle01` → V3.2 对齐版）**（清除 `ENGINE_SEMANTIC_CONTRACT.md` 与 `EQUIVALENCE_ACCEPTANCE_PLAN.json` 中的 `[PRE-A02-GUARD]` 和旧 `A05 e986c67` 引用，与 `A05` 共同消解 ABI 冲突并锁定 `Mode E1` 确定性参考 Oracle 验收项） | `main:ce279d2` (`omega_lpm_r2.py` 锁定原件)、`A04:1e887d6` (`oracle01`)、`A02:3af4d90` (v1.1)、`A05:b718096` (`pre02`)、`A06:v32_ic01` | 1. 更新版语义契约与 `EQUIVALENCE_ACCEPTANCE_PLAN`（升级对齐 `A02 3af4d90 v1.1`、`A03 3c967bc`、`A05 b718096`）；<br>2. 明确 `OmegaStatus` / `OmegaRefusalCode` / `Mode E1` `fixed_depth3_bin_cap` / `sleep_compress` 确定性排序 / `canonicalize_comm` 证明准则；<br>3. `Mode E1` 逻辑等价参考测试向量（无计时）。 | **非优先（纯静态/无计时逻辑等价）**；不得开展任何性能计时 | `A05`（编译型 CPU 引擎实现依据）、`A06`（ABI 联检） | 严禁修改 `omega_lpm_r2.py` 或将 Gen-18 性能外推至 `Ω-LPM-R2`；严禁单方面冻结 ABI；严禁解锁 `G5`/`H01` |
| **`A05`** | **优化 CPU 基线 ABI v0.2 候选演进与语义/计量对齐**（修正 `omega_lpm_r2_cpu_abi_v0.h` 中 `A02 v1.0` 过期标签、补齐 `A02 v1.1` 全量 `combined/pmon/cgroup` 计量字段、与 `A04` 统一 `int64 ns` 预算/哨兵/`OmegaStatus`/`OmegaRefusalCode`/`validity_mask`/生命周期与 `C++17/20` 口径） | `A05:b718096` (`pre02` + `IR v6`)、`A04:1e887d6` (`oracle01`)、`A02:3af4d90` (v1.1)、`A06:v32_ic01` | 1. 对齐 `UNIFIED_INTERFACE_CANDIDATE.json` 的演进版 ABI 头文件候选（如 `abi_v0_2` 草案）与 `OPT_CPU_TEST_SPEC` 修订；<br>2. 与 `A04` `EQ_0–EQ_7` 1:1 映射表及编译/ASan 静态检查；<br>3. 维持 `PRE-G1..PRE-G4` 与 `H01 HOLD` 红线。 | **非优先（纯静态/编译自检/无性能基准）**；正式 CPU 计时严格延后至 `A04` 等价通过且 `A03` 释放锁之后 | `A04`（ABI 双向联核）、`A06`（集成准入） | 严禁把微核 97.6x–830.4x 下界当端到端加速；严禁编造物理能耗/PMU 数据；严禁私自启动 `H01` 或绕过 `A04` 等价先跑性能宣传 |
| **`A06`** | **V3.2-IC01 联合接口闭环、依赖锁、排程调度与中央状态更新候选**（本轮唯一目标：消解 `A04`/`A05`/`A02` 接口冲突、确立 `A01 M3` 与 `A02` 替代运行时隔离边界、锁定 `A03` 优先性能权、准备中央文档更新候选并即刻停机） | `main:ce279d2` + 全部 6 个 V3.1-PRE 锁定提交（`eb46fec`, `3af4d90`, `3c967bc`, `1e887d6`, `b718096`, `7994c57`） | 本目录 8 项交付物 + 正常推送 `agy/v3-a06-integration` + `PROJECT_OMEGA_V32_IC01_A06_<shortCommit>.zip` | 无重负载计时占用 | 全窗口协调 + GPT/用户审核 | 严禁改动 A01–A05 或根目录公共文件；严禁合入候选分支/直推 `main`/强推；严禁擅自冻结接口或改变 `G1–G5`；完工立即停止，不自行进入正式集成 |

---

## 3. 两条强制隔离边界（防架构/版本污染）

### 3.1 `A01` `M3 (LM-EGBS)` 原型 vs 正式 `Ω-LPM-R2` 隔离边界
1. **代码与目录硬隔离**：
   - 正式参考实现 `rounds/gen21-r2/src/omega_lpm_r2.py`（SHA256 `3aee2c725da18ee15fd92df1d23eba7ce5e85aac7b54d8a3778b320b7145e193`）及整个 `rounds/gen21-r2/`（`27/27 SHA256`）维持**永久只读不可变**。
   - `rounds/gen21-r3/mechanism/` 历史提交 `a062230`（已撤回候选 E 负结果）与 `eb46fec`（`gen22_pre01` 理论方案）保持历史证据完整，严禁覆写或重启候选 E。
   - `M3 (LM-EGBS)` 实验原型仅允许写入 `A01` 专属独立子目录（如 `rounds/gen21-r3/mechanism/gen22_p01/`），**绝不得修改 `omega_lpm_r2.py`、不得写入 `A04`/`A05` 编译基线目录、不得冒充“新正式 `Ω-LPM-R2`”**。
2. **评测与接口隔离**：
   - `M3` 原型必须通过标准求解器适配接口 `solve_episode(prompt: str, max_output_bytes: int = 64) -> dict` 与 `A02` 外部计量器对接，便于未来经授权后与未修改 `A0_NoLib_R2`、`D_Omega_LPM_R2` 在完全同一计量口径下公平对照。
   - `A04`/`A05` 的编译型 CPU 基准工程在 `Ω` 架构未冻结前仅以锁定 `rounds/gen21-r2/src/omega_lpm_r2.py` 为唯一语义 Oracle，**不提前耦合 `M3` 未经证伪的算法原语**（留作未来扩展能力位）。
3. **盲态与门禁隔离**：
   - `A01` 严禁读取 `A03` `blind_suite_r3.py` / `analyze_r3_results.py` 或任何盲测种子标签。
   - `M3` 原型通过内部逻辑自检或 `FP1–FP5` 分析验证，**绝不等于** `Ω G1–G4 PASS` 或 `Gen-22` 正式立项。

### 3.2 `A02` 替代运行时（`rt_p01` / `v2_draft`）vs 生产锁定 `omega_metering_r3_v1.1` (`3af4d90`) 版本隔离边界
1. **生产基线不可变原则**：
   - `3af4d9027465843081bcf205e14ac95c87e32b86` 下的 `rounds/gen21-r3/metering/src/resource_meter_r3.py`（SHA256 `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5`）为 V3.2 阶段唯一锁定生产参考版本 **`omega_metering_r3_v1.1`**（已由 `A03 IC01-D` 证实 `OS_ACCOUNTING=PASS 87/87`、`LIVE_CONTROL=PASS 8/8`、离线摊销复算 `PASS`，同时如实记录 `PRODUCTION_BUDGET=FAIL 45/50`、`FINAL_RESOURCE_CONTROL=FAIL`、`ORIGINAL_M1_M10=7/10 FAIL`）。
   - 严禁在未获 GPT 审核与用户授权修改生产口径的情况下原地改写 `resource_meter_r3.py` 破坏 `3af4d90` 与 `A03 IC01-D/R1` 的可复现性。
2. **替代运行时严格版本/目录隔离**：
   - 面向解决 `2 ms` 每 episode `fork()+cgroup` 底噪（`2.177–4.370 ms`）、`pin_same_cpu=True` 单核 4 ms 调度片饥饿、以及终止尾部开销的任何替代运行时方案（例如常驻隔离 worker 池、预建 cgroup 复用、核亲和性分离或外部守护机制），**必须隔离在独立版本化子目录与命名空间内**（例如 `rounds/gen21-r3/metering/rt_p01/`，版本标识 `omega_metering_alt_runtime_v0_draft` 或 `v2_candidate`，**绝不得冒用 `omega_metering_r3_v1.1` 版本号**）。
3. **强制审计不变量（任何替代运行时不可豁免）**：
   - 必须完整保留 `combined_cpu_ns = measured_cpu_ns + parent_monitor_cpu_ns`（含常驻 worker 池初始化/重建/IPC 全部真实 OS CPU 摊销）、全样本守恒（含 `<ABSTAIN>`/`B7`/`H6`/异常/强杀零漏计）、双层超限（严格+容差）、零估算（`cpu_is_estimated == False`）与防跨情景状态污染隔离证明。
   - 任何替代运行时必须先经 **`A03` 独立对照复验 + GPT 科学审核 + 用户批准** 后，方可升级为正式生产版本替代 `v1.1`。

---

## 4. 已交付接口联合核对结论 vs 待输入清单（单次快照，零轮询）

对六个锁定 V3.1-PRE 提交已正式交付的接口执行一次性联合核对，结果如下：

| 联合核对对象 | 已交付锁定输入 | 核对状态 | 已确认一致项 | 检出的跨窗口冲突 / 缺陷（编号见 `CROSS_WINDOW_DEFECT_MATRIX.csv`） |
| :--- | :--- | :---: | :--- | :--- |
| **`A04` 语义契约 ↔ `A05` ABI v0** | `A04:1e887d6` (`ENGINE_SEMANTIC_CONTRACT.md`) ↔ `A05:b718096` (`omega_lpm_r2_cpu_abi_v0.h`, `OPT_CPU_TEST_SPEC_V0.md`) | **`CONFLICT_DETECTED`** | 1. 算术值域硬限 `\|v\| <= 10^8`；<br>2. `int64_t[m]` 签名与 `FP64 R^2 (<=1e-12)` 精度要求；<br>3. `Mode E1/Regime-A` (`max_evals=1800`) 先等价后性能原则；<br>4. 硬件中立与 `G5/H01 HOLD`。 | `CWD-001`（预算单位 `int64 ns` vs `double ms`）、`CWD-002`（无界哨兵 `NaN/-1` vs `<=0` vs `None`）、`CWD-003`（A05 缺 `rlimit_as_mb`/`fixed_depth3_bin_cap`/`budget_mode`/`max_memory_bytes`）、`CWD-004`（`solve_episode` 缺 `OmegaStatus`/`OmegaOutcomeKind`/`OmegaRefusalCode`/`OmegaChannelId` 与 `uint8_t*`）、`CWD-005`（`SynthStats` 缺 `e2e_cpu_ns`/`e2e_wall_ns`/`validity_mask`）、`CWD-006`（缺版本握手/配置创建/批量只读并发/学习校准/检查点 API 与宏统计字段）、`CWD-007`（`C++20` vs `C++17` 标准漂移）、`CWD-008`（A04 仍保留旧 `A05 e986c67` 与 `[PRE-A02-GUARD]` 引用）。 |
| **`A05` ABI v0 ↔ `A02` 计量 v1.1** | `A05:b718096` (`omega_lpm_r2_cpu_abi_v0.h:L10,L210-224`) ↔ `A02:3af4d90` (`METERING_INTERFACE.md`, `resource_meter_r3.py`) | **`CONFLICT_DETECTED (CRITICAL)`** | 1. `2/4/8/12/20 ms` 预算档、`0.20/0.50 ms` 容差、`64 B` 输出上限；<br>2. `cpu_is_estimated == False`；<br>3. 外部计量包裹 `solve_episode` 边界。 | `CWD-009`（A05 将 `3af4d90` 误标为 `v1.0`，实际为 `v1.1`）、`CWD-010`（A05 `OmegaLpmMeterRecord` 仅镜像 12 个 child-only 字段，**彻底遗漏** `parent_monitor_cpu_ns`/`combined_cpu_ns`/`combined_*_overrun`/cgroup/触发观测/退出码等 v1.1 核心反掩盖字段，违反 IC01 铁律）、`CWD-011`（生命周期失配：A05 假定常驻引擎 O(1) 复位 vs A02 v1.1 每 episode `fork()+cgroup` `2.18–4.37 ms` 底噪）。 |
| **`A04` 语义契约 ↔ `A02` 计量 v1.1** | `A04:1e887d6` (`L5,L22,L35,L141-144`) ↔ `A02:3af4d90` (`v1.1`) | **`PARTIAL_DRIFT`** | 1. 真实 OS CPU（禁估算）；<br>2. 全样本（含 `B7/H6/<ABSTAIN>`）双层超限；<br>3. UTF-8 安全输出字节截断规则与 `resource_guard_r2.py` 对齐。 | `CWD-008`（A04 仍挂 `[PRE-A02-GUARD]` 未绑定 `3af4d90` v1.1 字段）、`CWD-012`（输出截断职责边界需显式分层：引擎内部协作截断 vs A02 外部审计 `enforce_output_cap=False` 对照 `raw_output_bytes_len`）、`CWD-013`（`A02 METERING_INTERFACE.md:222` 文档值 `IN_PROCESS_SELF_CPU_NS` 与代码 `resource_meter_r3.py:1302` 实发值 `IN_PROCESS_EXTERNAL_CLOCK` 漂移）。 |
| **`A02` v1.1 ↔ `A03` `IC01-D` 验收** | `A02:3af4d90` ↔ `A03:3c967bc` (`IC01_D_REPORT.md`) | **`VERIFIED_WITH_OPEN_DEFECTS`** | 1. `OS_ACCOUNTING=PASS (87/87)`；<br>2. `LIVE_CONTROL=PASS (8/8)`（S3b/S3c_2 盲区关闭）；<br>3. D05.1 离线复算与合并摊销 `PASS (0 误差)`。 | `CWD-014`（`2 ms` 子进程热态 `2.18–4.37 ms` `PRODUCTION_BUDGET=FAIL 45/50`）、`CWD-015`（`headroom=0.0` 下终止尾部 `+0.68–1.05 ms` CPU / `+1.25–1.50 ms` wall 致 `FINAL_RESOURCE_CONTROL=FAIL`）、`CWD-016`（`pin_same_cpu=True` + `select()` 4 ms 调度片饥饿超调至 `+4.92 ms`）、`CWD-017`（`ORIGINAL_M1_M10=7/10 FAIL`，`HC1/HC2`）、`CWD-018`（A02 旧单测 `test_04/test_05` `5/7` 语义/抖动失败）、`CWD-019`（A03 `D05.3` `ADAPTER_DEFECT` 缺 `--out-dir` 致 `0` 执行及刷盘前 JSONL 丢失）。 |
| **`A01` `gen22_pre01` ↔ `A02`/`A03` 接口** | `A01:eb46fec` (`NEXT_EXPERIMENT.json`) ↔ `A02:3af4d90` / `A03:3c967bc` | **`PENDING_INPUT`（原型未提交）** | 1. `A01` 确认不改动 `rounds/gen21-r2/`；<br>2. 保持 2/4/8/12/20 ms 与 `B7/H6` 全样本口径。 | `CWD-022`（`M3 LM-EGBS` 尚未有正式提交的接口/代码与 `solve_episode` 适配器；`OMEGA_A01` 工作区 `gen22_p01/src/*` 为未提交 WIP，按规则标 `PENDING_INPUT`）。 |

### 尚未正式交付的 V3.2 接口（标记 `PENDING_INPUT`，零轮询、零编造）
1. **`A01` V3.2 (`gen22_p01` M3 原型与适配接口)**：`PENDING_INPUT`（当前锁定基线仍为 `eb46fec`）。
2. **`A02` V3.2 (`rt_p01` 替代运行时架构与隔离契约)**：`PENDING_INPUT`（当前锁定基线仍为 `3af4d90`）。
3. **`A03` V3.2 (`ic01_d/r1` `D05.3` 闭环及后续授权实验)**：`PENDING_INPUT`（当前锁定基线仍为 `3c967bc`）。
4. **`A04` V3.2（语义契约 V1.1 升级版与 `Mode E1` 确定性参考包）**：`PENDING_INPUT`（当前锁定基线仍为 `1e887d6`）。
5. **`A05` V3.2（ABI v0.2 候选对齐 `A04` 与 `A02 v1.1`）**：`PENDING_INPUT`（当前锁定基线仍为 `b718096`）。

---

## 5. 下一轮集成（`V3.2-IC02` / 候选集成）固定版本、准入门禁与未决阻塞

在进入任何正式跨分支集成或候选合入（`agy/v3-rc1-integration`）前，**必须同时满足以下全部准入条件**：

### 5.1 必须锁定的基础版本锚点
- `main`：`ce279d2560811275d3dceede29020d95a53fccff`（历史科研归档 `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`）
- 正式参考 Oracle：`rounds/gen21-r2/src/omega_lpm_r2.py`（SHA256 `3aee2c725da18ee15fd92df1d23eba7ce5e85aac7b54d8a3778b320b7145e193`）
- 生产计量锁定参考：`A02@3af4d9027465843081bcf205e14ac95c87e32b86` (`resource_meter_r3.py`, SHA256 `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5`, `omega_metering_r3_v1.1`)
- `A03` 盲测冻结四文件锚点：`55dd9adbd71fe36fa02d444ad22b7577d60adb0c`（零改动不可变）
- 联合契约基线：本轮 `A06` `V3.2-IC01` 提交 SHA（记录于 `A06_V32_IC01_COMMIT.txt`）

### 5.2 下一轮集成强制准入门禁（全部为 `HARD_GATE`）
1. **G-INT-1（精确提交与指纹全齐）**：参与集成的每一窗口分支必须具有已推送远端的精确 40 位 Commit SHA、零越界文件所有权（`git diff --name-only ce279d2..HEAD` 严格限于授权前缀）及 `100%` 通过的 `SHA256SUMS`。
2. **G-INT-2（`A04`↔`A05`↔`A02 v1.1` 联合契约闭环）**：`CROSS_WINDOW_DEFECT_MATRIX.csv` 中所有标记 `blocks_next_integration=true` 的接口冲突（`CWD-001` 至 `CWD-010`, `CWD-012`, `CWD-013`）必须由责任窗口提交修复并在 `UNIFIED_INTERFACE_CANDIDATE.json` 升级版中经 GPT 审核确认（`A06` 不得单方面冻结）。
3. **G-INT-3（`A03` `D05.3` 独立验证闭环）**：`CWD-019`（`A03 D05.3` `ADAPTER_DEFECT`）必须在隔离目录 `ic01_d/r1/` 完成独占持锁实测与刷盘归档，且 `55dd9ad` 四冻结文件与 `3c967bc` 原始报告保持 0 字节改动。
4. **G-INT-4（双隔离边界零污染审计）**：确认 `A01 M3` 原型对 `rounds/gen21-r2/` 与 `A04/A05` 零修改；确认 `A02` 替代运行时草案/实现与 `3af4d90` `v1.1` 生产代码严格版本隔离、零静默替换。
5. **G-INT-5（科学门禁非替代与盲态零泄漏）**：确认共享协调区与全部非 `A03` 分支零盲测内容泄漏；确认所有科研门禁（`Ω G1–G4`、`Ω-H G1–G5`、`H01`）裁决权仍完全归属 GPT 审核与用户最终决策。

### 5.3 当前具体未决缺陷摘要（详见 `CROSS_WINDOW_DEFECT_MATRIX.csv`）
- **跨窗口接口阻断冲突（10 项）**：`CWD-001`–`CWD-010`（预算单位/哨兵/缺省字段、`solve_episode` 返回结构与错误码、`SynthStats` 死字段与单位、生命周期/批并发/检查点/宏统计缺口、`C++20` vs `C++17`、`A04 [PRE-A02-GUARD]` 过期引用、`A05` 误标 `v1.0` 且漏掉全部 `A02 v1.1` `combined/pmon/cgroup` 字段）。
- **计量与验证器生产/平台未决缺陷（7 项）**：`CWD-011`–`CWD-019`（`A05` 常驻生命周期 vs `A02` fork 底噪、截断边界澄清、`A02` `METERING_INTERFACE.md:222` 字符串漂移、`2 ms` `45/50 FAIL`、`headroom=0.0` 终止尾部 `FINAL_RESOURCE_CONTROL FAIL`、`pin_same_cpu` 4 ms 调度片饥饿、`ORIGINAL_M1_M10 7/10 FAIL`、旧单测 `test_04/05` 失败、`A03 D05.3` 适配器缺参）。
- **上游算法与硬件前置未决项（5 项）**：`CWD-020`–`CWD-024`（`omega_lpm_r2.py:L616/663` `PYTHONHASHSEED` 平局与 `L1219–1220` 时间相关 `b_cap`、`A05 H01 PRE-G1..PRE-G4` 及未测 PMU/RAPL 能耗、`A01 M3` 原型待输入、`A02` 替代运行时待输入、多语种 UCD `\w+` 范围待定）。
