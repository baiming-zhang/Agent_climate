"""Zero-step analysis of actual 60/30/15-second native transport outputs."""
from pathlib import Path
from netCDF4 import Dataset
import numpy as np,json,re,math,datetime,time
B=Path('/home/research/hangzhou_v8_runtime_20261124/storage/work')
R=Path('/mnt/c/Users/ASUS/Desktop/Agent_contact/execution/pollution_hangzhou_convergence_v1')
OUT=B/'convergence-validation-v1/transport_time';BASE=B/'flex08';t0=time.monotonic()
R.mkdir(exist_ok=True)
state=json.loads((OUT/'status.json').read_text());assert state['state']=='native_cases_complete_pending_analysis'
combined_file=BASE/'native-resolution13-768-weighted.nc'
with Dataset(combined_file) as d:
 near=np.asarray(d['near_plume'][:],dtype='f8')+np.asarray(d['pending_sync'][:],dtype='f8')
 total_control=np.asarray(d['total'][:],dtype='f8')
 area=np.asarray(d['cell_area'][:],dtype='f8');volume=np.asarray(d['cell_volume'][:],dtype='f8')
def regional(case):
 arrays=[];valid=[]
 for f in sorted((case/'out').glob('flxout*.nc')):
  with Dataset(f) as d:
   c=np.asarray(d['CONC'][:],dtype='f8')
   assert d['CONC'].dimensions==('Time','ageclass','species','bottom_top','south_north','west_east')
   assert np.isfinite(c).all() and c.min()>=0
   for name in ('DRYDEP','WETDEP'):
    a=np.asarray(d[name][:],dtype='f8');assert np.isfinite(a).all() and a.min()>=0
   arrays.append(c.sum(axis=(1,2)));valid.append({'file':f.name,'frames':len(c),'minimum':float(c.min()),'maximum':float(c.max()),'finite_nonnegative':True})
 a=np.concatenate(arrays);assert len(a)==13
 return a[-3:],valid
def budget(case):
 log=(case/'run.log').read_text(errors='replace');reference=json.loads((BASE/'weighted-ledger13.json').read_text())['768-weighted'];out={}
 for h,tag in [(10,'LEAD10'),(13,'AUDIT')]:
  out[str(h)]={}
  for k,label in [(1,'stack'),(2,'distributed')]:
   m=re.search(rf'{tag} species, airborne dry wet exported\s+{k}\s+([^\n]+)',log);assert m,(case,h,k)
   airborne,dry,wet,exported=map(float,m[1].split());inj=reference[str(h)][label]['injected_kg']
   out[str(h)][label]={'injected_kg':inj,'airborne_kg':airborne,'dry_kg':dry,'wet_kg':wet,'outflow_kg':exported,'residual_kg':inj-math.fsum([airborne,dry,wet,exported])}
 return out
def metrics(a,b,w):
 delta=a-b;weights=np.broadcast_to(w,a.shape);den=np.sum(weights*np.abs(b));n=np.sum(weights)
 return {'RMSE_ug_m3':float(np.sqrt(np.sum(weights*delta**2)/n)/1000),'relative_L1_percent':float(100*np.sum(weights*np.abs(delta))/den) if den else None,'relative_integral_difference_percent':float(100*abs(np.sum(weights*a)-np.sum(weights*b))/abs(np.sum(weights*b))) if np.sum(weights*b) else None,'peak_a_ug_m3':float(a.max()/1000),'peak_b_ug_m3':float(b.max()/1000)}
cases={'60s_CTL10':BASE/'case-13-768-weighted','30s_CTL20':OUT/'sync30_ctl20','15s_CTL40':OUT/'sync15_ctl40'}
fields={};results={}
for name,case in cases.items():
 regional_field,checks=regional(case);fields[name]=regional_field+near
 results[name]={'native_field_checks':checks,'budget':budget(case)}
control=float(np.max(np.abs(fields['60s_CTL10']-total_control)));assert control<1e-10,control
comparisons={}
for a,b in [('60s_CTL10','30s_CTL20'),('30s_CTL20','15s_CTL40'),('60s_CTL10','15s_CTL40')]:
 comparisons[a+'__'+b]={'per_hour':[{'hour':11+i,'ground_0_25m':metrics(fields[a][i,0],fields[b][i,0],area),'volume_0_10km':metrics(fields[a][i],fields[b][i],volume)} for i in range(3)],'all_three_hours':{'ground_0_25m':metrics(fields[a][:,0],fields[b][:,0],area),'volume_0_10km':metrics(fields[a],fields[b],volume)}}
d1=comparisons['60s_CTL10__30s_CTL20']['all_three_hours'];d2=comparisons['30s_CTL20__15s_CTL40']['all_three_hours']
trend={}
for key in d1:
 a,b=d1[key]['RMSE_ug_m3'],d2[key]['RMSE_ug_m3'];trend[key]={'coarse_medium_RMSE':a,'medium_fine_RMSE':b,'difference_ratio':a/b if b else None,'apparent_order':math.log(a/b,2) if a>0 and b>0 else None,'successive_difference_decreased':b<a,'caveat':'Single fixed-seed realizations; changing time discretization changes the sequence of sampled stochastic increments. No deterministic Richardson-error claim.'}
residual=max(abs(s['residual_kg']) for c in results.values() for h in c['budget'].values() for s in h.values())
result={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'Final regional FLEX time-refinement test:10h adjustment+3h report; fixed plume/handoff/masses/weather, same serial native binary','new_forecast_steps_in_analysis':0,'baseline_combined_control_max_abs_ng_m3':control,'cases':results,'comparisons':comparisons,'refinement_trend':trend,'maximum_mass_residual_kg':residual,'original_1g_mass_gate_passed':residual<=0.001,'particle_noise_reference':json.loads((BASE/'compare-384-weighted-768-weighted.json').read_text()),'interpretation':'These are numerical differences against finer native runs, not observed concentration errors. Deterministic convergence is not established by a single stochastic realization.','analysis_wall_s':time.monotonic()-t0}
(OUT/'analysis.json').write_text(json.dumps(result,indent=2));(R/'transport_time_results.json').write_text(json.dumps(result,indent=2))
np.savez_compressed(OUT/'hourly_combined_fields.npz',**fields,cell_area=area,cell_volume=volume)
print(json.dumps({'state':'transport_time_analysis_complete','maximum_mass_residual_kg':residual,'refinement_trend':trend,'analysis_wall_s':result['analysis_wall_s']}),flush=True)
