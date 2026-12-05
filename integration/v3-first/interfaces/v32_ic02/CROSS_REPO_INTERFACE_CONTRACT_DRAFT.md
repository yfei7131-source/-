# PROJECT Ω ↔ PROJECT Ω-H Pro｜跨仓库共享接口契约草案 (`CROSS_REPO_INTERFACE_CONTRACT_DRAFT.md`)

- **文档状态**：**`DRAFT_CANDIDATE_NOT_FROZEN`**（基于 `management/PROJECT_SPLIT_DECISION_2026-12-05.md` @ `56b43e46` 与 V3.2 六窗口锁定实证编制，须经双项目联合审批与 GPT 独立验收后生效）
- **原主仓库（`PROJECT Ω`）**：`https://github.com/yfei7131-source/-`（锁定 `main`: `ce279d2560811275d3dceede29020d95a53fccff`）
- **独立服务器仓库（`PROJECT Ω-H Pro`）**：`https://github.com/yfei7131-source/AI-`（登记 `main`: `1e325bfad87facb5623cbe9198aa8f465bf3b8c3`；当前未发生任何代码迁移）
- **独立项目边界**：`PROJECT Ω-Agent` 独立管理，**不迁入上述任一仓库**；`Ω-Q` 维持暂停，历史证据保留在原仓库只读归档。

---

## 1. 跨仓库权责划分与反循环依赖铁律

| 接口域 | 主所有权仓库（Producer / Spec Owner） | 联合审批与消费方（Consumer / Verifier） | 单向版本锁定机制（防循环依赖） |
| :--- | :--- | :--- | :--- |
| **1. 基准算法与黄金 Python Oracle** (`rounds/gen21-r2/src/omega_lpm_r2.py`, `resource_guard_r2.py`, 校准宏库快照) | **`PROJECT Ω`**（永久只读冻结原件） | **`PROJECT Ω-H Pro`**（`A04` 语义映射/等价验收、`A05` 差分测试） | `Ω-H Pro` 仅以**精确 Commit SHA + 文件 SHA256**（如 `3aee2c72...`）只读引用或锁定子模块/验证包；缺失或 1 字节漂移触发 `EQ0` Fail-Closed 退出码 `2`。`Ω` 绝不依赖 `Ω-H Pro` 的编译产物。 |
| **2. 资源计量与隔离运行时契约** (`omega_metering_r3_v1.1` @ `3af4d90`；隔离草案 `v1.2_draft` @ `64ddfc6`) | **`PROJECT Ω`**（`A02` 计量工程 + `A03` 独立验收） | **`PROJECT Ω-H Pro`**（`A04` E2 合规、`A05` WP06 端到端等预算实测） | 统一以 `INTERFACE_VERSION` + 精确 SHA256 锁定；`Ω-H Pro` 仅消费经 `A03` 独立验收并获 GPT 批准的锁定计量版本，不得在 `Ω-H Pro` 内私自魔改或降格计量口径。 |
| **3. 计算语义与三层等价契约** (`RAW / E1 / E2`, `ORACLE_SEMANTIC_DIFF`, `EQ0–EQ7`) | **联合契约**（`PROJECT Ω-H Pro` `A04` 起草维护，需 `PROJECT Ω` 架构侧联签） | `PROJECT Ω-H Pro` (`A05` 编译器/引擎实现) & `PROJECT Ω` (算法演进边界) | 所有语义契约带显式版本标签与 `is_raw_oracle_unmodified` 反冒充标记；`Ω` 算法若进入新版本（如未来经冻结的 `Gen-22`），须以**新版本契约**增量发布，绝不覆写已锁定的 `R2` 语义契约。 |
| **4. 工作负载 IR (`Workload IR V6+`) 与编译型引擎 C ABI** (`omega_h_workload_ir_lpm_r2_v6`, `omega_lpm_r2_cpu_abi_v1.h` 演进版) | **`PROJECT Ω-H Pro`**（`A05` 工作负载与 ABI 实现 + `A04` 语义校核） | **`PROJECT Ω`**（通过 `ctypes`/C-ABI 适配层承接未来等预算实测与能力复验） | 纯 C11/C++17/C++20 `extern "C"` ABI + 运行时结构体握手（版本号、`struct_size`、`feature_flags`、`validity_mask`、`metering_contract_version`、`workload_ir_ref`）；未实现模块强制返回 `-100 DEFERRED`，未决语义强制返回 `-101 BLOCKED`。 |
| **5. 联合端到端正确性 / 性能 / 物理能耗验收** | **双项目联合门禁**（`A03` / 独立验证窗口执行，**GPT** 中央独立验收，**用户**最终决策） | `PROJECT Ω` & `PROJECT Ω-H Pro` | 遵循“先 Tier 1/2 比特级等价 → 再 Tier 3 实时合规 → 再独占排他锁单机/整机实测 → 物理能耗实测前强制 `UNMEASURED`”四步铁律；禁止以微核比值替代端到端实测。 |

