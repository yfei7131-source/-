# Run with Gen15 original src on PYTHONPATH; independent minimal examples.
from omega_unified_lm import OmegaLM02
from omega_complexity import solve_boundary_quotient_lowrank
m=OmegaLM02(vocab_size=4,use_literal=False,use_structural=True,use_pointer=False)
m.fit_stream([0,1,0,1,0,1])
d,_=m.predict_dist([0,1,0])
print("probability mass",sum(m._prob_of(d,j) for j in range(4)),d)
m=OmegaLM02(vocab_size=128,use_literal=False,use_structural=False,use_pointer=True)
print("untrained pointer",m.predict_next_argmax([1,60,2,61,1,62,2,63,1,60,2]))
w=(.98,.01,.01);L=[.4,.39,.21];S=[0,.99,.01];P=[.1,.88,.02]
print("theorem3 counterexample",[sum(a*b for a,b in zip(w,x)) for x in zip(L,S,P)],w[0]*L[0],w[2]*P[1])
for f,n in [([],20),([(3,)],2),([(0,)],2)]:
    r=solve_boundary_quotient_lowrank(f,n,time_budget_ms=0)
    print("invalid/zero-budget",f,n,r.count,r.aborted)
try: OmegaLM02(max_contexts_lit=0).fit_stream([0,1])
except Exception as e: print("zero-cap",repr(e))
m=OmegaLM02(vocab_size=4);m.fit_stream([1,2,9]);print("invalid token",m.unigram)
