# PROJECT Ω / Ω-H Pro｜双项目工程拆分迁移就绪评估报告 (`PROJECT_SPLIT_READINESS_REPORT.md`)

- **评估任务**：`V3.2-IC02`（WP04 / WP05 工程拆分准入准备）
- **决策依据**：`management/PROJECT_SPLIT_DECISION_2026-12-05.md`（提交 `56b43e469bd6a90128788da15010128c9bc524a2`，SHA256 `5dedf61d...`）
- **原主仓库（`PROJECT Ω`）**：`https://github.com/yfei7131-source/-`（`main`: `ce279d2560811275d3dceede29020d95a53fccff`）
- **独立服务器仓库（`PROJECT Ω-H Pro`）**：`https://github.com/yfei7131-source/AI-`（`main`: `1e325bfad87facb5623cbe9198aa8f465bf3b8c3`，本轮已只读核验远端可达，**零写入、零迁移**）
- **综合工程迁移准备裁决**：**`READY_FOR_GPT_REVIEW_CUTOVER_DEFERRED`**（拆分清单、指纹映射、历史保留方案与双路线候选已准备就绪，**但实际仓库切换必须等待 GPT 独立验收及下述 3 项前置动作完成后经用户批准执行**）。

---

## 1. 对照正式拆分决策 5 项“交付后迁移门禁”逐项核查

| 决策门禁条款 (`PROJECT_SPLIT_DECISION_2026-12-05.md`) | 当前核验状态 | 实证依据与剩余动作 |
| :--- | :---: | :--- |
| **门禁 1：收齐 V3.2 六份交付并独立验收，核验最终远端及文件指纹** | **`工程核验 PASS / 待 GPT 验收`** | `WP01` 已实证 6 窗口最终 Commit 与远端 `100%` 一致（`A01 7d87fdb`, `A02 64ddfc6`, `A03 c2e3aea`, `A04 9a207cc`, `A05 e6fa285`, `A06 4e6cda4`），`282/282` 远端 Git Blob 一致、`282/282` `SHA256SUMS` 通过、`0` 越界、历史冻结源码与 `A03` 盲测四文件零漂移。**尚待 GPT 中央独立验收签署。** |
| **门禁 2：按硬件、共享接口、科研依赖建立文件与提交映射，制定保历史迁移方案（禁删改历史、禁过滤新 SHA 冒充原 SHA）** | **`PASS（候选方案完备）`** | `PROJECT_SPLIT_MIGRATION_MATRIX.csv` 已完整建立 `MIG-01`–`MIG-13` 映射，明确：`rounds/`、`audits/`、`research-archives/`、`Ω-Q` 保留原仓只读；`hardware/h00-*`（`MIG-07`–`MIG-09`）规划迁入 `AI-` 并随附 `ORIGIN_COMMIT_MAP.json`（禁止将任何新 SHA 冒充原 SHA）；`rounds/gen21-r2/` 与 `A02 v1.1` 以精确 Commit + SHA256 锁定为跨仓只读引用；`A03` 盲测文件与 `Ω-Agent` 严格不迁入 `AI-`。 |
| **门禁 3：独立核查迁移文件、历史引用、依赖、复现说明、权限及仓库可访问性；通过后才切换工作目录与远端** | **`DEFERRED（待执行前检查）`** | 本轮仅核验 `AI-` 远端 `main == 1e325bfa...` 可读取；**两项安全/工程前提待操作**：① 正式拆分决策注明 `yfei7131-source/AI-` 当前为**公开仓库（建议私有）**，迁入核心引擎代码前建议由用户调整为私有；② 实际切换、验证复现脚本在 `AI-` 跑通及切换工作目录 remote 须在下一轮获得正式迁移执行授权后开展。 |
| **门禁 4：分别制定 `Ω` 和 `Ω-H` 新任务矩阵及门禁，建立双方联合审批的共享接口，避免循环依赖** | **`PASS（候选文档完备）`** | 已分别交付 `PROJECT_OMEGA_ROADMAP_CANDIDATE.md`、`PROJECT_OMEGA_H_PRO_ROADMAP_CANDIDATE.md` 与 `CROSS_REPO_INTERFACE_CONTRACT_DRAFT.md`；尚需双侧在 WP03 前收敛 `A05-COMPAT-01/02/04/07` 与 `CWD-029`（共 5 项接口命名/布局/语义对齐项）。 |
| **门禁 5：优先复用现有六窗口及 worktree，不自动启用十二窗口；保留共同重负载排他协议** | **`PASS`** | 双路线候选明确复用现有 `OMEGA_A01`–`OMEGA_A06` 六窗口，不自动启十二窗口，且明确在建立可验证独立物理测量环境前继续共用 `/tmp/omega_v3_shared/heavy_bench.lock`。 |

