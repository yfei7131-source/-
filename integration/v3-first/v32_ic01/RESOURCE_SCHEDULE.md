# PROJECT Ω / Ω-H｜V3.2 跨窗口资源排程与性能实验互斥协议 (`RESOURCE_SCHEDULE.md`)

- **维护窗口**：`A06`（中央工程集成与排程调度）
- **适用轮次与范围**：`V3.2` 全阶段 `A01`–`A06` 六个独立工作区窗口（宿主机 WSL2 Ubuntu `24.04.5 LTS`，内核 `6.18.58.1-microsoft-standard-WSL2`，`Intel(R) Core(TM) 5 210H` `6` 物理核 / `12` 逻辑核，`7.6 GiB` RAM，Conda `omega-rd`）
- **继承底层锁协议**：完全继承 `7994c57:integration/v3-first/LOCK_PROTOCOL.md`（SHA256 `f6ec5ac46baf45659fff74c7afeee19478f329e71c556222724ab47d8403d8ca`），**不重建环境、不变更锁路径、严禁同时运行多个性能实验**。

---

## 1. 核心排程裁决（V3.2 强制生效）

1. **`A03` 拥有本轮第一顺位（优先独占）性能实验权限**：
   - 在 `V3.2` 轮次中，**`A03` 优先独占 `/tmp/omega_v3_shared/heavy_bench.lock`** 以完成 `IC01-D` 中因适配器缺参阻塞的 `D05.3` 实时 `2×6` Ledger + `N=0` + 负向控制闭环（隔离目录 `ic01_d/r1/`）以及后续经 GPT/用户明确授权的独立计量/基准复验。
2. **其余窗口默认仅执行无重负载的轻量工作**：
   - `A01`、`A02`、`A04`、`A05`、`A06` 在本轮默认开展静态分析、接口契约演进、数据结构/架构设计、单测/编译检查与逻辑正确性验证（Mode E1 无计时），**严禁与 `A03` 并发开展任何毫秒级计时、重负载基准、高并发压测或长时满核任务**。
3. **禁止同时运行多个性能实验（零并发红线）**：
   - 宿主机仅 `6` 物理核 / `7.6 GiB` 内存，且 `A02`/`A03` 计量标定对 `0.1–0.2 ms` 调度抖动、L2/L3 缓存争用与睿频热节流高度敏感。
   - 任意时刻全机**最多仅允许 1 个窗口**持有 `heavy_bench.lock` 运行计时/性能实验；其余窗口即使经授权需运行轻量计时自检，也**必须**确认 `heavy_bench.holder` 为 `IDLE` 且通过内核阻塞式或非阻塞式 `flock` 成功获取排他锁后方可串行执行。

---

## 2. V3.2 六窗口分级排程表

| 优先级 | 窗口 | V3.2 允许的并发/持锁工作范围 | 锁要求 (`heavy_bench.lock`) | 运行目录要求 | 禁止行为 |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **P1（最高优先独占）** | **`A03`** | 1. 隔离目录 `ic01_d/r1/` 下修复 `D05.3` 适配器并运行实时 `2×6` Ledger + `N=0` + 负向控制；<br>2. 经 GPT/用户明确授权的后续独立计量或对照评测。 | **强制持有排他锁 (`flock -x`)**，持锁期写入 `heavy_bench.holder`，释放时写回 `IDLE` | **仅限 ext4 `/tmp/omega_v3_scratch/A03/`** | 严禁在 `/mnt/d` 计时；严禁修改 `55dd9ad` 四冻结文件或覆写 `3c967bc` 原日志；严禁未经授权启动正式 `A/B/C/D` 盲测 |
| **P2（无锁轻量并行）** | **`A04`** | 更新 `ENGINE_SEMANTIC_CONTRACT` 与 `EQUIVALENCE_ACCEPTANCE_PLAN`、消解 `CWD-001..008/012`、整理 `Mode E1` 确定性逻辑参考向量（零计时）。 | **不持重负载锁**（纯静态/短时逻辑核对） | 仅静态读/轻量脚本 | **严禁任何性能计时**、重跑全量 Gen-18 基准或并发编译压测 |
| **P2（无锁轻量并行）** | **`A05`** | 修订 `ABI v0.2` 候选头文件对齐 `A04` 与 `A02 v1.1`（关闭 `CWD-001..010`）、头文件 `-Wall -Wextra -Werror` 单文件语法编译检查与契约文档。 | **不持重负载锁**（禁止开启优化 CPU 性能基准） | 语法检查可在 `/tmp/omega_v3_scratch/A05/` 短时完成（`< 5 s` 单核） | **严禁抢占 `A03` 跑编译型 CPU 性能测试**；严禁并行 `make -j` 满核编译干扰 `A03` 计时 |
| **P2（无锁设计优先）** | **`A02`** | 隔离目录 `rt_p01/` 下撰写替代运行时架构与隔离契约草案、核查 `METERING_INTERFACE.md:222` 字符串漂移及 `test_04/05` 冲突分析。 | 设计期不持锁；若后续获授权做最小原型验证，**须排在 `A03` 释放锁 (`IDLE`) 之后串行持锁** | 若有计时须在 `/tmp/omega_v3_scratch/A02/` | 严禁在 `A03` 持锁期间执行任何 `SubprocessIsolatedRunner` / 忙循环 / cgroup 压测；严禁原地修改 `3af4d90` v1.1 生产文件 |
| **P2（无锁轻量原型）** | **`A01`** | 隔离目录 `gen22_p01/` 下编写 `M3 (LM-EGBS)` 原型代码、纯逻辑/确定性单元测试与符号反证脚本（无正式毫秒计时）。 | 逻辑自测不持锁；若后续获授权做等预算计时自检，**须排在 `A03` 释放锁 (`IDLE`) 之后串行持锁** | 逻辑单测控制单线程低 CPU；计时须在 `/tmp/omega_v3_scratch/A01/` | 严禁多线程跑满 CPU 干扰 `A03`；严禁读写 `rounds/gen21-r2/` 或 `A03` 盲测文件 |
| **P3（零重负载协调）** | **`A06`** | 跨窗口只读巡检、接口联核、SHA256 校验、依赖锁维护与协调镜像发布。 | **不持有重负载性能锁** | 只读 + `integration/v3-first/v32_ic01/` | 严禁在 `A06` 内运行科研实验或重跑其他窗口测试 |

