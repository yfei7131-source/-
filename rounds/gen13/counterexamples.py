# Run alongside original Gen13 sources.
from omega_runtime import *
from gen13_experiments import *
rt=OmegaRuntimeV06()
rt.register('p',EquivariantProgram('pointer_chain','p',2,56,(1,),anchor_consistent=True))
x=[9,1,2,7,1,3,8,1]
g=lambda x: -1 if x==7 else 7 if x==-1 else x
print(rt.execute_pointer_chain('p',x,1,ExecutionBudget(256)),rt.execute_pointer_chain('p',[g(i) for i in x],1,ExecutionBudget(256)))
rt=OmegaRuntimeV06(total_mem_budget_bytes=48)
print(rt.register('p',EquivariantProgram('pointer_chain','p',2,-1000,(1,))),rt.total_tracked_bytes())
print(rt.register('q',EquivariantProgram('pointer_chain','q',2,900,(1,))),rt.total_tracked_bytes())
rt=OmegaRuntimeV06()
rt.register('p',EquivariantProgram('pointer_chain','p',2,56,(1,)))
x=[1,2]+[3]*10000+[1]
b=ExecutionBudget(32)
print(rt.execute_pointer_chain('p',x,1,b),b.ops_used,len(x))
def pred(s,k):
    q=s[-1]
    for _ in range(k):
        v=next((s[i+1] for i in range(len(s)-3,-1,-1) if s[i]==q and s[i+1]!=q and (k==1 or i>0 and s[i-1]==s[0])),None)
        if v is None: return None
        q=v
    return q
for seed in SEEDS:
    rng=np.random.default_rng(seed)
    tasks=[(gen_task_a_perm_pattern,gen_task_a_perm_pattern),(gen_task_b_nonadj_bind,gen_task_b_nonadj_bind),(lambda n,r,o:gen_task_multihop(2,n,r,o),lambda n,r,o:gen_task_multihop(2,n,r,o)),(lambda n,r,o:gen_task_multihop(3,n,r,o),lambda n,r,o:gen_task_multihop(3,n,r,o)),(gen_task_e_conflict,gen_task_e_conflict),(lambda n,r,o:gen_task_multihop(2,n,r,o),gen_task_f_diamond_dag)]
    scores=[]
    for gen,test in tasks:
        tr,y=gen(40,rng,0);va,vy=gen(15,rng,0);te,ty=test(40,rng,16)
        k=max(range(1,4),key=lambda k:sum(pred(s,k)==z for s,z in zip(va,vy)))
        scores.append((k,sum(pred(s,k)==z for s,z in zip(te,ty))/40,len(set(map(tuple,tr))&set(map(tuple,va)))))
    print(seed,scores)
