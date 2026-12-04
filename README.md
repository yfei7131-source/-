# PROJECT Ω | 后 Transformer 智能计算研究

目标：AI 主导，从第一性原理发现新智能计算规律；CPU 优先、硬件无关、非 CUDA 依赖，待数学机制及模型验证成熟后才研发专用硬件。不预设任何猜想或候选机制成立。

## 当前科研阶段（2026-12-04）
[统一状态](PROJECT_STATUS.md) · [研发路线 V2.0](ROADMAP.md)

- 主线一 PROJECT Ω：S01–S03；[Gen-21-R2](rounds/gen21-r2/) 已归档，Ω-LPM-R2 未冻结，G1–G3 PARTIAL、G4 FAIL；Gen-21-R3 为候选，尚未正式下发。
- 主线二 [PROJECT Ω-H](hardware/README.md)：H00；[H00-03-R3-V1](hardware/h00-03-r3-v1/) 已归档，原始模型及性能待 GPT 独立复验；G1/G2/G4 PARTIAL，G3 受测范围 PASS，G5 HOLD；H01 HOLD。
- [Ω-Q](quantum/README.md)：P00-05-R2 完整归档，阶段性暂缓；未关闭问题保留。
- CPU-first 仅用于当前科研，正式训练/推理硬件待定；无通用智能、全面超越 Transformer 或实测能耗优势证明。

[Gen-20 原始成果](rounds/gen20/) · [H00-03-R1 原始成果](hardware/h00-03-r1/) · [Gen-19 原始成果](rounds/gen19/) · [H00-03 原始成果](hardware/h00-03/) · [Gen-18 原始成果](rounds/gen18/) · [H00-02 成果](hardware/h00-02/)（[检查点恢复说明](hardware/h00-02/ARCHIVE_NOTE.md)） · [Gen-17 原始成果](rounds/gen17/) · [H00-01 原始成果](hardware/h00-01/) · [Gen-16 原始成果](rounds/gen16/) · [Gen-15 Ω-UQM](rounds/gen15/) · [旧版 Gen-15 审查](audits/gen15/2026-11-24-omega-lm02/)（不同版本）。

## Gen-14 历史基线
Gen1–13 由 Gemini 执行，ChatGPT 进行阶段性独立审查（实际复现范围见各轮）；Gen14 由 GPT-6.2 执行与自审，待 Gemini 独立复现。
- 30 个 CNF、120 次计数算法运行，重复结构获益，随机结构规范化反而慢；已有对称分量缓存先例。
- CPU 字节模型训练、保存、加载和生成闭环建立，但结构候选弱于普通字面模型，不能对话。
- 尚无原创基础数学原语、统一智能架构、全面超越 Transformer 或能耗优势证据。
- Gen15 原研究计划：Gemini 独立复现、精确低秩边界表示、成本驱动计算选择、统一学习机制的可证伪测试。

## 档案
[Gen6](rounds/gen06/README.md) · [Gen7](rounds/gen07/README.md) · [Gen8](rounds/gen08/README.md) · [Gen9](rounds/gen09/README.md) · [Gen10](rounds/gen10/README.md) · [Gen11](rounds/gen11/README.md) · [Gen12](rounds/gen12/README.md) · [Gen13](rounds/gen13/README.md) · [Gen14](rounds/gen14/README.md)

[Gen15 执行指令](rounds/gen14/GEN15_GEMINI.md) · [原始包指纹与归档边界](rounds/gen14/PROVENANCE.md) · [早期路线图](ROADMAP.md)

本次[完整科研归档 ZIP](research-archives/PROJECT_OMEGA_FULL_ARCHIVE_GEN21_R2_H00_03_R3_V1.zip)及172个原始文件路径已完成同步，逐文件 Git Blob 指纹172/172一致；[最新独立审核](audits/2026-12-04-gen21-r2-h00-03-r3-v1/REVIEW.md)。更早历史轮次的归档边界见各自记录。保留失败，独立验证，不按轮数虚构进度。

