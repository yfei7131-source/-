import sys,json,time,resource
from pathlib import Path
root=Path(__file__).resolve().parents[1]; sys.path[:0]=[str(root/'ai/src'),str(root/'ai/tests')]
from run_gen21_r2_experiments import *
from collections import defaultdict
wake=build_wake_tasks_r1(2026); val=build_validation_tasks_r1(9001)
mw=OmegaLPMR2(max_synth_evals=1800,allow_binary_macros=True,use_mitm=True);mw.wake_sleep_train_library(wake,max_macros=4); clean=mw.library.macros
mc=OmegaLPMR2(1800,12.,28.,macros=clean,mode='C_Gen21_R1_VOI');mc.calibrate_r1_style(val)
md=OmegaLPMR2(1800,12.,28.,macros=clean,mode='D_BayesMDL_Stratified_VOI');md.calibrate_on_validation_counterfactual(val)
allres=[]
for suite,seeds,builder,cats in [('audit',[42,101,719],build_blind_suite_r1,R1_MATH_CATS+['B7_Unidentifiable_And_Adversarial']),('fresh',[811,919,1021],build_new_blind_suite_r2,R2_SOLVABLE_CATS+['H6_Unidentifiable_Abstention'])]:
 cases={s:builder(s) for s in seeds}
 for mode,mac in [('A_MITM_NoLib',None),('B_FixedLib_MITM',clean),('C_Gen21_R1_VOI',mc.library.macros),('D_BayesMDL_Stratified_VOI',md.library.macros)]:
  by=defaultdict(lambda:dict(total=0,correct=0,wrong=0,abstain=0,over=0,tol_over=0,wall_over=0,max_over=0.,cpu=0.)); budget=EpisodeBudgetSpec(12.,28.,64)
  for seed in seeds:
   m=OmegaLPMR2(500000,12.,28.,macros=mac,mode=mode,online_feedback=True)
   for cat in cats:
    for pr,tg,_ in cases[seed][cat]:
     a=by[cat]; start=time.process_time_ns(); rr=m.solve_episode(pr,64);cpu=(time.process_time_ns()-start)/1e6; out=rr['output'];a['total']+=1;a['correct']+=out==tg;a['abstain']+=out=='<ABSTAIN>';a['wrong']+=out!=tg and out!='<ABSTAIN>';a['over']+=cpu>12;a['tol_over']+=cpu>12.2;a['max_over']=max(a['max_over'],cpu-12);a['cpu']+=cpu
  sol=[v for k,v in by.items() if not k.startswith(('B7','H6'))];allr=list(by.values());sumk=lambda k,l:sum(v[k] for v in l); r=dict(suite=suite,mode=mode,solvable=sumk('total',sol),correct=sumk('correct',sol),mean_cpu=sumk('cpu',sol)/sumk('total',sol),all_cases=sumk('total',allr),over=sumk('over',allr),tol_over=sumk('tol_over',allr),max_over=max(v['max_over'] for v in allr),categories=dict(by));allres.append(r);print({k:v for k,v in r.items() if k!='categories'},flush=True); print('neg:',[(k,v['correct'],v['total']) for k,v in by.items() if k.startswith(('N3','H1','B7','H6'))],flush=True)
json.dump(allres,open(root/'independent/ai_independent_compare.json','w'),indent=2)
# synthetic, isolated verifier aggregation check (test measurement code, not model)
class DelayedAbstain:
 def solve_episode(self,*a,**k):
  t=time.process_time_ns()
  while time.process_time_ns()-t<3_000_000:pass
  return {'output':'<ABSTAIN>'}
cat='B7_Unidentifiable_And_Adversarial'; o,c=eval_unified_external(DelayedAbstain,{1:{cat:[('x','<ABSTAIN>','test')]}},[1],[cat],EpisodeBudgetSpec(1.,100.,64),0.)
print('AGGREGATION_PROBE',o['strict_cpu_overruns'],c[0]['strict_cpu_overruns'],c[0]['max_cpu_overrun_ms']);json.dump({'summary':o,'category':c},open(root/'independent/ai_aggregation_probe.json','w'),indent=2)
