import sys,ctypes,json,csv,math
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(root/'prior/hw/src'))
from verify_against_original_gen18 import OmegaR2Config,OmegaR2EvalResult,OmegaR2StepTrace,load_r2_lib,MECH_ID_TO_NAME,generate_benchmark_suites
lib=load_r2_lib(root/'prior/hw/src/libomega_engine_v2_r2.so')
tr=(b'def compute_sum(alpha_val, beta_val):\n' b'    total = alpha_val + beta_val\n' b'    return total\n' b'SRC:TokenAlpha99; noise_x1=123; noise_y2=456; DST:TokenAlpha99\n' b'SRC:VectorBeta77; pad_a=999; pad_b=888; DST:VectorBeta77\n' b'a>b;b>c;c>d;e>f;Q:a>b>c>d\n')*6
te=(b'def compute_prod(gamma_val, delta_val):\n' b'    total = gamma_val + delta_val\n' b'    return total\n' b'SRC:NewSpan42; filler_q=777; DST:NewSpan42\n' b'N>O;O>P;P>Q;R>S;Q:N>O>P>Q\n')*2
def engine(train,coh):
 cfg=OmegaR2Config();lib.omega_r2_default_config(ctypes.byref(cfg));cfg.use_coherent_mix=int(coh);e=ctypes.c_void_p();assert lib.omega_r2_create(ctypes.byref(cfg),ctypes.byref(e))==0;assert lib.omega_r2_train(e,train,len(train),None)==0;return e
rows=list(csv.DictReader(open(root/'hw/data/state_trajectories_r3_320x4.csv'))); results=[]
for online in [False,True]:
 for coh in [False,True]:
  mode=f'{"online" if online else "frozen"}_{"coherent" if coh else "linear"}';rr=[r for r in rows if r['mode']==mode]; assert len(rr)==len(te)
  e=engine(tr,coh); ev=OmegaR2EvalResult();probs=(ctypes.c_double*len(te))(); traces=(OmegaR2StepTrace*len(te))();assert lib.omega_r2_eval_bpc(e,te,len(te),int(online),int(coh),1,0,probs,traces,ctypes.byref(ev))==0
  diffs=[abs(t.p_out-float(r['py_p_out'])) for t,r in zip(traces,rr)];alphas=[abs(t.alpha-float(r['py_alpha'])) for t,r in zip(traces,rr)]; mech=sum(MECH_ID_TO_NAME[t.mech_id]==r['mech'] and t.slot_key.decode()==r['slot_key'] for t,r in zip(traces,rr)); print(mode,len(rr),max(diffs),max(alphas),mech,ev.bpc);results.append(dict(mode=mode,steps=len(rr),max_prob=max(diffs),max_alpha=max(alphas),mech_slot_matches=mech,bpc=ev.bpc));lib.omega_r2_destroy(e)
vectors=json.load(open(root/'hw/data/probability_vectors_256d.json'))['vectors']; vr=[]
for coh in [False,True]:
 e=engine(tr,coh)
 for v in vectors:
  if v['coherent_mix']!=coh:continue
  pr=bytes.fromhex(v['prompt_hex']); dist=(ctypes.c_double*256)(); alpha=ctypes.c_double();amb=ctypes.c_int32();assert lib.omega_r2_predict_dist_after_prompt(e,pr,len(pr),0,int(coh),0,dist,ctypes.byref(alpha),ctypes.byref(amb))==0
  a=np.array(dist);b=np.array(v['py_dist_256']);mask=b<1e-4;vr.append(dict(prompt=v['prompt_id'],coherent=coh,l1=float(np.sum(np.abs(a-b))),tail=float(np.max(np.abs(a[mask]-b[mask])/np.maximum(b[mask],1e-18))) if mask.any() else 0,alpha=abs(alpha.value-v['py_alpha']),ambig_equal=bool(amb.value)==v['py_ambig']))
 lib.omega_r2_destroy(e)
print('vectors',len(vr),'max L1',max(v['l1'] for v in vr),'max tail',max(v['tail'] for v in vr))
record=json.load(open(root/'hw/data/discrete_outputs_685x2.json'))['modes']; dis=[]
for coh in [False,True]:
 mode='coherent' if coh else 'linear'
 for name,s in generate_benchmark_suites().items():
  e=engine(s['train'],coh); good=matched=nrec=0; examples={v['case_index']:v for v in record[mode][name]['recorded_cases']}
  for i,(pr,target,stop,maxn) in enumerate(s['cases']):
   buf=ctypes.create_string_buffer(max(16,maxn+16)); ln=ctypes.c_size_t();ab=ctypes.c_int32();assert lib.omega_r2_rollout(e,pr,len(pr),maxn,int(coh),stop,int(s.get('abstain',False)),buf,ctypes.byref(ln),ctypes.byref(ab))==0; out=buf.raw[:ln.value];good+=out==target
   if i in examples:
    nrec+=1;matched+=out.decode('utf-8',errors='replace')==examples[i]['py_output']
  lib.omega_r2_destroy(e);dis.append(dict(mode=mode,suite=name,total=len(s['cases']),correct=good,recorded=nrec,matched=matched)); print(dis[-1])
print('discrete',sum(x['total'] for x in dis),'recorded',sum(x['recorded'] for x in dis),'matched',sum(x['matched'] for x in dis))
json.dump(dict(traces=results,vectors=vr,discrete=dis),open(root/'independent/hw_recorded_oracle_compare.json','w'),indent=2)
