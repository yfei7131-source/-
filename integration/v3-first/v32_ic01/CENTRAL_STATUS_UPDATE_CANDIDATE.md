# PROJECT Ω / Ω-H｜中央管理文档更新候选 (`CENTRAL_STATUS_UPDATE_CANDIDATE.md`)

> [!IMPORTANT]
> **严格候选声明（根目录原件零修改）**：
> 本文件是 `A06` 严格在其专属目录 `integration/v3-first/v32_ic01/` 内为根目录 `PROJECT_STATUS.md`、`TASK_MATRIX.md`、`ROADMAP.md` 准备的**更新候选草案**，用于解决三份中央管理文档仍停留在基线 `ce279d2`（`2026-12-04`，尚记载“本地启动尚未确认”、“Gen-21-R3 候选未正式下发”）导致的管理滞后问题。
> - `A06` **未修改**根目录任何公共文件，**未向 `main` 推送**；
> - 本候选草案**不改变任何科研门禁裁决**（`Ω G1–G3 PARTIAL, G4 FAIL, Ω-LPM-R2 NOT FROZEN`；`Ω-H G1/G2/G4 PARTIAL, G3 受测范围 PASS, G5/H01 HOLD`；`Ω-Q PAUSED`）；
> - 需由 **GPT 独立审核并经用户批准后**，由根目录权限方合入 `main`。

---

## 滞后差距核查摘要（`ce279d2` 现状 vs 已核实工程证据）

| 根目录文件 | 当前 `ce279d2` 滞后条目 | 已核实最新客观事实（含精确锁定 SHA） |
| :--- | :--- | :--- |
| `PROJECT_STATUS.md` | 仍写“本地启动尚未确认”、“Gen-21-R3 候选未正式下发”、“原始 Gen-18 独立复验待运行” | 六窗口 V3.0 首轮全量交付、IC01/IC01-B 契约、IC01-C (`3af4d90` v1.1)、IC01-D (`3c967bc` 独立实测)、V3.1-PRE（`A01 eb46fec`、`A04 1e887d6`、`A05 b718096`）及 `V3.1-PRE-SYNC`（7/7 远端分支、192/192 Git Blob、192/192 SHA256）已全部完成并入库；**科研门禁严格未变**。 |
| `TASK_MATRIX.md` | 仍列出首轮 6 窗口全为 `READY`（“实际本地启动尚未确认”） | V3.0 与 V3.1-PRE 阶段均已收口并完成全量 GitHub 同步；当前已进入 V3.2 跨窗口联合接口闭环阶段（`A06 V3.2-IC01` 锁定基线、冲突消解与 `A03` 优先性能排程；`A01–A05` V3.2 新提交待交付）。 |
| `ROADMAP.md` | 最新增补止于 `2026-12-04 Gen-21-R2 / H00-03-R3-V1`（“尚未正式下发新任务”） | 需增补 V3.0 / V3.1-PRE / V3.2-IC01 阶段工程进展、双隔离边界（`A01 M3` 原型隔离于正式 `Ω-LPM-R2`；`A02` 替代运行时隔离于 `v1.1` `3af4d90`）及硬件侧“先等价后性能、物理能耗未测、`H01/G5 HOLD` 不变”的明确边界。 |

---

## 候选更新一：`PROJECT_STATUS.md` 增量更新候选（拟替换顶部摘要表并在文末增补章节）

> 适用说明：保留原 `PROJECT_STATUS.md` L12–L50 全部历史快照不删除；仅更新 L1–L10 顶部总览，并在 L50 后追加 `## 执行工作流 V3.0 → V3.1-PRE-SYNC → V3.2-IC01 工程进展增补`。

