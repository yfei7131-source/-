# PROJECT Ω / Ω-H Pro｜V3.2-IC02 联合验收与拆分准入最终评审报告 (`IC02_FINAL_REVIEW.md`)

- **任务编号 / 执行窗口**：`V3.2-IC02 MASTER` / `A06`（中央工程集成）
- **审核交付对象**：**GPT 中央独立验收** & **用户最终决策**
- **评审时间（UTC）**：`2026-12-05T08:58:00Z`
- **红线声明**：本轮仅执行静态核验、现有原始数据独立复算与轻量契约一致性审计；未重跑历史 87 条资源实验、未重跑完整开发集或盲测、未重复已过 C++ 测试、未启动 WP03–WP06 或任何硬件制造/采购、未修改其他窗口/`main`/独立服务器仓库 `AI-`。

---

## 1. 四项严格分离裁决（绝不混淆或互相替代）

| 评估维度 | 独立裁决 | 客观依据摘要 |
| :--- | :---: | :--- |
| **一、交付完整性（WP01）** | **`PASS`** | 全部 6 窗口最终 Commit（`A01 7d87fdb`, `A02 64ddfc6`, `A03 c2e3aea`, `A04 9a207cc`, `A05 e6fa285`, `A06 4e6cda4`）与远端 `100%` 精确匹配，`main` (`ce279d2`)、拆分决策 (`56b43e46`) 与 `AI-` (`1e325bfa`) 全部匹配；**`282/282`** 正式工程文件远端 Git Blob 一致、**`282/282`** `SHA256SUMS` 清单通过、`0` 越界文件、历史冻结源码与 `A03` 盲测四文件（`55dd9ad`）零漂移。*(注：交付完整性通过绝不等于科研性能通过。)* |
| **二、跨窗口接口与缺陷收口（WP02 / WP03）** | **`PARTIAL`** | 原 13 项 `V3.2-IC01` 集成阻塞中：**`7` 项 `CLOSED_VERIFIED`**（`CWD-001/002/003/007/008/009/019`）、**`3` 项 `CONTRACT_ALIGNED_IMPLEMENTATION_DEFERRED`**（`CWD-004/005/012`）、**`2` 项 `PARTIAL`**（`CWD-006/010`）、**`1` 项 `OPEN`**（`CWD-013` `A02 v1.1` 文档漂移）。同时登记 5 项新核查缺陷（`CWD-025`–`CWD-029`）与全部 7 项 `A05-COMPAT-01..07` 兼容性待收敛项。 |
| **三、科研与硬件技术门禁（不可越权更改）** | **`UNCHANGED_FAIL_HOLD`** | **`Ω`**：`G1`–`G3 PARTIAL`，**`G4 FAIL`**，**`Ω-LPM-R2 NOT FROZEN`**，**`LM-EGBS RESEARCH CANDIDATE`**；**`Ω-H Pro`**：`G1`/`G2`/`G4 PARTIAL`，`G3` 限定范围 `PASS`，**`G5 HOLD`**，**`H01 HOLD`**（PMU/物理能耗 `UNMEASURED`）；**`Ω-Q`**：暂停。原预算 `2/4/8/12/20 ms`、`0.2 ms` 容差及 `2.5 pp` 负迁移门禁严格未变。 |
| **四、双项目工程拆分迁移准备（WP04 / WP05）** | **`READY_FOR_GPT_REVIEW_CUTOVER_DEFERRED`** | `PROJECT_SPLIT_MIGRATION_MATRIX.csv`（`MIG-01`–`MIG-13`）、双独立研发路线候选、`CROSS_REPO_INTERFACE_CONTRACT_DRAFT.md` 与保历史迁移方案已齐备；实际向 `AI-` 迁移切换严格暂缓，等待 GPT 独立验收、`AI-` 私有化确认及用户授权。 |

---

## 2. WP01–WP02 关键实证与五项新增强制核查结论

1. **`A03` `aggregate_records()` 直接聚合绕过校验（`CWD-025` — `OPEN` 独立生产缺陷）**：
   - `A03 IC01-D-R1`（`c2e3aea`）成功关闭原 `ADAPTER_DEFECT`（`CWD-019` `CLOSED_VERIFIED`），经本轮 `wp02_verify_defects_and_recompute.py` 独立复算 `12/12` 原始 JSONL 记录与 A02 汇总 `0 ns` 偏差（`IN_PROCESS` 摊销 `11.947347 ms/ep`、`SUBPROCESS` 合并摊销 `14.872052 ms/ep`），且 `PREREG_R1`（`64b98b79`）在结果提交中 `0` 字节改动。
   - 但 `phase_d_negative_controls.json` 证实：虽然 `FullPopulationLedger.record()` 拒绝 `11/11` 畸形输入，但公开接口 **`aggregate_records([corrupted_rec])` 对 `4/4` 异常记录全部未拒绝**（`broken_conservation`、`bool_as_int`、`negative_int`、`cpu_is_estimated=True`，位于 `3af4d90:resource_meter_r3.py:2089-2126`）。该项必须保留为独立 **`PRODUCTION_DEFECT`**。
