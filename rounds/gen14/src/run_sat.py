import json,random,time,statistics,tracemalloc
from pathlib import Path
from solver import *
ROOT=Path(__file__).resolve().parents[1]
SEEDS=[42,137,256,512,1024]
def random_formula(r,n,m):
    return [tuple(v*r.choice([-1,1]) for v in r.sample(range(1,n+1),3)) for _ in range(m)]
def shifted(f,b): return [tuple((abs(x)+b)*(1 if x>0 else -1) for x in c) for c in f]
rows=[]; data=[]
# preregistered comparison: 5 seeds, two families, 3 sizes, 4 algorithms.
for seed in SEEDS:
    rng=random.Random(seed)
    for family in ('repeated','random'):
        base=random_formula(rng,6,10)
        for n in (6,12,18):
            f=sum([shifted(base,i) for i in range(0,n,6)],[]) if family=='repeated' else random_formula(rng,n,2*n)
            data.append(dict(seed=seed,family=family,n=n,clauses=f))
            truth=brute(f,n) if n<=12 else (brute(base,6)**(n//6) if family=='repeated' else None)
            counts=[]
            for mode in ('dpll','decompose','exact','rank'):
                s=CounterSolver(mode); t=time.perf_counter_ns(); a=s.count(f,n); elapsed=(time.perf_counter_ns()-t)/1e6
                # separate memory pass; not included in timing
                tracemalloc.start(); m=CounterSolver(mode); assert m.count(f,n)==a; _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
                if truth is not None: assert a==truth,(f,a,truth)
                counts.append(a); rows.append(dict(seed=seed,family=family,n=n,mode=mode,count=a,nodes=s.nodes,hits=s.hits,ms=elapsed,peak_python_bytes=peak,oracle_checked=truth is not None))
            assert len(set(counts))==1
(ROOT/'data/sat.json').write_text(json.dumps(data));(ROOT/'logs/sat.json').write_text(json.dumps(rows,indent=2))
for family in ('repeated','random'):
    for n in (6,12,18):
        print(family,n,[(mode,round(statistics.mean(r['nodes'] for r in rows if r['family']==family and r['n']==n and r['mode']==mode),1),round(statistics.mean(r['ms'] for r in rows if r['family']==family and r['n']==n and r['mode']==mode),3)) for mode in ('dpll','decompose','exact','rank')])