---

## 3. 共享路径与锁文件弹性维护规则

| 资源 | 规范路径 | 文件系统 | V3.2 维护规则 |
| :--- | :--- | :--- | :--- |
| 排他锁文件 | `/tmp/omega_v3_shared/heavy_bench.lock` | WSL2 ext4 | **严禁 `rm` 删除或截断 (`>`)**；仅允许 `O_CREAT \| O_RDWR` 幂等建文件，防止破坏 `flock` inode 一致性 |
| 持锁状态文件 | `/tmp/omega_v3_shared/heavy_bench.holder` | WSL2 ext4 | 持锁时写 `agent=<ID> pid=<PID> utc_start=<UTC> task=<NAME>`；释放前写 `IDLE last_agent=<ID> pid=<PID> utc_end=<UTC> exit_code=<RC> task=<NAME>` |
| 共享协调主控 | `/tmp/omega_v3_shared/coord/v32_ic01/` | WSL2 ext4 | 存放本轮非盲接口/排程副本；**严禁写入任何盲测数据** |
| D 盘持久化镜像 | `/mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/v32_ic01/` | NTFS (9P) | 位于 6 个 Worktree 之外，WSL 重启后可无损回溯查阅 |
| 各窗口隔离计时区 | `/tmp/omega_v3_scratch/{A01..A06}/` | WSL2 ext4 | 所有正式计时与 cgroup 实验必须将只读源码镜像到此 ext4 路径执行 |

> [!IMPORTANT]
> 本轮快照检查发现因宿主机/WSL2 重启，`/tmp/omega_v3_shared/` 已被系统重置清空（当前无任何活跃持锁进程）。`A06` 在本轮交付收尾阶段将按 `LOCK_PROTOCOL.md` 幂等恢复 `/tmp/omega_v3_shared/heavy_bench.lock`、`heavy_bench.holder`（初始写入 `IDLE`）、`/tmp/omega_v3_shared/coord/v32_ic01/` 及 `/tmp/omega_v3_scratch/{A01..A06}/`，便于 `A03` 第一顺位直接持锁使用。

---

## 4. 强制执行红线与单线程环境变量

1. **禁止 `/mnt/d` 毫秒级计时**：Windows 9P 挂载盘存在不可控宿主机 I/O 与元数据时延，任何在 `/mnt/d/...` 下采集的毫秒级性能数据一律作废。
2. **禁止自旋轮询 (`while true`)**：等待锁或上游提交时严禁空转轮询消耗 CPU；使用内核阻塞式 `flock -x` 或 `flock -n`（遇忙退出 `42` 并停机回报）。
3. **固定单线程数学库环境**（任何持锁实验与逻辑对比脚本必须导出）：
   ```bash
   export OMP_NUM_THREADS=1
   export OPENBLAS_NUM_THREADS=1
   export MKL_NUM_THREADS=1
   export NUMEXPR_NUM_THREADS=1
   export VECLIB_MAXIMUM_THREADS=1
   export PYTHONDONTWRITEBYTECODE=1
   ```
4. **单次持锁时间约束与礼让原则**：`A03` 完成 `D05.3` 等授权实验并落盘归档后立即释放锁更新为 `IDLE`；若其他窗口在 `A03` 持锁期间需运行超过 `2 s` 的密集 CPU 进程（如多文件 C++ 编译或大样本搜索），必须推迟至 `heavy_bench.holder` 显示 `IDLE` 之后执行，以保障 `A03` 计时零干扰。
