# PROJECT Ω / Ω-H / Ω-Q | 统一研发状态（2026-12-04）
路线 V2.0 不变：Ω 自主 AI 架构成熟后开发 Agent；Ω-H 研究适配 Ω 的经典算力产品；Ω-Q 暂缓。正式训练及推理硬件待定；CPU-first 是当前研究策略。Gemini 执行，GPT 独立复现、反证和管理。
本次继承 main `a1ce15fc4d1007e5d9e6850bbdef364fb88b5819`，两份原始交付均以此为基线。
## 当前门禁
| 主线 | 最新交付与审查裁决 | 下一步 |
|---|---|---|
| Ω S01–S03 | [Gen-20](rounds/gen20/STATE.md)，21 文件，20 SHA256 通过；部分通过，Ω-LPM 未冻结 | [Gen-21](rounds/gen21/GEMINI_TASK.md)，待执行 |
| Ω-H H00 | [H00-03-R1](hardware/h00-03-r1/STATE.md)，18 文件，17 SHA256 通过；部分通过；G1 通过、G2/G3 部分通过、G4 未通过、G5 待验证，H01 HOLD | [H00-03-R2](hardware/h00-03-r2/GEMINI_TASK.md)，待执行 |
| Ω-Q | P00-05-R2 暂缓，历史阻塞保留 | 不启动 |
| Agent / 正式训练 | 未启动 | 通过架构、能力及资源门禁后 |
## Gen-20 证据与边界
[原始 STATE](rounds/gen20/STATE.md)、[数学与相关工作](rounds/gen20/MATH_DERIVATIONS_AND_PRIOR_ART_GEN20.md)、[失败记录](rounds/gen20/FALSIFICATION_AND_FAILURES_GEN20.md)、[IR v4](rounds/gen20/OMEGA_H_INTERFACE_GEN20.md)。
原报告 Ω-LPM（Library-Learning Program Machine）由10组训练任务经 Wake-Sleep MDL 提取平方与三倍一元子程序；同1800候选上限，125个深层任务：无库与随机库均3/125，学习库49/125，1错、75拒绝，覆盖40%、条件准确98%、全样本39.2%；平均候选1491.7 vs1800。候选次数相同不等于运行成本相同；16.3倍为相对正确率，不是算力/速度。三次规律100例全部拒绝，预测覆盖0%，不能计作求解。原报告分隔符复制、拒识/循环及输出预算测试通过；语言生成非对话，开放中文及物理能耗未测。
此前对话独立审查记录：5/5自动测试，1425案例复跑；额外 ~ 和 ### 分隔符拒绝，说明仍有预设候选限制；程序库、图推理、语言预测仍分通道。程序合成、Wake-Sleep、MDL、库学习有先例，不宣称原创统一机制。Gen-21 重点验证多参数抽象、深层组合、等实际成本搜索与跨任务迁移，降低不必要拒绝但保留不可辨识任务拒识。不要通过扩大搜索预算、添加目标公式或重复同题型掩盖失败。
## H00-03-R1 证据与边界
[原始 STATE](hardware/h00-03-r1/STATE.md)、[根因与门禁矩阵](hardware/h00-03-r1/ROOT_CAUSE_DIFF_AND_GATE_MATRIX_R1.md)、[原始对照脚本](hardware/h00-03-r1/src/verify_against_original_gen18.py)。
原报告 C++ V2.1 修复关系覆盖、CASM tie-break、casm_span 先验、PPMD/role 精确键；单独625/625通过，但离线未实跑原始 Gen-18，G1/G2 待验证，未宣称等价加速。此前对话独立审查记录称直接导入原始 Gen-18 并核对两源码 SHA256，5/5自动测试、五类结构任务625/625逐例一致（不等于所有历史645例及语言全路径通过）；原对照脚本返回值类型错误，小规模独立对照线性 Python 4.747124 vs C++ 5.051576 BPC，相干 Python 4.689723 vs C++ 5.002593 BPC。语言概率尚不等价。G1通过、G2/G3部分通过、G4未通过、G5待验证；H01 HOLD。R2 只定位首个概率/状态分歧、修复原版调用接口及 C++ 实现，结构625例只作回归。不得重写原版 oracle、不得降精度/删除模块换性能、不得把单独 C++ 计时当等价性能。
## 归档边界
本次实际重新读取两 ZIP，37/37 SHA256 核验通过，39个原始解包文件按原路径归档，包括原始二进制检查点，逐路径 Git Blob 一致。原 ZIP 容器不提交。此前独立审查数据为历史对话摘要，独立日志尚未完整入库；本次未重跑科研实验，不修改原始报告、任务书、日志，不删除历史成果。[上一版状态](https://github.com/yfei7131-source/-/blob/a1ce15fc4d1007e5d9e6850bbdef364fb88b5819/PROJECT_STATUS.md)；[路线](ROADMAP.md)。H00-02 历史压缩检查点仍按其原恢复说明处理。任务就绪不等于 Gemini 已运行，不预设完成率。
