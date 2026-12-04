import sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'gen21_run'/'src'))
sys.path.insert(0,str(Path(__file__).parent/'gen21_run'/'src'/'gen20_ref'))
from omega_lpm_gen21 import OmegaLPMGen21,parse_fewshot_mdl
from preregistered_blind_suite_gen21 import build_wake_tasks_gen21,build_blind_suite_gen21
m=OmegaLPMGen21(1800,allow_binary_macros=True,use_mitm=True); m.wake_sleep_train_library(build_wake_tasks_gen21(),max_macros=4)
results=[]
for seeds in [[42,101,202,303,404],[719,887]]:
    cases=[(cat,p,t) for seed in seeds for cat,items in build_blind_suite_gen21(seed).items() if cat[:2] in ('B1','B2','B3','B4','B5','B6') for p,t,_ in items]
    for name,mac in [('MITM_only',None),('Full',m.library.macros)]:
        mod=OmegaLPMGen21(500000,12.,macros=mac,use_mitm=True); n=ok=wr=ab=over=0; elapsed=0.; groups={}
        for cat,p,t in cases:
            start=time.process_time(); r=mod.solve_episode(p,max_output_bytes=64); dt=(time.process_time()-start)*1000; elapsed+=dt; over+=dt>12.; n+=1
            a=groups.setdefault(cat,[0,0,0,0]); a[0]+=1
            if r['output']==t:ok+=1;a[1]+=1
            elif r['output']=='<ABSTAIN>':ab+=1;a[3]+=1
            else:wr+=1;a[2]+=1
        row=dict(seeds=seeds,model=name,total=n,correct=ok,wrong=wr,abstain=ab,ms_per_episode=elapsed/n,episodes_over_12ms=over,groups=groups);results.append(row); print(json.dumps(row),flush=True)
for sep in ['@@@','◊◊',' |NEXT| ','  ', 'RECORD']:
    prompt=sep.join(['copy(abc)=abc','copy(def)=def','copy(ghi)=']);print('SEP',repr(sep),repr(parse_fewshot_mdl(prompt)),repr(m.solve_episode(prompt,max_output_bytes=64)),flush=True)
Path('/mnt/data/omega_audit/gen21_independent.json').write_text(json.dumps(results,indent=2))
