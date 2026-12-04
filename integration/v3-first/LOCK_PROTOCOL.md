# PROJECT Ω / Ω-H V3.0 — 跨窗口排他锁与重负载计时调度协议 (`LOCK_PROTOCOL.md`)

- **维护窗口**：`A06`（中央工程集成与调度负责人）
- **适用范围**：`A01`–`A06` 全部六个 Antigravity 独立工作区窗口（WSL2 Ubuntu 24.04 + Conda `omega-rd`）
- **锁定执行基线**：`ce279d2560811275d3dceede29020d95a53fccff`
- **生效时间（UTC）**：`2026-12-04T09:02:09Z`

---

## 1. 标准化共享路径与隔离运行区（零路径猜测）

| 用途 | 规范路径 | 文件系统 | Git 纳管 | 说明 |
| --- | --- | --- | --- | --- |
| 排他锁主目录 | `/tmp/omega_v3_shared/` | WSL2 ext4 | 否 | 跨窗口唯一重负载锁控制区 |
| 排他锁文件 | `/tmp/omega_v3_shared/heavy_bench.lock` | WSL2 ext4 | 否 | 所有重负载计时统一 `flock` 对象，**严禁删除 (`rm`)** |
| 持锁登记文件 | `/tmp/omega_v3_shared/heavy_bench.holder` | WSL2 ext4 | 否 | 持锁期间写入持锁者元数据，释放前更新为 `IDLE` |
| 共享协调看板（主控） | `/tmp/omega_v3_shared/coord/` | WSL2 ext4 | 否 | `A06` 发布的 `LOCK_PROTOCOL.md`、`DEPENDENCY_STATE.json`、`STATE.md` 等实时副本 |
| 各窗口隔离运行区 | `/tmp/omega_v3_scratch/{A01,A02,A03,A04,A05,A06}/` | WSL2 ext4 | 否 | **所有编译、实验复现、正式计时唯一允许执行目录** |
| D 盘只读协调镜像 | `/mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/` | NTFS (9P) | 否 | 严格位于六个 Worktree 之外，持久化镜像，供 WSL 重启后快速恢复查阅 |

> [!IMPORTANT]
> **WSL2 重启弹性提示**：`/tmp` 位于 WSL2 虚拟盘内，若 WSL2 VM 发生重启，`/tmp/omega_v3_shared/` 与 `/tmp/omega_v3_scratch/` 可能被系统重置。各窗口脚本在获取锁前应先执行幂等建目录 `mkdir -p /tmp/omega_v3_shared/coord /tmp/omega_v3_scratch/<AgentID>`，但**绝不删除或截断已存在的 `heavy_bench.lock`**（否则会破坏 `flock` 的 inode 一致性）。

---

## 2. 强制执行红线

1. **ext4 强制执行，严禁 `/mnt/d` 毫秒级计时**：
   - 任何正式计时、CPU/wall 计量标定、等价性能对比、通道 C 零插桩计时与盲测实验，**必须**先将只读输入/代码镜像到 `/tmp/omega_v3_scratch/<AgentID>/`（ext4）并在该目录下执行。
   - **严禁**直接在 `/mnt/d/...`（Windows 9P 挂载盘）上运行毫秒级计时或重负载 I/O 基准，以免 9P 文件系统开销与宿主机调度噪声污染测量结果。
2. **重负载严格串行排他**：
   - 宿主机 WSL2 可见 `12` 逻辑核（`6` 物理核 × `2` 超线程，Intel Core 5 210H）与 `7.6 GiB` 内存。为防止多核抢占、睿频降频、L2/L3 缓存抖动与子进程 CPU 计量漂移，**同一时刻只允许一个窗口持有 `/tmp/omega_v3_shared/heavy_bench.lock` 执行重负载或正式计时任务**。
   - 单线程或确定性基准测试持锁运行时，建议显式固定 BLAS/OpenMP 线程数环境变量：
     `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1`
3. **禁止空转轮询**：
   - 未到依赖条件或等待上游交付时，完成当前阶段提交并停止，**严禁**在后台启动 `while true` 死循环轮询锁文件或上游分支占用 CPU。
   - 需等待 `heavy_bench.lock` 释放时，使用内核阻塞式 `flock /tmp/omega_v3_shared/heavy_bench.lock ...`（零 CPU 空转），禁止自旋重试。
4. **WSL2 Git 统一入口**：
   - 六个 Worktree 的 `.git` 指针均指向 WSL POSIX 路径 `/mnt/c/Users/Admin（无密码）/PROJECT_OMEGA/.git/worktrees/OMEGA_A0N`，Windows 宿主机 `git.exe` 无法直接识别。所有 Git 操作（`status` / `diff` / `commit` / `push`）**必须在 WSL2 Ubuntu 24.04 内执行**。

---

## 3. 重负载排程优先级（四级队列）