```markdown
# PROJECT Ω / Ω-H / Ω-Q | 统一研发状态（候选更新：2026-12-05）
路线 V2.0 不变：Ω 自主 AI 架构成熟后开发 Agent；Ω-H 研究适配 Ω 的经典算力产品；Ω-Q 暂缓。正式训练及推理硬件待定；CPU-first 是当前研究策略。Antigravity 六窗口多 Agent 执行工作流已于 V3.0 启动并完成 V3.1-PRE 全量 GitHub 同步（7/7 远端分支、192/192 文件 Git Blob 与 SHA256 一致）；用户保留最终研发与产品决策权，GPT 负责独立科研审核及门禁裁决，Antigravity 负责工程执行。

## 最新状态（V3.1-PRE-SYNC 已完成；V3.2-IC01 联合接口闭环发布；科研门禁严格未变）
| 主线 | 最新已核实工程成果（分支精确 SHA） | 当前门禁（严格不变） | 下一步（需审核/授权） |
|---|---|---|---|
| Ω S01–S03 | 基线 [Gen-21-R2](rounds/gen21-r2/) 保持只读；`A01` 撤回候选 E (`a062230`) 并交付 `gen22_pre01` 理论方案 (`eb46fec`)；`A02` 交付 `omega_metering_r3_v1.1` (`3af4d90`)；`A03` 完成 `IC01-D` 独立计量实测 (`3c967bc`) | **G1–G3 PARTIAL、G4 FAIL；Ω-LPM-R2 未冻结**（`A03 IC01-D`: `OS_ACCOUNTING=PASS 87/87`, `LIVE_CONTROL=PASS 8/8`, 但 `PRODUCTION_BUDGET=FAIL 45/50`、`FINAL_RESOURCE_CONTROL=FAIL`、`ORIGINAL_M1_M10=7/10 FAIL`、`D05.3` 因 `A03` 适配器缺参 `BLOCKED`） | `A03` 优先持锁闭环 `D05.3`；`A02` 隔离设计替代运行时；`A01` 隔离原型 `M3`；正式盲测及任何 `G4` 变动待 GPT 审核与用户批准 |
| Ω-H H00 | `A04` 完成原始 Gen-18 独立复验 (`e38dfcb`) 与 `H00-ORACLE-01` 语义映射/契约草案 (`1e887d6`)；`A05` 完成 `Ω-LPM-R2` Workload IR v6 (`e986c67`) 与 `PRE02` CPU ABI v0/算力需求 (`b718096`) | **G1/G2/G4 PARTIAL；G3 受测范围 PASS；G5 HOLD；H01 HOLD**（物理能耗与 PMU/DRAM 带宽 `UNMEASURED`；Gen-18 性能严禁外推至 LPM-R2；微核下界严禁当端到端加速） | `A04`/`A05` 对齐 `V3.2-IC01` 联合接口候选（关闭 `CWD-001..010`），经 GPT 审核后再进入等价实现；暂不启动 `H01` |
| Ω-Q | P00-05-R2 | **暂停** | 不启动 |
| Agent / 正式训练 / 采购 | 无 | **未启动** | 等待门禁 |

## V3.0 → V3.1-PRE-SYNC → V3.2-IC01 工程证据增补（2026-12-05 候选）
- **V3.1-PRE 全量同步核验（已入库，不改变门禁）**：锁定 `main` `ce279d2560811275d3dceede29020d95a53fccff`（历史科研归档 `d487f1d1...`），六个专属分支均已正常推送至 `https://github.com/yfei7131-source/-` 并逐文件校验 Git Blob 与 `SHA256SUMS` 一致：
  - `A01` (`agy/v3-a01-mechanism`): `eb46feccbac7dcef551060aa72bdd08a3b2da8d7`（`gen22_pre01` 理论方案，未改 `gen21-r2`，候选 E 已撤回）
  - `A02` (`agy/v3-a02-metering`): `3af4d9027465843081bcf205e14ac95c87e32b86`（`omega_metering_r3_v1.1`，delegated cgroup v2 + `COMBINED_CPU_NS` 实时看门狗 + 合并摊销）
  - `A03` (`agy/v3-a03-validation`): `3c967bc13f3d00d35163eed3142502be16b03d48`（`IC01-D` 独立非盲验收；冻结盲测四文件锚点 `55dd9ad` 零改动）
  - `A04` (`agy/v3-a04-oracle`): `1e887d6067ce15e8c1e779c22e7234fdf363579f`（`H00-03-R3-V2` 继承证据 + `oracle01` 语义契约与验收方案草案）
  - `A05` (`agy/v3-a05-workload`): `b7180967b8f5fb022560109bff050d69041d5249`（`Workload IR v6` + `PRE02` 算力需求、`H01` 前置门禁与 CPU ABI v0 骨架）
  - `A06` (`agy/v3-a06-integration`): `7994c5777958af55c405fd904ca4a206ad605a8f`（Stage 1 环境准入 + `IC01` v1.0 + `IC01-B` 方案 C；本轮新增 `v32_ic01/` 联合接口候选，不合入 `main`）
