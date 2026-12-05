# PROJECT Ω-H｜H00-ORACLE-02 执行状态与交付摘要（A04）

- **任务编号**：`H00-ORACLE-02`（计算语义与确定性 Oracle 工程闭环）
- **执行窗口**：`A04`
- **专属分支**：`agy/v3-a04-oracle`
- **前置基线 Commit**：`1e887d6067ce15e8c1e779c22e7234fdf363579f`（`H00-ORACLE-01` + `V3.1-PRE-SYNC`）
- **唯一新增写入目录**：`hardware/h00-03-r3-v2/oracle02/`（历史目录 `h00-03-r3`、`h00-03-r3-v1`、`h00-03-r3-v2`、`oracle01` 及原始 Python/C++ 源码严格只读零修改）
- **共享协调交付**：`D:\ai新架构及算力硬件开发\_omega_v3_coord\A04_ORACLE02_CONTRACT.json`（供 A05 / A06 消费，未触碰任何其他窗口文件）
- **状态**：`COMPLETED_PENDING_JOINT_AUDIT`（**联合审核候选，不自行冻结**）

---

## 1. 治理门禁状态（严格保持，零越权提升）

| 门禁 / 维度 | 当前状态 | 说明 |
|---|---|---|
| `H01` | **HOLD** | 未启动正式硬件/体系结构冻结合同 |
| `G5` | **HOLD** | 保持原门禁不变 |
| 物理能效 | **UNMEASURED** | `OmegaValidityMaskBits` bit 7 强制置 `0` |
| 计算语义与 ABI 契约 (`0.2-candidate`) | **JOINT_AUDIT_CANDIDATE_NOT_FROZEN** | 仅供 A04/A05/A06/A02/A03 联合审核与 GPT 独立验收 |
| 历史 Gen-18 / `H00-03-R4` | **NOT_RERUN / NOT_STARTED** | 完整继承 `oracle01` 27 项复用矩阵与 `EQ0–EQ7` 契约 |
| 性能实验 / A03 独占资源 | **ZERO_INTERFERENCE** | 未运行全量回归、大规模编译或性能压测；轻量单线程正确性自检仅耗时 `2.99s` |

---

## 2. 跨窗口锁定依赖指纹

| 依赖项 | Commit / 路径 | SHA256 |
|---|---|---|
| A04 基线 (`oracle01/`) | `1e887d6067ce15e8c1e779c22e7234fdf363579f` | `oracle01/SHA256SUMS` (5/5 OK) |
| A05 ABI v0 (`omega_lpm_r2_cpu_abi_v0.h`) | `b7180967b8f5fb022560109bff050d69041d5249` | `98ac07d708996f54a2dfb357a04cdac5e34b39ce06bd497a7a820faf9cc04bab` |
| A02 计量协议 v1.1 (`resource_meter_r3.py`) | `3af4d9027465843081bcf205e14ac95c87e32b86` | `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5` |
| A06 联合契约 (`IC01` / `IC01-B`) | `7994c5777958af55c405fd904ca4a206ad605a8f` | `_omega_v3_coord/SHA256SUMS` |
| `rounds/gen21-r2/src/omega_lpm_r2.py` | 冻结只读源码 | `3aee2c725da18ee15fd92df1d23eba7ce5e85aac7b54d8a3778b320b7145e193` |
| `rounds/gen21-r2/src/resource_guard_r2.py` | 冻结只读源码 | `9c3a2a1ade020cb272034465e5cb9f8ad6e10820aa8dfa68bd37aea72162e304` |
| `rounds/gen21-r2/checkpoints/omega_lpm_r2_calibrated_library.json` | 冻结只读快照 | `bc22081413f29614393945c4f59dd8e719391f3c725a4e6499950e17fe58e53f` |

---

## 3. 本轮 9 项核心任务闭环与关键发现

