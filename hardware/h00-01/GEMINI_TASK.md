# Gemini 执行任务 | PROJECT Ω-H H00-01
GitHub：https://github.com/yfei7131-source/-
使用远程浏览器完整读取最新 main 的 PROJECT_STATUS.md、ROADMAP.md、rounds/gen16、rounds/gen15、quantum/p00-05-r2 和 rounds/gen17/GEMINI_TASK.md；记录实际 commit。Ω-Q 暂缓，继承可用经典数学成果与进程资源限制，不能把 R2 未关闭的量子成本模型当有效硬件依据。
主线二：面向 PROJECT Ω 的新型经典 AI 算力产品。H00-01 仅真实工作负载、需求及计算体系探索；训练/推理硬件、产品形态及预算待定。
1. 直接执行 Gen-16 源码与检查点，测量训练、冻结/在线预测、结构推理及条件 CNF 工作负载。保留输出 oracle，记录输入规模、算子调用、墙钟、RSS、工作集、访存/数据搬运、分支和精度；区分实测、推导、估算及不可测。
2. 对 PPMD 后缀 trie、suffix/cross-anchor、stabilizer quotient、MDL-Bayes gate、coherent phase mix 及宽整数精确计算做实际热点分析；采用合理的优化 CPU 基线（例如更紧凑的数组/hash、可编译热点、SIMD），验证是否仍存在硬件加速需求。不得把未经测量的 85% 热点、FP32 或 4–16 MB SRAM 直接冻结。
3. 自主研究 CPU/GPU/NPU/FPGA、稀疏/不规则计算、存算协同、hash/trie/关联查找与宽整数单元的已有技术和候选新机制；分别推导面积/容量、精度、带宽、吞吐、延迟、数据搬运及主机调度开销。用可运行的功能/性能模型比较至少一个优化经典软件基线和合理候选，允许无收益结论。不得把仿真估算冒充芯片实测。
4. 定义硬件无关 IR、输入输出语义、正确性验证及可扩展 trace 接口，避免绑死当前 Ω-UQM。当前使用 Gen-16 已归档负载并与 Gen-17 保持版本化接口；不等待未交付成果，不虚构 Gen-17 数据。
5. 产出分阶段产品可行性（加速模块/算力卡/芯片等候选）、计算资源预算和下一阶段门禁；明确无必要时继续软件优化。真实功耗不可测则标注未测；资源、成本给范围和依据。
交付 PROJECT_OMEGA_H_H00_01.zip：STATE.md、源代码、实际 profile/trace、优化 CPU baseline、oracle/测试、功能及成本模型、需求/IR 规范、候选评估与反证、日志、依赖及 SHA256SUMS。不采购、不画 PCB、不启动 RTL/流片、不冻结 GPU/FPGA/ASIC 路线、不擅自启动 H01、不修改 main。

