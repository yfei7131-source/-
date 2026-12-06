# PROJECT Ω — G4-R3-A03-01 V1.0 独立科研验收与反证报告

- **任务编号**：`PROJECT Ω — G4-R3-A03-01 V1.0`（原生有界计算机制分阶段独立验收与科研反证）
- **执行窗口**：Antigravity A03（独立验证与反证）
- **研发分支**：`rd/omega-a03-validation`
- **受测候选版本**：`R3-V2` 最终候选提交 `30b3e18bbba7f28bb69686c2bce71bb715dbb093`（依赖 `R3-A` `44d93d44`、`R3-01` `3410f1a1`、`R3-V2 Prereg` `8bcff7c7`）
- **执行平台**：`Linux 6.18.58.1-microsoft-standard-WSL2 x86_64` · `Ubuntu 24.04.5 LTS` · `gcc 13.3.0` · `conda omega-rd (Python 3.11 / numpy 2.1.3)`
- **Phase A 准入门禁裁决**：**`REJECTED — BLOCKED_BY_DETERMINISTIC_DEFECT`**（6 项准入条件中第 3 项未通过；严格按第 4 节与第 9 节规则**停止 Phase B 61 次正式计时实验**）
- **最终候选建议**：**`BLOCKED_BY_DETERMINISTIC_DEFECT`**
- **治理状态（严格不变）**：`GEN-22` · 技术成熟度 **`28%`** · `G1–G3 = PARTIAL` · **`G4 = FAIL`** · `Ω-LPM-R2 = NOT FROZEN` · `M3 LM-EGBS = RESEARCH CANDIDATE` · `Ω-Q = PAUSED` · `HC1/HC2 = OPEN` · `PLATFORM_GENERALIZATION = BLOCKED` · 冻结盲测访问次数 **`0`**

---

## 1. 唯一科研目标与执行总览

> **唯一科研问题**：`R3-V2` 能否在真实 OS 计量、完整成本及可信计算状态约束下，为受约束计算任务提供可验证的紧预算执行与恢复能力？

**独立结论**：**在当前锁定提交 `30b3e18b` 下，尚不能作为可信多任务紧预算执行与恢复机制通过验收（`BLOCKED_BY_DETERMINISTIC_DEFECT`）**。

1. **已独立确认的真实进展**：
   - `R3-A`（`44d93d44`/`3410f1a1`）确定性缺陷闭环全部通过（`37/37` 冻结检查、`6/6` SUPP、`7/7` F01–F06 扩展、`D02` 高 fd `ppoll(2)` 纳秒精度、`D03` `cpuset` 与 advisory affinity 分离、`D04` 43 项非法参数拒绝、`7/7` `test_rt_p01_functional.py` 回归）。
   - `R3-V2`（`30b3e18b`）在**单任务内部**关闭了原 R3 语义篡改与参数解析漏洞（`CE1–CE7`、`26/26` 非法参数、`--formal-mode 1` 禁用测试钩子、`objdump -d` 证实 LCG 循环未被编译器消除），且 A03 独立 Python Oracle 与统计复算完整复现了 A02 历史 31 条记录的 18/18 输出、9/9 检查点、11/11 Worker 生命周期、`90,010 ns`（`0.1237%`）会话未归属差额与 `t04_r3_historical_erratum.json` 全部数据。
2. **阻断 Phase B 的实质性确定性缺陷（`R3-V2-AUD-01`）**：
   - A03 独立构造并实证复现了 **GPT 任务身份反例 `P01a`、`P01b`、`P02a`、`P02b`、`P03`** 及 **消费后失败原子性缺陷 `P06a`/`P06b`**。
   - 核心事实：`OmegaCheckpointV2`（`omega_native_proto_v2.h:L94-107`）与 `RUN` 协议中**完全不存在逻辑 `task_id`/`chain_id` 与签发序号 `issuance_id`/nonce**；`ProvenanceEntry.issued_by_episode`（`omega_native_runner_v2.c:L616, L790`）是**只写不读的死字段**，`verify_and_find_provenance()`（`L744-768`）从未校验任务身份，且在 `L751-766` 遇到首个 `provenance_tag` 匹配即直接退出。
   - **直接影响正式 Phase B 矩阵**：在正式矩阵 `I02/I03` 中，`CHAIN_2ms_s101` 与 `CHAIN_4ms_s101`（以及 `s102`、`s103`）在同一 Controller 会话内拥有完全相同的 `(task_kind=1, seed, total_iters=6,400,000)`。`P01a` 在 `--formal-mode 1` 下直接实证：`CHAIN_4ms_s101` 可静默盗用 `CHAIN_2ms_s101` 的检查点继续推进，并使真正所有者 `CHAIN_2ms_s101` 被永久拒绝（`DUPLICATE_CHECKPOINT_REPLAY`）。
   - 依据任务规范第 4 节与第 9 节强制停机规则：**立即停止 Phase B（0/61 提交未运行），不修改 A02 源码，不弱化状态可信标准，直接交付 Phase A 独立证据、17 维独立裁决与最小修复要求**。

---

## 2. 锁定输入与编译非消除审计

所有 7 个锁定提交与 16 个锁定文件均在启动时通过 `git rev-parse` 与 `git show` 逐字节校验（`DEPENDENCY_LOCK.json`，`16/16 VERIFIED`，零静默替换）：

