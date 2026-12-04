# PROJECT Ω / Ω-H V3.0 — A06 中央工程集成与调度状态 (`STATE.md`)

- **窗口编号与角色**：`A06` — 多工作区环境准入、排他锁调度、依赖审计与工程集成负责人
- **技术路线 / 协同工作流**：路线 `V2.0` | 多 Agent 执行工作流 `V3.0`
- **专属协调分支**：`agy/v3-a06-integration`（严格仅修改 `integration/v3-first/`）
- **候选合入烟测分支**：`agy/v3-rc1-integration`（当前阶段未派生；仅在第二阶段收到合规上游交付后基于锁定基线 `ce279d2` 创建）
- **锁定执行基线 (`main`)**：`ce279d2560811275d3dceede29020d95a53fccff`
- **历史科研归档基线**：`d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **当前运行阶段**：**第一阶段完成（环境准入、排他锁初始化、排程发布已完成）→ 第二阶段状态：`WAIT_UPSTREAM_AGENTS`**（已暂停等待上游窗口交付，严禁后台空转轮询）
- **更新时间（UTC）**：`2026-12-04T09:03:00Z`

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
- **当前推送通道状态**：`READY_AND_VERIFIED_VIA_HOST_GCM`（实际远端分支 SHA 与推送回执见最终汇报及协调看板）