- **关键实测边界与未决阻塞**：
  1. `A03 IC01-D` 独立证实 `A02 v1.1` 关闭了 OS 计量边界缺口（`87/87`）与 `S3b`/`S3c_2` 实时看门狗盲区（`8/8`），但同时证伪了当前“每 episode `fork()` + 新建/销毁 cgroup v2 + `headroom=0.0` + `pin_same_cpu=True`”实现在 WSL2 6.18 上的 `2 ms` 生产预算可行性（热态零工作量底噪 `2.177–4.370 ms`，`5/5` 失败；强杀尾部 `+0.68–1.05 ms` CPU；单核 4 ms 调度片饥饿超调至 `+4.92 ms`）。
  2. `A06 V3.2-IC01` 联合审计识别出 `A04` 语义契约、`A05` ABI v0 与 `A02 v1.1` 之间存在 10+ 项必须先闭环的跨窗口接口冲突（含 `A05` 遗漏全部 `A02 v1.1` `parent_monitor_cpu_ns`/`combined_cpu_ns`/cgroup 字段、预算单位 `ns` vs `ms` 与无界哨兵冲突、`solve_episode` 缺失结构化错误码/拒识码等），已建立机器可读 `UNIFIED_INTERFACE_CANDIDATE.json` 供各窗口对齐与 GPT 审核（严禁单方冻结）。
- **门禁维持声明**：上述所有工程推进与管理文件更新候选均**不构成任何科研门禁通过**；`G4` 维持 `FAIL`，`Ω-LPM-R2` 维持 `NOT FROZEN`，`G5`/`H01` 维持 `HOLD`。
```

---

## 候选更新二：`TASK_MATRIX.md` 全量更新候选（替换滞后的 V3.0 首轮 `READY` 表）

```markdown
# V3.2 六窗口任务矩阵（候选更新：2026-12-05）
历史科研基线 `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`，锁定主干 `main` `ce279d2560811275d3dceede29020d95a53fccff`。V3.0 首轮、IC01/IC01-B/IC01-C/IC01-D 及 V3.1-PRE 均已完成全量交付与 GitHub 同步（7/7 分支、192/192 文件一致）；当前处于 V3.2 跨窗口联合接口闭环与并行研发阶段。任务状态仅以精确提交与 GPT 审核证据更新。

| ID | 角色 | V3.1-PRE 已锁基线 SHA | V3.2 当前任务 | 依赖与隔离边界 | 性能实验权限 | 状态 |
|---|---|---|---|---|---|---|
| A01 | 数学机制 | `eb46fec` (`gen22_pre01`) | `M3 (LM-EGBS)` 隔离原型实现与反证（`gen22_p01/`） | 严格隔离于只读 `rounds/gen21-r2/` 与 `A04/A05` 编译基线；不重启候选 E；不读盲测 | 轻量/非优先（计时需等 A03 释锁） | `V3.2 PENDING_INPUT` |
| A02 | 资源计量工程 | `3af4d90` (`v1.1`) | 替代运行时隔离架构设计（`rt_p01/`）与 `v1.1` 文档字符串/单测冲突梳理 | 严禁原地修改 `3af4d90` `omega_metering_r3_v1.1`；替代运行时强制版本隔离且全量计入 `combined_cpu_ns` | 轻量/非优先（计时需等 A03 释锁） | `V3.2 PENDING_INPUT` |
| A03 | 独立实验 | `3c967bc` (`IC01-D`) | 优先闭环 `D05.3` 实时 `2×6` Ledger + `N=0` + 负向控制（`ic01_d/r1/`）；承接授权独立评测 | 冻结四文件锚点 `55dd9ad` 及 `3c967bc` 原日志 0 字节不变；禁未经授权正式盲测 | **P1 优先独占 `heavy_bench.lock`** | `V3.2 PRIORITY_1_ACTIVE` |
| A04 | 语义与等价验收 | `1e887d6` (`oracle01`) | 语义契约升级（清除 `[PRE-A02-GUARD]` 与旧 `e986c67` 引用）并与 `A05` 对齐 `UNIFIED_INTERFACE_CANDIDATE` | 不修改 `omega_lpm_r2.py`；不外推 Gen-18 性能至 LPM-R2；先 `Mode E1` 等价后性能 | 轻量/零计时 | `V3.2 PENDING_INPUT` |
| A05 | 工作负载与 CPU 基线 | `b718096` (`pre02`) | CPU ABI 演进对齐 `A04` 语义与 `A02 v1.1` 全量 `combined` 字段（关闭 `CWD-001..010`） | 维持 `PRE-G1..PRE-G4` 与 `H01/G5 HOLD`；禁将微核下界当端到端加速 | 轻量/零基准（延后至等价通过后） | `V3.2 PENDING_INPUT` |
| A06 | 中央工程集成 | `7994c57` (`IC01-B`) → `V3.2-IC01` | 发布 `v32_ic01/` 联合接口候选、依赖锁、缺陷矩阵、排程与中央状态更新候选后停机 | 仅写 `integration/v3-first/v32_ic01/`；不改其他窗口/根目录文件；不擅自冻结接口或合入 `main` | 无重负载占用 | **`V3.2-IC01 READY_STOPPED`** |