| 锁定项 | Commit | 文件 / 校验结果 | SHA256 |
|---|---|---|---|
| `A03_HIST_BASE` | `3d487b17` | `g4_r2_a03_01/REPORT.md` (28,055 B) | `21a81f2a...92f1a813` |
| `GATE_MATRIX` | `b5d81764` | `GATE_MATRIX.md` (921 B) | `84f37478...e2e7496` |
| `R3A_RUNTIME` | `44d93d44` | `persistent_worker_runtime_r3a.py` (139,967 B) | `56abcc04...e92cda` |
| `R3A_TESTS` | `3410f1a1` | `test_r3a_deterministic.py` (22,955 B) | `c0bd6710...84a97` |
| `R3_01_RUNNER_C` | `3410f1a1` | `omega_native_runner.c` (68,231 B) | `1858de61...4f7827` |
| `R3_01_RAW_JSONL` | `3410f1a1` | `formal_e01_e08_raw.jsonl` (124,563 B) | `86029b8d...427a6` |
| `R3_V2_PREREG` | `8bcff7c7` | `g4_r3_a02_02/PREREGISTRATION.md` (7,694 B) | `c5592d06...912a7a` |
| `R3_V2_PROTO_H` | `30b3e18b` | `omega_native_proto_v2.h` (11,544 B) | `9a8157df...538c06` |
| `R3_V2_RUNNER_C` | `30b3e18b` | `omega_native_runner_v2.c` (92,188 B) | `8ea69e7a...195e4` |
| `R3_V2_TESTS` | `30b3e18b` | `test_r3_02_deterministic.py` (35,407 B) | `ef6153db...735847` |
| `R3_V2_RAW_JSONL` | `30b3e18b` | `formal_v01_v05_raw.jsonl` (82,528 B) | `a112776b...e2c18a` |
| `R3_V2_LIFECYCLE` | `30b3e18b` | `formal_v01_v05_session_lifecycle.json` (25,939 B) | `f3d88153...73502` |
| `R3_V2_ERRATUM` | `30b3e18b` | `t04_r3_historical_erratum.json` (9,921 B) | `3cc333af...2d0f90e` |

- **独立隔离编译**：A03 适配器直接从锁定 Git blob 导出源码至 `/tmp/omega_v3_scratch/A03/g4_r3_a03_01/isolated_build/`，使用锁定编译参数 `gcc -O2 -std=c11 -Wall -Wextra -Werror`（`gcc 13.3.0`）零警告编译产出二进制 `omega_native_runner_v2_a03`，SHA256 = `afd72427aff426f215408853337c06db2cd81c6010190a7230f8bd89c14bdfff`（与 A02 `formal_v01_v05_session_lifecycle.json` 中记录的 `bin_sha256` 逐位一致！）。
- **`objdump -d` 非消除审计**：`omega_lcg_run_chunk` 及内联至 `spawn_worker` / `main` 的路径均包含真实迭代 `imul` 常数 `0x19660d`（1664525）、增量 `0x3c6ef35f`（1013904223）与循环回跳分支，确认未被编译器折叠为闭式公式。
- **隔离边界保护**：A02 测试脚本仅在 `/tmp/.../work/iso_*` 稀疏克隆（仅检出 `rounds/gen21-r3/metering` 及 `gen21-r2` 非盲依赖，零盲测文件落盘）中运行，零字节修改任何历史或 A02 目录。

---

## 3. Phase A 详细实证结果

### 3.1 T01：R3-A 与 R3-V2 隔离确定性复验

| 子项 | 执行方式 | 实测分母与关键证据 | 结论 |
|---|---|---|---|
| **T01.1 R3-A 确定性闭环** | 隔离稀疏克隆运行 `test_r3a_deterministic.py`（`omega-rd` 环境）并独立逐项核验断言 | 冻结检查 **`37/37`**（同步复现 R2 历史 `F06_minimal_4key_dict` 失败→R3-A 修复）；`SUPP` **`6/6`**；`F01–F06 EXT` **`7/7`**；`D02` 高 fd (`fd=1050`) `poll(2)` 中位 `1,172.95 us` vs `ppoll(2)` `115.57 us` 且无 libc 时 fail-closed；`D03` 子进程成功将亲和性从 `1->12` 扩宽且无 `cpuset` 委派时 `enforced_single_cpu_isolation=False`；`D04` 拒绝 `43/43` 非法参数并保留合法零值；原运行时功能回归 **`7/7`**（`logs/phase_a_t01_r3a_isolated.log`） | **PASS** |
| **T01.2 R3-V2 隔离单元测试** | 隔离运行 `test_r3_02_deterministic.py`（二进制重定向至 A03 scratch） | 复现只读 R3 的 `R3-AUD-01a/b`（状态篡改静默输出错误值 `847562426`/`1617667037` vs 正确 `1502055253`）与 `R3-AUD-04`（`-1` 回绕为 `UINT64_MAX`）；V2 全部 `10/10` 检查点反例、`26/26` 非法参数、`2/2` 合法零边界、CLI `--formal-mode -1` (`rc=2`)、B 类容器化 (`NONCOOP_SPIN`/`FORK_ESCAPE` `0` 残余进程与 `null` 不可观测量) 全过（`logs/phase_a_t01_r3v2_isolated.log`） | **PASS** |
| **T01.2 A03 独立复验** | 直接调用 A03 编译二进制，对照 A03 独立迭代 Python LCG Oracle | (1) `--formal-mode 1` 严格 `max_ops_per_slice=1,024`（`seed=103, total_iters=3,200`）精确切分 4 片 `[1024, 1024, 1024, 128] = 3,200`，每片中间状态与最终输出与 A03 迭代 Oracle 逐位一致；(2) `N0 6.4M`（`seed=101`）输出 `673540821` 逐位匹配；(3) A03 额外 4 项解析器边界（未知命令、短 hex、非 hex、`check_stride > max_ops` 声明不匹配）4/4 拒绝且零 Worker 派生 | **PASS** |