---

## 2. 推荐历史保留与迁移执行方案（供 GPT 与用户批准，本轮未执行）

为严格满足“保留源仓库原始历史，不删除、不重写，禁止把过滤后的新 SHA 冒充原始 SHA”铁律，推荐采用 **方案 A（只读历史保留 + 显式来源映射导入）**：

1. **源仓库 `yfei7131-source/-` 永久保留全部历史**：
   - `main` (`ce279d2`)、历史归档 (`d487f1d`) 与全部 `agy/v3-a01..a06-*` 历史分支均**零删除、零 rebase、零 `filter-repo` 覆盖**。
   - 在原仓库中为 V3.2 锁定节点打只读不可变标签（例如 `v3.2-pre-split-anchor`）供永久溯源。
2. **新仓库 `yfei7131-source/AI-` 干净导入 + 强制 `ORIGIN_COMMIT_MAP.json` 溯源**：
   - 先由用户将 `AI-` 设为私有仓库，确认读写权限与分支保护。
   - 在 `AI-` 中新建初始迁移 PR 分支（不直推 `main`），将 `MIG-07`（`h00-01..03-r3-v1`）、`MIG-08`（`h00-03-r3-v2` 含 `oracle01/02`）、`MIG-09`（`h00-lpm-r2-workload` 含 `pre02/cpu_p01`）、`MIG-10`（共享接口契约副本）与 `MIG-11`（拆分决策副本与独立治理框架）按规划目标路径写入。
   - 同步提交 `ORIGIN_COMMIT_MAP.json` 与 `MIGRATION_SHA256SUMS`，逐文件登记：**`source_repo`、`source_branch`、`original_commit_sha`、`original_git_blob_sha1`、`file_sha256`、`migrated_target_path`**，明确声明新仓库 Commit SHA 仅为迁移载体而非原始历史 SHA。
3. **跨仓库只读 Oracle 与计量锚点锁定**：
   - 在 `AI-/shared-pins/` 中仅存放锁定清单（`omega_lpm_r2.py` `3aee2c72...`、`resource_guard_r2.py` `9c3a2a1a...`、`calibrated_library.json` `bc220814...`、`resource_meter_r3.py` `769624ed...`），复现验证时通过只读锁定检出或 SHA256 校验验证器强制 `EQ0` 校验（缺件/篡改退出码 `2`）。
4. **切换前强制验证清单（全通方可批准切流）**：
   - `sha256sum -c` 核验所有迁移目录 `100% OK`（`h00-03-r3-v2` `39/39`、`h00-lpm-r2-workload` `52/52`）；
   - 在 `AI-` 隔离临时区运行 `oracle02/tests/test_oracle02_equivalence.py`（`8/8 PASS`）与 `cpu_p01/scripts/build_and_test.sh`（`C11/C++17/C++20`、`5/5` Std+ASan/UBSan、`6/6` Python 差分）；
   - 核验 `AI-` 中 **0 个盲测文件**（`blind_suite_r3.py` / `analyze_r3_results.py`）、**0 个 `Ω-Q`/`Ω-Agent` 文件**、**0 个 `.zip`/凭据文件**。

---

## 3. 明确未满足的切流前置项（当前禁止立即迁移）

1. **GPT 独立验收尚未完成**：本轮 `V3.2-IC02` 报告与全部 6 窗口成果须待 GPT 独立验收。
2. **`AI-` 仓库访问权限待确认私有化**：当前登记状态为公开，建议用户切换为私有后再导入研发工程。
3. **跨窗口 ABI 命名/位图/布局需在 WP03 前收口**：`A05-COMPAT-01`、`A05-COMPAT-02`、`A05-COMPAT-04`、`A05-COMPAT-07` 与 `CWD-029` 建议在切换后第一轮小步契约收敛任务中联合关闭，避免两仓库形成接口分叉。
