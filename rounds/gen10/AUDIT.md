# Gen-10 独立审查

## 独立执行
原始 gen10_tests.py 六项全部通过（0.080s）。完整 gen10_experiments.py（OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1）在独立副本执行19.33s；worlds_pair_acc、worlds_long_acc、worlds_relabel_acc、worldF_shift_acc 四个完整日志对象与原始文件完全一致。S3配对100/100/100/100/57.14%，L16为100/100/100/100/20%。任意关系表50%均值。时变修订100%。本次训练语料哈希前16字符 e5d275ed2fd08800（原 b0c0ea84244d528a），测试948703bcf1cb4a2d一致，词表50（原53）；BPC参见lm_reproduction.csv。
另从用户第九轮原始包提取 omega_core.py，按原脚本同200组三跳图重新测量：Gen9 54.240ms/686.87KB，Gen10 27.217ms/17.86KB，BFS 5.267ms/2.50KB。tracemalloc为Python分配峰值非RSS，时序及平台相关。Gen10约1.99倍快于Gen9，但约5.17倍慢于BFS。能耗未测。

## 科学与工程审查
1. Ω-Discovery 是有限模仿射/双线性系数枚举（最多1200候选）+ 部分Cayley表约束传播。A/C/D/F/G/H 六世界正好由模仿射规律生成，主要验证强归纳偏置匹配，不是任意未知数学发现。Simple-Symbolic 84.82% vs Ω 92.68%（原报告），预算400 vs1200；应增加同预算搜索、同验证集、群CSP基线及域外规则。World E只有2个测试配对。重标为重新拟合非零样本迁移。
2. 部分表观察不到反例不等于结合律/拉丁方/单位元已经证明。probe选择第一个满足局部阈值的单位元而非证明唯一；闭包可靠性需真实群、正确单位元和性质等条件。最终补零可能造成错误，不能从假设推出实际未知世界的必然真值。规则修订使用新阶段带标签样本，非无监督因果发现；其他基线未获同等适应训练。
3. Transformer分类训练未更新Wq/Wk/Wv，嵌入采用近似更新；LM仅更新Wout/bout/W2，SSM LM仅训练读出。神经长序列部分直接预测序列终点而非与符号引擎同样逐步折叠。输入相同并非算法先验、训练信息及预算等价。不可宣布全面超越Transformer。
4. 真实文本是GPL/Python与Apache许可证，实际180×48训练预测位置及60×48测试位置，词表按训练全文构建，未知字符映射空格。训练预算不同。Ω-LM为对角门控循环+固定混合权重的2/3-gram缓存；与Ω-Discovery分离，缓存增益不等于规则发现促进语言能力。原始权重文件仅保存部分参数；精确语料未随包附带；日志哈希仅16字符。
5. 成本：独立报告训练/搜索均时Transformer 31.507ms、Ω 4.465ms，约7.06倍。86,022 vs24,437,732软件计数不是同一完整执行成本；源代码cost_summary只记录训练/搜索时间，遗漏重标、外推、漂移适应、注册指纹等，计数也非硬件实测。不得声称284倍完整计算节省或能耗优势。
6. 新运行时实测反例：OmegaRuntimeV03(max_registered_ops=1) 连续注册3个相同行为、复杂度3/2/1的不同ID，registry大小1/2/3，简化替换分支绕过容量上限；max_ops_budget=0仍可exec_binary成功。未验证输入范围/任意回调终止，history亦无界。回滚只是删除，不是恢复旧版本；指纹仅有限域行为等价。需修复后才能声称资源受控。
7. 进化实验是3个预设候选的评估，不是自主改写底层；原“隐藏世界”仍同模仿射家族。LM缓存与发现模块尚未集成。能源与新颖性均未证实。

## 原始资产 SHA256（待完整归档）
gen10_experiments.py a658d1bd96a13fee073de9001f314a774714f159c3430face54aa19cdbcdfacd
gen10_raw_logs.json 12b2c6c27d6da602ce872e40c954aaa6f2e8a3a7b57ccecc0eb6aebb3cc83822
omega_discovery.py 45d177d6a8ab385e371da9d2ae42f907faf3169dd4aa82d90dd9aead60bf4b8a
omega_learning.py 2b068dd8c04e8629a1d8e0caac1e91ee63bd0c8ab980dbbec18ae52c4ba9d68e