规则：严禁多窗口并发执行性能实验；所有正式计时仅限 ext4 `/tmp/omega_v3_scratch/<AgentID>/` 并持 `/tmp/omega_v3_shared/heavy_bench.lock` 串行运行。管理文件与工程接口闭环不计作任何科研门禁通过；实际门禁裁决由 GPT 独立审核并由用户最终决定。
```

---

## 候选更新三：`ROADMAP.md` 增量增补候选（保留 V2.0 原文结构，仅追加阶段管理增补）

> 适用说明：路线 `V2.0` 与阶段编号 `S00–S08`、`H00–H10`、`Ω-Q` 暂停规则**完全保持不变**；仅建议在 `## Gen-21-R2 / H00-03-R3-V1 当前执行决策（2026-12-04）` 之后追加以下一段管理增补，并将表内 `H00` / `S01` 状态注记与当前核实事实对齐。

```markdown
## V3.0 / V3.1-PRE / V3.2-IC01 阶段管理增补（2026-12-05 候选）
- **路线 V2.0 与核心门禁不变**：`Ω`（S01–S03，`Ω-LPM-R2 NOT FROZEN`，`G4 FAIL`）与 `Ω-H`（H00，`G5/H01 HOLD`）双活跃主线保持不变；`Ω-Q` 维持暂停；产品 Agent、正式训练硬件、推理硬件、RTL/FPGA/ASIC 与采购均不提前启动。
- **计量与运行时演进纪律**：`A02 omega_metering_r3_v1.1` (`3af4d90`) 已由 `A03 IC01-D` (`3c967bc`) 证实关闭 OS 计量与多代子进程看门狗盲区，但同时实证揭示当前每 episode `fork()+cgroup` 实现存在 `2.18–4.37 ms` 热态底噪与终止尾部约束。下一阶段任何替代运行时架构（如常驻隔离 worker 池、去同核绑定或跨平台 bare-metal 对照）必须以**严格版本隔离命名空间**研发，全量计入 `combined_cpu_ns` 与摊销成本，经 `A03` 独立复验与 GPT 审核后方可替换生产基线。
- **机制原型与编译基线双隔离**：`A01` 探索性 `M3 (LM-EGBS)` 原型必须严格隔离于只读 `rounds/gen21-r2/` 及 `A04`/`A05` 编译型 `Ω-LPM-R2` CPU 基线之外，不提前耦合未经证伪的算法原语；`A04`/`A05` 必须在统一接口候选经审核收敛且通过 `Mode E1` 比特级等价验收后，才允许开展优化 CPU 端到端实测与后续硬件差距评估。
- **排程与审核纪律**：V3.2 阶段由 `A03` 享有优先独占性能实验权，禁止并发计时；所有跨窗口接口冻结、协议修订（含 `HC1`/`HC2` 与 `watchdog_headroom_ms` 政策）及门禁变更均须由 GPT 独立科学审核并经用户明确批准。
```
