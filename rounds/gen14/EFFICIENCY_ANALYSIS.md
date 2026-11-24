# CPU实测摘要
每行5种子均值；计时含 count 内输入检查、规范化、分解、搜索、缓存维护，不含对象构造、数据生成、独立 oracle、单独 tracemalloc pass。峰值为 Python 分配峰值，非RSS；能耗未测。

|分布|n|算法|节点|毫秒|Python峰值字节|
|---|---:|---|---:|---:|---:|
|repeated|6|dpll|25.6|0.171|7779|
|repeated|6|decompose|25.6|0.181|8147|
|repeated|6|exact|23.6|0.178|9910|
|repeated|6|rank|21.4|0.258|13318|
|repeated|12|dpll|193.2|1.146|27565|
|repeated|12|decompose|52.2|0.421|11254|
|repeated|12|exact|48.2|0.798|16590|
|repeated|12|rank|23.4|0.367|17086|
|repeated|18|dpll|1335.0|7.661|79990|
|repeated|18|decompose|77.8|0.599|12654|
|repeated|18|exact|71.8|0.588|22266|
|repeated|18|rank|24.4|0.466|18635|
|random|6|dpll|24.2|0.146|7944|
|random|6|decompose|24.2|0.184|8238|
|random|6|exact|23.6|0.192|10331|
|random|6|rank|22.2|0.344|14651|
|random|12|dpll|156.8|1.022|24549|
|random|12|decompose|150.4|1.268|29275|
|random|12|exact|131.2|1.319|55170|
|random|12|rank|115.2|1.935|75941|
|random|18|dpll|559.2|3.760|51179|
|random|18|decompose|464.0|4.259|61262|
|random|18|exact|365.4|4.230|171626|
|random|18|rank|316.6|16.534|248752|

|模型|协议|加权bits/byte|训练秒|5文档预测秒|checkpoint字节|
|---|---|---:|---:|---:|---:|
|literal|frozen|4.119257|0.144776|1.599123|187039|
|literal|online|2.873451|0.144776|2.016525|187039|
|struct|frozen|4.184584|0.325206|3.583809|187923|
|struct|online|3.206718|0.325206|4.181804|187923|

相同上下文条目不等于相同内存；训练不含保存，测试不含加载；没有实际熵编码。
