# PROJECT Ω / Ω-H / Ω-Q | 统一研发状态（2026-12-04）
路线 V2.0 不变：Ω 自主 AI 架构成熟后开发 Agent；Ω-H 研究适配 Ω 的经典算力产品；Ω-Q 暂缓。正式训练及推理硬件待定；CPU-first 是当前研究策略。Antigravity 多 Agent 执行工作流 V3.0（本地启动尚未确认），GPT 独立复现、反证和管理。
## 最新状态（全量归档完成）
| 主线 | 最新成果 | 当前门禁 | 下一步 |
|---|---|---|---|
| Ω S01–S03 | [Gen-21-R2](rounds/gen21-r2/) | G1–G3 PARTIAL、G4 FAIL；Ω-LPM-R2未冻结 | Gen-21-R3候选；未正式下发 |
| Ω-H H00 | [H00-03-R3-V1](hardware/h00-03-r3-v1/) | G1/G2/G4 PARTIAL；G3受测范围PASS；G5/H01 HOLD | 原始Gen-18独立复验；暂不启动R4 |
| Ω-Q | P00-05-R2 | 暂停 | 不启动 |
| Agent / 正式训练 | 无 | 未启动 | 等待门禁 |
[最新独立审核](audits/2026-12-04-gen21-r2-h00-03-r3-v1/REVIEW.md) · [完整归档 ZIP](research-archives/PROJECT_OMEGA_FULL_ARCHIVE_GEN21_R2_H00_03_R3_V1.zip) · [逐路径指纹](research-archives/GEN21_R2_H00_03_R3_V1_GIT_BLOB_SHA1SUMS)。172/172 原始路径一致，171/171归档清单SHA256通过；全量同步已完成。此前“待上传”为历史记录。

## 历史快照（Gen-20 / H00-03-R1）
历史交付继承 main `a1ce15fc4d1007e5d9e6850bbdef364fb88b5819`。
## 当时门禁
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

## 2026-12-04 Gen-21 / H00-03-R2 独立审核增补（部分归档，非全量科研基线）
两份 Gemini 交付已收到；48 个原始文件、46/46 SHA256 校验通过。独立审核见 [REVIEW](audits/2026-12-04-gen21-h00-03-r2/REVIEW.md)。Gen-21 PARTIAL/HOLD，Ω-LPM 未冻结；H00-03-R2 PARTIAL/HOLD，原版 Gen-18 概率等价运行阻塞、严格编译及检查点边界待关闭，H01 HOLD。原始成果和完整独立实验日志仍在本地归档包，尚未上传；完整包 SHA256：`8b62adadc4f18d7bcd3cb1e7f610be068dc1b69e00b628b38448f7cc31b6f3f4`。此提交仅同步独立审核正文与状态，不宣称完整归档。上一节待执行状态为历史快照；当前候选下一轮 Gen-21-R1、H00-03-R3 待全量同步后正式建立任务。V2.0 不变。

## 2026-12-04 Gen-21-R1 / H00-03-R3 独立审核增补（部分同步）
[独立审核](audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md)：两包38文件、36/36 SHA256。Gen-21-R1 PARTIAL/HOLD，预算统计排除超时拒绝，独立864例外部计时31次超限，N3负迁移仍在；G4撤回PASS。H00-03-R3 GCC14严格构建及10/10安全、7/7工程测试通过，原版Gen18实际运行仍BLOCKED（退出2）；H01 HOLD。先准备原版Gen18/Gen20锁定源码并全量归档，再确定下一轮正式任务；不重复已过编译与安全研究。V2.0不变。原始成果及独立完整日志仍待全量上传。

## 原始参考文件传输支持
已从锁定历史提交 58f0dfe49dea5f431e6eb02a8afc6145f29375be 读取并校验 Gen-18 两份及 Gen-20 三份原始源码 5/5 SHA256，封装为 [原始源码包](research-support/OMEGA_LOCKED_ORIGINAL_SOURCES.zip)；ZIP SHA256 `4032dbbaf1a1d1918b8e8491453db71333ff208b71edc8c364e426f820cafb46`。下载并交付实际运行环境后才可解除执行文件阻塞。未运行 R3 对照，G1/G2 仍 BLOCKED，完整科研归档仍待同步。

## 2026-12-04 Gen-21-R2 / H00-03-R3-V1 独立审核（部分同步）
[审核报告](audits/2026-12-04-gen21-r2-h00-03-r3-v1/REVIEW.md)：45原始文件、43/43 SHA256。公共输入 ZIP 远端字节 SHA256 与 Gemini 日志一致；Gemini 原版 Gen18 严格验证退出0，GPT 重新严格编译并对照保存的1280步及16组完整概率向量、100条逐例输出全部在阈值内；1370次C++输出能力汇总复现，但本地缺原始Python，G1/G2/G4 PARTIAL待独立原件复跑，G3受测路径PASS，G5 HOLD，H01 HOLD。无需盲目启动R4。Gen-21-R2 6/6测试、2304次独立求解，D历史225/288、新123/198；N3 22/36 vs A23/36；历史D 4次预算超限（3次超过容差），整体汇总排除不可辨识超限，子进程CPU估算；G1-G3 PARTIAL、G4 FAIL。候选Gen-21-R3定点修正计量和资源控制，未正式下发。完整本地归档172文件、171/171 SHA256，ZIP SHA256 `c019f51ad669c3e574f9a3a20930c4c8fbe879ca1ead8e3a0729f54174ef822b`，原始源码、实验日志及数据仍待上传。V2.0不变；Ω-LPM-R2未冻结，Agent未启动，Ω-Q暂缓。

## 全量原始归档 ZIP 同步（2026-12-04）
[完整科研归档 ZIP](research-archives/PROJECT_OMEGA_FULL_ARCHIVE_GEN21_R2_H00_03_R3_V1.zip) 已上传，原始字节 610910，SHA256 `c019f51ad669c3e574f9a3a20930c4c8fbe879ca1ead8e3a0729f54174ef822b`，含172个文件及171项清单校验。前述“完整归档仍待上传”仅为历史状态；当前完整 ZIP 已入库，逐路径展开仍待复核。科研门禁不因归档改变。

## 全量原始文件逐路径归档完成
完整 ZIP 已提交；其172个文件均已按原始相对路径写入或确认既有相同文件，逐路径 Git blob SHA 172/172 一致，无覆盖冲突。新增171个原始路径，1个既有文件完全一致。此前“原始科研文件仍待上传”为历史记录。全量归档完成，V2.0及科研门禁保持不变：Ω-LPM-R2未冻结，G4 FAIL；Ω-H原始模型独立执行及等价性能仍待复核，H01 HOLD；无正式新任务下发。

## 执行工作流 V3.0（2026-12-04）
用户同意切换至 Antigravity 六窗口。任务书 [TASK_MATRIX.md](TASK_MATRIX.md)，[启动说明](integration/v3-first/START.md)，技术基线 d487f1d1a5e7c9c50b16d22563711aa1fb4defff；实际执行从工作流发布提交锁定。Gen-21-R3 为本轮定点任务，H00-03-R3-V2为原始模型补充验收而非R4，最新LPM负载测量独立开展。任务书已建立，本地Agent尚未确认启动，所有科研门禁及路线V2.0不变。
