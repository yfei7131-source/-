import sys,time,json
from pathlib import Path
root=Path(__file__).parent/'gen21_run'/'src'; sys.path[:0]=[str(root/'gen20_ref'),str(root)]
from omega_lpm_gen21 import OmegaLPMGen21
from preregistered_blind_suite_gen21 import build_wake_tasks_gen21,build_blind_suite_gen21
learn=OmegaLPMGen21(1800,allow_binary_macros=True,use_mitm=True);learn.wake_sleep_train_library(build_wake_tasks_gen21(),max_macros=4)
rows=[]
for name,lib in [('MITM_only',None),('Full',learn.library.macros)]:
    m=OmegaLPMGen21(1800,macros=lib,use_mitm=True); d={}; t0=time.process_time()
    for seed in [42,101,202,303,404]:
        for cat,items in build_blind_suite_gen21(seed).items():
            a=d.setdefault(cat,[0,0,0,0]);
            for p,t,_ in items:
                r=m.solve_episode(p,max_output_bytes=64);a[0]+=1
                a[1 if r['output']==t else 3 if r['output']=='<ABSTAIN>' else 2]+=1
    row={'model':name,'cpu_ms':(time.process_time()-t0)*1000,'groups':d};rows.append(row);print(json.dumps(row),flush=True)
Path(__file__).with_suffix('.json').write_text(json.dumps(rows,indent=2))