2. **`A01` `LM-EGBS` 极紧预算负迁移 `FB1`（`CWD-026` — `OPEN` 高风险科学边界）**：
   - 在 `S3` 非共享任务上，`op_budget = 300` 时 `A0 = 50%`、`A1 = 25%`、`M3 = 0%`（`-50.0 pp`）；`work_budget = 25,000` 时 `A1 = 25%`、`M3_lam020 = 6.25%`、`M3_lam035 = 0%`。该边界绝不能掩盖，必须作为未来真机 `2 ms` CPU 首要淘汰监控点（`FP2 > 2.5 pp`）。
3. **`A01` 理论工作量上界 vs 实测 `1.2580` / `1.5525` 偏差核查（`CWD-027` — `OPEN`，不修改原数学结论）**：
   - 独立复算：`lam = 0.20` 理论连续比 `(1-0.20)^-1 = 1.250000`，实测 `1.2580`（超出 **`+0.0080` / `+0.64%`**）；`lam = 0.35` 理论连续比 `(1-0.35)^-1 = 1.538462`，实测 `1.5525`（超出 **`+0.014038` / `+0.91%`**）。
   - 精确源码定位（`test_lm_egbs_invariants_and_falsification.py:L265-272` + `lm_egbs.py:L174,L430`）：偏差源于离散调度器的**单量子超调松弛 $+\Delta w_L^{\max}$**（`ro_probe_chunk=4` 及赤字轮转翻转前最后一次 Track L 离散步；测试代码 `L268` 实际断言 `work_ratio <= theo_ratio + 0.05`）。同时检出两处表述误差：① `L272` 日志格式串未打印 `+0.05` 导致输出字面写为 `1.2580<=1.2500` 与 `1.5525<=1.5385`；② `STATE.md:L20` 文字表述遗漏了加法单量子项 $+\Delta w_L^{\max}$。本轮仅忠实登记核查结果，不擅改 `A01` 原数学结论。
4. **`A02 RT-P01` 剩余运行时成本与隔离边界（`CWD-028` — `OPEN`，严禁虚假关闭）**：
   - 本轮独立复算 `rt_p01_dev_bench_episodes_raw.jsonl` 确认 **`96/96`** 记录整数守恒精确成立，热态常驻底噪中位数 `0.5475 ms`（`24/24` 热态 Pareto 零超限）。
   - 但以下 4 项真实限制严禁虚假关闭：① 冷启动 `N=1` 全生命周期 `7.8704 ms/ep`（冷 `#0` 直接+拉起 `5.0895 ms > v1.1`）；② `watchdog_headroom_ms=0.0` 下强杀尾部仍为 `+0.84–2.45 ms`（`S3b/S3c/spin` `3.93–7.45 ms`，`diag_sleep_kill_c5_w25` `pmon=2.64 ms`）；③ 高回收对抗批每次重建 `~3.9 ms`（16 次强杀 `62.80 ms`，`POLLUTE_ENV` 回收 `11.8–14.7 ms`）；④ `WorkerStateGuard` 无法数学排除顺序热态间的 C 扩展隐蔽静态状态残留；⑤ 尚未经 `A03` 独立验证，绝不替代锁定 `v1.1`。
5. **`A05-COMPAT-01`–`07` 与 `A04 SD06` 交叉发现（`CWD-029`）**：
   - `A05-COMPAT-01..07` 全部纳入 `CROSS_WINDOW_DEFECT_MATRIX_R2.csv`（其中 `A05-COMPAT-04` 因 `A04 oracle02` `9a207cc` 已更新至 `A02 v1.1` 而部分收口为并发交叉引用滞后）。
   - 新增实证交叉发现 **`CWD-029`**：`A04 oracle02 T02`（`SD06`）证实原版 R2 `_eval_binary_on_sigs` 与 `compile_macro_sig_fn` 仅支持 **5** 算子（对 `mod` 返回 `None`），仅 `eval_knode_single` 支持 **6** 算子（含 `mod`）；而 `A05 cpu_p01` 的 `omega_lpm_eval_binary_sig` 目前允许 `OMEGA_OP_MOD`，须在 WP03/WP04 显式受控（或增补 `allow_mod_op` 参数）以防 R2 等价漂移。

---

## 3. 下一阶段建议优先顺序（等待 GPT 审定与用户批准）

1. **GPT 独立验收本轮 `V3.2-IC02` 与六窗口完整交付**，确认四项分离裁决与门禁红线。
2. **授权仓库切换前准备**：用户将 `yfei7131-source/AI-` 设为私有，批准按 `PROJECT_SPLIT_MIGRATION_MATRIX.csv` 执行保历史迁移并跑通迁移后 `SHA256` / `oracle02` / `cpu_p01` 回归。
3. **两条主线并行推进（复用现有 6 Worktree 与共用 `heavy_bench.lock`）**：
   - **`PROJECT Ω` 线**：授权 `A03` 独立验证 `A02 RT-P01`、授权 `A02` 修复 `CWD-025`（`aggregate_records`）与 `CWD-013`（文档漂移），由 GPT/用户裁决 `G4` 与 `HC1/HC2` 口径，随后开展 `A01 LM-EGBS` 真实时间预算与 `FB1 @ 2ms` 独立评测。
   - **`PROJECT Ω-H Pro` 线**：由 `A04`+`A05`+`A06` 联合收口 `A05-COMPAT-01/02/04/07` 与 `CWD-029` 形成统一 C ABI 冻结候选，获批后推进 `WP03`–`WP06` 编译实现与裸机 PMU/物理能耗测试台建设。