---

## 2. 当前必须先收敛的 6 项共享接口待决点（迁移切换前或 WP03 前）

依据 `V3.2-IC02` 联合核验（详见 `CROSS_WINDOW_DEFECT_MATRIX_R2.csv` 与 `UNIFIED_INTERFACE_CANDIDATE_R2.json`），在正式冻结跨仓库共享契约 v1.0 前，必须联合关闭以下 6 项：

1. **统一符号前缀与版本号策略（`A05-COMPAT-01`）**：在 `omega_lpm_*` (`A04 V2` & `A05 P01`) 与 `omega_eng_*` (`A06 IC01`) 之间裁定唯一公开符号前缀，并统一运行时结构体握手 `omega_lpm_abi_version(OmegaLpmAbiVersionInfo*)` 及预冻结版本号口径（`0.2-candidate` vs `1.1.0`）。
2. **统一 64 位 `feature_flags` 位图（`A05-COMPAT-02`）**：合并 `A05` WP 进度位与 `A06` 引擎能力位（建议低 16 位为引擎能力，16–31 位为计量与 WP 模块就绪位）。
3. **统一 `OmegaLpmMeterRecord` C 布局（`A05-COMPAT-07`）**：收敛 `A05` `v1.1` 显式布尔+18位掩码、`A02` `v1.2_draft` `OmegaMeterRecordV12`（含冷/热/生命周期成本）与 `A06` 紧凑掩码为单一无损 ABI 布局，强制保留 `valid_fields_mask` 与 `-1` 无效哨兵（严禁静默填 `0` 掩盖未测能耗/PMU）。
4. **修正 `A02 v1.1` 两项独立发现（`CWD-013`, `CWD-025`）**：在未来授权的 `A02` 修订中，对齐 `METERING_INTERFACE.md:222` 字符串与代码 `IN_PROCESS_EXTERNAL_CLOCK`，并在公开 `aggregate_records()` 内补齐 `validate_record_conservation()` 防御性校验（关闭 4/4 畸形记录绕过）。
5. **落位 `A04 SD06` 6-op vs 5-op `mod` 不对称性（`CWD-029`）**：确保 `A05` WP03/WP04 签名搜索与宏字节码执行器严格按 R2 5-op 语义运行（`mod` 仅经 MITM `mod_banks[p]` 与标量 `eval_knode_single` 执行）。
6. **维持未决语义 Fail-Closed 门禁（`A05-COMPAT-06` / `CWD-020` / `CWD-024`）**：`BigInt AST`、`R3` 动态 `elem_cap`/`VOC`、多语种 `UCD \w+`、非 `.pretty()` 哈希序证明及多线程 `online_feedback=1` 在正式立项冻结前维持 `-101 BLOCKED` 或 `-8 CONCURRENCY` 保护。

---

## 3. 跨仓库变更审批与发布流程

1. **变更提案（RFC）**：任何涉及共享接口（IR、ABI、Oracle 语义、计量 Schema、联合验收阈值）的变更须提交版本化提案，标明受影响仓库、破坏性分级（`PATCH` 兼容 / `MINOR` 增量可协商 / `MAJOR` 需双侧迁移）及回滚路径。
2. **双侧只读影响核查**：`PROJECT Ω` 侧核查对算法评测、盲测隔离与计量守恒的影响；`PROJECT Ω-H Pro` 侧核查对编译器/引擎 ABI、内存布局与测试套件的影响。
3. **独立验收与不可变标签**：经 **GPT 独立科学审核** 与 **用户批准** 后，在双仓库同步登记锁定 Commit SHA、文件 SHA256 与语义版本标签（如 `iface-v1.0.0`），**严禁把过滤/重写后的新 Git SHA 冒充原始历史 SHA**。
4. **共享重负载排他锁延续**：在建立可验证的独立双机物理测量环境前，两项目在本机 WSL2 环境中**继续共用 `/tmp/omega_v3_shared/heavy_bench.lock`**，严禁跨项目并发运行毫秒级性能计时。
