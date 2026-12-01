from pathlib import Path
from netCDF4 import Dataset
import numpy as np,json,math,re,datetime,time
B=Path('/home/research/hangzhou_v8_runtime_20261124/storage/work/convergence-validation-v1/regional_grid')
R=Path('/mnt/c/Users/ASUS/Desktop/Agent_contact/execution/pollution_hangzhou_convergence_v1')
t=time.monotonic();state=json.loads((B/'status.json').read_text());assert state['state']=='regional_grid_cases_complete_pending_analysis'
control=json.loads((B/'model/capacity_control.json').read_text());assert control['all_numeric_fields_exact']
def rows(path):
 a=path.read_text().splitlines();i=next(i for i,l in enumerate(a) if l.strip().isdigit() and len(a)==i+1+13*int(l));return [a[i+1+13*k:i+1+13*(k+1)] for k in range(int(a[i]))]
source=rows(B/'grid3000/flexwrf.input');mass=[math.fsum(float(r[10+k]) for r in source) for k in range(2)]
fields={};checks={};geometry={};budgets={}
for name in ['grid6000','grid3000','grid1500']:
 case=B/name;assert rows(case/'flexwrf.input')==source
 a=[];valid=[]
 for p in sorted((case/'out').glob('flxout*.nc')):
  with Dataset(p) as d:
   v=np.asarray(d['CONC'][:],dtype='f8');assert np.isfinite(v).all() and v.min()>=0
   for key in ['DRYDEP','WETDEP']:
    x=np.asarray(d[key][:],dtype='f8');assert np.isfinite(x).all() and x.min()>=0
   a.append(v.sum(axis=(1,2)));valid.append({'file':p.name,'frames':len(v),'minimum_concentration_ng_m3':float(v.min()),'finite_nonnegative':True})
 fields[name]=np.concatenate(a);assert fields[name].shape==(3,15,75,100)
 with Dataset(case/'out/header_d01.nc') as d:geometry[name]={k:np.asarray(d[k][:],dtype='f8').squeeze() for k in ['XLAT','XLONG','TOPOGRAPHY']}
 checks[name]=valid;budgets[name]={};log=(case/'run.log').read_text(errors='replace')
 for k in range(2):
  m=re.search(rf'AUDIT species, airborne dry wet exported\s+{k+1}\s+([^\n]+)',log);assert m
  air,dry,wet,out=map(float,m[1].split());budgets[name]['stack' if k==0 else 'distributed']={'nominal_regional_injection_kg':mass[k],'airborne_kg':air,'dry_kg':dry,'wet_kg':wet,'outflow_kg':out,'nominal_residual_kg':mass[k]-math.fsum([air,dry,wet,out])}
area=np.loadtxt(B/'grid3000/native-area.txt').reshape(75,100);edges=np.array([0,25,50,100,150,250,400,600,900,1300,1800,2500,3500,5000,7000,10000]);vol=np.diff(edges)[:,None,None]*area
def metric(a,b,w):
 w=np.broadcast_to(w,a.shape);d=a-b;den=np.sum(abs(b)*w)
 return {'RMSE_ug_m3':float(np.sqrt(np.sum(d*d*w)/w.sum())/1000),'MAE_ug_m3':float(np.sum(abs(d)*w)/w.sum()/1000),'relative_L1_percent':float(100*np.sum(abs(d)*w)/den) if den else None,'maximum_absolute_difference_ug_m3':float(abs(d).max()/1000),'peak_a_ug_m3':float(a.max()/1000),'peak_b_ug_m3':float(b.max()/1000)}
comparisons={}
for a,b in [('grid6000','grid3000'),('grid3000','grid1500'),('grid6000','grid1500')]:
 comparisons[a+'__'+b]={'ground_0_25m':metric(fields[a][:,0],fields[b][:,0],area),'volume_0_10km':metric(fields[a],fields[b],vol),'hourly':[{'lead_hour':h+1,'ground_0_25m':metric(fields[a][h,0],fields[b][h,0],area),'volume_0_10km':metric(fields[a][h],fields[b][h],vol)} for h in range(3)]}
trend={}
for key in ['ground_0_25m','volume_0_10km']:
 a=comparisons['grid6000__grid3000'][key]['RMSE_ug_m3'];b=comparisons['grid3000__grid1500'][key]['RMSE_ug_m3'];trend[key]={'coarse_medium_RMSE':a,'medium_fine_RMSE':b,'successive_difference_decreased':b<a,'observed_order':math.log(a/b,2) if a>0 and b>0 else None,'caveat':'Grid changes both resolved meteorology and model terrain; single fixed-seed particle realizations also contain sampling noise.'}
alignment={}
for name in fields:
 alignment[name]={'maximum_latitude_difference_deg':float(abs(geometry[name]['XLAT']-geometry['grid3000']['XLAT']).max()),'maximum_longitude_difference_deg':float(abs(geometry[name]['XLONG']-geometry['grid3000']['XLONG']).max()),'maximum_terrain_difference_m':float(abs(geometry[name]['TOPOGRAPHY']-geometry['grid3000']['TOPOGRAPHY']).max())}
 assert alignment[name]['maximum_latitude_difference_deg']<.001 and alignment[name]['maximum_longitude_difference_deg']<.001
residual=max(abs(x['nominal_residual_kg']) for v in budgets.values() for x in v.values())
result={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'Regional concentration sensitivity to6/3/1.5km actually-integrated WRF grids; common3h, no background','handoff_boundary':'Frozen physical source rows, masses and AGL handoff locations; thermal-plume trajectories not recomputed','weather_time_step_parent_child_s':[9,3],'regional_sync_s':60,'CTL':10,'source_rows_equal':True,'source_release_events':len(source),'capacity_control':control,'native_checks':checks,'output_grid_alignment':alignment,'comparisons':comparisons,'refinement_trend':trend,'budgets':budgets,'maximum_nominal_mass_residual_kg':residual,'original_1g_nominal_mass_gate_passed':residual<=.001,'not_established':['end-to-end thermal-plume grid convergence','vertical-grid convergence','full360h convergence','observation accuracy'],'analysis_wall_s':time.monotonic()-t}
(B/'analysis.json').write_text(json.dumps(result,indent=2));(R/'regional_grid_results.json').write_text(json.dumps(result,indent=2));np.savez_compressed(B/'regional_hourly_fields.npz',**fields,cell_area=area,cell_volume=vol)
print(json.dumps({'state':'regional_grid_analysis_complete','refinement_trend':trend,'maximum_nominal_mass_residual_kg':residual}),flush=True)
