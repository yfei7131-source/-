import sys,time,json,collections,pathlib
p=pathlib.Path(__file__).parent/'PROJECT_OMEGA_GEN21_R1';sys.path[:0]=[str(p/'src'),str(p/'tests')]
from omega_lpm_r1 import OmegaLPMR1
from preregistered_suite_r1 import build_wake_tasks_r1,build_validation_tasks_r1,build_blind_suite_r1
m=OmegaLPMR1();m.wake_sleep_train_library(build_wake_tasks_r1(2026),max_macros=4);clean=m.library.macros
c=OmegaLPMR1(1800,12,macros=clean,autonomous_gating=True);c.calibrate_on_validation(build_validation_tasks_r1(9001));cal=c.library.macros
rows=[]
for seed in [42,101,719]:
 suite=build_blind_suite_r1(seed)
 for name,mac,g in [('A',None,False),('B',clean,False),('C',cal,True)]:
  model=OmegaLPMR1(500000,12,macros=mac,autonomous_gating=g)
  for cat,items in suite.items():
   if not cat.startswith(('B1_','B2_','B5_','B6_','N1_','N2_','N3_')):continue
   for pr,tg,tag in items:
    t=time.process_time();r=model.solve_episode(pr);ms=(time.process_time()-t)*1000
    rows.append(dict(seed=seed,model=name,category=cat,output=r['output'],target=tg,external_cpu_ms=ms,internal_cpu_ms=r['e2e_cpu_ms'],over=ms>12,reported_over=(r['e2e_cpu_ms']>12 and r['output']!='<ABSTAIN>'),prompt=pr))
for name in 'ABC':
 r=[x for x in rows if x['model']==name];n=[x for x in r if x['category'].startswith('N3_')];print(name,len(r),sum(x['output']==x['target'] for x in r),sum(x['external_cpu_ms'] for x in r)/len(r),'over',sum(x['over'] for x in r),'reported',sum(x['reported_over'] for x in r),'N3',sum(x['output']==x['target'] for x in n),len(n))
# Stress with long but valid-looking records, independently time parsing even when returning abstain
m=OmegaLPMR1(max_synth_evals=500000,max_e2e_cpu_ms=4.0)
for n in [100,1000,5000]:
 pr='SRC:ab/PAD:'+'x'*n+'/DST:ab |NEXT| SRC:cd/PAD:'+'y'*n+'/DST:cd |NEXT| SRC:ghi/PAD:'+'z'*n+'/DST:'
 t=time.process_time();r=m.solve_episode(pr);ms=(time.process_time()-t)*1000;print('stress',n,ms,r['e2e_cpu_ms'],r['channel'],r['output'][:20]);rows.append(dict(stress=n,cpu_ms=ms,result=r))
(p.parent/'independent_ai.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
