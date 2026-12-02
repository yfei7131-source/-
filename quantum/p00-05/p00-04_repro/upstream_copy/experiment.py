import csv,math,time,random,sys,json,platform
from pathlib import Path
from collections import Counter
import numpy as np
from previous import forward,local_table
O=Path(__file__).parent; METHODS=['dense','factor','hybrid']; TOL=1e-10
start=time.perf_counter()
TABLE={k:local_table((k,(0,) if k=='H' else (0,1),0.)) for k in ('H','CX')}
for tab in TABLE.values():
 for key,val in tab.items():
  assert len(val)==1 and abs(abs(val[0][1])-1)<TOL
  tab[key]=(val[0][0],int(round(val[0][1])))
SETUP=time.perf_counter()-start
# Independent tensor-axis oracle; independently defined matrices.
def oracle(n,g,o):
 st=np.zeros((2,)*n,complex);st[(0,)*n]=1
 P={'I':np.eye(2),'X':np.array([[0,1],[1,0]]),'Y':np.array([[0,-1j],[1j,0]]),'Z':np.diag([1,-1])}
 def apply(st,qs,u):
  a=[n-1-q for q in qs];p=a+[i for i in range(n) if i not in a]
  return (u@st.transpose(p).reshape(2**len(a),-1)).reshape((2,)*n).transpose(np.argsort(p))
 for k,qs,a in g:
  if k=='H':u=np.array([[1,1],[1,-1]])/math.sqrt(2)
  elif k=='CX':u=np.array([[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]])
  else:u=math.cos(a/2)*P['I']-1j*math.sin(a/2)*P[k[-1]]
  st=apply(st,qs,u)
 v=st
 for q,p in enumerate(o):
  if p!='I':v=apply(v,(q,),P[p])
 return float(np.vdot(st.ravel(),v.ravel()).real)
def cliff(g,o):
 s=list(o);c=1
 for k,qs,a in reversed(g):
  t,d=TABLE[k][''.join(s[q] for q in qs)];c*=d
  for q,p in zip(qs,t):s[q]=p
 return float(c if all(p in 'IZ' for p in s) else 0)
def plan(n,g,o):
 S={q for q,p in enumerate(o) if p!='I'};keep=[]
 for gate in reversed(g):
  if any(q in S for q in gate[1]):keep.append(gate);S.update(gate[1])
 parent={q:q for q in S}
 def root(q):
  while parent[q]!=q:q=parent[q]
  return q
 for k,qs,a in keep:
  for q in qs[1:]:parent[root(q)]=root(qs[0])
 groups={}
 for q in sorted(S):groups.setdefault(root(q),[]).append(q)
 by={key:[] for key in groups}
 for k,qs,a in reversed(keep):by[root(qs[0])].append((k,qs,a))
 result=[]
 for key,qs in groups.items():
  m={q:i for i,q in enumerate(qs)};gg=[(k,tuple(m[q] for q in z),a) for k,z,a in by[key]]
  result.append((len(qs),gg,''.join(o[q] for q in qs),all(k in TABLE for k,_,_ in gg)))
 return result
def execute(pl,hy):
 v=1.
 for n,g,o,c in pl:v*=cliff(g,o) if hy and c else forward(n,g,o)
 return v
def fixed(m,n,g,o):return forward(n,g,o) if m=='dense' else execute(plan(n,g,o),m=='hybrid')
def features(n,g,pl):
 fw=sum((len(gg)+1)*2**m for m,gg,_,_ in pl);hy=sum((len(gg)+1)*(1 if c else 2**m) for m,gg,_,c in pl)
 return np.array([1.,np.log1p((len(g)+1)*2**n),np.log1p(fw),np.log1p(hy),np.log1p(len(g)),np.log1p(len(pl)),np.log1p(max((m for m,_,_,_ in pl),default=0)),np.log1p(sum(len(gg) for _,gg,_,_ in pl))])
