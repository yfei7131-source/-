# PROJECT Ω / Ω-H / Ω-Q | 统一研发状态（2026-12-04）
路线 V2.0 不变：Ω 自主 AI 架构成熟后开发 Agent；Ω-H 研究适配 Ω 的经典算力产品；Ω-Q 暂缓。正式训练及推理硬件待定；CPU-first 为当前研究策略。Gemini 执行，GPT 独立复现、反证和管理。
本次继承 main `67519935275943cb5d545302cdbb9c1102ef1044`。两份原始交付均以此为基线；原始文件不修改。
## 当前门禁
| 主线 | 最新交付与审查裁决 | 下一步 |
|---|---|---|
| Ω S01–S03 | [Gen-19](rounds/gen19/STATE.md)，21 原始文件、20 SHA256 通过；部分通过，Ω-PQM 未冻结 | [Gen-20](rounds/gen20/GEMINI_TASK.md)，待执行 |
| Ω-H H00 | [H00-03](hardware/h00-03/STATE.md)，21 原始文件、20 SHA256 通过；部分通过，G1/G2 等价性未关闭，H01 HOLD | [H00-03-R1](hardware/h00-03-r1/GEMINI_TASK.md)，待执行 |
| Ω-Q | P00-05-R2 暂缓，历史阻塞保留 | 不启动 |
| Agent / 正式训练 | 未启动 | 通过架构和能力门禁后 |
## Gen-19 证据与剩余问题
[原始 STATE](rounds/gen19/STATE.md)、[数学推导与相关工作](rounds/gen19/MATH_DERIVATIONS_AND_PRIOR_ART_GEN19.md)、[失败记录](rounds/gen19/FALSIFICATION_AND_FAILURES_GEN19.md)、[接口](rounds/gen19/OMEGA_H_INTERFACE_GEN19.md)。
原报告 Ω-PQM（Unified Programmatic-Quotient MDL Machine）包括 SpanProgramInducer、CompositionalArithDSL、BoundedATQ、MDL 门控；五类盲测 608/625，97.28%，其中 B2=86.4%；B6 二次规律100例全拒绝，预测覆盖0%，不能将正确拒绝计作数学求解。原报告规则切换指定实验成功，缓存可变对象反例测试通过；在线真实小语料 BPC 有局部收益，冻结 Python 代码输给 LZ77，生成非对话。完整语言与物理能耗未独立验证。
此前对话独立审查记录称 5/5 自动测试和725个案例复跑，发现替换示例换行为分号后复制失败、max_output=2 仍输出6字节、三类程序路径按顺序分流。以上为历史审查摘要，本次未重跑；不能把指定 DSL 搜索等同于原创统一学习机制。Gen-20 必须对有限可组合程序搜索与跨任务抽象学习进行公平、可证伪对照；不得靠添加 B6 专用公式过关。
## H00-03 证据与剩余问题
[原始 STATE](hardware/h00-03/STATE.md)、[H01 门禁](hardware/h00-03/H01_GATE_AUDIT_H00_03.md)、[失败记录](hardware/h00-03/FALSIFICATION_AND_FAILURE_LOG_H00_03.md)。
原报告称 C++ V2.0 与包内重写的 Python oracle 645/645 一致，13,500字节概率轨迹一致，训练42.3–45.2倍、冻结预测42.8–46.1倍，T5仅72%；原报告 G1–G4 PASS 并不等同独立验收。
此前对话独立审查记录称使用原始 Gen-18 对照后 C++ 仅595/645一致；T5 原版100% vs C++72%，额外代码预测原版 BPC1.6338 vs 重写参考2.8149；5/5自动测试通过、缩小规模性能实测存在收益但非等价加速。原版 oracle 与重写 oracle 不得混用。R1 必须锁定原始 Gen-18 源码 SHA256，直接导入执行，逐字节概率/状态/rollout/输出及拒绝语义对照；不能修改原版模型使其配合 C++，不能以改写后的 oracle 证明等价。原报告 H01 HOLD，独立裁决维持，perf/RAPL 未测，剩余硬件收益未证明。
## 归档边界
本次实际核查两 ZIP 完整性及40/40 SHA256；42个原始解包文件（含两检查点）均以原路径保存，逐路径 Git Blob 一致，原 ZIP 容器不上传。此前独立审查日志未完整入库，历史对话审查摘要不等于本次重跑。本次未重复实验、未修改原始 STATE/任务书/日志。H00-02 历史压缩检查点仍需按原 [恢复说明](hardware/h00-02/ARCHIVE_NOTE.md) 操作；H00-03 检查点为原始二进制，无需解压恢复。[上一版状态](https://github.com/yfei7131-source/-/blob/67519935275943cb5d545302cdbb9c1102ef1044/PROJECT_STATUS.md)；[路线](ROADMAP.md)。任务书就绪不表示 Gemini 已启动。不预设科研完成率。
