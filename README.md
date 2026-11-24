# PROJECT Ω | 后 Transformer 智能计算研究

目标：由AI主导从第一性原理探索更强、更高效、不依赖CUDA的智能计算体系；结论服从数学与实验，不预设黎曼猜想成立或必然带来计算收益。

## 当前阶段 Gen-12
- Ω-VKG：PPM-C + 固定变量槽触发器 + 对角SSM + 熵门控。7项测试通过，完整CPU基准独立重跑28.36秒。
- 法律文本冻结：Ω无门控2.9489 BPC，Transformer3.6675，PPM3.0115。技术文本在线：PPM2.1508，Ω完整2.1810（独立重跑）。
- 独立变量槽消融：冻结无贡献，在线单种子收益极小；未见符号100%依赖人工键值规则。33%神经步跳过不等于整体成本同比减少。发现运行时预算反例。
- 研究尚未建立独立原创数学原语、全面超越Transformer或能耗优势。Gen13优先探索可学习的符号不变结构与低成本预测。

## 研究记录
- [Gen-6](rounds/gen06/README.md)
- [Gen-7](rounds/gen07/README.md)
- [Gen-8](rounds/gen08/README.md)
- [Gen-9](rounds/gen09/README.md)
- [Gen-10](rounds/gen10/README.md)
- [Gen-11](rounds/gen11/README.md)
- [Gen-12](rounds/gen12/README.md)
- [Gen-13优先任务](rounds/gen12/GEN13_PLAN.md)
- [早期路线图](ROADMAP.md)

各轮独立保存证据、反例、审查与复现。原始压缩包尚未全部入库，审查摘要不等于原始文件镜像。通过独立分支及PR审查新候选，保留失败记录。