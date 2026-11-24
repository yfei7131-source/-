"""Exact #CNF with optional decomposition and bounded rank-normalized cache. Not novel."""
from collections import Counter, OrderedDict
from math import prod

def norm(f):
    return tuple(sorted(set(tuple(sorted(set(c))) for c in f if not any(-x in c for x in c))))
def vars_(f): return {abs(x) for c in f for x in c}
def rank_key(f):
    m={v:i+1 for i,v in enumerate(sorted(vars_(f)))}
    return norm(tuple(tuple(m[abs(x)] if x>0 else -m[abs(x)] for x in c) for c in f))
def assign(f,x): return norm(tuple(tuple(y for y in c if y!=-x) for c in f if x not in c))
def components(f):
    groups=[]
    for c in f:
        s={abs(x) for x in c}; cs=[c]; rest=[]
        for vs,cl in groups:
            if vs&s: s|=vs; cs+=cl
            else: rest.append((vs,cl))
        groups=rest+[(s,cs)]
    return [norm(cs) for _,cs in groups]
class CounterSolver:
    def __init__(self,mode='rank',cap=4096,limit=1000000):
        self.mode=mode; self.cap=cap; self.limit=limit; self.cache=OrderedDict(); self.nodes=self.hits=0
    def count(self,f,n):
        if n<0 or any(type(x)!=int or not 1<=abs(x)<=n for c in f for x in c): raise ValueError('invalid literal')
        f=norm(f); return self._count(f)*2**(n-len(vars_(f)))
    def _count(self,f):
        self.nodes+=1
        if self.nodes>self.limit: raise RuntimeError('node budget exhausted (not total ops)')
        if not f: return 1
        if () in f: return 0
        vs=vars_(f)
        key=rank_key(f) if self.mode=='rank' else f
        if self.mode in ('rank','exact') and key in self.cache:
            self.hits+=1; self.cache.move_to_end(key); return self.cache[key]
        unit=next((c[0] for c in f if len(c)==1),None)
        if unit is not None:
            g=assign(f,unit); result=self._count(g)*2**(len(vs)-1-len(vars_(g)))
        else:
            parts=components(f) if self.mode!='dpll' else [f]
            if len(parts)>1: result=prod(self._count(p) for p in parts)
            else:
                freq=Counter(abs(x) for c in f for x in c); v=max(freq,key=lambda x:(freq[x],-x)); result=0
                for x in (v,-v):
                    g=assign(f,x); result+=self._count(g)*2**(len(vs)-1-len(vars_(g)))
        if self.mode in ('rank','exact') and self.cap:
            self.cache[key]=result; self.cache.move_to_end(key)
            if len(self.cache)>self.cap: self.cache.popitem(last=False)
        return result

def brute(f,n):
    return sum(all(any(bool((a>>(abs(x)-1))&1)==(x>0) for x in c) for c in f) for a in range(1<<n))
