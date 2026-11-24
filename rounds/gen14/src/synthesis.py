"""Bounded bottom-up expression synthesis. No universal discovery claim."""
import itertools, random, json, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def synth(points,labels,p=7,max_size=7,budget=50000):
    levels={1:[]};seen=set();tries=0
    for name,fn in [('x',lambda x,y:x),('y',lambda x,y:y),('0',lambda x,y:0),('1',lambda x,y:1)]:
        v=tuple(fn(*t)%p for t in points);levels[1].append((name,v));seen.add(v)
        if v==labels:return name,tries
    for size in range(3,max_size+1,2):
        levels[size]=[]
        for i in range(1,size-1,2):
            j=size-1-i
            for (a,av),(b,bv) in itertools.product(levels[i],levels[j]):
                for op,fn in [('+',lambda a,b:a+b),('-',lambda a,b:a-b),('*',lambda a,b:a*b)]:
                    tries+=1
                    if tries>budget:return None,tries-1
                    v=tuple(fn(x,y)%p for x,y in zip(av,bv))
                    if v in seen:continue
                    seen.add(v);expr=f'({a}{op}{b})';levels[size].append((expr,v))
                    if v==labels:return expr,tries
    return None,tries

def evaluate(expr,x,y,p):
    # trusted expressions emitted solely by above grammar; no user-supplied code
    return eval(expr,{'__builtins__':{}},{'x':x,'y':y})%p

def main():
    rows=[]; data=[]
    for seed in [42,137,256,512,1024]:
        r=random.Random(seed);pts=list(itertools.product(range(7),repeat=2));r.shuffle(pts);train,val,test=pts[:20],pts[20:30],pts[30:]
        for name,fn in [('affine',lambda x,y:x+y+1),('quadratic',lambda x,y:x*x+y),('outside',lambda x,y: int(x<y)),('random',None)]:
            table={t:(fn(*t)%7 if fn else r.randrange(7)) for t in pts}; labels=tuple(table[t] for t in train);t0=time.perf_counter();e,c=synth(train,labels);elapsed=time.perf_counter()-t0
            accept=e is not None and all(evaluate(e,*t,7)==table[t] for t in val)
            rows.append(dict(seed=seed,world=name,expression=e,attempts=c,accepted=accept,test_accuracy=sum(evaluate(e,*t,7)==table[t] for t in test)/len(test) if accept else None,seconds=elapsed))
            data.append(dict(seed=seed,world=name,train=[[list(t),table[t]] for t in train],validation=[[list(t),table[t]] for t in val],test=[[list(t),table[t]] for t in test]))
    (ROOT/'logs/synthesis.json').write_text(json.dumps(rows,indent=2));(ROOT/'data/synthesis.json').write_text(json.dumps(data));print(rows)
if __name__=='__main__':main()
