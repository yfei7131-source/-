# PROJECT Ω / Ω-H｜V3.2-IC01 联合接口闭环执行状态 (`STATE.md`)

- **任务编号 / 执行窗口**：`V3.2-IC01`（六窗口联合接口与依赖闭环） / `A06`（中央工程集成与跨窗口协调）
- **专属分支与唯一写入目录**：`agy/v3-a06-integration` → `integration/v3-first/v32_ic01/`
- **远端仓库**：`https://github.com/yfei7131-source/-`
- **起始锁定基线 (`A06`)**：`7994c5777958af55c405fd904ca4a206ad605a8f`（此前 `integration/v3-first/` 全部文件保持 0 字节不变）
- **当前运行状态**：**`V32_IC01_COMPLETED_STOPPED`（联合接口候选、依赖锁、缺陷矩阵、资源排程与中央状态更新候选已一次性交付并停止；不进入正式集成、不持续轮询、不单方冻结接口）**
- **更新时间（UTC）**：`2026-12-05T06:45:00Z`

---

## 1. 六窗口固定基线核验与单次联合核对结论（零轮询、零编造）

本轮严格继承现有六个 Worktree、文件所有权、共享协调目录与 `heavy_bench.lock`，未重搭环境，未重复 `V3.1-PRE-SYNC` 全量同步，未修改其他窗口或根目录公共文件：

| 窗口 | 锁定基线 SHA | 实际 Worktree `HEAD` | 已交付接口单次联合核对状态 | V3.2 新交付输入状态 |
| :--- | :--- | :---: | :--- | :--- |
| `main` | `ce279d2560811275d3dceede29020d95a53fccff` | MATCH (只读) | 根目录 `PROJECT_STATUS`/`TASK_MATRIX`/`ROADMAP` 停留在 `ce279d2`（已在 `CENTRAL_STATUS_UPDATE_CANDIDATE.md` 备齐更新候选，原件 0 改动） | `READ_ONLY` |
| `A01` | `eb46feccbac7dcef551060aa72bdd08a3b2da8d7` | MATCH | `gen22_pre01` 理论设计已核对；无新提交代码接口；已确立 `M3 (LM-EGBS)` 与只读 `rounds/gen21-r2/` 的硬隔离边界 | `PENDING_INPUT`（观测到工作区未提交 `gen22_p01/src/*` 草稿，按精确提交铁律未消费） |
| `A02` | `3af4d9027465843081bcf205e14ac95c87e32b86` | MATCH | `omega_metering_r3_v1.1` 已核对；检出 `METERING_INTERFACE.md:222` 字符串漂移 (`CWD-013`)；已确立替代运行时与 `v1.1` 版本隔离边界 | `PENDING_INPUT`（观测到工作区未提交 `rt_p01/*.md` 草稿，按精确提交铁律未消费） |
| `A03` | `3c967bc13f3d00d35163eed3142502be16b03d48` | MATCH | `IC01-D` 独立报告已核对（`OS_ACCOUNTING PASS 87/87`、`LIVE_CONTROL PASS 8/8`、`PRODUCTION_BUDGET FAIL 45/50`、`FINAL_RESOURCE_CONTROL FAIL`、`ORIGINAL_M1_M10 7/10 FAIL`、`D05.3` `ADAPTER_DEFECT` 阻塞）；已授予本轮 **P1 优先性能实验权限** | `PENDING_INPUT`（观测到工作区未提交 `ic01_d/r1/src/*` 草稿，按精确提交铁律未消费） |
| `A04` | `1e887d6067ce15e8c1e779c22e7234fdf363579f` | MATCH | `oracle01` 语义契约与验收计划已联核；检出 `[PRE-A02-GUARD]` 与旧 `A05 e986c67` 过期引用 (`CWD-008`) 及与 `A05` 的单位/哨兵/返回/生命周期冲突 | `PENDING_INPUT`（工作区 `CLEAN`） |
| `A05` | `b7180967b8f5fb022560109bff050d69041d5249` | MATCH | `pre02` CPU ABI v0 与 `OPT_CPU_TEST_SPEC_V0` 已联核；检出严重缺陷 `CWD-009`/`CWD-010`（误标 `A02 v1.0` 且遗漏全部 `A02 v1.1` `parent_monitor_cpu_ns`/`combined_cpu_ns`/cgroup 字段）及 `CWD-001..007` | `PENDING_INPUT`（工作区 `CLEAN`） |
| `A06` | `7994c5777958af55c405fd904ca4a206ad605a8f` | MATCH → 本次提交 | 8 项交付物全部完成并经 JSON/CSV/`SHA256SUMS` 自动化核验 | **`V3.2-IC01 DELIVERED`** |

