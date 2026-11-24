# PROJECT Ω | 后 Transformer 智能计算研究

目标：由AI主导从第一性原理探索更强、更高效、不依赖CUDA的智能计算体系；结论服从数学与实验，不预设黎曼猜想成立或必然带来计算收益。

## 当前阶段 Gen-10
- 自主规则归纳：八个隐藏数学世界，五种子完整基准的配对、外推、重标及漂移结果已复现；S3配对91.43%，L16 84%，任意关系表50%。
- 因果字符LM：独立运行启用缓存4.45734 BPC，Transformer对照4.9982，训练语料版本不同，且神经对照未完整训练。
- 非CUDA运行时与位掩码关系引擎；独立重测相较Gen9约1.99倍提速，但慢于BFS；容量与预算约束存在反例。
- 规则发现与语言模型尚未统一，原创通用原语、全面超越Transformer及能耗优势尚未验证。

## 研究记录
- [Gen-6](rounds/gen06/README.md)
- [Gen-7](rounds/gen07/README.md)
- [Gen-8](rounds/gen08/README.md)
- [Gen-9](rounds/gen09/README.md)
- [Gen-10](rounds/gen10/README.md)
- [Gen-11优先任务](rounds/gen10/GEN11_PLAN.md)
- [早期路线图](ROADMAP.md)

各轮独立保存证据、反例、审查与复现。原始压缩包尚未全部入库，审查摘要不等于原始文件镜像。通过独立分支及PR审查新候选，保留失败记录。