# PROJECT Ω-H / H00-03-R3-V2 — STATE

- **窗口编号与任务**：`A04`｜`H00-03-R3-V2` 原始 Gen-18 Oracle 与 C++17 V2.2 引擎实时等价性及同语义性能独立复验（补充验收编号，**非 `H00-03-R4` 引擎开发**）
- **验证日期**：`2026-12-04`（UTC `09:05Z–09:07Z`）
- **技术路线 / 协同工作流**：路线 `V2.0`｜多 Agent 工作流 `V3.0`（阶段 `H00`，`G5` / `H01` 严格维持 `HOLD`）
- **Git 锁定基线与专属分支**：
  - 锁定执行基线（`main`）：`ce279d2560811275d3dceede29020d95a53fccff`
  - 历史科研归档基线：`d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
  - 专属执行分支：`agy/v3-a04-oracle`
  - 唯一自主写入目录：`hardware/h00-03-r3-v2/`（零改动历史 `rounds/gen18/`、`hardware/h00-03-r3/`、`hardware/h00-03-r3-v1/` 与根目录公共文件）

## 1. 实测运行环境与只读隔离镜像

- **操作系统与内核**：WSL2 `Ubuntu 24.04.5 LTS (Noble Numbat)`，`Linux Admin 6.18.58.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC Tue Oct 27 00:24:11 UTC 2026 x86_64`
- **CPU 与内存**：`Intel(R) Core(TM) 5 210H`（6 核 / 12 逻辑 CPU），可用内存 `7.6 GiB`
- **工具链与依赖（未擅自安装或更换系统编译器）**：
  - C++ 编译器：`/usr/bin/g++` — `g++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`
  - 构建工具：`GNU Make 4.3`
  - Python 环境：Conda `omega-rd`（`/home/zyd/miniforge3/envs/omega-rd/bin/python3`），`Python 3.11.2`、`NumPy 2.1.3`
  - 单线程确定性约束：`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1`
- **隔离运行目录与排他锁**：
  - WSL2 ext4 镜像：`/tmp/omega_v3_scratch/A04/repo_mirror/`（完整保留 `rounds/gen18/`、`research-support/`、`hardware/h00-03-r3/`、`hardware/h00-03-r3-v1/` 相对路径）
  - 锁定公共语料快照：`/tmp/omega_v3_scratch/A04/locked_common_snapshot/`（原样解包自 `research-support/OMEGA_GEMINI_COMMON_INPUTS.zip`，SHA256 `d6151df60c91e5bf94c3325dfbfd6797b9aa4958b620ed74e7f42a61a70780a5`；**未使用仓库根部最新 `PROJECT_STATUS.md` / `ROADMAP.md` 替代**）
  - 排他锁：`flock /tmp/omega_v3_shared/heavy_bench.lock`（登记持有者 `A04`）
- **真实运行时导入路径与编译产物指纹**：
  - `omega_uqm_gen18.__file__`：`/tmp/omega_v3_scratch/A04/repo_mirror/rounds/gen18/src/omega_uqm_gen18.py`（SHA256：`78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`）
  - `resource_guard_gen18.__file__`：`/tmp/omega_v3_scratch/A04/repo_mirror/rounds/gen18/src/resource_guard_gen18.py`（SHA256：`6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`）
  - GCC 13.3.0 原参数编译产物 `libomega_engine_v2_r2.so` SHA256：`31bf19f67c7c5a10e8a94b8e6b36e090ed30e1c742a66d9210f6e0e93bd4fc60`

## 2. 实时复验核心结论（全部退出码为 `0`，零语义差异）

所有主线验证与补充导出脚本均在零修改原始 Gen-18 Python 源码、零修改 C++17 V2.2 引擎源码与原编译参数的前提下实时运行完成（详见证据报告 `ORACLE_VALIDATION_V2.md` 及 `logs/exit_codes.json`）：

1. **SHA256 强制指纹门禁**：原始 Gen-18 两源码 `2/2`、锁定支持包 `2/2`、锁定公共语料快照 `5/5 + 3/3`、R3 工程 `17/17`、V1 归档 `16/16` 全部精确匹配。
2. **GCC 13.3.0 严格构建与 G3 回归（`run_all.py --strict`）**：`-O3 -march=native -std=c++17 -Wall -Wextra -Werror` 零告警通过；ASan/UBSan 安全测试 `10/10 PASS`；便携 G3 工程测试 `7/7 PASS`；原始 Gen-18 严格验证器退出码 `0`。
3. **四模式逐步概率与内部状态轨迹等价（合计 29,978 步）**：
   - R3 预注册语料（`320 步 × 4 模式 = 1,280 步`）：线性模式 `|ΔBPC| = 0.0`，相干模式 `|ΔBPC| = 2.220e-16`（门禁 `≤ 1e-10`）；最大单步 `|Δp_out| = 7.327e-15`（门禁 `≤ 1e-11`）；最大单步 `|Δα| = 7.772e-16`（门禁 `≤ 1e-11`）；`mech` 与 `slot_key` `1,280/1,280` 精确一致，`first_divergence = null`。
   - 原始锁定中英双语语料（训练 `11,907 B` / 评估 `5,258 步 × 4 模式 = 21,032 步`，完整触发全部 7 类路由机制）：全部 4 模式 `|ΔBPC| = 0.0`，最大单步 `|Δp_out| = 3.775e-15`，最大单步 `|Δα| = 2.567e-16`，`mech/slot_key` `21,032/21,032` 精确一致，`first_divergence = null`。
   - 紧容量 LRU 驱逐 + CASM>64 溢出压力（`2,500 B` 训练 / `7,666 B` 评估，触发 `26,756` 次驱逐）：`|ΔBPC| = 0.0`；`PYTHONHASHSEED` 元组哈希不变性（501 模式）通过。
   - **误差性质区分**：GCC 13.3.0 下所有实测非零误差均位于 `~1e-15`–`1e-17` 量级，属于 IEEE-754 FP64 舍入底噪，低于预注册门禁 3–5 个数量级，无任何 `> 1e-11` 机制偏差。
4. **16 组 256 维完整概率分布、低概率尾部与检查点重载**：
   - 8 组提示词 × 线性/相干（共 16 组 256 维向量）：最大全分布 `L1` 误差 `8.468e-15`（门禁 `≤ 1e-10`），`< 1e-4` 低概率尾部最大相对误差 `5.270e-15`（门禁 `≤ 1e-8`），二进制检查点重载前后 `L1` 误差 `0.0`，`ambig` 与 `argmax` `16/16` 一致。
5. **1,370 次实时离散推演全量逐例对照（补齐 V1 仅存 100 例样本缺口）**：
   - `685 例 × 2 模式（linear / coherent） = 1,370 次` 全部实时运行 Python Oracle vs C++ V2.2，逐例完整落盘至 `data/discrete_rollouts_1370_full.csv`（1,370 数据行）。
   - 离散输出逐字节一致性：**`1,370 / 1,370`（零失配）**；含原样保留 `OOD_6_Mod11_Historical20` 的 `2/20 (10.0%)` 相同对错输出。
   - 全部 `13,618` 个生成步的触发机制（`mech`）、`slot_key` 与 `ambig` 均 **`13,618 / 13,618`（100% 精确一致）**，最大生成步 `|Δα| = 0.0`。
6. **首差异探针与 FP32 负对照**：
   - 标准 `FP64` 模式：`fp64_semantic_equivalence = true`，`first_divergence = null`（退出码 `0`）。
   - `FP32` 负对照（`--inject-fp32-control`）：在第 `9` 步（字节 `55` `'7'`，`mech="role_trans"`，`slot_key="rt:1853"`）精确捕获 `|Δp_out| = 4.207e-10 > 1e-11`（退出码 `0`），证实探针真实有效。
7. **严格等价通过后的同语义独占性能复验（`data/perf_exclusive_raw_runs.csv`）**：
   - 固定单线程环境变量、持排他锁、关闭计时段日志 I/O、丢弃 1 轮预热、每轮同步校验输出等价：
   - **V1 同款结构化语料 `r3_scaled_4x`（`5,616 B / 1,280 B`，9 轮实测）**：`train` 中位加速 **`18.08x`**（Py `159.32 ms` vs C++ `8.81 ms`，P95 `168.62 / 9.29 ms`，极差 `12.34 / 1.11 ms`），直接核实前序报告“训练加速约 17 倍”在当前 WSL2 + GCC 13.3.0 环境该语料下成立；其余阶段中位加速：`frozen_linear` `15.96x`、`frozen_coherent` `19.72x`、`online_linear` `17.65x`、`online_coherent` `18.76x`、`generate_32b` `3.99x`。
   - **真实锁定中英双语语料 `locked_bilingual_doc`（`11,907 B / 5,258 B`，7 轮实测）**：`train` 中位加速 **`6.04x`**（Py `456.77 ms` vs C++ `75.68 ms`），评估阶段 `6.55x–10.51x`。可见加速比强依赖语料熵值与唯一上下文/角色表基数，不可将结构化小语料的 `~18x` 外推为通用语料常数。

## 3. 口径铁律与建议门禁状态（提交审核，不替代独立裁决）

> **重要范围声明**：本次复验的全部等价性与性能数据**仅对应锁定 Gen-18 参考计算模型（`OmegaUQMGen18`）与 C++17 V2.2 引擎，绝不代表已适配 `Ω-LPM-R2`，更不得折算为 `Ω-LPM-R2` 硬件加速比**。物理功耗与能效在当前 WSL2 环境下**未实测（`UNMEASURED`）**。

| 门禁 | 既有基线裁决 | A04 建议裁决（待中央审核 / GPT 独立复核） | 证据与边界说明 |
| :--- | :--- | :--- | :--- |
| **G1** | `PARTIAL` | 建议 **`PASS`（待审核）** | 原始 Gen-18 两源码 SHA256 精确匹配并实时导入执行，无模拟替代；`run_all.py --strict` 退出码 `0`。 |
| **G2** | `PARTIAL` | 建议 **`PASS`（限锁定 Gen-18 UQM FP64，待审核）** | 29,978 步状态轨迹、16×256 维分布及尾部、检查点重载、1,370/1,370 离散输出与 13,618/13,618 生成步 `mech/slot` 全部通过，`FP32` 负对照检出有效；**不含 `Ω-LPM-R2`**。 |
| **G3** | `PASS`（受测范围） | 维持 **`PASS`（受测范围）** | GCC 13.3.0 `-Wall -Wextra -Werror` 严格构建通过，ASan/UBSan `10/10 PASS`，G3 套件 `7/7 PASS`。 |
| **G4** | `PARTIAL` | 建议 **`PASS`（限锁定 Gen-18 单线程等价基线，待审核）** | 排他锁下单线程 9 轮（结构化语料 `18.08x` 训练）与 7 轮（真实双语语料 `6.04x` 训练）原始耗时、中位数、P95、极差完整落盘；**不代表 `Ω-LPM-R2` 或多核/物理机整机基线**。 |
| **G5** | `HOLD` | **严格维持 `HOLD`** | 物理功耗与能效 **`UNMEASURED`**；最新 `Ω-LPM-R2` 负载与优化 CPU 基线不属于本窗口范围。 |
| **H01** | `HOLD` | **严格维持 `HOLD`** | 零真实首差异，**不启动 `H00-03-R4`**；不开展任何 RTL/FPGA/PCB/ASIC/采购工作。 |

## 4. 远端同步状态

- 分支：`agy/v3-a04-oracle`（基线 `ce279d2560811275d3dceede29020d95a53fccff`）
- 同步标记：**`PUSH_PENDING_AUTH`**（在 WSL2 内执行 `GIT_TERMINAL_PROMPT=0 git push -u origin agy/v3-a04-oracle` 时，因当前 WSL2 会话未配置 GitHub 写入认证凭据返回 `fatal: could not read Username for 'https://github.com': terminal prompts disabled`，退出码 `128`；本地已完整保留精确提交，严禁直推 `main` 或 force push，可在已认证环境直接执行 `git push -u origin agy/v3-a04-oracle` 完成同步）。