---

### 3.2 T02：`R3-V2-AUD-01` — 逻辑任务身份与检查点来源（P01–P06）

审查源码锚点：`omega_native_proto_v2.h:L94-107, L180-202`；`omega_native_runner_v2.c:L606-617, L744-792, L1363-1467`。

| 反例 ID | 构造方式与模式 | 实测结果（`data/phase_a_t01_t02_results.json`） | 裁决 |
|---|---|---|---|
| **`P01a`**（正式矩阵镜像互换） | `--formal-mode 1` 同会话运行 `CHAIN_2ms_s101` 与 `CHAIN_4ms_s101`（相同 `seed=101, total_iters=6,400,000`），分别自然暂停获 `CK_2ms`（`completed=1,769,472`, `tag=0xbfe8e5b957dc2c15`）与 `CK_4ms`（`completed=3,997,696`）；随后由 `CHAIN_4ms_s101` 提交 `CK_2ms` | `CHAIN_4ms_s101` **被静默准入并执行**（`admitted=True`, 从 `1,769,472` 推进 `3,964,928` ops 至 `5,734,400`）；原合法所有者 `CHAIN_2ms_s101` 随后提交 `CK_2ms` 被拒（`DUPLICATE_CHECKPOINT_REPLAY`） | **反例成立（阻塞）** |
| **`P01b`**（确定性 op 限额跨任务窃取） | `--formal-mode 1` 下 `Task_A` 在 `max_ops=1,024` 暂停获 `CK_A`；从未运行 Slice 1 的独立 `Task_B`（相同 `seed=101, total_iters=3,200`）提交 `CK_A` | `Task_B` **静默准入并 `COMPLETED`**，仅实际执行 `2,176` ops 即获得 `3,200` ops 完整结果（输出匹配 Oracle）；`Task_A` 的 Slice 2 被拒（`DUPLICATE_CHECKPOINT_REPLAY`） | **反例成立（阻塞）** |
| **`P02a`**（实机同内容双合法签发） | `--formal-mode 1` 下 `taskA`、`taskB` 各自在 `seed=101, total_iters=3,200, max_ops=1,024` 暂停签发 `CK_A`、`CK_B` | 两份检查点前 40 字节（`bytes 0..39`）**100% 逐位相同**；`provenance_tag` 仅因 `reported_cum_cpu_ns` 的偶然纳秒计时抖动（`68,258 ns` vs `59,842 ns`，差 `8,416 ns`）而不同，无任何 `task_id` 或签发 nonce；且 `taskB` 静默消费 `CK_A`、`taskA` 静默消费 `CK_B` 均成功 | **反例成立（阻塞）** |
| **`P02b`**（白盒结构性碰撞 C 证明） | 直接 `#include` 只读锁定 `omega_native_proto_v2.h` 并逐字复现 `omega_native_runner_v2.c:L744-792`，当两独立任务签发相同 `reported_cum_cpu_ns = 90,000 ns` | `ckpt_registry[0]`（`taskA`）与 `ckpt_registry[1]`（`taskB`）产生**逐字节完全相同的 64 B 检查点与 `provenance_tag = 0x8bc7d8afaa5f1979`**；消费 `registry[0]` 后，尝试恢复**从未被消费的 `registry[1]`**（`consumed == false`），因 `L751-766` 首项匹配即返回而**永久报 `DUPLICATE_CHECKPOINT_REPLAY`（`rc=-14`）** | **反例成立（阻塞）** |
| **`P03`**（重放、跨任务记账与流水线消费） | 在单线程 Controller stdin 连续流水线投递 `[racer_B(CK_A), owner_A(CK_A), racer_B_replay(CK_A)]` | 同份检查点二次执行被拦截（第 2、3 条均 `DUPLICATE_CHECKPOINT_REPLAY`），但 `racer_B` 成功抢占 `owner_A` 的 `1,024` ops 算力成果并获 `COMPLETED`（`owner_A` 支付 Slice 1 CPU 却遭拒，形成跨任务成本/成果错配） | **跨任务劫持成立** |
| **`P04`**（数学正确但来源未授权） | 构造 `state_x = LCG(101, 2048)` 且 FNV-1a 合法的检查点，分别测试 `tag=0`、随机伪造 tag、移植其他合法检查点 tag | `3/3` 全部拒绝为 `UNTRUSTED_CHECKPOINT_PROVENANCE`，`worker_spawned = False` | **防御有效（单会话外部伪造）** |
| **`P05a`/`P05b`**（跨 Worker vs 跨 Controller 边界） | `P05a`：同 Controller 内 `RETIRE_WORKER` + `WARM_START` 更换 OS 进程后恢复；`P05b`：将 Controller 1 合法检查点提交至新 Controller 2 | `P05a`：`worker_pid 103019 -> 103020`，`COMPLETED` 且 `3,200/3,200` ops 逐位一致（**支持**）；`P05b`：`controller1_pid 103018 -> controller2_pid 103021`，拒为 `UNTRUSTED_CHECKPOINT_PROVENANCE`（因 CSPRNG `session_key` 与内存 `ckpt_registry` 仅限单会话，**明确登记为不支持能力边界，不计为跨 Worker 失败**） | **边界清晰锁定** |
| **`P06a`/`P06b`**（消费后执行失败与账本一致性） | `P06a`：合法恢复片在并发 watchdog 下触发 `WATCHDOG_WALL_LIMIT` 硬终止（无替代检查点）后重试原检查点；`P06b`：静态审计 `L1434` 与 `L1459-1467` | `P06a`：`OS_HARD_KILLED` 后重试被永久拒绝（`DUPLICATE_CHECKPOINT_REPLAY`，检查点无进展永久烧毁），但该路径账本守恒（`3/3` vouchers、`COMPLETE`、未归属 `3,326 ns`）；`P06b` 证实 `consumed = true` 在 **`L1434` 早于 `spawn_worker()`（`L1459`）执行**，当 `BLOCKED_SPAWN_FAILED` 发生时**既不回滚 `consumed`，也未调用 `record_delivery_voucher()`** | **存在原子性与漏凭证缺陷** |

