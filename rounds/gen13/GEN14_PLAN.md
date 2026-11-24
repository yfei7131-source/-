# Gen-14 结构与计算复杂性
优先探究信息结构何时可严格减少计算复杂度，而非扩展固定指针模板。允许淘汰Gen13全部候选。
P0 修复负内存、-1哨兵、长扫描计费、全系统内存和生命周期计量；保存真实语料与完整参数。
P1 研究可辨识的结构商空间/充分统计量：明确任务、等价关系、输入输出、信息损失及恢复成本；证明或反驳结构复用的摊销及最坏情形收益；已有参数化匹配、图索引、动态规划、Datalog、程序合成均为强对照。
P2 变长、多关系、冲突、循环、无解、反向、多解、未见语法与无预设查询位置。统一原始输入，指针输出Transformer及BFS/索引/固定点/三候选基线。同样例与验证预算，去重，独立隐藏测试；避免只考同构。
P3 自主合成与拒识：开放组合、停止条件、可验证IR、候选复杂度成本，训练/验证/隐藏世界独立。区分选模板、程序合成及真正新计算规律。
P4 真实多文档文本，同预算PPM/强压缩器/同骨干结构开关，公平在线和冻结、完整实际编码长度、时间和内存；证明统一机制净贡献。
P5 复杂性：3-SAT/#3-SAT/CSP，结构参数扫描、与DPLL/CDCL/树宽DP/对称破缺等比较。不能从有限实验推断渐近结论。关注OpenAI 2026-10-26 ETH反驳公告及Anthropic 2026-10-27原论文，均称Lean形式化；核查具体命题、版本、假设与独立验证，不能据此认定P=NP或实际加速。https://openai.com/index/building-scientific-understanding-with-academic-communities/ https://hexagonmath.org/2610.00577 。RH：2026-11-21 Lean FRO/Mathlib联合声明确认Alpöge证明正确，CMI正式奖项另行核实；只有明确可计算数学映射才引入。https://leanprover-community.github.io/blog/posts/riemann-hypothesis/ 。P vs NP仍列未解：https://www.claymath.org/millennium/p-vs-np/ 。本轮未自行验证外部Lean证明。
P6 保留失败，CPU无CUDA；能耗无传感器则未测；暂停芯片与大规模训练。至少5独立种子及跨分布数据，预注册判负标准；交付可运行代码、数据、证明/反例、版本、完整日志与哈希。