---

## 2. 联合接口候选与跨窗口缺陷矩阵统计

- **`UNIFIED_INTERFACE_CANDIDATE.json`（机器可读接口候选，非冻结）**已对 `A04`、`A05`、`A02 v1.1` 及 `A01`/`A03` 接口项完成四态标记：
  - **`CONFIRMED`（确定项）**：核心 `int64[m]` 算术/`|v|<=1e8`/`__int128` 防溢出/欧氏取模/FP64 `R^2` 语义；冻结协议阈值（`2/4/8/12/20 ms`、`0.20/0.50 ms`、`64 B`、`384 MiB = 402,653,184 B`、`watchdog_headroom_ns = 0`）；`OmegaStatus (0..-8)` 系统错误码枚举。
  - **`PROPOSED`（提议项，待责任窗口确认与 GPT 审核）**：运行时版本握手 `omega_eng_abi_version (0.2)`；`A02 v1.1 (3af4d90)` 正式基线引用；`OmegaUnifiedBudgetSpec` 统一 `int64 ns` + `-1` 无界哨兵 + `rlimit_as_bytes` + `budget_mode (E1/E2)` + `fixed_depth3_bin_cap`；`omega_eng_solve_episode` 二进制安全 `uint8_t*` + `OmegaEpisodeResult` (`OmegaOutcomeKind`/`OmegaChannelId`/`OmegaRefusalCode`)；输出截断内外职责分层；`OmegaUnifiedSynthStats` (`validity_mask` 禁死字段 + `ns` 单位 + 真实竞技场字节)；`OmegaLpmMeterRecordV1_1`（完整补齐 `parent_monitor_cpu_ns`/`combined_cpu_ns`/cgroup/触发观测字段）；`OmegaEngineConfig` 范围校验创建 + 只读批并发 `const OmegaEngine*` + `online_feedback=1` 并发防护 (`-8`) + 检查点/宏统计字段补全。
  - **`BLOCKED`（阻塞项）**：`A02` `METERING_INTERFACE.md:222` 与 `resource_meter_r3.py:1302` 字符串漂移 (`CWD-013`)；`2 ms` 子进程底噪 (`45/50 FAIL`, `CWD-014`)、终止尾部 (`FINAL_RESOURCE_CONTROL FAIL`, `CWD-015`)、`pin_same_cpu` 4 ms 调度片饥饿 (`CWD-016`)、`ORIGINAL_M1_M10 7/10 FAIL` (`CWD-017`)、旧单测 `test_04/05` (`CWD-018`) 及 `A03 D05.3` 适配器阻塞 (`CWD-019`)。
  - **`PENDING_REVIEW`（待审核项）**：`C++17` vs `C++20` 标准对齐 (`CWD-007`)、`watchdog_headroom_ns` 政策、AST 交换律规范化证明与 `sleep_compress` `PYTHONHASHSEED` 确定性排序 (`CWD-020`)、多语种 UCD `\w+` 范围 (`CWD-024`)、`A01 M3` 隔离原型接入 (`CWD-022`) 与 `A02` 替代运行时版本隔离方案 (`CWD-023`)。
- **`CROSS_WINDOW_DEFECT_MATRIX.csv`** 共登记 **`24` 项**可精确溯源至行号的跨窗口缺陷/阻塞（`CWD-001` 至 `CWD-024`），其中 **`13` 项**标记 `blocks_next_integration=true`（`CWD-001..010`, `CWD-012`, `CWD-013`, `CWD-019`），须在进入下一轮正式集成前由责任窗口闭环。