#### `R3-V2-AUD-01` 六项独立分报告
1. **数学状态正确性**：**PASS**（`omega_lcg_fast_forward_verify` + FNV-1a 拦截全部单任务内状态/进度篡改）。
2. **来源登记有效性**：**PARTIAL**（单会话内可拦截外部伪造 `P04`，但不提供任务归属绑定与签发唯一性）。
3. **独立任务身份绑定**：**FAIL**（`P01a`/`P01b`/`P02a`/`P03`：协议、结构体与校验函数均无 `task_id`/`chain_id`，`issued_by_episode` 为死字段）。
4. **签发实例唯一性**：**FAIL**（`P02a`/`P02b`：无单调 `issuance_id`/nonce，完全依赖 `reported_cum_cpu_ns` 偶然计时抖动，同值即碰撞并锁死未消费条目）。
5. **防重放能力**：**PARTIAL**（单线程顺序处理下可防同一检查点被二次执行，但无法防止跨任务抢占劫持 `P03` 与碰撞误伤 `P02b`）。
6. **失败后的恢复语义**：**PARTIAL_WITH_DEFECT**（硬终止烧毁后不可重试但账本守恒；`BLOCKED_SPAWN_FAILED` 路径同时丢失检查点与交付凭证）。

---

### 3.3 T02：`R3-V2-AUD-02` — `reported_cum_cpu_ns` 真实语义审计

- **代码捕获点**：`omega_native_runner_v2.c:L1721-1735` 在 `register_issued_checkpoint()`、`hex_encode()`、可选 `.ckpt` 落盘、JSON `snprintf` 与 `stdout write()` **之前**捕获 `new_audited_cum`，因此其严格低于完整累计生产 CPU。
- **实测差额**：
  - A03 实时 3 片链：`aud02_s1` 差 `71,017 ns`（外账 `150,882` vs 检查点 `79,865`）；`aud02_s2` 差 `98,964 ns`（外账 `223,355` vs 检查点 `124,391`）。
  - T03 对 A02 历史 9 份检查点全量复算：外账累计 `full_production_cpu_ns` 减去 `reported_cum_cpu_ns` 差额为 **`90,562 – 491,688 ns`**，且 9/9 严格单调递增、无回退。
- **语义裁决（不构成正确性缺陷，属已锁定字段边界）**：静态与动态均确认运行期**从未**将 `reported_cum_cpu_ns` 用于预算授权（`max_cpu_ns`）、watchdog 触发或有效工作量核算，且外部 `DeliveryVoucher + events` 账本可 100% 精确补足差额（无重复记账、无漏记）。

---

### 3.4 T02：`R3-V2-AUD-03` — CPU 与墙钟七维计量边界分离

A03 实时 5 场景分离实测（`data/phase_a_t01_t02_results.json#T02_R3_V2_AUD_03_metering_boundaries`，时钟分辨率 `CLOCK_MONOTONIC=1 ns`、`CLOCK_PROCESS_CPUTIME_ID=1 ns`、`cgroup cpu.stat=1,000 ns`、`wait4=1,000 ns`，观察器 IPC 污染 **`0` 次**）：

| 场景 | (1) Controller 内部完整墙钟 | (2) 调用方端到端墙钟（含 IPC+JSON） | 墙钟差 `(2)-(1)` | (3) Worker CPU (runner / 独立 cg / 独立 clk) | (4) Controller 生产 CPU (runner / 独立 clk / 差额) | (5) 调用方驱动 CPU | (7) 专属生命周期总 CPU |
|---|---:|---:|---:|---:|---:|---:|---:|
| `warm_N0_short` | `74,838 ns` | `141,115 ns` | `+66,277 ns` | `27,000 / 28,000 / 28,136` | `53,544 / 57,123 / +3,579` | `47,989 ns` | `0` |
| `warm_N1_short` | `62,017 ns` | `114,490 ns` | `+52,473 ns` | `25,000 / 25,000 / 25,184` | `38,126 / 38,295 / +169` | `37,899 ns` | `0` |
| `warm_N1_paused` | `1,763,915 ns` | `1,843,787 ns` | `+79,872 ns` | `1,544,000 / 1,545,000 / 1,544,755` | `95,504 / 96,652 / +1,148` | `56,824 ns` | `0` |
| `admission_rejected` | `13,511 ns` | `83,099 ns` | `+69,588 ns` | `0 / null / null` | `18,666 / — / —` | `43,450 ns` | `0` |
| `cold_N1_short` | `93,400 ns` | `872,437 ns` | `+779,037 ns` | `19,000 / null / null` | `71,088 / 524,532 / +1,111*` | `55,000 ns` | `636,690 ns`（父 `452,333`） |

