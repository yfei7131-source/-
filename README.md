# PROJECT Ω | 后 Transformer 智能计算研究

目标：AI 主导，从第一性原理发现新智能计算规律；CPU 优先、硬件无关、非 CUDA 依赖，待数学机制及模型验证成熟后才研发专用硬件。不预设任何猜想或候选机制成立。

## 当前科研阶段（2026-12-02）
[统一科研进度 PROJECT_STATUS.md](PROJECT_STATUS.md) · [Gen-16 研究交接](rounds/gen16/README.md) · [Ω-Q 量子计算研究](quantum/README.md)

## 当前阶段 Gen-15（2026-12-02 Ω-UQM 原始成果已归档，部分通过审查）
Gen-15 的 Gemini 原始交付现存于 [rounds/gen15](rounds/gen15/)：32 个文件，31 项 SHA256 原始校验通过，全部 Git Blob 与 ZIP 解包原件一致。Ω-UQM 为候选架构，尚未冻结；无全面超越 Transformer 或原创基础数学原语的证明。下一步 Gen-16 已有任务书，尚无实验交付。2026-11-24 旧版 Ω-LM-0.2 的独立审查另存于 [历史审查档案](audits/gen15/2026-11-24-omega-lm02/)，不得与新版结果混用。

## Gen-14 历史基线
Gen1–13 由 Gemini 执行，ChatGPT 进行阶段性独立审查（实际复现范围见各轮）；Gen14 由 GPT-6.2 执行与自审，待 Gemini 独立复现。
- 30 个 CNF、120 次计数算法运行，重复结构获益，随机结构规范化反而慢；已有对称分量缓存先例。
- CPU 字节模型训练、保存、加载和生成闭环建立，但结构候选弱于普通字面模型，不能对话。
- 尚无原创基础数学原语、统一智能架构、全面超越 Transformer 或能耗优势证据。
- Gen15 原研究计划：Gemini 独立复现、精确低秩边界表示、成本驱动计算选择、统一学习机制的可证伪测试。

## 档案
[Gen6](rounds/gen06/README.md) · [Gen7](rounds/gen07/README.md) · [Gen8](rounds/gen08/README.md) · [Gen9](rounds/gen09/README.md) · [Gen10](rounds/gen10/README.md) · [Gen11](rounds/gen11/README.md) · [Gen12](rounds/gen12/README.md) · [Gen13](rounds/gen13/README.md) · [Gen14](rounds/gen14/README.md)

[Gen15 执行指令](rounds/gen14/GEN15_GEMINI.md) · [原始包指纹与归档边界](rounds/gen14/PROVENANCE.md) · [早期路线图](ROADMAP.md)

GitHub 保存审查证据与选定核心源码，不等于历轮完整 ZIP 镜像。保留失败，独立验证，不按轮数虚构进度。