def make(n,f,seed):
 r=np.random.default_rng(seed);g=[]
 for l in range(3):
  for q in range(n):g.append(('H',(q,),0.) if f=='clifford' or (f=='hybrid' and q<n//2) else (str(r.choice(['RX','RY','RZ'])),(q,),float(r.uniform(-2,2))))
  if f=='product':pairs=[]
  elif f=='blocks':pairs=[(q,q+1) for q in range(0,n-1,2)]
  elif f=='hybrid':a=list(range(n//2));b=list(range(n//2,n));pairs=list(zip(a[:-1],a[1:]))+list(zip(b[::2],b[1::2]))
  elif f=='latebridge':pairs=[(q,q+1) for q in range(l%2,n-1,2)]
  else:p=r.permutation(n);pairs=list(zip(p[::2],p[1::2]))
  for a,b in pairs:g.append(('CX',(int(a),int(b)),0.))
 if f=='latebridge':g.append(('CX',(0,n-1),0.))
 o='Z'+'I'*(n-1) if f=='localobs' else ''.join(r.choice(list('IXYZ'),n));o=o if o!='I'*n else 'Z'+'I'*(n-1)
 return g,o
def measured(fn):
 a=time.perf_counter_ns();v=fn();return v,(time.perf_counter_ns()-a)/1e6
def cases(fs,seeds):return [(n,f,s,*make(n,f,s)) for n in (6,10,14) for f in fs for s in seeds]
def save(name,rr):
 with (O/name).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=rr[0]);w.writeheader();w.writerows(rr)
def run():
 fs=['product','blocks','clifford','mixed','localobs'];train=cases(fs,range(4));test=cases(fs+['hybrid','latebridge'],range(100,104));rng=random.Random(44);x=[];y=[];rows=[];start=time.perf_counter()
 for n,f,s,g,o in train:
  X=features(n,g,plan(n,g,o));ts={m:[] for m in METHODS};ref=oracle(n,g,o)
  for i in range(3):
   order=METHODS.copy();rng.shuffle(order)
   for m in order:
    v,t=measured(lambda:fixed(m,n,g,o));assert abs(v-ref)<TOL;ts[m].append(t)
  x.append(X);y.append([np.log(np.median(ts[m])) for m in METHODS]);rows.append(dict(n=n,family=f,seed=s,reference=ref,**{m+'_ms':float(np.median(ts[m])) for m in METHODS}))
 X=np.array(x);Y=np.array(y);reg=np.eye(X.shape[1])*.1;reg[0,0]=0;W=np.linalg.solve(X.T@X+reg,X.T@Y);train_s=time.perf_counter()-start
 def adaptive(n,g,o):
  pl=plan(n,g,o);m=METHODS[int(np.argmin(features(n,g,pl)@W))];return (forward(n,g,o) if m=='dense' else execute(pl,m=='hybrid')),m
 rr=[]
 for n,f,s,g,o in test:
  ref=oracle(n,g,o);ts={m:[] for m in METHODS+['adaptive']};err=0.;choices=[]
  for i in range(3):
   order=list(ts);rng.shuffle(order)
   for m in order:
    if m=='adaptive':(v,ch),t=measured(lambda:adaptive(n,g,o));choices.append(ch)
    else:v,t=measured(lambda:fixed(m,n,g,o))
    err=max(err,abs(v-ref));assert err<TOL,(n,f,s,m,err);ts[m].append(t)
  assert len(set(choices))==1
  ms={m+'_ms':float(np.median(ts[m])) for m in ts};best=min(METHODS,key=lambda m:ms[m+'_ms']);pl=plan(n,g,o)
  rr.append(dict(split='ood' if f not in fs else 'test',n=n,family=f,seed=s,reference=ref,error=err,components=len(pl),clifford_components=sum(c for _,_,_,c in pl),max_component=max((m for m,_,_,_ in pl),default=0),choice=choices[0],winner=best,regret=ms['adaptive_ms']/ms[best+'_ms'],**ms))
 save('train.csv',rows);save('test.csv',rr);summary={}
 for label,subset in [('all',rr),('test',[r for r in rr if r['split']=='test']),('ood',[r for r in rr if r['split']=='ood'])]+[(f,[r for r in rr if r['family']==f]) for f in fs+['hybrid','latebridge']]:
  sums={m:sum(r[m+'_ms'] for r in subset) for m in METHODS+['adaptive']};summary[label]=dict(count=len(subset),total_ms=sums,fastest_fixed=min(METHODS,key=lambda m:sums[m]),speed_vs_dense=sums['dense']/sums['adaptive'],speed_vs_best_fixed=min(sums[m] for m in METHODS)/sums['adaptive'],choices=dict(Counter(r['choice'] for r in subset)),winner_matches=sum(r['choice']==r['winner'] for r in subset),median_regret=float(np.median([r['regret'] for r in subset])),max_error=max(r['error'] for r in subset))
 meta=dict(python=sys.version,numpy=np.__version__,platform=platform.platform(),setup_s=SETUP,training_s=train_s,train_count=len(train),test_count=len(test),weights=W.tolist(),summary=summary);(O/'summary.json').write_text(json.dumps(meta,indent=2));print(json.dumps(meta,indent=2))
if __name__=='__main__':run()
