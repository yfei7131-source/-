# Gemini 正式执行任务 | PROJECT Ω-H H00-02
GitHub：https://github.com/yfei7131-source/-/tree/main/hardware
使用远程浏览器完整读取最新 main、PROJECT_STATUS.md、ROADMAP.md、hardware/h00-01、rounds/gen17、rounds/gen18/GEMINI_TASK.md。记录实际 commit。Ω-Q 暂缓，训练/推理硬件与产品形态未冻结。
目标：完成基于已归档 Gen-17 的 C/C++（或经论证的等价编译型语言）端到端计算引擎，区分软件开销与真实硬件瓶颈。不是芯片设计轮次。
1. 实际编译、运行 H00-01 原始 C 内核及 Gen-17 Python oracle。移植稳定的 PPMD trie、stabilizer quotient、suffix/cross-anchor、ATQ、MDL-Bayes gate、CoherentMix、条件 CNF 精确整数；完整训练、冻结推理、在线学习、结构推理及检查点保存/加载路径，确保语义一致；未移植路径明确报告，不以微基准或拼接估算冒充端到端实测。
2. 设计紧凑有界数据结构及内存管理，关闭可变对象、负预算、ATQ 无界等反例；设计版本化 C ABI/硬件无关 IR、trace、oracle 与跨语言回归，支持 Gen-18 后续增量适配。禁止硬编码任务答案及冻结算法。Gen-18 未交付时只使用 Gen-17，保持独立并行。
3. 优化 CPU：基于 profile 做 SIMD、批处理、缓存布局、并行/多线程（测试单核与实际可用多核）；公平比较相同输入、输出正确率、BPC、精度、时延、吞吐、峰值 RSS；记录编译器、flags、硬件、线程、种子、重复次数、测量范围及统计。优化前后端到端实测，排除 FFI/初始化遗漏；验证 FP64/FP32 与其他精度的全模型误差及概率尾部；精确计数不得固定128位而静默溢出，提供范围检查或任意精度 fallback。
4. 工作集 1MB 至 64MB+、batch 1 至高并发（能力不足明确限制）；实际 profiling、缓存/DRAM/分支与搬运，perf 不可用标记。真实功耗须物理 RAPL/功率计，无法获得标注未测。修订 H00-01 性能模型，以实测优化多核 CPU 为对照，纳入主机、传输、精度、内存及并发全成本；其他平台无设备只能估算，不宣称实测。
5. 评估 H00-01 所列 H01 入口条件：完整移植、真实功耗、优化 CPU 后可证实剩余硬件差距（原任务候选门槛 >=3倍端到端潜在收益，需证据，不作冻结产品指标）。无收益则继续软件优化；不得根据 Python 慢或单核模型宣传新芯片性能。向 Ω 反馈真实热点和接口。
交付 PROJECT_OMEGA_H_H00_02.zip：完整引擎源码、可复现构建与测试、Python oracle 对照、端到端原始 CSV/JSON、profile/trace/IR、精度与资源反例、模型修订、门禁矩阵、STATE、失败记录、日志、依赖及 SHA256SUMS。禁止采购、PCB、RTL、流片、冻结 ASIC/FPGA/GPU、不提前启动 H01、不修改 main。