1. **继承既有成果**：完整继承 `oracle01/ENGINE_REUSE_MATRIX.csv`（27 项组件）与 `EQ0–EQ7` 契约，零修改历史文件。
2. **三模式严格边界（RAW / E1 / E2）**：明确界定 `RAW_ORACLE`、`E1_DETERMINISTIC_ORACLE`、`E2_REALTIME_BUDGET_MODE`；每条 E1 输出强制携带 `is_raw_oracle_unmodified=false` 与 `semantic_diff_flags`，杜绝 E1 冒充原版时间受限 Oracle。
3. **16 项逐条语义差异表（`ORACLE_SEMANTIC_DIFF.csv`）**：覆盖 `b_cap` 时间依赖（`SD01`，`SEMANTIC_CHANGE`）、时间裁剪（`SD02`，`SEMANTIC_CHANGE`）、Sleep `Set[KNode]` 排序（`SD03`，`NONDETERMINISM_FIX`）、GC（`SD04`，`NON_SEMANTIC_CONTROL`）以及 12 项继承语义/潜在偏差/行为包络项。
4. **最小确定性 Oracle 适配器（`src/deterministic_oracle_adapter.py`）与轻量测试（`tests/test_oracle02_equivalence.py`）**：
   - 执行结果：**`8/8 PASS`，总耗时 `2989.96 ms`（单线程 `omega-rd`）**，原始日志见 `logs/test_oracle02_equivalence.log` 与 `logs/test_oracle02_summary.json`。
   - **关键实证发现 1（`T02`）**：验证原版 R2 存在 **6 算子 vs 5 算子不对称性**——`eval_knode_single`（`L492-L509`）支持 `mod`，但 `_eval_binary_on_sigs`（`L767-L780`）与 `compile_macro_sig_fn`（`L573-L586`）对 `mod` 显式返回 `None`（`mod` 仅经由 MITM `mod_banks[p]` 合成）。
   - **关键实证发现 2（`T05`）**：验证 `E1(b_cap=16)` 重复运行及与无界 `RAW_ORACLE` 在全 4 渠道（`OE_R2` 基础、`OE_R2(LIB_1)`、`SPAN_PROG`、`ATQ` / `<ABSTAIN>`）100% 一致；并实证 `E1(b_cap=16)` vs `E1(b_cap=8)` 产生 `synth_prim_ops`（`110,960` vs `106,755`）与 `synth_bank_size`（`3,168` vs `3,105`）明确语义分歧。
   - **关键实证发现 3（`T06`）**：实证原版 `RAW_ORACLE` `sleep_compress` 在精确 MDL 平局语料上随 `PYTHONHASHSEED` 在 `mul($0,$0)` 与 `add($0,$0)` 间翻转，而 `E1` 规范排序在 8/8 种子上 100% 稳定选出 `add($0,$0)`。
   - **关键源码审计发现 4（`SD13`）**：发现 `calibrate_on_validation_counterfactual` 的 docstring（`L1626-L1628`）与可执行代码（`L1666-L1681`）存在偏差，明确以可执行代码（严格 `lsz < bsz`、1-hop 闭包、`1.5+1.15*w` / `1.5+0.55*f` 经验贝叶斯）作为唯一权威语义。
   - **负对照敏感性（`T08`）**：4/4 典型 C++ 移植缺陷注入（向零截断 `%`、关闭 `±10^8` 限幅、非 UTF-8 安全字节截断、关闭 ATQ 环检测）全部被准确捕获。
5. **三层等价判定体系**：在 `ENGINE_SEMANTIC_CONTRACT_V2.md` 与 `EQUIVALENCE_ACCEPTANCE_PLAN_V2.json` 中正式区分 Tier 1（无条件语义等价）、Tier 2（E1 固定逻辑预算等价）与 Tier 3（E2 实时行为合规）。
6. **A05 ABI v0 逐字段比对（`ABI_SEMANTIC_FIELDS.json`）**：覆盖 `b7180967:omega_lpm_r2_cpu_abi_v0.h` L26–L255 全部符号，提出 `0.2-candidate` 修订建议（含零字节扩容将 `BankSlot._pad` 改为 `insert_seq`、显式 `improve_eps` 参数、`.pretty()` 规范化边界、`int64_t *_ns` 守恒计时与 `solve_episode_const` 读写隔离）。
7. **A02 v1.1 与 A06 联合对接**：将 ABI 计量结构从 `v1.0` 子集补齐至 `omega_metering_r3_v1.1`（`3af4d902` 组合 CPU、cgroup v2、两档超限、`raw_output_bytes_len`、`learn_calib_cpu_ns`、`amortization_valid`），明确 `OmegaValidityMaskBits`（`MEASURED`/`DERIVED`/`UNMEASURED`）、`OmegaTerminationReason` 及引擎 8 态生命周期状态机。
8. **共享协调交付**：向 `_omega_v3_coord/A04_ORACLE02_CONTRACT.json` 发布机器可读语义契约索引与全部锁定 SHA256 指纹，供 A05、A06 直接校验消费。

---

## 4. `hardware/h00-03-r3-v2/oracle02/` 交付清单

- `STATE.md`
- `ENGINE_SEMANTIC_CONTRACT_V2.md`
- `ORACLE_SEMANTIC_DIFF.csv`
- `ABI_SEMANTIC_FIELDS.json`
- `EQUIVALENCE_ACCEPTANCE_PLAN_V2.json`
- `src/deterministic_oracle_adapter.py`
- `tests/test_oracle02_equivalence.py`
- `logs/test_oracle02_equivalence.log`
- `logs/test_oracle02_summary.json`
- `SHA256SUMS`（覆盖上述全部 9 个交付文件并经 `sha256sum -c` 100% 校验通过）