---

## 3. 门禁红线与严格不越界声明

1. **科研门禁严格保持不变**（管理与契约准备工作**绝不计作科研门禁通过**）：
   - **Ω 主线**：`G1–G3 PARTIAL`，`G4 FAIL`，**`Ω-LPM-R2 NOT FROZEN`**；
   - **Ω-H 主线**：`G1/G2/G4 PARTIAL`，`G3` 受测范围 `PASS`，`G5 HOLD`，**`H01 HOLD`**（物理能耗与 PMU/DRAM 带宽 `UNMEASURED`）；
   - **Ω-Q 主线**：维持暂停，不重启。
2. **严禁事项全部遵守**：
   - 未修改 `A01–A05` 任何文件，未修改根目录 `PROJECT_STATUS.md`、`TASK_MATRIX.md`、`ROADMAP.md`、`AGENTS.md`、`FILE_OWNERSHIP.md`、`GATE_MATRIX.md`；
   - 未修改 `7994c57` 既有的 `integration/v3-first/` 任何文件；
   - 未替其他窗口开发或重跑科研实验，未读取 `A03` 盲测源码/种子/标签；
   - 未合并任何候选分支，未直推 `main`，未 force push，未擅自冻结接口或启动 `H01`。

---

## 4. 本轮 8 项交付物清单（100% 位于 `integration/v3-first/v32_ic01/`）

1. [`V32_TASK_MATRIX.md`](V32_TASK_MATRIX.md) — 六窗口 V3.2 任务/依赖矩阵、双隔离边界、单次联合核对与下一轮集成准入条件
2. [`V32_DEPENDENCY_LOCK.json`](V32_DEPENDENCY_LOCK.json) — 机器可读 V3.2 精确 SHA/SHA256 依赖锁、DAG、隔离规则与门禁锁
3. [`UNIFIED_INTERFACE_CANDIDATE.json`](UNIFIED_INTERFACE_CANDIDATE.json) — `A04`↔`A05`↔`A02 v1.1` 四态标记统一接口候选（`CONFIRMED`/`PROPOSED`/`BLOCKED`/`PENDING_REVIEW`）
4. [`CROSS_WINDOW_DEFECT_MATRIX.csv`](CROSS_WINDOW_DEFECT_MATRIX.csv) — 24 项跨窗口接口冲突、生产/适配器缺陷与待输入清单
5. [`RESOURCE_SCHEDULE.md`](RESOURCE_SCHEDULE.md) — V3.2 互斥排程协议（明确 `A03` P1 优先独占性能实验权限，禁止并发基准）
6. [`CENTRAL_STATUS_UPDATE_CANDIDATE.md`](CENTRAL_STATUS_UPDATE_CANDIDATE.md) — 根目录 `PROJECT_STATUS.md`/`TASK_MATRIX.md`/`ROADMAP.md` 更新候选草案（原件未改动）
7. [`STATE.md`](STATE.md) — 本状态报告与停机声明
8. [`SHA256SUMS`](SHA256SUMS) — 上述 7 项交付物逐文件 SHA256 校验清单（`7/7 OK`）

---

## 5. 下一轮集成输入与停机声明

- **下一轮集成（`V3.2-IC02` / 候选集成）前置输入**：需待 `A01–A05` 各自提交并推送 V3.2 精确 Commit SHA 与 `SHA256SUMS`、关闭 `13` 项集成阻断缺陷（`CWD-001..010`, `CWD-012`, `CWD-013`, `CWD-019`）并经 **GPT 审核 + 用户明确授权**后方可由 `A06` 触发。
- **停机声明**：`A06` 在推送 `agy/v3-a06-integration`、幂等恢复共享锁/同步非盲协调镜像并打包 `PROJECT_OMEGA_V32_IC01_A06_<shortCommit>.zip` 后**立即停止**，不持续轮询，不自行进入正式集成。
