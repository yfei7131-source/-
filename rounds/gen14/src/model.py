"""Bounded context-count byte LM with rank-normalized repetition patterns. Not a general AI."""
from collections import OrderedDict,Counter
import random,math,json
from pathlib import Path

def roles(s):
    m={}; rev=[]; seq=[]
    for c in s:
        if c not in m: m[c]=len(rev);rev.append(c)
        seq.append(m[c])
    return tuple(seq),rev
class ByteLM:
    def __init__(self,structure=True,cap=4096,k=5):
        self.structure=structure;self.cap=cap;self.k=k;self.table=OrderedDict();self.history=[]
    def keys(self,h):
        for k in range(min(len(h),self.k),-1,-1):
            w=tuple(h[-k:]) if k else ()
            yield (0,w),None
            if self.structure and k>=2:
                c,r=roles(w);yield (1,c),r
    def update(self,h,y):
        for key,rev in self.keys(h):
            target=y if rev is None else rev.index(y) if y in rev else -1
            if key not in self.table:self.table[key]=Counter()
            d=self.table[key];d[target]+=1;self.table.move_to_end(key)
            if len(self.table)>self.cap:self.table.popitem(last=False)
    def predict(self,h):
        p=[1/256]*256
        # interpolate progressively longer contexts; no mutation during prediction
        for key,rev in reversed(list(self.keys(h))):
            d=self.table.get(key)
            if not d:continue
            n=sum(d.values()); lam=n/(n+8)
            if rev is None:
                q=[d.get(i,0)/n for i in range(256)]
            else:
                # distribute NOVEL mass using current literal/backoff distribution
                rem=1-sum(p[i] for i in rev)
                q=[(d.get(-1,0)/n)*v/max(rem,1e-15) for v in p]
                for j,i in enumerate(rev):q[i]=d.get(j,0)/n
            p=[(1-lam)*a+lam*b for a,b in zip(p,q)]
        z=sum(p);return [x/z for x in p]
    def train(self,data):
        h=[]
        for y in data:self.update(h,y);h=(h+[y])[-self.k:]
    def evaluate(self,data,online=False):
        h=[];loss=0
        for y in data:
            p=self.predict(h);loss-=math.log2(p[y]);
            if online:self.update(h,y)
            h=(h+[y])[-self.k:]
        return loss/len(data)
    def save(self,path):
        Path(path).write_text(json.dumps(dict(structure=self.structure,cap=self.cap,k=self.k,table=[(a,list(b),list(c.items())) for (a,b),c in self.table.items()])))
    @classmethod
    def load(cls,path):
        d=json.loads(Path(path).read_text());m=cls(d['structure'],d['cap'],d['k']);m.table=OrderedDict(((a,tuple(b)),Counter(dict(c))) for a,b,c in d['table']);return m
    def generate(self,prompt,n=120,seed=42):
        r=random.Random(seed);h=list(prompt[-self.k:]);out=[]
        for _ in range(n):
            y=r.choices(range(256),weights=self.predict(h))[0];out.append(y);h=(h+[y])[-self.k:]
        return bytes(out)
