# Gemini 正式执行任务 | PROJECT Ω-H H00-03-R2
GitHub：https://github.com/yfei7131-source/-/tree/main/hardware
使用远程浏览器读取最新 main、PROJECT_STATUS.md、ROADMAP.md、rounds/gen18 原始源码及 hardware/h00-03-r1 全部成果，记录实际 commit。R2 为概率计算差异定点纠正，不升级 H00-04、不进入 H01；固定原始 Gen-18 oracle，不等待 Gen-21。
1. 硬门禁：执行原始 rounds/gen18/src/omega_uqm_gen18.py 及真实依赖，SHA256 分别核对 78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639、6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db；记录 __file__、输入哈希、参数和调用链。若离线环境无法取得原件，输出明确 BLOCKED 与可运行 harness，不重写 oracle 或伪造对照。修复 verify_against_original_gen18.py 返回值类型/接口错误，只改 harness 和 C++，原始 Python 不改。
2. 复现此前独立审查的小规模概率差异：线性 Python4.747124 vs C++5.051576 BPC；相干 Python4.689723 vs C++5.002593 BPC（历史摘要，非强制拟合）。用固定短序列逐步对照首次分歧：PPMD 上下文/escape/更新、键及计数、role/anchor、CASM、MDL 门控、机制 log odds、归一化、混合/相位、浮点运算顺序。输出第一个差异位置、输入、状态和概率向量，修复根因后增量复测，禁止只调最终BPC。
3. 预注册 FP64 容差，实际验证逐概率向量/低概率尾部、训练与在线更新状态、冻结、生成及EOS/拒绝、保存加载、重启后状态一致；容差内近似不称bit-exact。625结构案例仅作回归，并补足历史645对照的剩余20例和独立小盲测，保留原始模型自身失败。未实现路径单列，不筛掉不一致例。先通过语义门禁再优化。
4. G3：修复一键可移植性及严格原版验证脚本，覆盖线程安全、宽整数、资源限制、检查点和硬超时，测试失败须正确退出。不能以5/5单独测试替代完整G2/G3。
5. G4/G5：仅在原始语义等价成立后，测同数据/参数/输出下训练、冻结/在线预测和生成全路径的CPU时间、墙钟、吞吐、RSS、单核/多核、初始化/转换/FFI及checkpoint成本，保留原始数据与重复次数。G5仍需优化CPU后剩余硬件收益及真实能耗；缺RAPL/功率计标未测，不作物理硬件性能声明。G1–G5逐项裁决，H01保持HOLD直至GPT复核，不提前进入PCB/RTL/采购/流片/架构冻结。
交付 PROJECT_OMEGA_H_H00_03_R2.zip：完整可编译C++及可移植harness、原版oracle指纹、首差异定位和修复证据、概率/状态轨迹、回归、原始端到端数据（门禁不通过则标阻塞）、STATE、门禁矩阵、ABI/IR、日志、依赖、SHA256SUMS。减少无效报告，不擅自修改main。