> `*` `cold_N1_short` 中独立 Controller 时钟差 `524,532 ns` 包含 `452,333 ns` 专属 spawn+retire 父进程 CPU；扣除后单次 Controller 差额仅 **`+1,111 ns`**。
> 会话汇总：(5) 调用方驱动总 CPU `384,865 ns`；(6) 纯科研观察器总 CPU `220,409 ns` / 墙钟 `242,270 ns`（20 次只读系统调用，0 次 IPC）；(7) 共享池生命周期 `503,499 ns` + `runtime_init 956,272 ns` + 非任务命令 `79,330 ns`；Controller 进程树 `wait4 = 4,080,000 ns` vs 账本总计 `4,067,719 ns`，未归属差额 **`12,281 ns`**，残余 cgroup **`0`**。

---

### 3.5 T03：独立数据复算（31 条历史记录）与理论模型审查

A03 独立编写 Python Oracle 与统计复算器（`src/run_phase_a_t03_audit.py`，零复用 A02 汇总代码），直接从 Git blob 重算 `formal_v01_v05_raw.jsonl`、`formal_v01_v05_session_lifecycle.json` 与 `R3-01` `formal_e01_e08_raw.jsonl`：

1. **历史核心计数 100% 复核**：
   - `31/31` 记录凭证与 `LIFECYCLE_SUMMARY` 逐字段一致；`18/18` 完成输出与 A03 独立 LCG Oracle 逐位匹配；`9/9` 检查点 64 B 解码 + FNV-1a + LCG 数学验证通过；`17/17` 热态 N1 片段满足 `+200 us` CPU / `+500 us` 墙钟容差（含独立观察器上界 `+2 us` 量化误差检查亦 `17/17`）；`V02` 非合作 `N0` 最终资源控制 **`0/4`**（超限 `+371,560` 至 `+3,816,864 ns`）；`11/11` Worker 生命周期守恒（`max |cg + precg - wait4| = 1,149 ns`）。
   - **精确复现 `90,010 ns`（`0.1237%`）会话未归属差额**：`wait4 (72,758,000) - full_accounted_tree (72,667,990) = 90,010 ns`，拆解为汇总打印前 Controller 未归属 `86,255 ns` + 汇总后 `QUIT` 退出残余 `3,755 ns`。
   - **揭示 A02 `live_controller_clock_max_abs_diff_ns = 475,408 ns` 真实成因**：27 条非 `V05` 任务 Controller 时钟差中位数仅 `1,381 ns`（范围 `-3,076..24,364 ns`）；4 条 `V05` 冷启动任务因独立时钟窗口覆盖了 `370,194–471,895 ns` 专属 spawn+retire 父进程 CPU，导致与仅含生产 CPU 口径对比出现 `373,425–475,408 ns` 假差额，补入专属生命周期父 CPU 后全部收敛至 **`1,990–3,513 ns`**！
2. **四条恢复链双口径公平比较**（修复 A02 将“已摊销链成本”除以“未摊销 N0 成本”的不对称分母问题）：

| 恢复链 | 片段数 | 仅片段+专属生命周期 CPU | 完整摊销链 CPU（含 `344.30 us/片`） | N0 未摊销参考 CPU | N0 公平单任务摊销 CPU | 专属比（同口径未摊销） | A02 原报比（不对称） | **A03 公平同口径比（双方均摊销）** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `CHAIN_2ms_s101` | 5 | `8,501,492 ns` | `10,223,011 ns` | `6,264,405 ns` | `6,608,709 ns` | `1.3571x` | `1.6319x` | **`1.5469x`** |
| `CHAIN_2ms_s102`* | 4 | `8,127,029 ns` | `9,504,244 ns` | `6,943,303 ns` | `7,287,607 ns` | `1.1705x` | `1.3688x` | **`1.3042x`** |
| `CHAIN_4ms_s101` | 2 | `7,018,270 ns` | `7,706,878 ns` | `6,264,405 ns` | `6,608,709 ns` | `1.1203x` | `1.2303x` | **`1.1662x`** |
| `CHAIN_4ms_s102`* | 2 | `7,415,961 ns` | `8,104,569 ns` | `6,943,303 ns` | `7,287,607 ns` | `1.0681x` | `1.1672x` | **`1.1121x`** |

> `*` 含跨 OS 进程 Worker 切换专属成本（`CHAIN_2ms_s102`: `946,959 ns`；`CHAIN_4ms_s102`: `789,835 ns`）。所有 4 条历史链在全部口径下均 `<= 4.0x` 工程筛选阈值（注意：4 倍是候选可行性筛选线，不是正式 G4 门禁，且仅属历史 A02 样本，不替代被阻断的 Phase B 独立实验）。

