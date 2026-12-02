import numpy as np
from collections import defaultdict
from itertools import product
from pathlib import Path
import csv,time,math

# Qubit 0 is least significant bit. Forward oracle uses direct indexed amplitudes.
P={'I':np.eye(2,dtype=complex),'X':np.array([[0,1],[1,0]],complex),'Y':np.array([[0,-1j],[1j,0]],complex),'Z':np.diag([1,-1]).astype(complex)}
H=np.array([[1,1],[1,-1]],complex)/np.sqrt(2)
CX=np.array([[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]],complex)
def matrix(g):
 k,qs,a=g
 if k=='H':return H
 if k=='CX':return CX
 return np.cos(a/2)*P['I']-1j*np.sin(a/2)*P[k[-1]]
def local_table(g):
 u=matrix(g); l=len(g[1]); basis={''.join(s):P[s[0]] if l==1 else np.kron(P[s[0]],P[s[1]]) for s in product('IXYZ',repeat=l)}
 out={}
 for s,p in basis.items():
  v=u.conj().T@p@u; out[s]=[(t,float(c.real)) for t,q in basis.items() if abs(c:=np.trace(q@v)/2**l)>1e-14]
 return out

def backward(n,gates,obs,cap=None):
 d={obs:1.}; peak=1; lost=0.
 for g in reversed(gates):
  qs=g[1]; tab=local_table(g); z=defaultdict(float)
  for s,c in d.items():
   for t,a in tab[''.join(s[q] for q in qs)]:
    r=list(s)
    for q,b in zip(qs,t):r[q]=b
    z[''.join(r)]+=c*a
  d={s:c for s,c in z.items() if c!=0}; peak=max(peak,len(d))
  if cap is not None and len(d)>cap:
   ranked=sorted(d.items(),key=lambda x:(-abs(x[1]),x[0])); lost+=sum(abs(c) for _,c in ranked[cap:]);d=dict(ranked[:cap])
 return sum(c for s,c in d.items() if set(s)<=set('IZ')),peak,lost,len(d)

def forward(n,gates,obs):
 s=np.zeros(1<<n,complex);s[0]=1; idx=np.arange(len(s))
 for k,qs,a in gates:
  q=qs[0];m=1<<q
  if k=='CX':s=s[idx^(((idx>>q)&1)<<qs[1])];continue
  if k=='RZ':s*=np.exp(-.5j*a*(1-2*((idx>>q)&1)));continue
  i=idx[(idx&m)==0];j=i|m;x=s[i].copy();y=s[j].copy()
  if k=='H':s[i]=(x+y)/np.sqrt(2);s[j]=(x-y)/np.sqrt(2)
  elif k=='RX':s[i]=np.cos(a/2)*x-1j*np.sin(a/2)*y;s[j]=-1j*np.sin(a/2)*x+np.cos(a/2)*y
  elif k=='RY':s[i]=np.cos(a/2)*x-np.sin(a/2)*y;s[j]=np.sin(a/2)*x+np.cos(a/2)*y
  else:raise ValueError(k)
 # Direct Pauli action on basis states; no use of backward tables.
 outidx=idx.copy();phase=np.ones(len(s),complex)
 for q,p in enumerate(obs):
  b=(idx>>q)&1
  if p in 'XY':outidx^=1<<q
  if p=='Z':phase*=1-2*b
  if p=='Y':phase*=1j*(1-2*b)
 return float(np.vdot(s[outidx],phase*s).real)

def make(n,kind,seed):
 r=np.random.default_rng(seed);g=[]
 for layer in range(3):
  for q in range(n):
   k='H' if kind=='clifford' else str(r.choice(['RX','RY','RZ']));g.append((k,(q,),float(r.uniform(-2,2))))
  ids=r.permutation(n) if kind!='local' else np.arange(n)
  for a,b in zip(ids[::2],ids[1::2]):g.append(('CX',(int(a),int(b)),0.))
 obs=''.join(str(x) for x in r.choice(list('IXYZ'),size=n,p=[.55,.15,.15,.15]));obs=obs if obs!='I'*n else 'Z'+'I'*(n-1)
 return g,obs

def main():
 rows=[]
 for n in (4,6,8):
  for kind in ('clifford','local','mixed'):
   for seed in range(8):
    g,o=make(n,kind,seed);a=time.perf_counter();ref=forward(n,g,o);fms=(time.perf_counter()-a)*1000
    a=time.perf_counter();v,peak,lost,end=backward(n,g,o);bms=(time.perf_counter()-a)*1000
    w,p16,bound,_=backward(n,g,o,16);err=abs(v-ref);ae=abs(w-ref)
    assert err<1e-10,(n,kind,seed,v,ref);assert ae<=bound+1e-10
    rows.append(dict(n=n,kind=kind,seed=seed,observable=o,reference=ref,exact=v,exact_error=err,peak_terms=peak,final_terms=end,cap16=w,cap16_error=ae,cap16_bound=bound,cap16_peak_before_trim=p16,forward_ms=fms,backward_ms=bms))
 out=Path(__file__).parent
 with (out/'results.csv').open('w',newline='') as f:
  wr=csv.DictWriter(f,fieldnames=rows[0]);wr.writeheader();wr.writerows(rows)
 for n in (4,6,8):
  for kind in ('clifford','local','mixed'):
   rr=[r for r in rows if r['n']==n and r['kind']==kind];print(n,kind,'median peak',np.median([r['peak_terms'] for r in rr]),'max peak',max(r['peak_terms'] for r in rr),'cap16 error max',max(r['cap16_error'] for r in rr),'bound max',max(r['cap16_bound'] for r in rr))
 print('exact agreements',len(rows),'max error',max(r['exact_error'] for r in rows));print('cap16 bound checks',len(rows),'error>0.01',sum(r['cap16_error']>.01 for r in rows))
 stress=[]
 for n in (2,4,6,8,10,12):
  g=[('RX',(q,),np.pi/4) for q in range(n)];v,p,_,_=backward(n,g,'Z'*n);ref=forward(n,g,'Z'*n);assert p==2**n and abs(v-ref)<1e-10;stress.append((n,p,ref));print('product stress',n,p,ref)
 with (out/'stress.csv').open('w',newline='') as f:
  wr=csv.writer(f);wr.writerow(['n','peak_terms','reference']);wr.writerows(stress)
 # One observable Z is not sufficient after H: +/- states share Z but differ in X.
 print('counterexample: |+>,|-> have Z=0; H maps them to |0>,|1> with Z=+1,-1')
if __name__=='__main__':main()
