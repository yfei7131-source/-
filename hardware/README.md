# PROJECT Ω-H | 自主 AI 算力硬件研发
2026-12-02 新活跃主线（Ω-H 为工作代号）。面向 Ω 架构真实负载的经典算力产品，量子研究另存并暂缓。先实测、优化软件、建模及公平比较，再决定是否需要专用硬件、选择何种实现。当前 H00-03-R3-V1 已全量归档：Gemini 原始Gen-18严格验证退出0，GPT对保存的概率及离散输出复核一致；本地原始模型实时对照及等价性能独立复验尚未完成。G1/G2/G4 PARTIAL、G3受测范围PASS、G5 HOLD、H01 HOLD；暂不启动R4；未采购、未设计 PCB/RTL、未冻结训练或推理硬件。
[H00-03-R3-V1 原始成果](h00-03-r3-v1/) · [H00-03-R3 引擎](h00-03-r3/) · [H00-03-R2 成果](h00-03-r2/) · [最新独立审核](../audits/2026-12-04-gen21-r2-h00-03-r3-v1/REVIEW.md) · [全量归档](../research-archives/PROJECT_OMEGA_FULL_ARCHIVE_GEN21_R2_H00_03_R3_V1.zip)。
[H00-01 原始成果](h00-01/) · [H00-02 成果](h00-02/) · [检查点恢复说明](h00-02/ARCHIVE_NOTE.md) · [H00-03 原始成果](h00-03/) · [H00-03-R1 原始成果](h00-03-r1/) · [H00-03-R2 执行指令](h00-03-r2/GEMINI_TASK.md) · [整体路线](../ROADMAP.md) · [状态](../PROJECT_STATUS.md) · [Gen-16 真实负载](../rounds/gen16/OMEGA_Q_WORKLOAD_SPEC_GEN16.md) · [R2 历史硬件需求及估算](../quantum/p00-05-r2/HARDWARE_REQUIREMENTS_AND_COST_R2.md)（非已验证产品规格）。

[Gen-17 负载接口](../rounds/gen17/OMEGA_H_INTERFACE_GEN17.md)。局部内核收益已见证据，完整模型与物理能耗未验证；H01 不启动。

[Gen-18 负载接口](../rounds/gen18/OMEGA_H_INTERFACE_GEN18.md)。H00-02 语义未等价、物理能耗未测，H01 HOLD。

[Gen-19 负载接口](../rounds/gen19/OMEGA_H_INTERFACE_GEN19.md)；H00-03 与重写参考一致不等于原版一致，R1 仍锁定 Gen-18。H01 HOLD。

[Gen-20 负载接口](../rounds/gen20/OMEGA_H_INTERFACE_GEN20.md)；R1历史独立审查625结构例等价，语言概率仍不等价；R2固定原始Gen-18，H01 HOLD。