3. **直接重审 `R3-01` 62 条原始记录与 `t04_r3_historical_erratum.json`**：100% 独立吻合——共 `8` 条硬终止（`E03: 3, E04: 3, E05: 2`），触发后追加 CPU 最小值确为 `247,802 ns`（`E05_G2_3_fork_escape_setsid_bclass`，而非旧报告误引的 `261,793 ns`），最大值 `308,495 ns`（`E03_N0_s103`），触发期 `7/8` 在 `200 us` 内，最终资源超限 **`0/8`**（`+302,917` 至 `+1,220,431 ns`）。
4. **数学资源模型审查（`H >= S(H) - eps`, `H >= 0`, `B - H - M_fixed(H) > 0`）**：
   - `H = 500,000 ns >= 0` 成立；`B - H - max(M_fixed)` 在 `2 ms` 档为 `1,047,803 ns > 0`，`4 ms` 档为 `3,227,548 ns > 0`。
   - **关键模型修正发现**：Worker 协作检查（`L494-496`）仅读取 `worker_self_cpu`，未计入 Controller 监控与交付 CPU；因此合并口径下真实约束为 **`H >= S_worker(H) + M_fixed_ctrl(H) - eps`**。在 `V02_2ms_N1_s102` 上，超过 `B - H (1.5 ms)` 的总超额达 `591,197 ns`（相对 `H + eps = 700,000 ns` 仅余 **`108.8 us`** 经验裕度！）。
   - **明确适用条件**：`max_ops_per_slice` 与 `check_stride` 仅对**逻辑操作数**给出确定性上界；单步 `32,768` ops 对应的 CPU 纳秒（本机约 `32.1–35.6 us`）完全依赖主频、调度与宿主噪声，因此有限样本（17/17）通过**绝不等价于可证明的硬实时 WCET 保证**。

---

## 4. Phase A 准入门禁独立裁决与最小修复要求

| 准入条件 | 裁决 | 决定性依据 |
|---|---|---|
| 1. 影响正确性与计量有效性的确定性测试通过 | **PASS** | `T01.1` R3-A 全过、`T01.2` R3-V2 隔离测试 + A03 独立 Oracle/op 限额/非消除审计全过 |
| 2. 不存在错误状态被接受并计为正确成果的反例 | **PASS** | 单任务内数学状态篡改与未授权来源（`CE1/CE2/P04`）`100%` 拦截（跨任务状态误归属归入条件 3） |
| **3. 不存在影响受测任务的错误身份授权、重复记账或来源混淆** | **FAIL（阻断）** | **`P01a` 在 `--formal-mode 1` 下直接实证正式矩阵同种并行链（`CHAIN_2ms_s101` vs `CHAIN_4ms_s101`）检查点可静默互换并锁死合法所有者；`P01b`/`P03` 实证跨任务工作量劫持；`P02a`/`P02b` 实证零签发唯一性与首项匹配碰撞锁死未消费条目；`P06b` 实证 `BLOCKED_SPAWN_FAILED` 未回滚 `consumed` 且漏记凭证** |
| 4. 完整 CPU 及墙钟计量具有可信且可审计的边界 | **PASS** | `AUD-02` 差额可由外账精确闭环且无误用；`AUD-03` 七维边界分离、`wait4` 差 `12,281 ns` |
| 5. 独立观察工具具备必要分辨率且无生产计量污染 | **PASS** | 1 ns / 1 us 真实分辨率，观察器 IPC 污染 `0` 次 |
| 6. 受测执行范围及不支持能力明确锁定 | **PASS** | `P05b` 跨 Controller、`RLIMIT_AS` 单进程虚存语义、无 `cpuset`、WSL2 单平台均已锁定 |

**准入决定**：**未通过 Phase A 准入门禁，立即停止 Phase B 正式计时矩阵（`0/61` 未运行）**。

### 给 A02 的最小修复要求（不代修源码，由 GPT 与用户决策后续）
1. **`REQ-1`（协议与结构体的显式逻辑任务身份绑定）**：在 `RUN` 命令、`OmegaCheckpointV2/V3` 受认证字段及 `ProvenanceEntry` 中引入不可变逻辑 `task_id`（或 `chain_id` 哈希/规范标识），纳入 `provenance_tag` 计算；在 `verify_and_find_provenance()` 强制校验 `pe->task_id == req_task_id`，不匹配返回明确错误码 `CHECKPOINT_TASK_IDENTITY_MISMATCH`。
2. **`REQ-2`（单调递增签发实例唯一标识）**：在受认证检查点载荷与 `ProvenanceEntry` 中增加由 Controller 单调分配的 `uint64_t issuance_id`（及可选 CSPRNG nonce）并在计算 `provenance_tag` 之前写入，彻底消除对 `reported_cum_cpu_ns` 偶然计时抖动的依赖。
3. **`REQ-3`（修复注册表首项匹配短路漏洞）**：`verify_and_find_provenance()` 按唯一键 `(issuance_id, task_id, provenance_tag)` 精确索引并校验单调唯一不变量，杜绝两条合法签发共享单次消费状态或互相锁死。
4. **`REQ-4`（`consumed` 原子性与 `BLOCKED_SPAWN_FAILED` 凭证补齐）**：将 `consumed = true` 提交移至 `spawn_worker()` 成功之后（或在 `BLOCKED_SPAWN_FAILED` 时显式回滚 `consumed = false`），并在 `BLOCKED_SPAWN_FAILED` 路径调用 `record_delivery_voucher()` 保证凭证账本无遗漏；同时在协议中明确定义执行中硬终止的消费语义（不可重试烧毁 vs 进展提交）。
5. **`REQ-5`（准入复验门槛）**：A02 提交新候选后，A03 须重跑 `P01a/P01b/P02a/P02b/P03/P04/P05a/P05b/P06a/P06b` 全部闭环，方可解禁 Phase B 61 次正式计时矩阵。

