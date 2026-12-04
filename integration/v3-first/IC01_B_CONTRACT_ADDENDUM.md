# PROJECT Ω / Gen-21-R3-IC01-B — 方案 C 非盲双轨计量验证补充契约 (`IC01_B_CONTRACT_ADDENDUM.md`)

- **管理编号与性质**：`Gen-21-R3-IC01-B` ｜ 补充契约版本 `omega_ic01_b_option_c_addendum_v1.0`
- **批准依据**：用户已正式批准 **方案 C**（保留原冻结协议 `55dd9ad...` 与原 `IC01` v1.0 `BLOCKED` 阻塞事实零字节不变，增量发布非盲双轨计量验证补充契约与双步提交因果锁）。
- **严格边界声明**：本补充契约 **不是 `Gen-22`**、**不是 `G4` 放行**、**不是 `A02 +1` 定向修复授权**、**不是 `A/B/C/D` 正式盲测授权**。
- **现行治理与门禁口径**：用户保留最终研发与产品决策权；**GPT** 负责独立科研审核与门禁管理；**Gemini** 负责执行提示词独立核实；**Antigravity** 负责工程执行。
- **发布窗口**：`A06`（仅维护契约与机器可读依赖锁；不编写 `A03` 适配代码、不改 `A02`/`A03` 源码、不运行计时实验、不占用重负载排他锁）。

---

## 0. 历史事实不可篡改声明与锁定锚点

1. **原 `IC01` v1.0 契约严格零字节不变**：[`IC01_INTERFACE_CONTRACT.md`](IC01_INTERFACE_CONTRACT.md)（锁定于 `5ee825a8e964ed4b438495e6d2d0f7d9594f63af`，SHA256 `b5e15dee7260020442caea0dcb60e1e1b4c5385c06841598eb8b6e94547b7f7e`）及其 **`BLOCKED`** 状态与已登记的 `HC1`、`HC2` 硬性语义冲突作为永久历史审计事实完整保留，**绝不宣称原语义冲突已自动消失**。
2. **关联锁定提交锚点**：
   - `main` 执行基线：`ce279d2560811275d3dceede29020d95a53fccff`
   - `A06` 起始 HEAD：`5ee825a8e964ed4b438495e6d2d0f7d9594f63af`
   - `A02` 冻结生产计量：`eb5bf8b16d286205b0780a2752bdd71b647ca364`（`rounds/gen21-r3/metering/src/resource_meter_r3.py`，维持 `WAIT_FOR_A03`，`extra_repair_quota_approved = false`）
   - `A03` 起始 HEAD / 冻结协议锚点：`b42cc3cb2c4e97e266965e1ae7229c3710daf7f6` / `55dd9adbd71fe36fa02d444ad22b7577d60adb0c`（4 项冻结文件 blob 指纹 100% 锁定零改动）
   - `PAUSED_READONLY` 窗口：`A01` `a0622302327d5a0b1a807554ff4d9e032c838bdd`（候选 E 已撤回）、`A04` `e38dfcbe48e7edb36e8de497900fd8751f248ca9`、`A05` `e986c67268ee62e1ea1143fc205fdc3fee3c7051`。

---

## 1. 轨一契约（`ORIGINAL_M1_M10` — 原冻结探针零篡改实跑）

### 1.1 授权范围与执行条件
在 `A03` 完成安全运行确认与只读无损 API 适配层编写（严格遵循 `IC01` v1.0 第 1–3 节：符号映射、精确整数纳秒无损转换 `float64 ms = ns / 1_000_000.0`、二进制 `384 MiB = 402,653,184 B`、`64 B` UTF-8、三元组→二元组及侧车保留、完整异常/强杀映射、`watchdog_headroom_ms = 0.0`、`1×` 单次执行、零 `RUSAGE_CHILDREN` 双计）后，授权 `A03` 持锁 `/tmp/omega_v3_shared/heavy_bench.lock` 在 ext4 `/tmp/omega_v3_scratch/A03/` 上对原冻结 `55dd9ad:rounds/gen21-r3/validation/src/audit_a02_metering.py` 全部 `M1–M10` 探针与原始断言**完整执行 1 次**，逐项如实记录 `PASS / FAIL / BLOCKED` 与完整原始观测数据。

### 1.2 轨一刚性禁止项（违反任一条立即判 `ADAPTER_DEFECT` 并作废该次运行）

