# Gemini 正式执行任务 | PROJECT Ω-H H00-03
GitHub：https://github.com/yfei7131-source/-/tree/main/hardware
使用远程浏览器读取最新 main、PROJECT_STATUS.md、ROADMAP.md、hardware/h00-02、rounds/gen18、rounds/gen19/GEMINI_TASK.md。记录实际 commit。先按 H00-02 ARCHIVE_NOTE.md 恢复无损 checkpoint 并验证原 SHA256。H00 保持开放、H01 HOLD；训练/推理硬件未冻结，Ω-Q 暂缓。
目标：等价 C++ 计算引擎、真实端到端性能、H00 收口证据。正确性先于加速，不能把 Gen-16 参考当 Gen-18。以已交付 Gen-18 为独立基线，不等待/虚构 Gen-19。
1. 明确 Python oracle 导入路径、实际模块版本、commit/文件哈希及参数，修复基准误用旧版 reference。复现 Gen-17 三跳53.6%、六跳76.8% C++ 差距及 separator-overwrite，逐输入逐步对比 ATQ 关系更新、回溯、上下文、概率向量与 rollout；修复后必须与相应 Python oracle 逐案例一致，而非只匹配平均分。
2. 完整适配 Gen-18 CASM、BoundedATQ、SparseCoherentMix、PPMD、MDL-Bayes、stabilizer/anchor 等实际语义，覆盖训练、冻结/在线预测、生成及自主终止、保存/加载、宽整数/拒绝。对照原 Python 实际支持能力，不擅自宣称 MDL 独立通道已统一；不掩盖 Gen-18 自身失败。版本化 ABI/IR、checkpoint 读写/转换；记录未移植路径，跨语言回归与盲测保留。
3. 实际资源硬约束：对象/数组所有权、哈希表容量、负数预算、进程超时、RSS、整数溢出、线程安全。全路径反例、精度及概率尾部测试，FP32/BF16 仅在正确性门禁通过后采用。
4. 优化 gate_mix/CoherentPhaseMix 与 PPMD（原报告热点约44%/40%），稀疏活跃集、布局、SIMD/AVX、多核及批处理，逐项消融。先通过语义等价，再以同数据、参数、正确性、精度和输出长度测量完整训练、在线、冻结及 rollout，计入初始化、FFI、checkpoint 及传输；记录单核/实际多核、样本规模、重复次数、p50/p95、吞吐、RSS、编译参数。报告退化及工作集跨缓存变化；不得拼接内核估计当端到端实测。
5. 复核 H01 门禁：完整等价引擎、可验证优化多核 CPU 基线、真实功耗及原候选>=3倍剩余端到端收益。无 RAPL/功率计或 PMU 则明确未测，不伪造；GPU/NPU/FPGA/近SRAM模型注明假设、数据搬运及主机成本，未经物理设备验证不能称实测。无硬件必要性证据则 HOLD，继续软件研究，不提前进入 H01。
交付 PROJECT_OMEGA_H_H00_03.zip：完整 C++/构建、Python oracle/指纹、跨语言测试、端到端原始 CSV/JSON/profile/trace、ABI/IR、检查点、资源与精度反例、门禁矩阵、STATE、日志、依赖及 SHA256SUMS。禁止采购、PCB、RTL、流片、冻结 GPU/FPGA/ASIC、不擅自修改 main。