---

## 5. HC1/HC2 与 G4 科研边界分析

保持历史 `HC1/HC2` 协议冲突 **`OPEN`**、`G4 = FAIL`、`PLATFORM_GENERALIZATION = BLOCKED`：

1. **受约束计算与非合作计算必须采用不同控制机制**：`R3-01`（`0/8` 硬终止最终超限 `302.9–1,220.4 us`，仅触发后清理即消耗 `247.8–308.5 us`）与 `R3-V2`（`V02 N0 0/4`，超限 `371.6–3,816.9 us`）共同证明，在 `watchdog_headroom_ms = 0.0` 下，被动 OS 硬终止在物理与内核调度层面无法满足 `<= +200 us` 最终 CPU 容差。紧预算控制必须依赖受约束协作机制（`N1` 预留 `H` + 有限步长），而非合作/不可信代码只能适用独立 OS 容器化与更高清理余量的隔离包络，不可混用同一门禁契约。
2. **当前候选 `30b3e18b` 尚不可作为独立研究计量基线**：虽然其 OS 计量守恒（`0.1237%`）、无观察器 IPC 污染与解析器严密性具备良好工程基础，但在 `REQ-1..REQ-4` 闭环并通过 A03 Phase A/B 独立验收前，其多任务状态隔离与失败路径账本原子性尚未达标。
3. **原正式 G4 门禁仍存在的未解决缺陷**：(a) `R3-V2` 任务身份/签发唯一性/spawn 失败原子性缺陷；(b) `HC1/HC2` 正式协议与受约束计算语义冲突未裁决；(c) A03 Phase B 61 次独立计时验证未执行；(d) 原生裸机 Linux 与 `cpuset` 硬件核隔离未验证（`PLATFORM_GENERALIZATION = BLOCKED`）；(e) `RLIMIT_AS = 384 MiB` 仅为单进程虚拟地址空间上限而非进程树 RSS/物理内存硬限；(f) `S(H)` 仍为经验值（2 ms 档仅余 `108.8 us` 裕度），非可证明硬实时界。
4. **下一步是否可研究 M3 机制及最小前置条件**：**不批准 M3 进入正式冻结盲测**（`M3 LM-EGBS` 维持 `RESEARCH CANDIDATE`）。开展任何基于原生运行时的 M3 研究的最小前置条件为：(1) A02 关闭 `REQ-1..REQ-4`；(2) A03 Phase A 6/6 准入复验通过；(3) A03 Phase B 61 次计时矩阵独立验收完成；(4) GPT 与用户就 `HC1/HC2` 边界作出治理裁决。

---

## 6. 17 项独立科研维度裁决总表

