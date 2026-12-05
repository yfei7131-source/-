# PROJECT Ω 迁移复核说明

A06 使用 WSL2 读取原仓库锁定对象。R1 将治理候选提交至独立分支，并保留六个执行窗口的仓库和分支配置。

1. 从 `DEPENDENCY_LOCK.json` 获取源 Commit、路径、SHA256 和 Git Blob。对照同一 Commit 的 Git 对象逐字节计算。A03 以目录树 ID 和受控证据核验。
2. 对照 `ce279d2560811275d3dceede29020d95a53fccff`、六窗口 HEAD、原始分支及远端引用。核对 Ω-LPM-R2、Gen-18 与计量只读锚点。
3. 核对 `DELIVERY_INTEGRITY_MATRIX_START_SUPPLEMENT.csv`。本轮使用 IC02 锁定对象、IC02 父提交、A06 磁盘 SHA256 与 GitHub REST Git 树对象查询核对 START.md。
4. 待迁移门禁解除后，仅按正式迁移回归范围执行。A03 盲测和新的科研实验依现有门禁另行调度。

保留共同排他锁 `/tmp/omega_v3_shared/heavy_bench.lock`。
