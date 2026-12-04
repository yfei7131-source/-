# PROJECT Ω — Multi-Agent execution rules V3.0
技术路线 V2.0 不变。当前科研基线 d487f1d1a5e7c9c50b16d22563711aa1fb4defff。本工作流发布提交由任务分配者锁定；所有窗口从同一发布提交起步。阅读 PROJECT_STATUS.md、ROADMAP.md、TASK_MATRIX.md、FILE_OWNERSHIP.md、GATE_MATRIX.md 和指定任务书。
- 用户最终决策，GPT独立复现、审查和门禁批准；Antigravity仅执行。工作流 V3.0 不是 AI 架构版本。
- 每窗口独立 Git worktree、分支及输出目录。只修改分配路径；历史 rounds/gen21-r2、hardware/h00-03-r3、hardware/h00-03-r3-v1、原始 Gen18/20 与 audits 不得改写。复现若会覆盖历史输出，先复制到独立 scratch（不提交），保留相对目录布局。
- 禁止直接 push main、force push、修改历史证据、伪造运行、把失败写成 PASS、扩大任务范围、重复已验收研究。分支提交并推送，提供 PR 或精确 commit；GPT 批准后才合入 main。
- 先核对源码 SHA256、运行环境及 git HEAD，后执行。原始源码不符则 BLOCKED，不重写 oracle。原始指纹见 research-support/LOCKED_SOURCES.md 及对应审核。历史报告引用的语料须使用其锁定快照，不能拿持续更新的 README/STATUS 代替。
- Windows 主机建议 WSL2 Linux（若已有），原生 Windows 未验证的 POSIX fork/resource/so/ASan 不得假装可用。实际记录 OS、Python、NumPy、编译器、CPU、线程数、依赖、命令、退出码；不自动安装系统组件、不变更安全权限、不上传凭据。
- 计算限额须含全部样本、拒绝、错误、父子进程 CPU、墙钟、内存及输出；测量不可能时标记未测。性能测试串行、固定线程及负载，禁止并行重载污染计时。无能耗实测不声称优势。
- 不预设新算法有收益；保留负结果、全样本统计、原始日志、检查点、复现命令、SHA256。提交前核对 diff、git status 及验收。达到任务预注册上限即停止，输出最小反例。
- Ω-LPM-R2 未冻结，AI G1–G3 PARTIAL/G4 FAIL；Ω-H G1/G2/G4 PARTIAL、G3受测范围PASS、G5 HOLD、H01 HOLD；不重启Ω-Q、不启动产品Agent、RTL/FPGA/PCB/ASIC/采购。不得由执行Agent自行改变这些裁决。
