# PROJECT Ω | 后 Transformer 智能计算研究

目标：由AI主导从第一性原理探索更强、更高效、不依赖CUDA的智能计算体系；结论服从数学与实验，不预设黎曼猜想成立或必然带来计算收益。

## 当前阶段 Gen-11
- 误差驱动规则归纳已接入因果字符预测；7项测试通过，完整CPU实验独立重跑47.53秒。
- 八个数学世界逐种子复现；域外随机表5.45%，5/5标记UNDERDETERMINED。
- 法律文本冻结BPC：完整训练Transformer 3.7079，Ω完整系统4.3745。技术文本独立在线重跑：普通n-gram缓存3.4188，自动规则5.1999，Ω完整系统5.5653。
- 核心缺口：规则学习尚不胜普通缓存，完整系统墙钟仍慢，资源管理及公平对照需修复；尚未发现原创通用计算原语或证实能耗领先。

## 研究记录
- [Gen-6](rounds/gen06/README.md)
- [Gen-7](rounds/gen07/README.md)
- [Gen-8](rounds/gen08/README.md)
- [Gen-9](rounds/gen09/README.md)
- [Gen-10](rounds/gen10/README.md)
- [Gen-11](rounds/gen11/README.md)
- [Gen-12优先任务](rounds/gen11/GEN12_PLAN.md)
- [早期路线图](ROADMAP.md)

各轮独立保存证据、反例、审查与复现。原始压缩包尚未全部入库，审查摘要不等于原始文件镜像。通过独立分支及PR审查新候选，保留失败记录。