| # | 科研维度 | 状态 | 实际分母 / 核心证据 | 适用边界与限制 |
|---|---|---|---|---|
| 1 | `DETERMINISTIC_CORRECTNESS` | **`PARTIAL`** | R3-A `37/37 + 6/6 + 7/7 + D02–D04(43) + 7/7` PASS；R3-V2 T01.2 PASS，但 `R3-V2-AUD-01` `P01a/b, P02a/b, P03, P06b` FAIL | R3-A 已闭环；R3-V2 存在阻断性多任务身份与原子性缺陷 |
| 2 | `NATIVE_PARAMETER_VALIDITY` | **`PASS`** | `26/26` 非法参数 + `2/2` 合法零值 + CLI `--formal-mode -1` + `4/4` A03 额外解析边界 | 仅覆盖现有 16 字段 `RUN` 协议语法/值域，不含缺失的 `task_id` |
| 3 | `CHECKPOINT_SEMANTIC_VALIDITY` | **`PASS`** | `10/10` 篡改/非法版本反例拒绝 + `9/9` 历史检查点经 A03 独立 Oracle 验证 + `objdump` 非消除 | 仅保证单任务内 LCG-v1 数学状态一致，不等价于任务归属隔离 |
| 4 | `CHECKPOINT_TASK_ISOLATION` | **`FAIL`** | `0/4` 防御成功（`P01a` 正式矩阵互换、`P01b` 窃取、`P02a` 交叉消费、`P03` 流水线劫持均静默通过） | 直接破坏正式矩阵并行链状态归属；根因为无 `task_id` 且 `issued_by_episode` 只写不读 |
| 5 | `CHECKPOINT_PROVENANCE` | **`FAIL`** | `P04` 外部伪造 `3/3` 拦截；`P02a` 仅靠计时抖动区分；`P02b` 碰撞锁死未消费条目 `1/1`；`P01a/b` 任务绑定 `0/2` | 单会话标签能防外部伪造，但缺乏签发唯一性 nonce 与任务所有权绑定 |
| 6 | `CHECKPOINT_RESUMABILITY` | **`PARTIAL`** | `P05a` 跨 Worker `1/1` PASS (`PID 103019->103020`)；`P05b` 跨 Controller 明确不支持；`P06a` 硬终止永久烧毁；`P06b` spawn 失败无回滚 | 同 Controller 正常路径可跨进程恢复；跨 Controller 不支持；失败路径无回滚 |
| 7 | `OS_ACCOUNTING` | **`PASS`** | T03 历史 `23/23` 实时 cgroup 差 `0–7 us`、`27/27` 非冷启动 Controller 差中位 `1.38 us`、`4/4` 冷启动补父 LC 后差 `1.99–3.51 us`、`11/11` `wait4` 差 `<=1.15 us`；`AUD-03` 实测 `5/5` | 仅限 WSL2 Phase A 实测与历史复算；Phase B 计时实验未运行 |
| 8 | `LEDGER_COMPLETENESS` | **`PARTIAL`** | 历史 `31/31` 凭证、`90,010 ns` (`0.1237%`) 差额、`AUD-03` `12,281 ns` 差额、`9/9` `AUD-02` 差额闭环；但 `P06b` `BLOCKED_SPAWN_FAILED` 漏记 `DeliveryVoucher`，且 `512` 上限静默截断 | 正常与 watchdog 终止路径守恒；spawn 失败与超长会话存在账本缺口 |
| 9 | `FULL_LIFECYCLE_COST` | **`PARTIAL`** | `AUD-03` 七维实测 + T03 `V05` `4/4` Worker 冷启动（`690.7–1,070.7 us` CPU）；Phase B `I05` 未运行 | Worker 冷启动不含 Controller 启动与 D-Bus 初始化（`2.87 ms` CPU / `21.51 ms` 墙钟）；调用方驱动与 IPC 墙钟差居于外部 |
| 10 | `CHAIN_TOTAL_COST` | **`PARTIAL`** | T03 历史 `4/4` 链：专属 `1.0681–1.3571x`、A02 不对称 `1.1672–1.6319x`、A03 公平同口径 `1.1121–1.5469x`（均 `<=4x`）；Phase B `I02/I03` 6 链未运行 | `4x` 仅作可行性筛选非正式 G4；多任务链成本归属受 `P01a/P03` 身份缺陷破坏 |
| 11 | `BOUNDED_OPERATION_ENFORCEMENT` | **`PASS`** | T01.2 A03 实测 `--formal-mode 1` `max_ops=1024` 精确 `[1024,1024,1024,128]=3200` + `declared!=max` 拒绝 + `objdump` 非消除 | 仅在 `N1` 协作 LCG-v1 下确定性约束操作次数，不约束物理 CPU 时间 |
| 12 | `LIVE_CONTROL` | **`PARTIAL`** | 历史 `17/17` 热态 N1 协作暂停 + `7/8` R3-01 / `2/4` R3-V2 N0 触发 `<=200 us` + `P06a` 并发硬终止；Phase B 未运行 | 细步长 N1 可协作暂停；`pin_cpu=True` 配大步长（`1,048,576`）时单核调度量子可延迟 watchdog |
| 13 | `FINAL_RESOURCE_CONTROL` | **`FAIL`** | T03 历史 `V02 N0` 非合作压力任务 **`0/4`**（超限 `+371.6–3,816.9 us`）；`R3-01` 硬终止 **`0/8`**（`+302.9–1,220.4 us`）；Phase B 未运行 | 非合作任务硬终止清理开销结构性超出 `+200 us`；N1 不可推广至任意/非合作任务 |
| 14 | `PRODUCTION_BUDGET` | **`NOT_RUN`** | Phase B `0/61` 提交（被 Phase A 准入门禁停止）；历史复算仅表明 A02 `17/17` 热态 N1 达标（2 ms 最小裕度 `108.8 us`）、N0 `0/4` | 严格不以 A02 历史数据替代 A03 独立 Phase B 验收 |
| 15 | `USEFUL_WORK_EFFICIENCY` | **`NOT_RUN`** | Phase B `0/6` 链未运行；历史 `4/4` 链确为真实 `6.4M` 迭代计算，但 `P01b/P03` 证明缺任务身份可引发跨任务成果窃取 | 需修复身份隔离并完成 Phase B 后方可独立裁决 |
| 16 | `THEORETICAL_BOUND_VALIDITY` | **`PARTIAL`** | 3 条不等式实证核查：合并口径实际需 `H >= S_worker(H) + M_fixed_ctrl(H) - eps`，2 ms 仅余 `108.8 us` 经验裕度 | 操作数界为确定性，但 `S(H)` 纳秒映射依赖宿主，绝非硬实时 WCET 证明 |
| 17 | `PLATFORM_GENERALIZATION` | **`BLOCKED`** | `0/1` 裸机原生 Linux 宿主（仅测试 WSL2 `6.18.58.1` 且无 `cpuset` 委派） | 未获原生 Linux 授权，不得将 WSL2 表现归因或外推至裸机 Linux |

---

## 7. 交付清单与不可变性声明

- **唯一新增目录**：`rounds/gen21-r3/validation/g4_r3_a03_01/`（含 `DEPENDENCY_LOCK.json`、`PREREGISTRATION.md`、`REPORT.md`、`src/`、`data/`、`logs/`、`SHA256SUMS`）。
- **提交顺序**：Commit 1（依赖锁、预注册与独立验证矩阵 `9b25761`）→ Commit 2（Phase A 原始证据与准入停机裁决 `5063b3c`）→ Commit 3（最终 `REPORT.md`、`g4_r3_final_verdict.json` 与 `SHA256SUMS`；原第 3 步 Phase B 锁定与正式计时严格因 Phase A 门禁未通过而跳过）。
- **零越界修改**：未触碰 `main`、A02 源码、`GATE_MATRIX.md`、历史 A03 证据（`3d487b17`）及 Stage-1 冻结盲测（`55dd9ad`）。