| 序号 | 刚性禁止项 | 对应防线与校验依据 |
| :---: | :--- | :--- |
| 1 | **严禁关闭或绕过 A02 生产 CPU 守卫（watchdog）** | 必须将原始 `budget.max_cpu_ms` 无损透传至 `SubprocessIsolatedRunner.run_callable`（禁止置 `None` 或放大 `watchdog_headroom_ms`）。 |
| 2 | **严禁隐匿 `parent_monitor_cpu_ns`** | 子进程路径下 `ext_cpu_ms` 必须采用真实合计口径 `combined_cpu_ns / 1_000_000.0`（`parent_cpu + child_cpu`），并在 `raw_result` 同步公开 `child_cpu_ms` 与 `parent_monitor_cpu_ms`，严禁二次叠加 `RUSAGE_CHILDREN`。 |
| 3 | **严禁适配层代执行进程清理（`M4`）** | 进程组与逃逸孙进程清理（`setsid`/`PR_SET_CHILD_SUBREAPER`/`killpg`/`wait4`）必须 100% 由 `A02` 生产模块完成，适配层严禁调用 `os.kill`/`os.killpg`。 |
| 4 | **严禁适配层代为截断输出（`M8`）** | 必须保持 `enforce_output_cap=False`，严禁裁剪超长输出掩盖 `output_byte_overrun`。 |
| 5 | **严禁填充默认 `0 / 0.0 / False / ""` 掩盖缺字段** | 任一必填字段缺失、类型不符、`cpu_is_estimated == True` 或账本不守恒必须 Fail-Closed 触发 `FAIL / BLOCKED`。 |
| 6 | **严禁适配层手算重聚替代 A02 生产 `FullPopulationLedger`（`M1`）** | `M1` 全局汇总与分类行必须 100% 取自 `A02` `evaluate_suite_full_population` 产出的 `FullPopulationLedger` 及 `assert_conservation()`，第 3 元 `ledger` 须保留于侧车日志。 |
| 7 | **严禁选择性跳过、删改探针或模拟结果** | 必须完整运行 `M1–M10` 全部 10 项原断言；若存在无法安全无损执行的硬阻塞，必须原样保留 `BLOCKED` 状态与根因日志，禁止伪造或模拟结果。 |

---

## 2. 轨二契约（`SUPPLEMENT_S1_S4` — 面向 `HC1–HC4` 的独立非盲预注册验证）

### 2.1 授权路径与认识论定界
授权 `A03` 在独立子目录 **`rounds/gen21-r3/validation/ic01_b/`** 下编写独立非盲补充预注册协议 `PRE_REGISTRATION_SUPPLEMENT.md` 与受控合成验证脚本（**绝不修改 `55dd9ad...` 四项冻结文件，绝不触碰任何盲测题目或盲测种子标签**），面向 `HC1–HC4` 执行受控合成对照与独立 OS 真值核验：

| 补充探针 | 对应风险项 | 认识论定界（严禁预设结论） | 受控验证目标（具体断言与阈值由 `A03` 在实验前预注册锁定） |
| :---: | :---: | :--- | :--- |
| **`S1`** | **`HC1`** | **`IC01` v1.0 已确认规范冲突** | 在不关闭 `A02` 生产 CPU 守卫前提下，使用与实时 CPU 守卫语义相容的受控合成载荷（纯自旋 / 纯休眠 / 半休眠半自旋及跨 CPU 预算阶梯）对照独立外层 OS 真值，检验 `A02` 实时 CPU 抢占与 `wait4` 真实核态 CPU 计量的真实性与单调性。 |
| **`S2`** | **`HC2`** | **`IC01` v1.0 已确认规范冲突** | 在休眠强杀与混合等待载荷下，独立定量分解 `child/tree`（`wait4`）、`parent_monitor`（父进程 `/proc` 轮询）与 `combined` 三项真实纳秒消耗，对照独立外层 OS 真值核验父监控开销的客观量级与反掩盖守恒性。 |
| **`S3`** | **`HC3`** | **待实证检验风险假设（不预设结论）** | 检验多代子孙进程（含已完成孙进程、强杀时活跃自旋孙进程及 `setsid()` 逃逸后代）的累计 `wait4` 计量真实性、零孤儿残留与连续多 episode 隔离无 `RUSAGE_CHILDREN` 串扰。 |
| **`S4`** | **`HC4`** | **待实证检验风险假设（不预设结论）** | 检验紧预算（`2 / 4 ms`）与标准预算下 fork/teardown 及 `SIGKILL` 物理下界、CPU/wall 边界竞态、全样本零遗漏守恒账本（含 `B7`/异常/强杀）及学习/校准摊销项（`aggregate_records`）的跨模式一致性。 |

