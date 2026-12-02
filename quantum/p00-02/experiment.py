import numpy as np, csv, time, pathlib
from statistics import median
H=np.array([[1,1],[1,-1]],complex)/np.sqrt(2)
X=np.array([[0,1],[1,0]],complex)
CX=np.array([[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]],complex)
def ry(a): return np.array([[np.cos(a/2),-np.sin(a/2)],[np.sin(a/2),np.cos(a/2)]],complex)
def circuit(n,depth,seed,kind):
 r=np.random.default_rng(seed); g=[]
 for _ in range(depth):
  for q in range(n): g.append(((q,),ry(r.uniform(-np.pi,np.pi))))
  if kind=='local': pairs=[(q,q+1) for q in range(n-1) if q//3==(q+1)//3]
  else: pairs=list(zip(r.permutation(n)[::2],r.permutation(n)[1::2])); pairs=[(int(a),int(b)) for a,b in pairs if a!=b]
  for a,b in pairs: g.append(((a,b),CX))
 return g
def run(n,g,obs):
 s=np.zeros(2**n,complex);s[0]=1
 for qs,u in g:
  order=list(qs)+[q for q in range(n) if q not in qs]; inv=np.argsort(order)
  s=(u@s.reshape([2]*n).transpose(order).reshape(2**len(qs),-1)).reshape([2]*n).transpose(inv).reshape(-1)
 p=np.abs(s.reshape([2]*n))**2; a=np.moveaxis(p,obs,0).reshape(2,-1).sum(axis=1);return float(a[0]-a[1])
def cone(g,obs):
 active={obs}; chosen=[]
 for qs,u in reversed(g):
  if active.intersection(qs): active.update(qs);chosen.append((qs,u))
 idx={q:i for i,q in enumerate(sorted(active))}
 return len(active),[(tuple(idx[q] for q in qs),u) for qs,u in reversed(chosen)],idx[obs]
def main():
 rows=[]
 for n in (6,9,12):
  for kind in ('local','mixed'):
   for seed in range(10):
    g=circuit(n,4,seed,kind); t=[];u=[]
    for _ in range(3):
     a=time.perf_counter();v=run(n,g,0);t.append(time.perf_counter()-a)
     a=time.perf_counter();k,gg,q=cone(g,0);w=run(k,gg,q);u.append(time.perf_counter()-a)
    err=abs(v-w);assert err<1e-10,(n,kind,seed,err)
    rows.append(dict(n=n,kind=kind,seed=seed,gates=len(g),cone_gates=len(gg),cone_qubits=k,error=err,full_ms=median(t)*1000,cone_ms=median(u)*1000))
 out=pathlib.Path(__file__).with_name('results.csv')
 with out.open('w',newline='') as f: wr=csv.DictWriter(f,fieldnames=rows[0]);wr.writeheader();wr.writerows(rows)
 for n in (6,9,12):
  for kind in ('local','mixed'):
   rr=[r for r in rows if r['n']==n and r['kind']==kind]; print(n,kind,'cone median',median(r['cone_qubits'] for r in rr),'speedup median',round(median(r['full_ms']/r['cone_ms'] for r in rr),2),'maxerr',max(r['error'] for r in rr))
 print('PASS',len(rows))
if __name__=='__main__':main()
