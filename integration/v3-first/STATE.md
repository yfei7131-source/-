# PROJECT Ω / Ω-H V3.0 — A06 中央工程集成与调度状态 (`STATE.md`)

- **窗口编号与角色**：`A06` — 多工作区环境准入、排他锁调度、跨窗口接口契约、依赖锁定与工程集成负责人
- **技术路线 / 协同工作流**：路线 `V2.0` | 多 Agent 执行工作流 `V3.0` | 当前管理任务 **`Gen-21-R3-IC01-B`**（用户已批准**方案 C** 非盲双轨计量验证补充契约与双步依赖锁；非 `Gen-22`、非 `G4` 放行、非 `A02 +1` 修复授权）
- **专属协调分支**：`agy/v3-a06-integration`（严格仅修改 `integration/v3-first/`）
- **候选合入烟测分支**：`agy/v3-rc1-integration`（未派生；IC01 / IC01-B 阶段严禁创建或合入候选）
- **锁定执行基线 (`main`)**：`ce279d2560811275d3dceede29020d95a53fccff`
- **历史科研归档基线**：`d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **首轮 Stage 1 锁定提交**：`ced982d99aa706cdbc30cd511463a32e2c222bfe`（全量保留原始日志与交付轨迹）
- **`IC01` v1.0 锁定提交**：`5ee825a8e964ed4b438495e6d2d0f7d9594f63af`（`IC01_INTERFACE_CONTRACT.md` 保持 0 字节不变，原 `BLOCKED` 事实永久保留）
- **同步审核参照提交**：`6c2614574acbd237eb550d40efaec8f1b86a8c1f`（`audits/2026-12-04-v3-first/DELIVERY_SYNC.md`）
- **当前运行阶段**：**`Gen-21-R3-IC01-B` 方案 C 补充契约与两步依赖锁已一次性发布 → 已立即停止（无后台轮询；下一顺位交由 `A03` 执行两步提交双轨非盲验证，`A02` 维持 `WAIT_FOR_A03`）**
- **更新时间（UTC）**：`2026-12-04T11:44:00Z`

---

## 1. 管理与审核口径演进差异备忘（根目录公共文件严格只读）

远端基线 `ce279d2560811275d3dceede29020d95a53fccff` 中的公共管理文件（`AGENTS.md`、`PROJECT_STATUS.md`、`TASK_MATRIX.md`、`FILE_OWNERSHIP.md`、`GATE_MATRIX.md`、`integration/v3-first/START.md` 及 `.agents/tasks/*.md`）仍记载历史口径“GPT 独立复现、审查和门禁批准”。

依据本轮 V3.0 正式执行指令，当前实际管理与审核职责演进如下：
- **用户**：保留最终研发与产品决策权；
- **Gemini**：担任中央科研、技术及门禁审核负责人（负责所有科学结论、Ω `G1–G4`、Ω-H `G1–G5` 与 `H01` 门禁裁决）；
- **GPT**：负责研发进度管理、提示词整理及 GitHub 同步（按 Gemini 审核裁决推进状态更新与 `main` 合入流程）。

> [!NOTE]
> `A06` 严格遵守只读边界，**未修改 `AGENTS.md` 或任何根目录公共管理文件，未覆盖任何历史证据**；上述管理口径演进差异仅在本文件与 `DEPENDENCY_STATE.json` 中如实登记备查。

---

## 2. 第一阶段环境准入结论

详细实测数据与原始命令日志见 [`ENV_ADMISSION_AND_WORKTREE_AUDIT.md`](ENV_ADMISSION_AND_WORKTREE_AUDIT.md)、[`logs/env_toolchain_audit.log`](logs/env_toolchain_audit.log)、[`logs/capability_smoke_test.log`](logs/capability_smoke_test.log) 及 [`logs/worktree_and_fingerprint_audit.log`](logs/worktree_and_fingerprint_audit.log)。

- **总结论**：**`PASS_ADMITTED_ZERO_DEVIATION`**
- **硬件与系统**：WSL2 Ubuntu `24.04.5 LTS`，内核 `6.18.58.1-microsoft-standard-WSL2`，`Intel(R) Core(TM) 5 210H`（`6` 物理核 / `12` 逻辑核），内存 `7.6 GiB`（可用 `6.9–7.1 GiB`），ext4 `/` 可用 `950 GiB`。
- **工具链与 `omega-rd`**：`gcc 13.3.0`、`g++ 13.3.0`、`GNU Make 4.3`、`git 2.43.0`（WSL2）、`flock 2.39.3`、`/home/zyd/miniforge3/envs/omega-rd/bin/python3`（`Python 3.11.2`）、`NumPy 2.1.3` — **全部与目标版本零偏差，未执行任何包安装或环境改动**。
- **最小能力烟测**（`/tmp/omega_v3_scratch/A06/` ext4）：
  - Python 3.11.2 + NumPy 2.1.3 `64×64 float64` 确定性矩阵运算：**PASS**
  - `g++ -std=c++17 -O2 -Wall -Wextra -Werror` 严格编译 + `clock_gettime`：**PASS**（零警告零错误）
  - Linux `os.fork` + `os.wait4` (`rusage`) + `clock_gettime` + `fcntl.flock` + CLI `flock`：**PASS**
- **六 Worktree 与指纹完整性**：
  - `OMEGA_A01`–`OMEGA_A06` 六个独立 Worktree 分支名与初始 `HEAD` 100% 对齐 `ce279d2560811275d3dceede29020d95a53fccff`。
  - 5 份锁定原始 Gen-18/Gen-20 源码 `5/5 MATCH`、3 份锁定归档/输入 ZIP `3/3 MATCH`、5 份历史 `SHA256SUMS` 清单 `101/101 OK`、跨六工作区 12 项受控原件逐字节 `6/6 (12/12)` 一致。
- **跨窗口排他锁与协调设施已就绪**：
  - ext4 排他锁 `/tmp/omega_v3_shared/heavy_bench.lock`、协调主控 `/tmp/omega_v3_shared/coord/`、六窗口隔离运行区 `/tmp/omega_v3_scratch/{A01..A06}/`、D 盘 Worktree 外持久化只读镜像 `/mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/` 均已初始化。
  - 完整锁协议与四级排程优先级见 [`LOCK_PROTOCOL.md`](LOCK_PROTOCOL.md)。

---

## 3. 六分支状态、所有权与 DAG 依赖矩阵

机器可读版本同步维护于 [`DEPENDENCY_STATE.json`](DEPENDENCY_STATE.json)，只读自动化审计脚本见 [`scripts/audit_v3_branches.py`](scripts/audit_v3_branches.py)。

| 窗口 | 分支 | 唯一授权目录 | 当前审计 `HEAD` | 相对 `ce279d2` 变更数 | 所有权审计 | 重负载排程顺位 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `A01` | `agy/v3-a01-mechanism` | `rounds/gen21-r3/mechanism/` | `ce279d2` | `0` | CLEAN (0 越界) | 第一阶段无锁并行；若需 E 自检排第三顺位 | `WAIT_DELIVERY_COMMIT` |
| `A02` | `agy/v3-a02-metering` | `rounds/gen21-r3/metering/` | `ce279d2` | `0` | CLEAN (0 越界) | 第一顺位（与 A04 错峰交替持锁） | `WAIT_DELIVERY_COMMIT` |
| `A03` | `agy/v3-a03-validation` | `rounds/gen21-r3/validation/` | `ce279d2` | `0`（工作区已启动自身目录预注册文件） | CLEAN (0 越界) | 一阶段无锁预注册；二阶段第二顺位；三阶段第四顺位 | `WAIT_DELIVERY_COMMIT` |
| `A04` | `agy/v3-a04-oracle` | `hardware/h00-03-r3-v2/` | `ce279d2` | `0` | CLEAN (0 越界) | 第一顺位（与 A02 错峰交替持锁） | `WAIT_DELIVERY_COMMIT` |
| `A05` | `agy/v3-a05-workload` | `hardware/h00-lpm-r2-workload/` | `ce279d2` | `0` | CLEAN (0 越界) | 一阶段无锁静态/计数；通道 C 计时排第三顺位 | `WAIT_DELIVERY_COMMIT` |
| `A06` | `agy/v3-a06-integration` | `integration/v3-first/` | 本阶段提交 | 仅限 `integration/v3-first/` | PASS (100% 单目录合规) | 无重负载计时占用 | **`STAGE1_PUBLISHED` / `WAIT_UPSTREAM_AGENTS`** |

### 核心有向无环（DAG）与盲态防篡改约束（第二阶段强制核验项）

1. **主依赖链**：`A02 计量锁定` → `A03 第二阶段计量独立验收 PASS` → `A01 最终封板（含或不含候选 E）` → `A03 第三阶段正式盲测` → `A06` RC1 合入烟测。
2. **并行独立分支**：`A04`（H00-03-R3-V2 原始 Oracle 复验）、`A05`（Ω-LPM-R2 真实负载测量）可独立完成并经 `A06` 所有权与哈希审计后进入 `agy/v3-rc1-integration` 阶段性或全量烟测。
3. **盲态防篡改铁律**：第二阶段将校验 `A03` 第一阶段 `PRE_REGISTRATION.md` 的提交哈希与时间戳是否严格早于 `A03` 读取/引用任何 `A01` 提交；任何越界改动或 `SHA256SUMS` 失配立即退回并标记 `OWNERSHIP_OR_HASH_VIOLATION`。

---

## 4. 门禁红线与继承裁决（严格保持不变）

- **`A06` 工程集成合规 ≠ 科研门禁通过**。`A06` 仅对环境准入、排他锁调度、文件所有权、哈希完整性与无冲突工程烟测负责，绝不更改任何科研门禁裁决。
- **当前继承门禁状态（全部维持不变，待 Gemini 中央技术审核裁决后由 GPT 同步）**：
  - **Ω 主线**：`G1`–`G3 PARTIAL`，`G4 FAIL`，**`Ω-LPM-R2 NOT FROZEN`**；
  - **Ω-H 主线**：`G1`/`G2`/`G4 PARTIAL`，`G3` 受测范围 `PASS`，`G5 HOLD`，**`H01 HOLD`**；
  - **Ω-Q 主线**：维持暂停，不重启；
  - **严格禁止范围**：严禁启动产品 Agent、H01、RTL、FPGA、PCB、ASIC、采购或 Ω-Q。

---

## 5. 交付物清单与远端同步状态

- **本目录保留原件**：`START.md`（逐字节保持原样未修改）。
- **本阶段新增交付**：
  - [`STATE.md`](STATE.md)
  - [`LOCK_PROTOCOL.md`](LOCK_PROTOCOL.md)
  - [`ENV_ADMISSION_AND_WORKTREE_AUDIT.md`](ENV_ADMISSION_AND_WORKTREE_AUDIT.md)
  - [`DEPENDENCY_STATE.json`](DEPENDENCY_STATE.json)
  - [`REPRODUCE.md`](REPRODUCE.md)
  - [`SHA256SUMS`](SHA256SUMS)
  - [`scripts/audit_v3_branches.py`](scripts/audit_v3_branches.py)
  - [`logs/env_toolchain_audit.log`](logs/env_toolchain_audit.log)
  - [`logs/capability_smoke_test.log`](logs/capability_smoke_test.log)
  - [`logs/worktree_and_fingerprint_audit.log`](logs/worktree_and_fingerprint_audit.log)
  - [`logs/branch_ownership_diff_audit.log`](logs/branch_ownership_diff_audit.log)
- **分支推送策略**：严禁直推 `main`，严禁 force push。WSL2 内完成 `agy/v3-a06-integration` 提交后，通过 Windows 宿主机共享对象库 GCM 通道推送专属分支 `agy/v3-a06-integration`（`git -C "C:\Users\Admin（无密码）\PROJECT_OMEGA" push --dry-run origin ...:refs/heads/agy/v3-a06-integration` 已验证退出码 `0`；WSL2 本地无推送凭据，直推会返回 `128`）。
- **当前推送通道状态**：`READY_AND_VERIFIED_VIA_HOST_GCM`（首轮 Stage 1 提交 `ced982d99aa706cdbc30cd511463a32e2c222bfe` 及全部六个上游分支 `102/102` 文件均已推送并完成 Git Blob 一致性核验；IC01 新提交将经同一通道推送并回报精确 SHA）。

---

## 6. `Gen-21-R3-IC01` 跨窗口接口契约发布与依赖锁定增补（2026-12-04）

> [!NOTE]
> 上述第 1–5 节完整保留 `ced982d99aa706cdbc30cd511463a32e2c222bfe` 首轮交付历史记录及原始日志（零覆盖、零删除）。以下记录 `Gen-21-R3-IC01` 增量变更轨迹。

### 6.1 现行治理与审核口径（以 `DELIVERY_SYNC.md` 与 IC01 正式指令为准）

- **用户**：保留最终研发与产品决策权；
- **GPT**：负责独立科研审核及门禁管理；
- **Gemini**：负责执行提示词独立核实；
- **Antigravity**：负责工程执行。
- 根目录公共管理文件（`AGENTS.md`、`FILE_OWNERSHIP.md`、`GATE_MATRIX.md` 等）与历史交付报告严格保持只读零改动。

### 6.2 Step 1 故障关闭（Fail-Closed）核验与盲态保护结论

原始核验日志见 [`logs/ic01_sha_and_frozen_fingerprint_audit.log`](logs/ic01_sha_and_frozen_fingerprint_audit.log)：
1. **A06 起点强校验 PASS**：`git fetch origin --prune` 退出码 `0`；分支精确为 `agy/v3-a06-integration`、起始 `HEAD == ced982d99aa706cdbc30cd511463a32e2c222bfe`、工作区 `CLEAN`。
2. **十项锁定提交存在性校验 `10/10 PASS`**（`git cat-file -e <sha>^{commit}`）：
   - `main`: `ce279d2560811275d3dceede29020d95a53fccff`
   - 历史归档: `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
   - 同步审核参照 (`DELIVERY_SYNC.md`): `6c2614574acbd237eb550d40efaec8f1b86a8c1f`
   - `A06` 起始 HEAD: `ced982d99aa706cdbc30cd511463a32e2c222bfe`
   - `A02` 锁定生产计量 (`WAIT_FOR_A03`): `eb5bf8b16d286205b0780a2752bdd71b647ca364`（`resource_meter_r3.py` blob `155c9ee46627ae4cce20333359cc7a0672c08a0d`，SHA256 `3afa4d41dc584d1aeb0eef84cfbc25a4d851f54243af1500d620f1f4fd5d700a`）
   - `A03` 当前 HEAD / 冻结协议锚点: `b42cc3cb2c4e97e266965e1ae7229c3710daf7f6` / `55dd9adbd71fe36fa02d444ad22b7577d60adb0c`
   - 暂停且只读锁定 (`PAUSED_READONLY`)：`A01` `a0622302327d5a0b1a807554ff4d9e032c838bdd`（候选 E 已撤回）、`A04` `e38dfcbe48e7edb36e8de497900fd8751f248ca9`、`A05` `e986c67268ee62e1ea1143fc205fdc3fee3c7051`
3. **四项冻结文件盲态安全校验 `4/4 IDENTICAL`（`55dd9ad...` vs `b42cc3c...`）**：
   - `rounds/gen21-r3/validation/PRE_REGISTRATION.md`: blob `9a118d18c1beb60ded293e1ed62ea169bee83284` / SHA256 `a75d98abdb4fa3aba3b4c8a6e8b8d28fb05fbf22bcbe8d6158593176b65cb2fa`
   - `rounds/gen21-r3/validation/src/audit_a02_metering.py`: blob `23d88a7105e8879b328e24b1eb27e5e7f800c8b5` / SHA256 `d39625a7e684623fcf95a5cb19357aadeea3aee876f026d9d007e7a0e8f14460`
   - `rounds/gen21-r3/validation/src/blind_suite_r3.py`: blob `e423787d23d37685110cfd5003c2a25e3cad6609` / SHA256 `16ed4e4481a0054aeb40d9a1205098a7b77a65bd6adce777d000dd00fe963104`（**仅校哈希，零正文读取**）
   - `rounds/gen21-r3/validation/src/analyze_r3_results.py`: blob `4cb23cb9370c681f8d8301a389fc927de4c12bc6` / SHA256 `32f03c1d11f446defeccf69a06e8f2249a104921820e3d0f0a8ea907cdad7d9e`（**仅校哈希，零正文读取**）
   - 盲态时序证明：`55dd9ad` (`17:10:18+08:00`) 严格早于 `A02` (`17:26:21+08:00`) 与 `A01` (`17:49:53+08:00`)。

### 6.3 `IC01_INTERFACE_CONTRACT.md` 契约裁定（**`BLOCKED`**）与串行流转规则

完整逐行对照契约见 [`IC01_INTERFACE_CONTRACT.md`](IC01_INTERFACE_CONTRACT.md)，机器可读依赖锁见 [`DEPENDENCY_STATE.json`](DEPENDENCY_STATE.json)：
- **第一层（符号/字段/单位/元组）**：`M1`、`M2`（边界注记）、`M6`、`M7`、`M8`、`M9`、`M10` 共 7 项已给出精确无损映射规范（含 `ns / 1_000_000.0` 无损毫秒转换、`384 MiB = 402,653,184 B`、单次执行与防 `RUSAGE_CHILDREN` 双计、三元组→二元组与侧车保留、`M1`/`M4`/`M8` 职责红线）。
- **第二层（两项不可无损适配的硬性语义冲突 → 契约状态置 `BLOCKED`）**：
  - **`HC1`**（波及 `M3`/`M4a`/`M4b`/`M5`）：`A02` 实时进程树 CPU 看门狗（`clock_getcpuclockid` + `killpg(SIGKILL)`）会在 `max_cpu_ms`（`5.0`/`6.0 ms`）处提前强杀，与 `A03` 冻结验证器基于“仅墙钟强杀”假设的大超限数值下界断言（`spin_25 >= 12ms`、`spin_45 - spin_15 >= 15ms`、`M4a >= 11ms`、`M4b >= 10ms`、`M5 ep4/ep8 >= 10ms`）数学冲突；严禁适配层删除 `max_cpu_ms` 绕过守卫。
  - **`HC2`**（波及 `M3`/`M5`）：`A02` 同机实测（`parent_child_accounting_comparison.csv`）在 `6 ms` 休眠强杀即产生 `1.56–2.06 ms` 父进程 `/proc` 轮询 CPU（`combined_cpu = 2.78–3.32 ms`），如实归属 `combined_cpu = parent_cpu + child_cpu` 与冻结 `M3 sleep_25 < 2.5 ms` / `M5 ep6 < 4.5 ms` 冲突；严禁丢弃 `parent_cpu` 掩盖监控开销。
- **串行门禁流转（Step A → B → C → D）**：
  - **Step A（已完成并停止）**：`A06` 发布 `IC01_INTERFACE_CONTRACT.md` 与 `DEPENDENCY_STATE.json`（已同步至 `/tmp/omega_v3_shared/coord/` 与 `/mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/`，零盲测泄漏）。
  - **Step B（当前受 `HC1`/`HC2` 阻塞，待 GPT/用户明确裁决）**：`A03` 独占只读适配层并仅允许在锁定口径下执行 1 次正式 `M1–M10`，期间 `A02` 严格保持 `WAIT_FOR_A03`。
  - **Step C（条件解锁）**：仅当 `A03` 实测排除适配问题后的真实 `A02` 生产缺陷、经 **GPT 独立审核 + 用户明确批准新增有限修复额度（最多 1 次）** 后，才解锁 `A02` 定向修复并由 `A06` 锁定新 SHA、`A03` 复验 1 次。
  - **Step D（强制停机审定）**：即便 `A03` 报告 `M1–M10` `10/10 PASS`，仍须停止交 **GPT 审核**；正式 `A/B/C/D` 盲测须用户/GPT 另行授权（本轮严禁启动，不等待已撤回候选 `E`）。

### 6.4 IC01 阶段新增/更新文件清单（100% 位于 `integration/v3-first/`）

- 新增：[`IC01_INTERFACE_CONTRACT.md`](IC01_INTERFACE_CONTRACT.md)、[`logs/ic01_sha_and_frozen_fingerprint_audit.log`](logs/ic01_sha_and_frozen_fingerprint_audit.log)
- 增量更新：[`DEPENDENCY_STATE.json`](DEPENDENCY_STATE.json)、[`STATE.md`](STATE.md)、[`REPRODUCE.md`](REPRODUCE.md)、[`SHA256SUMS`](SHA256SUMS)
- 严格保留零改动：`START.md`、`LOCK_PROTOCOL.md`、`ENV_ADMISSION_AND_WORKTREE_AUDIT.md`、`scripts/audit_v3_branches.py` 及全部 4 份首轮原始日志。
- **全局技术门禁维持不变**：`Ω-LPM-R2` 保持 **`NOT FROZEN`**，`G4` 保持 **`FAIL`**，`H01` 保持 **`HOLD`**，未启动 Gen-22、H01、产品 Agent、Ω-Q 或采购。

---

## 7. `Gen-21-R3-IC01-B` 方案 C 补充契约与双轨依赖锁增补（2026-12-04）

> [!NOTE]
> 第 1–6 节与 `5ee825a8e964ed4b438495e6d2d0f7d9594f63af` 中的 [`IC01_INTERFACE_CONTRACT.md`](IC01_INTERFACE_CONTRACT.md) 保持严格 **0 字节不变**，原 `IC01` v1.0 `BLOCKED` 事实与 `HC1`/`HC2` 冲突记录永久保留，绝不宣称原语义冲突已自动消失。

### 7.1 Step 1 故障关闭预检结论
原始日志见 [`logs/ic01_b_precheck_audit.log`](logs/ic01_b_precheck_audit.log)：
- `git fetch origin --prune` 退出码 `0`；`agy/v3-a06-integration` 起始 `HEAD == 5ee825a8e964ed4b438495e6d2d0f7d9594f63af`，工作区 `CLEAN`。
- 8 项锁定提交（`main` `ce279d2`、`A06` `5ee825a`、`A02` `eb5bf8b`、`A03` `b42cc3c` / 冻结锚点 `55dd9ad`、`A01` `a062230`、`A04` `e38dfcb`、`A05` `e986c67`）`8/8` 存在性校验通过。
- 通过 `git ls-tree -r 55dd9adbd71fe36fa02d444ad22b7577d60adb0c rounds/gen21-r3/validation/` 仅核对 `A03` 四项冻结文件 blob 指纹 `4/4` 匹配（零盲测正文读取）。
- 观测到 `/tmp/omega_v3_shared/heavy_bench.lock` 因环境状态已不在 `/tmp`，已按 `5ee825a8...` 版 `LOCK_PROTOCOL.md` 幂等恢复空锁文件与隔离运行区目录（不删除已有锁文件）。

### 7.2 方案 C 双轨契约与动态两步提交锁要点
完整条款见 [`IC01_B_CONTRACT_ADDENDUM.md`](IC01_B_CONTRACT_ADDENDUM.md)，机器可读依赖锁见 [`DEPENDENCY_STATE.json`](DEPENDENCY_STATE.json)（`ic01_b` 块）：
1. **轨一（`ORIGINAL_M1_M10`）**：授权 `A03` 在无损 API 映射（遵循 `IC01` v1.0 单位/元组/防双计规范，`headroom=0`）下将原冻结 `55dd9ad:audit_a02_metering.py` 完整运行 **1 次**，如实记录 `PASS / FAIL / BLOCKED`；严禁关闭 CPU 守卫、严禁隐匿 `parent_monitor_cpu_ns`、严禁代杀（M4）/代截断（M8）/手算重聚（M1）/填默认值/跳过或模拟。
2. **轨二（`SUPPLEMENT_S1_S4`）**：授权 `A03` 在 `rounds/gen21-r3/validation/ic01_b/` 制定独立非盲预注册验证（`HC1/HC2` 为 `IC01` v1.0 已确认规范冲突；`HC3/HC4` 仅登记为待实证检验风险假设，不预设结论），严格分离 **计量真实性**（允许外层 `PR_SET_CHILD_SUBREAPER` 观察进程无损采真值）、**诊断对照设置**（严禁用于 `T1`/Pareto 或关闭 CPU 守卫）、**生产资源控制合格性**（原预算与容差不变），完整保留子进程树/父监控/合计整数 `ns`、OS 来源与 `aggregate_records` 摊销项。
3. **三组独立状态 + 五类归因枚举 + 原 `G4` 防替代红线**：强制并列输出 `ORIGINAL_M1_M10`、`SUPPLEMENT_S1_S4`、`RESOURCE_CONTROL` 及五类标签（`VALIDATOR_SEMANTIC_CONFLICT`、`ADAPTER_DEFECT`、`PRODUCTION_DEFECT`、`PLATFORM_LIMIT`、`UNRESOLVED`）；**轨二 `PASS` 绝不替代轨一 `FAIL`，绝不解锁 `A/B/C/D` 正式盲测，绝不构成 `A02 +1` 修复授权**（`extra_repair_quota_approved: false`）。
4. **`A03` 动态两步提交锁（免中途重跑 `A06`）**：`A03` 须先提交预注册锁 `A03_IC01B_PREREG_SHA`（运行任何新增实验前），再提交实测结果 `A03_IC01B_RESULT_SHA`（预注册文件与 4 项冻结文件 0 字节改动），完工后立即停止交 **GPT** 审计该因果提交链。

### 7.3 IC01-B 新增/更新文件与门禁红线
- **新增**：[`IC01_B_CONTRACT_ADDENDUM.md`](IC01_B_CONTRACT_ADDENDUM.md)、[`logs/ic01_b_precheck_audit.log`](logs/ic01_b_precheck_audit.log)
- **增量更新**：[`DEPENDENCY_STATE.json`](DEPENDENCY_STATE.json)、[`STATE.md`](STATE.md)、[`REPRODUCE.md`](REPRODUCE.md)、[`SHA256SUMS`](SHA256SUMS)
- **严格零改动验证**：`IC01_INTERFACE_CONTRACT.md`、`START.md`、`LOCK_PROTOCOL.md`、`ENV_ADMISSION_AND_WORKTREE_AUDIT.md`、`scripts/audit_v3_branches.py` 及全部 5 份历史日志均 0 字节改动。
- **全局技术门禁维持不变**：`Ω-LPM-R2` 保持 **`NOT FROZEN`**，`G4` 保持 **`FAIL`**，`H01` 保持 **`HOLD`**。