> [!IMPORTANT]
> **认识论约束**：`HC1`、`HC2` 为 `IC01` v1.0 基于源码与同机实测日志已确认的规范冲突项；`HC3`、`HC4` 仅登记为**待实证检验风险假设**，在 `A03` 实测前**不预设 `PASS` 或 `FAIL` 结论**。

### 2.2 三类概念严格分离（`A03` 报告必须分栏独立呈现，严禁混淆）

1. **（a）计量真实性（Metering Truthfulness）**：
   - 衡量 `A02` 报告的 CPU / wall / RSS / 输出字节 / 孤儿清理状态与**独立外层 OS 真值**的一致性。
   - **明确允许外层隔离观察器**：授权 `A03` 使用独立外层 `PR_SET_CHILD_SUBREAPER` 观察进程包裹被测调用，以无损捕获被测子进程树及任何逃逸孤儿的真实 OS `rusage` 与 PID 存活状态；该观察器位于被测进程之外，**严禁改动被测进程内部 `A02` 运行语义或参数**。
2. **（b）诊断对照设置（Diagnostic Control Settings）**：
   - 仅用于非盲诊断分离 CPU 触发 vs wall 触发机制，或验证多代进程累计 `wait4` 计量的受控合成预算设置（例如使 `max_cpu_ms` 与 `max_wall_ms` 分别成为主导触发边界的诊断配对）。
   - **严格限制**：诊断对照设置**严禁关闭 `A02` 生产 CPU 守卫**，且**绝不可用于 `T1` 达标宣称、Pareto 对比或任何架构能力结论**。
3. **（c）生产资源控制合格性（Production Resource-Control Compliance）**：
   - 原协议正式参数严格保持不变：CPU 预算 `2.0 / 4.0 / 8.0 / 12.0 / 20.0 ms`、CPU 容差 `0.20 ms`、wall 容差 `0.50 ms`、虚拟内存上限 `384 MiB (402,653,184 B)`、输出上限 `64 B`。
   - **零豁免记录**：任何在正式预算下超出容差的样本（含不可辨识、拒识、异常、强杀、以及由物理截断下界或父监控开销引起的超限）必须如实计入 `RESOURCE_CONTROL` 控制超限，绝不以“平台限制”或“轨二通过”抵消。

### 2.3 全量计量要素强制保留清单
轨一与轨二的全部原始逐例数据（JSONL/CSV）与汇总必须无损保留：
- 精确整数纳秒 `int ns`：`measured_cpu_ns`（`direct_child_cpu_ns` + `descendants_cpu_ns`）、`parent_monitor_cpu_ns`、`combined_cpu_ns`、`measured_wall_ns`、`cpu_overrun_ns`、`wall_overrun_ns`、`termination_latency_ns`；
- 真实 OS 计量来源字段：`cpu_measurement_source` 与 `cpu_is_estimated == False`（若为 `True` 立即判失败）；
- 学习/校准摊销项：通过 `A02` `aggregate_records(..., learn_calib_cpu_ms=...)` 保留并核验 `learn_calib_cpu_ms` 与 `amortized_cpu_ms_per_episode`；
- 全部原始超限、异常类型/消息、退出码、终止信号与峰值 RSS 字节记录（零裁剪、零过滤）。

---

## 3. 统一三组状态输出、五类归因枚举与原 `G4` 门禁防替代红线

### 3.1 强制并列三组独立状态输出
`A03` 最终交付（`STATE.md` 与结构化 JSON 汇总）必须显式并列输出以下三组独立状态，**严禁合并为单一总 `PASS`**：

| 状态组键名 | 含义与合法取值 | 说明 |
| :--- | :--- | :--- |
| **`ORIGINAL_M1_M10`** | `PASS` \| `FAIL` \| `BLOCKED`（附 `k/10` 逐项明细） | 轨一：原冻结 `55dd9ad:audit_a02_metering.py` 零篡改实跑结果 |
| **`SUPPLEMENT_S1_S4`** | `PASS` \| `FAIL` \| `BLOCKED`（附 `S1–S4` 逐项明细） | 轨二：`ic01_b/` 独立非盲预注册补充验证结果（含外层 OS 真值对照） |
| **`RESOURCE_CONTROL`** | `PASS` \| `FAIL` \| `PARTIAL` \| `NOT_EVALUATED_BLIND` | 正式生产预算与容差（`2/4/8/12/20ms`, `0.20ms` CPU, `0.50ms` wall, `384 MiB`, `64 B`）下的资源控制客观合格性（本轮仅覆盖非盲回归/合成样本，正式盲测未授权） |

