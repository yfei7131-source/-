# PROJECT Ω / Ω-H / Ω-Q | 统一研发状态（2026-12-04）
路线 V2.0 不变：Ω 自主 AI 架构成熟后开发 Agent；Ω-H 研究面向 Ω 的经典算力产品；Ω-Q 暂缓。正式训练及推理硬件待定，CPU-first 为研究策略。Gemini 执行，GPT 独立审核与管理。
本次继承 main `df890e8c5408af71f396b4d31f1e616b7f693772`，两份原始成果的基线均与之匹配。
## 当前门禁
| 主线 | 最新交付及裁决 | 下一步 |
|---|---|---|
| Ω S01–S03 | [Gen-18](rounds/gen18/STATE.md)，22 原始文件、21 SHA256 通过；部分通过，Ω-UQM + ATQ + CASM 未冻结 | [Gen-19](rounds/gen19/GEMINI_TASK.md)，待执行 |
| Ω-H H00 | [H00-02](hardware/h00-02/STATE.md)，24 原始文件、23 SHA256 通过；部分通过，H01 HOLD | [H00-03](hardware/h00-03/GEMINI_TASK.md)，待执行 |
| Ω-Q | P00-05-R2 暂缓，未关闭阻塞保留 | 不启动 |
| Agent / 正式训练 | 未启动 | 架构、数据及能力验证后 |
## Gen-18 证据与剩余问题
[原始 STATE](rounds/gen18/STATE.md)、[失败记录](rounds/gen18/FALSIFICATION_AND_FAILURES_GEN18.md)、[数学推导](rounds/gen18/MATH_DERIVATIONS_AND_COUNTEREXAMPLES_GEN18.md)、[接口](rounds/gen18/OMEGA_H_INTERFACE_GEN18.md)。原报告五类结构任务 100%，新增 CASM，取消 CASM 后 OOD_3 归零；原始纯字节模11任务 0%、独立 MDL 模仿射规则搜索 100%，不能视为统一自主学习。此前对话独立审查记录：6/6 自动测试、600/600 指定任务，完全未知复制标记 0/25、取消答案长度出现多余输出；NumPy 可变对象绕过、拒绝新规律后旧规则残留。上述审查摘要不是本次复跑；完整语言基准未独立复跑结束，生成非对话，开放中文及物理能耗未测。原报告资源关闭和预测优势不自动等同于通用机制已证明。Gen-19 必须停止固定题型补丁式迭代，以盲测自主归纳、规则切换、终止学习及共同机制可证伪验证为重点。
## H00-02 证据与剩余问题
[原始 STATE](hardware/h00-02/STATE.md)、[H01 门禁](hardware/h00-02/H01_GATE_AND_HARDWARE_MODEL_R2.md)、[失败记录](hardware/h00-02/FALSIFICATION_AND_FAILURE_LOG.md)。C++17 引擎含训练、在线/冻结预测、ABI、保存加载及宽整数 fallback；原报告 5/5 测试，三跳53.6%、六跳76.8%，低于 Python 历史100%。此前对话审查记录称实际编译和全套性能程序成功，训练14.1–15.4倍、冻结预测39.7–48.8倍，但参考实现来自 Gen-16，语义和正确率未对齐，不能称等价加速。原始报告称 gate_mix 43.7–45%、PPMD 39.2–41.1% 热点；多核/工作集测试及其他平台估算非物理能耗证明。perf/RAPL 缺失，H01 保持 HOLD。H00-03 对齐真实 Gen-18 Python oracle，修复 ATQ 关系覆盖及 rollout，完整迁移 CASM 等，正确性优先，再测端到端性能。
## 归档说明
本次本地实际 ZIP 完整性及 44/44 SHA256 验证通过。45 个原始文件按原路径 Git Blob 一致；H00-02 原始 15,205,560 字节二进制检查点的直传连接中断，采用 544,607 字节 zlib 无损存储，压缩 Git Blob 与本地一致。原 SHA256SUMS 不改。使用 `python hardware/h00-02/restore_checkpoint.py` 恢复原路径并校验 SHA256，恢复后再运行原复现流程；[归档说明](hardware/h00-02/ARCHIVE_NOTE.md)。原 ZIP 容器未上传。历史独立审查日志未完整入库；本次不重新跑科研实验。原报告、源码、日志及历史任务书不修改。[上一版状态](https://github.com/yfei7131-source/-/blob/df890e8c5408af71f396b4d31f1e616b7f693772/PROJECT_STATUS.md)；[路线](ROADMAP.md)。任务书就绪不表示 Gemini 已经启动，不预设总体完成率。
