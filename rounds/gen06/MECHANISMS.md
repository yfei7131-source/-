# Gen-6 核心数学机制（Gemini 报告提炼）

## 七条设计公理
A1 信息产生与湮灭：有限状态容量要求选择性删除或合并。
A2 关系建立：采用类型化态射，而不是只用内积相似度。
A3 输入驱动的结构态射：允许输入改变拓扑、槽位分配、算子连线。
A4 结构即计算：以关系复合进行推理。
A5 非破坏性保留：局部改写不应造成无关结构全局衰减。
A6 离散结构的平滑可训练性：寻求可微信用分配。
A7 任务自适应执行派发：动态选择检索、组合、群转移或压缩。
这些是设计约束，不是已经证明的数学公理系统。

## 信息价值理论
设历史 H、事件 e、未来查询分布 Q、查询标签 Y_q。
- 即时惊奇度 S(e) = -log P(e|H)。
- 未来任务价值 V_Q(e|H) = E_q[I(Y_q; e | H,q)]。
- 条件描述长度 K(e|H)。
- 可恢复性 R(e;S_T) = I(e;S_T)/H(e)（分母非零时）。
- 推理必要性 Δ_inf(e) = L(S_T 去除 e) - L(S_T)。

反例 T2：重复三次的键值块惊奇度低但决定末端答案。反例 T3：18 个高熵罕见符号与答案无关。其工程含义是惊奇度与下游价值不同，记忆驱逐策略应学习延迟信用，而非只追踪即时新奇度。实验优势局部成立，不等于普适定理。

## ATRA — Algebraic Term-Rewriting & Contraction Algebra
状态 A_t∈[-1,1]^(r×r)，秩一写入 R_t=b_t a_t^T。
$$A_t=\\tanh(d_t A_{t-1}+v_t[R_t+\\eta_t(A_{t-1}R_t+R_tA_{t-1})]).$$
读出 A_t q_t，投影后残差输出。秩一化简使每步时间 O(r²)，状态空间 O(r²)。tanh 逐元素有界；不能据此推出谱范数≤1或长期梯度稳定。报告 T5 失败，跨 token 键值绑定被列为待检验机制，不是已证明表达力下界。

## FV-DSR — Future-Value-Gated Dynamic Slot-Graph Rewriting
状态 K,V,ν；未来价值预测 v_hat=σ(hWval+bval)，匹配混合系数 c=σ(hWmatch+bmatch)，τ=5。
a_m=softmax(τ K k)，a_e=softmax(-τν)，g=σ(τ(v_hat-ν))。
w=g⊙[c a_m+(1-c)a_e]。
K'=(1-w)K+w k，V'=(1-w)V+w v，ν'=(1-w)ν+w v_hat（按槽广播）。
读出 softmax(τ K' q)^T V'。时间 O(NMd)，状态 O(Md)，非线性串行。值向量有界需输入/投影有界假设；凸组合本身不证明任意参数下统一界。当前价值由当前输入投影产生，尚非完整上下文价值估计。

## CGM — Data-Driven Self-Routing Computation-Graph Morphism
异质算子池 ATRA、DeltaProduct、DiagonalSSM；π_t=softmax(router(x_t))。
$$y_t=x_t+\\sum_k\\pi_{t,k}(x_t)\\Delta O_k(x_t,S_{t-1}^{(k)}).$$
当前实现为全部子模块计算后软融合，而非真正稀疏执行或自主拓扑生成。原报告时间 O(N(r²+S))，空间 O(r²+S)，需要实测同预算比较。

## 原创性边界
Gemini 报告关联 H2O、NTM/DNC、Titans、在线传递闭包、fast weights 与动态路由。当前未独立核验其文献检索覆盖率；不可声称首创或突破。保留其局部形式差异作为待检验假设。
