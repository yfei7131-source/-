from model import *
import sysconfig,time,statistics,zlib,tracemalloc
ROOT=Path(__file__).resolve().parents[1]
# exact local Python source snapshots: independent files, no train/test windows crossing documents.
stdlib=Path(sysconfig.get_path('stdlib'))
train_files=['statistics.py','difflib.py','fractions.py']; test_files=['decimal.py','random.py','textwrap.py','functools.py','pathlib.py']
# decimal.py can be short; actual sizes recorded
for f in train_files+test_files:
    if (ROOT/'data'/f).exists(): continue
    p=stdlib/f
    if not p.is_file():
        if f=='pathlib.py':p=stdlib/'pathlib'/'__init__.py'
        else: raise FileNotFoundError(p)
    (ROOT/'data'/f).write_bytes(p.read_bytes()[:12000 if f in train_files else 3000])
rows=[]
for structure in (False,True):
    m=ByteLM(structure);t=time.perf_counter()
    for f in train_files:m.train((ROOT/'data'/f).read_bytes())
    train_s=time.perf_counter()-t;name='struct' if structure else 'literal';path=ROOT/'weights'/f'{name}.json';m.save(path)
    assert ByteLM.load(path).predict(b'def ')==m.predict(b'def ')
    for f in test_files:
        data=(ROOT/'data'/f).read_bytes()
        for online in (False,True):
            clone=ByteLM.load(path);t=time.perf_counter();bpc=clone.evaluate(data,online);sec=time.perf_counter()-t
            rows.append(dict(model=name,file=f,n=len(data),online=online,bits_per_byte=bpc,train_seconds=train_s,test_seconds=sec,checkpoint_bytes=path.stat().st_size,contexts=len(clone.table)))
    (ROOT/'logs'/f'generation_{name}.txt').write_text(repr(m.generate(b'def ',160)))
(ROOT/'logs/lm.json').write_text(json.dumps(rows,indent=2));print(rows)
