# PROJECT Ω 工程执行规则

- 用户最终裁决。GPT 独立复现和批准门禁。A06 负责本次集成。工作窗口按 `FILE_OWNERSHIP.md` 管理路径与分支。
- 开工先读 `PROJECT_STATUS.md`、`ROADMAP.md`、`TASK_MATRIX.md`、`GATE_MATRIX.md`、`DEFECT_MATRIX.csv` 和 `DEPENDENCY_LOCK.json`，核对任务、Git HEAD、源码指纹和运行环境。
- 锁定历史只读保存。迁移原件按 Git Blob 与 SHA256 双核验。路径兼容用独立适配器，在临时目录运行会产生输出的检查。
- 正式 Git 变更使用候选分支与 PR。保持 main 受保护，保留全部原历史和分支。现有 worktree 切换须经 GPT 最终迁移验收。
- 共享接口按完整 Commit、路径及 SHA256 锁定。缺件或不匹配即失败。共享接口的变更提案同时登记影响、版本和回滚方式。双方对照同一缺陷 ID 联签，GPT 独立复核，用户批准后发布固定版本。
- 共享排他锁为 `/tmp/omega_v3_shared/heavy_bench.lock`。保留失败、拒绝、错误与原始日志。遵守各项目技术门禁和本轮回归范围。
