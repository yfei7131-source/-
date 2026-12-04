# PROJECT Ω / Ω-H V3.0 — 环境准入与六工作区全景核验报告

- **核验窗口**：`A06`（中央工程集成与调度负责人）
- **核验时间（UTC）**：`2026-12-04T09:02:09Z` – `2026-12-04T09:02:23Z`
- **锁定执行基线 (`main`)**：`ce279d2560811275d3dceede29020d95a53fccff`
- **历史科研归档基线**：`d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **准入结论**：**`PASS_ADMITTED_ZERO_DEVIATION`**（所有硬件、工具链、`omega-rd` Python/NumPy 版本、POSIX 能力烟测、六工作区基线对齐及锁定源码 SHA256 指纹全部精确通过；全过程未执行任何 `conda install` / `pip install` / `apt install` 或系统权限变更）

---

## 1. 硬件、操作系统与基础工具链核验

原始采集日志见 [`logs/env_toolchain_audit.log`](logs/env_toolchain_audit.log)。

| 核验项 | 目标/预期值 | 实测精确值 | 状态 |
| --- | --- | --- | --- |
| 运行环境 | WSL2 Ubuntu 24.04 | `Ubuntu 24.04.5 LTS (Noble Numbat)` / `Linux Admin 6.18.58.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC x86_64` | PASS |
| CPU 拓扑 | 12 逻辑核 | `Intel(R) Core(TM) 5 210H`，`1` socket × `6` cores × `2` threads = `12` logical CPUs (`0-11`)，1 NUMA node，L1d 288 KiB(6)、L1i 192 KiB(6)、L2 7.5 MiB(6)、L3 12 MiB(1)，支持 AVX2 / AVX-VNNI / constant_tsc / nonstop_tsc | PASS |
| 内存与交换区 | 记录实测 | `Mem: 7.6Gi total`（`6.9Gi–7.1Gi available`，`544Mi–699Mi used`）；`Swap: 2.0Gi`（`0B used`） | PASS |
| 磁盘空间 | ext4 `/tmp` 充裕 | `/` (ext4 `/dev/sdd`): `1007G` 总量 / `950G` 可用 (`1%` 已用)；`/mnt/d` (`D:\` 9P): `281G` 总量 / `53G` 可用 (`82%` 已用) | PASS |
| `gcc` | `13.3.0` | `gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0` | PASS (精确匹配) |
| `g++` | `13.3.0` | `g++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0` | PASS (精确匹配) |
| `make` | `4.3` | `GNU Make 4.3` | PASS (精确匹配) |
| `git` (WSL2) | `2.43.0` | `git version 2.43.0` | PASS (精确匹配) |
| `flock` / `sha256sum` | 可用 | `flock from util-linux 2.39.3`；`sha256sum (GNU coreutils) 9.4` | PASS |
| Conda 环境 `omega-rd` | 存在且激活 | `/home/zyd/miniforge3/envs/omega-rd`（`CONDA_DEFAULT_ENV=omega-rd`） | PASS |
| `which python3` | `omega-rd` 路径 | `/home/zyd/miniforge3/envs/omega-rd/bin/python3` | PASS |
| `python3 -V` | `3.11.2` | `Python 3.11.2` (`3.11.2 \| packaged by conda-forge \| (main, Mar 31 2023, 17:51:05) [GCC 11.3.0]`) | PASS (精确匹配) |
| `NumPy` 版本 | `2.1.3` | `numpy 2.1.3` (`py311h71ddf71_0`, OpenBLAS `0.3.34 pthreads`) | PASS (精确匹配) |
| 远端只读可达性 | `origin` 可达 | `git ls-remote --heads origin` 退出码 `0`，`refs/heads/main = ce279d2560811275d3dceede29020d95a53fccff` | PASS |

### 环境运行关键操作提示（供 A01–A05 避坑）

1. **Git 本地操作在 WSL2 执行、远端推送可通过 Windows GCM 完成**：Windows 宿主机 `git 2.56.0.windows.4` 读取 `OMEGA_A01..A06/.git` 时报错 `fatal: gitfile does not point to a valid repository`（因各 worktree 的 `.git` 指向 WSL POSIX 路径 `/mnt/c/Users/Admin（无密码）/PROJECT_OMEGA/.git/worktrees/OMEGA_A0N`）。因此各窗口的 `status`/`diff`/`add`/`commit` **必须在 WSL2 Ubuntu 24.04 内执行**；而 WSL2 中未配置 GitHub 推送凭据（`GIT_TERMINAL_PROMPT=0` 时 `push --dry-run` 返回 `128`），各窗口如需推送自身分支，可在 WSL2 完成 commit 后于 Windows 侧对共享对象库执行 `git -C "C:\Users\Admin（无密码）\PROJECT_OMEGA" push -u origin <your-branch>`（不改动主目录工作区，已通过 `--dry-run` 验证返回 `0`），严禁推 `main` 或 `--force`。
2. **WSL2 Git 提交身份未全局配置**：`git config --list --show-origin` 显示 WSL2 中未配置 `user.name` / `user.email`。各窗口提交时应使用单次命令行参数 `git -c user.name="..." -c user.email="..." commit ...`，不得擅自修改共享主仓库 `.git/config`。
3. **主目录 `/mnt/c/Users/Admin（无密码）/PROJECT_OMEGA` 保持严格只读**：该目录在 Windows 侧检出含 CRLF 换行，在 WSL2 `git diff` 下表现为 528 文件换行符差异；六个 D 盘执行工作区 `OMEGA_A01..A06` 均为干净 LF 检出且 SHA256 100% 一致。所有窗口严禁写入 `/mnt/c/.../PROJECT_OMEGA`，且在自身工作区写入文本文件时保持 LF 换行。
4. **OpenBLAS 线程控制**：`omega-rd` 内 `numpy 2.1.3` 链接 `libopenblas 0.3.34 pthreads`，持锁执行单线程计时任务时应设置 `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`。

---

## 2. 最小能力烟测结果 (`/tmp/omega_v3_scratch/A06/`, ext4)

原始执行日志见 [`logs/capability_smoke_test.log`](logs/capability_smoke_test.log)。全过程严格在 ext4 运行，且 `flock` 竞态测试使用私有测试锁 `/tmp/omega_v3_scratch/A06/smoke_flock.lock`，未干扰共享锁 `/tmp/omega_v3_shared/heavy_bench.lock`。

| 烟测项目 | 执行命令 / 验证方式 | 关键实测输出 | 退出码 | 结论 |
| --- | --- | --- | --- | --- |
| Python + NumPy 数值运算 | `omega-rd` Python 3.11.2 + NumPy 2.1.3，固定种子 `20261204` 执行 `64×64 float64` 矩阵乘 | `sum=249.302506773668`, `fro_norm=517.721863365337`, `elapsed_monotonic_ms=54.374` | `0` | **PASS** |
| C++17 严格编译与运行 | `g++ -std=c++17 -O2 -Wall -Wextra -Werror smoke_cpp17.cpp -o smoke_cpp17` 并运行 `clock_gettime` | 零警告零错误；`cpp17_sum=524800 mono_sec=8358 cpu_ns=882090` | 编译 `0` / 运行 `0` | **PASS** |
| POSIX `clock_gettime` | `CLOCK_MONOTONIC`, `CLOCK_PROCESS_CPUTIME_ID`, `CLOCK_THREAD_CPUTIME_ID` | 三时钟均返回高精度有效值 (`8358.252155s`, `1.256292s`, `0.145904s`) | `0` | **PASS** |
| POSIX `os.fork` + `os.wait4` | 子进程确定性 CPU 循环，父进程 `os.wait4` 回收并读取 `rusage` | `child_pid=453, exit_code=0, ru_utime=0.015828s, ru_stime=0.000000s, ru_maxrss=18656 KiB` | `0` | **PASS** |
| `fcntl.flock` 与 CLI `flock` | 双 FD 非阻塞排他锁冲突校验 + 持锁/释放后 CLI `flock -n` 校验 | 持锁期间次 FD `BlockingIOError=True`、CLI `flock -n` 返回 `1`；释放后 CLI 返回 `0` (`flock_cli_ok`) | 符合预期 | **PASS** |

---

## 3. 六工作区全景只读巡检表

原始日志见 [`logs/worktree_and_fingerprint_audit.log`](logs/worktree_and_fingerprint_audit.log) 与 [`logs/branch_ownership_diff_audit.log`](logs/branch_ownership_diff_audit.log)。

| 窗口 | WSL 工作区路径 | 当前分支 | 初始 `HEAD`（对齐 `ce279d2`） | 初始状态 (`08:57Z`) | 复检状态 (`09:02Z`) | 唯一授权写入目录 | 越界变更 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `A01` | `/mnt/d/ai新架构及算力硬件开发/OMEGA_A01` | `agy/v3-a01-mechanism` | `ce279d2560811275d3dceede29020d95a53fccff` (对齐) | CLEAN | CLEAN | `rounds/gen21-r3/mechanism/` | `0` |
| `A02` | `/mnt/d/ai新架构及算力硬件开发/OMEGA_A02` | `agy/v3-a02-metering` | `ce279d2560811275d3dceede29020d95a53fccff` (对齐) | CLEAN | CLEAN | `rounds/gen21-r3/metering/` | `0` |
| `A03` | `/mnt/d/ai新架构及算力硬件开发/OMEGA_A03` | `agy/v3-a03-validation` | `ce279d2560811275d3dceede29020d95a53fccff` (对齐) | CLEAN | 进行中（仅限自身目录 `rounds/gen21-r3/validation/src/blind_suite_r3.py`） | `rounds/gen21-r3/validation/` | `0` |
| `A04` | `/mnt/d/ai新架构及算力硬件开发/OMEGA_A04` | `agy/v3-a04-oracle` | `ce279d2560811275d3dceede29020d95a53fccff` (对齐) | CLEAN | CLEAN | `hardware/h00-03-r3-v2/` | `0` |
| `A05` | `/mnt/d/ai新架构及算力硬件开发/OMEGA_A05` | `agy/v3-a05-workload` | `ce279d2560811275d3dceede29020d95a53fccff` (对齐) | CLEAN | CLEAN | `hardware/h00-lpm-r2-workload/` | `0` |
| `A06` | `/mnt/d/ai新架构及算力硬件开发/OMEGA_A06` | `agy/v3-a06-integration` | `ce279d2560811275d3dceede29020d95a53fccff` (对齐) | CLEAN | 本阶段交付写入中（仅限 `integration/v3-first/`） | `integration/v3-first/` | `0` |

> 注：六工作区之外的持久化协调镜像目录 `/mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/` 独立于所有 Git Worktree，绝不纳入任何仓库跟踪。

---

## 4. 核心锁定原件与历史清单 SHA256 指纹核查表

### 4.1 五份锁定原始 Gen-18 / Gen-20 源码与三份归档/输入 ZIP（`OMEGA_A06` 实测）

| 受控原件路径 | 实测 SHA256 | 锁定值核对 |
| --- | --- | --- |
| `rounds/gen18/src/omega_uqm_gen18.py` | `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639` | **MATCH** |
| `rounds/gen18/src/resource_guard_gen18.py` | `6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db` | **MATCH** |
| `rounds/gen20/src/omega_lpm_gen20.py` | `126af8c81ae3f50e27a0c8f3dc1a7f069c4621e950cf0ecb77f5d2e3fea306c5` | **MATCH** |
| `rounds/gen20/src/preregistered_blind_suite_gen20.py` | `a2c96fd13d185c9113cf26faaf01cf6bcbebf57dabc487a0e0a008ea2f37d419` | **MATCH** |
| `rounds/gen20/src/resource_guard_gen20.py` | `8547a5250d437fedaa27e51bc313ae7ae08686b888ce18dfa81b219925874cb2` | **MATCH** |
| `research-support/OMEGA_LOCKED_ORIGINAL_SOURCES.zip` | `4032dbbaf1a1d1918b8e8491453db71333ff208b71edc8c364e426f820cafb46` | **MATCH** |
| `research-support/OMEGA_GEMINI_COMMON_INPUTS.zip` | `d6151df60c91e5bf94c3325dfbfd6797b9aa4958b620ed74e7f42a61a70780a5` | **MATCH** |
| `research-archives/PROJECT_OMEGA_FULL_ARCHIVE_GEN21_R2_H00_03_R3_V1.zip` | `c019f51ad669c3e574f9a3a20930c4c8fbe879ca1ead8e3a0729f54174ef822b` | **MATCH** |

### 4.2 历史轮次 `SHA256SUMS` 全量清单校验（`OMEGA_A06` 实测）

| 历史清单路径 | 校验结果 | 退出码 |
| --- | --- | --- |
| `rounds/gen18/SHA256SUMS` | `21/21 OK` | `0` |
| `rounds/gen20/SHA256SUMS` | `20/20 OK` | `0` |
| `rounds/gen21-r2/SHA256SUMS` | `27/27 OK` | `0` |
| `hardware/h00-03-r3/SHA256SUMS` | `17/17 OK` | `0` |
| `hardware/h00-03-r3-v1/SHA256SUMS` | `16/16 OK` | `0` |
| **合计** | **`101/101 OK`** | **`0`** |

### 4.3 跨六工作区关键原件字节一致性核对（12 项核心受控文件）

对 `OMEGA_A01` 至 `OMEGA_A06` 全部六个工作区的 5 份锁定 Gen-18/Gen-20 源码、`rounds/gen21-r2/{SHA256SUMS, src/resource_guard_r2.py, src/omega_lpm_r2.py}`、`hardware/h00-03-r3/{SHA256SUMS, src/run_all.py}`、`hardware/h00-03-r3-v1/SHA256SUMS` 及 `AGENTS.md` 执行逐字节 SHA256 比对：
- **`OMEGA_A01`–`OMEGA_A06` 六工作区全部 `12/12` 精确一致（`0` 失配）**。

---

## 5. 重负载排程与共享协调基础设施初始化结果

以下目录与协议设施已由 `A06` 初始化就绪（详见 [`LOCK_PROTOCOL.md`](LOCK_PROTOCOL.md) 与 [`DEPENDENCY_STATE.json`](DEPENDENCY_STATE.json)）：
- `/tmp/omega_v3_shared/heavy_bench.lock`（ext4 排他锁文件已就绪）
- `/tmp/omega_v3_shared/coord/`（ext4 实时协调看板目录已就绪）
- `/tmp/omega_v3_scratch/{A01,A02,A03,A04,A05,A06}/`（六窗口隔离 ext4 运行区已就绪）
- `/mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/`（D 盘 Worktree 外只读持久化协调镜像已就绪）
- 排程队列：第一顺位 `A02` & `A04` 错峰交替持锁 → 第二顺位 `A03`（第二阶段计量对抗验收） → 第三顺位 `A05`（通道 C 零插桩计时）& `A01`（若需第二阶段候选 E 自检） → 第四顺位 `A03`（第三阶段正式盲测）；第一阶段 `A01`/`A03`/`A05` 无锁静态分析、预注册协议编写与纯计数剖析并行推进。
