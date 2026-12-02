# PROJECT Ω / Ω-H / Ω-Q | 统一研发状态（2026-12-02）
研发路线 V2.0 不变：Ω 自主 AI 架构，成熟后开发 Agent；Ω-H 面向 Ω 的经典算力硬件；Ω-Q 暂缓。训练、推理硬件待定。CPU-first 是当前实验策略，不是产品选型。Gemini 执行，GPT 独立复现、反证和管理。
本次归档继承 main `5bcdf6019b9faf48ac9371310d48f91de174f026`。两原始 ZIP 均以该提交为基线；原始文件不修改。
## 当前门禁
| 主线 | 最新交付及裁决 | 下一项 |
|---|---|---|
| Ω | [Gen-17](rounds/gen17/STATE.md)：23 原始文件、22 SHA256 通过，部分通过 | [Gen-18](rounds/gen18/GEMINI_TASK.md)，任务书就绪 |
| Ω-H | [H00-01](hardware/h00-01/STATE.md)：23 原始文件、22 SHA256 通过，部分通过 | [H00-02](hardware/h00-02/GEMINI_TASK.md)，任务书就绪 |
| Ω-Q | P00-05-R2 暂缓、历史阻塞未全部关闭 | 不启动 R3/P00-06 |
| Agent | 未启动 | 新 AI 架构成熟后 |
| 正式训练/推理硬件 | 未冻结 | 真实负载及端到端收益决定 |
## Gen-17 证据与阻塞
原始 [STATE](rounds/gen17/STATE.md)、[反证](rounds/gen17/FALSIFICATION_AND_FAILURES_GEN17.md)、[数学推导](rounds/gen17/MATH_DERIVATIONS_AND_COUNTEREXAMPLES_GEN17.md)、[IR](rounds/gen17/OMEGA_H_INTERFACE_GEN17.md)。Ω-UQM + ATQ 是候选；不冻结。原报告 T5 三跳 100%、OOD_1/2/4/5 100%、OOD_3 长干扰变长复制 0%，新增五任务等权 80%。此前对话独立审查记录称 900/1025 全答案正确、5/5 自动测试通过；仍为预设结构任务，不能证明通用推理或原创计算原语。真实小语料 BPC 有局部优势；冻结预测相对于 PPMD 仍有高延迟，CoherentMix 原报告比 Linear 慢 3.8–4.6 倍；完整语言基准尚未独立复跑。原报告 18KB 代码训练 2.99 倍加速属于特定测试。开放中文语料、外部训练框架及能耗仍有阻塞；生成非对话。
独立审查记录发现资源漏洞：512B 缓存插入后对象变异可超过 1MB 而计费 162B；负数运算计费绕过限制；窗口16仍累积1999关系键；深度计费缓存未完全接入核心。原报告关闭声明不等于系统级门禁通过。Gen-18 必须关闭并验证全路径。不能仅增加固定任务模板。
## H00-01 证据与阻塞
原始 [STATE](hardware/h00-01/STATE.md)、[反证](hardware/h00-01/FALSIFICATION_LOG_H00_01.md)、[候选与门禁](hardware/h00-01/HARDWARE_FEASIBILITY_AND_GATES.md)、[IR](hardware/h00-01/OMEGA_H_IR_SPEC_V1.md)。交付 C11 内核、Gen-16 profiling 及可执行性能模型。此前对话独立审查记录称 4/4 测试、C 内核局部加速 5.7–63.8 倍；不能将微基准相加作为端到端实测。完整模型尚未 C/C++ 移植；Gen-16 全热点未独立复测。GPU/NPU/FPGA/近 SRAM 性能为模型估算，非硬件实测，不能据此全面否决或冻结平台。FP32 仅局部内核验证、FP16 反例不构成所有数值方案否定；真实整模型精度、宽整数溢出和功耗待验证。H00-02 先完成编译型端到端引擎及优化多核 CPU 基线；按原始 H01 门禁评估剩余瓶颈及真实功耗，未通过不进入 H01/RTL/采购/PCB。
## 历史与证据边界
[上一版完整状态](https://github.com/yfei7131-source/-/blob/5bcdf6019b9faf48ac9371310d48f91de174f026/PROJECT_STATUS.md) 保留 Gen-16/R2 及全部历史阻塞；[量子研究索引](quantum/README.md) 不变。此前独立复现数据为对话审查摘要，原始独立日志未随此次归档；本次实际做 ZIP/SHA256 及逐路径 Git Blob 核验，不重跑实验。原 ZIP 容器未提交，46 个解包原始文件完整归档；不修改原始 STATE/日志/任务书，不合并其他 PR。新任务就绪不表示 Gemini 已启动或完成。无项目完成百分比或物理能耗优势证明。
