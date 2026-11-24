# Gen14 CPU exploratory research — partial
2026-11-24. 执行与自审：GPT-6.2 / ChatGPT；不是 Gemini 输出，也非第三方独立复现。
9 tests passed; exact counts consistent; structural cache benefits on repeated components but loses on random input. Byte model trained, saved/reloaded, yet worse than literal baseline. No new mathematical primitive or unified AI architecture established.

- [实际研究报告](REPORT.md)
- [计数结果](results.csv) / [语言模型结果](lm_results.csv) / [完整成本摘要](EFFICIENCY_ANALYSIS.md)
- [数学正确性与成本条件](INFORMATION_COMPLEXITY.md) / [失败边界](FALSIFICATION.md)
- [核心代码](src/) / [原始包指纹](PROVENANCE.md)
- [Gen15方向](GEN15_DIRECTION.md) / [Gemini执行指令](GEN15_GEMINI.md)

完整本地ZIP另行交付，未镜像全部权重、语料、原始逐样本日志或补丁运行时。
