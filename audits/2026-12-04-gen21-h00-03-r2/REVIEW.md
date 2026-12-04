# PROJECT Ω / Ω-H 独立科研审核（2026-12-04）

基线：58f0dfe49dea5f431e6eb02a8afc6145f29375be；路线 V2.0。GitHub 实际 main、README、ROADMAP、PROJECT_STATUS、hardware/README、两份 GEMINI_TASK 及两份历史 STATE 已读取。私有仓库；GitHub connector 可读写，但本地运行环境网络不可用，connector 不提供本地 ZIP 上传入口。本次未写入 main，不能称全量归档或新基线生效。

## 原始文件
两 ZIP 25+23=48 文件，SHA256SUMS 24+22=46 项全部通过。
原 ZIP SHA256：
- Gen-21 a85fbab4f44c6e86e28e1ebe9d5d00ce440dd3a711065db1ed4af3c65498609e
- H00-03-R2 26ff85149fb733d9625654e958ec665cd35f3774f4cc48e328039c7e5fa95e0f

## Ω Gen-21：PARTIAL / HOLD，S01–S03，NOT FROZEN
独立环境 Python 3.13.5；6/6 自测通过；原 master driver 完成 Part1 后在 Part2 执行时超出工具时限（未完成全套），保留日志。随包 Gen20 reference：三文件远端 SHA256 vs 随包 SHA256 不同：
- omega_lpm_gen20.py: 126af8c81ae3f50e27a0c8f3dc1a7f069c4621e950cf0ecb77f5d2e3fea306c5 vs d89eb4937d90edbc88a65b7e4410a0d5a67eeefbe4b7dffac621606ce46a5ae1
- preregistered_blind_suite_gen20.py: a2c96fd13d185c9113cf26faaf01cf6bcbebf57dabc487a0e0a008ea2f37d419 vs 7f3ea37a88b9f4c9a1cf0597d834dd5fe86b45f8d8fb58f84bab8382c15a49ba
- resource_guard_gen20.py: 远端 Git Blob b0faddab46c7737aa1fec83cd5440a72876b1d17，随包 SHA256 911412fe646f391b2e3e7b7f056af48bceb9c7ed9d87f43e649efa457f753f0b；随包 Git Blob be1d0c7115e75f16d81b3cf83f0fceac46964fa5。


Part1 深层125：随包参考 Gen20 无库3/125，学习库48/125；Gen21 多参数库无MITM 53/125；MITM无库54/125；完整103/125（2错20拒）。本地历史参照未锁原始仓库，不能宣称严格原版对照；原报告 CPU 优势不可直接迁移。Part1 共9模型×225例，完成后写出CSV。独立等候选1560次（5种子×780例/模型×2模型）：可解680例 MITM 567/680、完整594/680（3错83拒）；B7各100例按期望拒绝；B8各120/120。B1 100%→80%、B6 86%→80%，B2 42%→79%；收益和负迁移同时复现。

独立12ms名义CPU预算：原5种子每模型560例，MITM 446/560（4错110拒），2.949ms/例，39例端到端>12ms；完整450/560（3错107拒），4.559ms/例，108例>12ms。新增两种子719/887每模型224例，MITM180/224、3.081ms/例，完整190/224、4.277ms/例。该实验记录整个 solve_episode CPU，不含一次性库训练；不是严格等端到端成本结论。新增种子并非新规则族。分隔符 @@@、◊◊、双空格通过；' |NEXT| ' 错误输出 ghi |NEXT、置信1.0；RECORD 拒绝。分隔符通用能力未关闭。

原报告开放中文、现代Transformer、物理能耗阻塞；语言基准未独立复跑，统一机制未证明。不能冻结架构。

## Ω-H H00-03-R2：PARTIAL / HOLD，H01 HOLD
GitHub 原始两文件通过 base64 解码及 SHA256 计算（哈希实现 abc 自检通过）：omega_uqm_gen18.py 78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639；resource_guard_gen18.py 6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db。远端身份确认，不等于当前运行时执行。严格 verifier 未取得本地原件，退出2，未实际做 Python vs C++ R2 parity。
GCC 14.2.0 默认 -Werror 编译失败：RolePat::operator== 行213 potential array bound/uninitialized warning。降级诊断只对 maybe-uninitialized 不作为 error，其余 flags 保持不变：8/8 测试、625/625 结构、Mod11 2/20、额外盲测40/40通过；合计667/685目标正确，另18例Mod11失败。上述为C++对目标，不是原始Python/C++逐例等价。C++单独性能只作诊断：train p50 10.117 ms；eval linear 3.776ms、coherent sparse 7.129ms、dense 9.61ms；2线程测试2.169x，不作为等价性能或硬件收益。
静态检查：RolePat pat 容量12，load 在2032行读取 rp.len 未检查上界，随后 hash/equality 使用该长度；须校验非法 checkpoint 字段（不仅校验 checksum）及 sanitizer 测试。现未构造恶意检查点动态验证，因此定性为代码风险而非已证实崩溃。R1-vs-R2 trace 为模拟R1门控差异，不是Python原版首差异。严格 harness 当前对四模式仅汇总BPC/alpha、少量冻结向量；未充分逐步验证全路径状态，性能仅训练和冻结预测，不能认定完整G2/G4。
G1：远端指纹 PASS，当前运行时原件调用 BLOCKED；G2：PARTIAL，待原版逐状态对照；G3：PARTIAL，8/8 诊断通过但严格构建及长度校验未关闭；G4：BLOCKED；G5：HOLD，物理能耗未测。禁止 H01、RTL/FPGA/PCB/ASIC/采购。

## 下一步（候选任务，尚未正式建立）
Ω：Gen-21-R1（定点纠正）。锁定GitHub 原始Gen20三文件并逐字节核验后复跑；以独立 MITM 无库为主要基线，基于训练/验证任务学习宏调用价值与成本，不允许按盲测类别/目标公式切换；预注册真正新规则族、多种子、负对照，比较同候选预算及严格整个episode CPU/墙钟/内存，核算训练、索引、解析、搜索及成本摊销。预算终止时拒绝且记录超限数，报告正确/错/拒、逐种子、B1/B2/B6及成本-Pareto曲线。修复带单词的复合分隔符与歧义错误高置信度；保留已通过测试；不强行统一语言及符号通道。若无净收益保留 MITM-only，继续 HOLD。交付 PROJECT_OMEGA_GEN21_R1.zip。
Ω-H：H00-03-R3（定点纠正，非H00-04）。用完整 checkout 的原始Gen18固定指纹，不再重复离线模拟oracle。修复 GCC14 strict build（GCC12/14 -Werror）、RolePat长度/配置/检查点边界校验及 ASan/UBSan；保留8项和625+20+40回归；实际对照四模式逐token概率向量/alpha/ambiguity/PPMD、CASM、role、门控状态、在线与冻结、低概率尾、EOS/拒绝、重启状态。严格报首分歧与失败退出，不为BPC调参，不重写oracle。只有G1/G2/G3全过才进行同语义端到端训练、预测、生成、初始化/FFI、保存加载、RSS、重复计时及多线程；能耗未测明确标记，G5和H01保持HOLD。交付 PROJECT_OMEGA_H_H00_03_R3.zip。
两条任务建议须在原始成果及独立日志同步后再以实际最新commit建立正式任务书。不得将本文件替换 PROJECT_STATUS/ROADMAP 或冒充已同步。