| 排程顺位 | 窗口 | 持锁任务内容 | 调度策略与前置条件 |
| --- | --- | --- | --- |
| **第一顺位** | `A02` / `A04` | `A02`：计量精度标定、全样本聚合与最小回归；`A04`：原始 Gen-18 / C++ V2.2 实时等价复验与等价性能测试 | 无上游科研依赖；两窗口通过 `heavy_bench.lock` **错峰交替持锁**，互不并发 |
| **第二顺位** | `A03` | 第二阶段：独立读取 `A02` 精确 commit，执行计量对抗验收（总表汇总、子进程真实 CPU、B7/忙循环/sleep 反例） | 需等待 `A02` 计量模块提交并冻结 commit，且 `A03` 第一阶段盲测预注册已先行提交 |
| **第三顺位** | `A05` / `A01` | `A05`：Ω-LPM-R2 通道 C 零插桩计时；`A01`：若需第二阶段候选 E 预算自检 | `A05` 通道 C 避开第一/二顺位高峰；`A01` 仅在 `A02` 计量通过验收后才可做候选 E 预算自检 |
| **第四顺位** | `A03` | 第三阶段：正式盲测公平对照实验（原 A/B/C/D 及已封板候选 E，全样本 2/4/8/12/20ms 预算） | 严格依赖 `A02` 通过 `A03` 独立计量验收且 `A01` 最终封板（含或不含 E） |

### 第一阶段无锁并行工作（无需获取 `heavy_bench.lock`）

以下轻量级/静态工作可在第一阶段与第一顺位重负载并行推进（严禁占用大量 CPU/内存干扰持锁窗口）：
- `A01`：基于既有 `rounds/gen21-r2/` 数据开展数学分析、理论推导与反证设计（无正式计时）。
- `A03`：编写并冻结第一阶段盲测预注册协议 `PRE_REGISTRATION.md` 与盲测框架代码（严格先于读取任何 `A01` 提交）。
- `A05`：静态代码剖析、工作负载 IR Schema 设计与小样本纯计数剖析（与通道 C 零插桩计时严格分离）。
- `A06`：环境准入核验、只读 Worktree 巡检、所有权 `git diff` 审计与文档发布。

---

## 4. 标准持锁调用模板

### 4.1 持锁登记格式 (`/tmp/omega_v3_shared/heavy_bench.holder`)

持锁期间写入单行（或键值行）状态，必须包含 **窗口号、PID、UTC 时间、任务名**：

```text
agent=A02 pid=12345 utc_start=2026-12-04T09:10:00Z task=metering_calibration_and_regression
```

释放前清空或写入 `IDLE last_agent=<AgentID> utc_end=<ISO8601Z> exit_code=<RC>`，切勿删除 `/tmp/omega_v3_shared/heavy_bench.lock`。

### 4.2 Bash 标准调用模板（推荐）

```bash
#!/usr/bin/env bash
set -euo pipefail

AGENT_ID="A02"                       # 替换为 A01/A02/A03/A04/A05
TASK_NAME="metering_calibration"     # 替换为当前重负载任务名
LOCK_FILE="/tmp/omega_v3_shared/heavy_bench.lock"
HOLDER_FILE="/tmp/omega_v3_shared/heavy_bench.holder"

mkdir -p /tmp/omega_v3_shared/coord "/tmp/omega_v3_scratch/${AGENT_ID}"
# 仅在不存在时创建锁文件，绝不删除或截断
[ -e "${LOCK_FILE}" ] || : >> "${LOCK_FILE}"

exec 9>>"${LOCK_FILE}"
echo "[${AGENT_ID}] Waiting for exclusive lock ${LOCK_FILE}..."
flock -x 9

cleanup_holder() {
  local rc=$?
  printf 'IDLE last_agent=%s pid=%s utc_end=%s exit_code=%s task=%s\n' \
    "${AGENT_ID}" "$$" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${rc}" "${TASK_NAME}" \
    > "${HOLDER_FILE}"
  flock -u 9 || true
}
trap cleanup_holder EXIT

printf 'agent=%s pid=%s utc_start=%s task=%s\n' \
  "${AGENT_ID}" "$$" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${TASK_NAME}" \
  > "${HOLDER_FILE}"

export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cd "/tmp/omega_v3_scratch/${AGENT_ID}"

# === 在此处运行正式计时 / 重负载命令 ===
# /home/zyd/miniforge3/envs/omega-rd/bin/python3 your_benchmark.py
```

### 4.3 Python 标准上下文管理器模板

```python
import contextlib
import datetime
import fcntl
import os
import pathlib

@contextlib.contextmanager
def acquire_heavy_bench_lock(agent_id: str, task_name: str):
    shared = pathlib.Path("/tmp/omega_v3_shared")
    shared.mkdir(parents=True, exist_ok=True)
    lock_path = shared / "heavy_bench.lock"
    holder_path = shared / "heavy_bench.holder"
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o664)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        utc_start = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        holder_path.write_text(
            f"agent={agent_id} pid={os.getpid()} utc_start={utc_start} task={task_name}\n",
            encoding="utf-8",
        )
        yield
    finally:
        utc_end = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            holder_path.write_text(
                f"IDLE last_agent={agent_id} pid={os.getpid()} utc_end={utc_end} task={task_name}\n",
                encoding="utf-8",
            )
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
```