### 3.2 统一五类缺陷/差异归因枚举（允许单探针多标签并存）
对轨一与轨二中出现的任何 `FAIL`、`BLOCKED` 或观测偏差，`A03` 必须且仅可使用以下五类标准枚举标签进行归因（允许并存，并附精确证据行号/数据指标）：
1. **`VALIDATOR_SEMANTIC_CONFLICT`**：原冻结验证器断言假设与锁定生产模块已实现语义之间的客观规范冲突（如 `HC1`）；
2. **`ADAPTER_DEFECT`**：`A03` 兼容适配层实现缺陷（须由 `A03` 自行定位并在记录中公开，不得归咎 `A02`）；
3. **`PRODUCTION_DEFECT`**：排除适配层与验证器语义冲突后确认的 `A02` 生产计量模块真实缺陷（如实测证实不可接受的计量失真或看门狗缺陷）；
4. **`PLATFORM_LIMIT`**：宿主机 Linux 6.18 / WSL2 物理或内核边界限制（如 `fork`/`do_exit` 固定开销、`SIGKILL` 投递下界、`CONFIG_HZ=250` 调度颗粒度）；
5. **`UNRESOLVED`**：当前非盲证据尚不足以唯一归因的未决差异（须明确最小复现与待查项）。

### 3.3 原 `G4` 门禁不可替代红线
1. **原 `G4` 门禁标准不变**：原 `G4` 通过条件仍严格为 **“原 `M1–M10` `10/10 PASS` + 另行授权的正式盲测 `T1` 达标”**。
2. **禁止轨二替代轨一**：**`SUPPLEMENT_S1_S4 == PASS` 绝不自动覆盖、替代或豁免 `ORIGINAL_M1_M10 == FAIL`**，也**绝不自动解锁 `A/B/C/D` 正式盲测**，更**绝不构成 `A02 +1` 定向修复授权**。
3. **规则调整唯一合法路径**：未来如基于本轮双轨实测证据需修订验收规则或授予 `A02` 有限修复额度，必须另案提交 **GPT 独立科研审核** 并获得 **用户显式书面批准**，严禁在本轮自动生效。

---

## 4. `A03` 动态两步提交因果锁（免中途重跑 `A06`）

`A03` 在引用本次 `A06` 新提交完整 SHA（记录于共享协调看板 `A06_IC01B_COMMIT.txt` 及 `DEPENDENCY_STATE.json`）后，须在专属分支 `agy/v3-a03-validation` 严格按先后顺序产生两个独立 Git Commit，由 **GPT** 直接核验 Git 因果提交链（中途无需再次唤醒 `A06`）：

1. **Commit 1 — 预注册锁定提交（`A03_IC01B_PREREG_SHA`）**：
   - **严格前置条件**：在执行任何新增 smoke、轨一运行或轨二计时实验**之前**完成提交。
   - **必含内容**：`rounds/gen21-r3/validation/ic01_b/PRE_REGISTRATION_SUPPLEMENT.md`、只读兼容适配层源码及 `S1–S4` 测试矩阵/脚本。
2. **Commit 2 — 实测结果提交（`A03_IC01B_RESULT_SHA`）**：
   - **严格后置条件**：在 ext4 `/tmp/omega_v3_scratch/A03/` 持锁完成轨一与轨二运行后提交。
   - **必含内容**：完整原始逐例数据、日志、三组并列状态（`ORIGINAL_M1_M10`、`SUPPLEMENT_S1_S4`、`RESOURCE_CONTROL`）、五类归因清单、`STATE.md`、`REPRODUCE.md` 与 `SHA256SUMS`。
   - **因果零篡改硬约束**：`git diff A03_IC01B_PREREG_SHA..A03_IC01B_RESULT_SHA -- rounds/gen21-r3/validation/ic01_b/PRE_REGISTRATION_SUPPLEMENT.md` 以及 `git diff 55dd9adbd71fe36fa02d444ad22b7577d60adb0c..A03_IC01B_RESULT_SHA -- rounds/gen21-r3/validation/PRE_REGISTRATION.md rounds/gen21-r3/validation/src/audit_a02_metering.py rounds/gen21-r3/validation/src/blind_suite_r3.py rounds/gen21-r3/validation/src/analyze_r3_results.py` **均必须为 0 字节改动**。
3. **执行后强制停机**：`A03` 提交并推送 `A03_IC01B_RESULT_SHA` 后立即停止并交 **GPT 审核**，严禁继续启动 `A/B/C/D` 正式盲测；`A02` 始终保持 `WAIT_FOR_A03`（`extra_repair_quota_approved = false`）。
