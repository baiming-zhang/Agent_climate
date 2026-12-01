"""Full-common-domain analysis of actual WRF spatial/temporal short refinements."""
from pathlib import Path
from netCDF4 import Dataset
import numpy as np,json,math,time,datetime,sys
B=Path('/home/research/hangzhou_v8_runtime_20261124/storage/work/convergence-validation-v1/weather_suite')
R=Path('/mnt/c/Users/ASUS/Desktop/Agent_contact/execution/pollution_hangzhou_convergence_v1')
started=time.monotonic();AGL=np.array([50,100,300,1000,3000],dtype='f8')
TIME_ONLY='--time-only' in sys.argv
state=json.loads((B/'status.json').read_text());weather=[c for c in state['cases'] if c['kind']=='weather' and (not TIME_ONLY or c['name'] in ['grid3000_dt18','grid3000_dt9','grid3000_dt4p5'])]
assert len(weather)==(3 if TIME_ONLY else 5) and all(c['state']=='completed_pending_fullfield_analysis' for c in weather)
required=['U','V','W','T','QVAPOR','P','PB','PH','PHB','HGT','T2','PSFC','U10','V10','PBLH','RAINNC']
def read2(d,k):return np.asarray(d[k][0],dtype='f8')
def interpolate(q,z):
 out=[]
 for h in AGL:
  assert np.all(h>=z[0]) and np.all(h<=z[-1]),('Unsupported AGL height',h,float(z[0].max()),float(z[-1].min()))
  i=np.clip((z<=h).sum(axis=0)-1,0,len(z)-2)
  lo=np.take_along_axis(z,i[None],axis=0)[0];hi=np.take_along_axis(z,(i+1)[None],axis=0)[0]
  a=np.take_along_axis(q,i[None],axis=0)[0];b=np.take_along_axis(q,(i+1)[None],axis=0)[0]
  out.append(a+(b-a)*(h-lo)/(hi-lo))
 return np.array(out)
def load_case(name):
 case=B/name;valid=[];fields=[];areas=[];coords=[]
 for file in sorted(case.glob('wrfout_d0*')):
  with Dataset(file) as d:
   d.set_auto_mask(False)
   for key in required:assert np.isfinite(d[key][:]).all(),(file,key)
   z=(read2(d,'PH')+read2(d,'PHB'))/9.81;dz=np.diff(z,axis=0);assert dz.min()>0
   assert (read2(d,'P')+read2(d,'PB')).min()>0
   valid.append({'file':file.name,'finite_required_fields':len(required),'minimum_layer_thickness_m':float(dz.min())})
   if 'wrfout_d02_' not in file.name or file.name.endswith('_06:00:00'):continue
   hgt=read2(d,'HGT');zm=.5*(z[:-1]+z[1:])-hgt
   u=read2(d,'U');u=.5*(u[:,:,:-1]+u[:,:,1:]);v=read2(d,'V');v=.5*(v[:,:-1,:]+v[:,1:,:]);w=read2(d,'W');w=.5*(w[:-1]+w[1:])
   ca=read2(d,'COSALPHA');sa=read2(d,'SINALPHA');east=u*ca-v*sa;north=v*ca+u*sa
   f={'east_wind':interpolate(east,zm),'north_wind':interpolate(north,zm),'vertical_wind':interpolate(w,zm),'potential_temperature':interpolate(read2(d,'T')+300,zm),'water_vapor_mixing_ratio':interpolate(read2(d,'QVAPOR'),zm),'T2':read2(d,'T2'),'PSFC':read2(d,'PSFC'),'east_U10':read2(d,'U10')*ca-read2(d,'V10')*sa,'north_V10':read2(d,'V10')*ca+read2(d,'U10')*sa,'PBLH':read2(d,'PBLH'),'RAINNC':read2(d,'RAINNC'),'terrain':hgt}
   fields.append(f);areas.append(float(d.DX)*float(d.DY)/read2(d,'MAPFAC_M')**2);coords.append({'lat':read2(d,'XLAT'),'lon':read2(d,'XLONG')})
 assert len(valid)==8 and len(fields)==3,(name,len(valid),len(fields))
 return {k:np.array([f[k] for f in fields]) for k in fields[0]},np.array(areas),valid,coords
cases={};allvalid={};geo={}
for c in weather:
 f,area,valid,coords=load_case(c['name']);cases[c['name']]=(f,area);allvalid[c['name']]=valid;geo[c['name']]=coords
def coarsen(a,area,n):
 if n==1:return a,area
 ny,nx=area.shape[-2:];assert ny%n==0 and nx%n==0
 w=area.reshape(*area.shape[:-2],ny//n,n,nx//n,n)
 # Area may have time but a can additionally contain fixed physical-height levels.
 if a.ndim==area.ndim+1:w=w[:,None]
 resh=a.reshape(*a.shape[:-2],ny//n,n,nx//n,n)
 out=np.sum(resh*w,axis=(-3,-1))/np.sum(w,axis=(-3,-1))
 return out,np.sum(area.reshape(*area.shape[:-2],ny//n,n,nx//n,n),axis=(-3,-1))
units={'east_wind':'m/s','north_wind':'m/s','vertical_wind':'m/s','potential_temperature':'K','water_vapor_mixing_ratio':'kg/kg','T2':'K','PSFC':'Pa','east_U10':'m/s','north_V10':'m/s','PBLH':'m','RAINNC':'mm','terrain':'m'}
def stat(a,b,area):
 weights=area[:,None] if a.ndim==4 else area;weights=np.broadcast_to(weights,a.shape);d=a-b;den=np.sum(weights*np.abs(b))
 return {'RMSE':float(np.sqrt(np.sum(weights*d*d)/weights.sum())),'MAE':float(np.sum(weights*np.abs(d))/weights.sum()),'maximum_absolute_difference':float(np.abs(d).max()),'relative_L1_percent':float(100*np.sum(weights*np.abs(d))/den) if den>0 else None}
def compare(a,b,names,space):
 fa,wa=cases[a];fb,wb=cases[b];out={}
 for key in fa:
  aa=fa[key];bb=fb[key];area=wb
  if space:
   na=aa.shape[-1]//75;nb=bb.shape[-1]//75;aa,_=coarsen(aa,wa,na);bb,area=coarsen(bb,wb,nb)
  out[key]={'unit':units[key],**stat(aa,bb,area)}
 return out
space_order=['grid6000_dt9','grid3000_dt9','grid1500_dt9'];time_order=['grid3000_dt18','grid3000_dt9','grid3000_dt4p5'];results={}
for scope,names in [('horizontal_weather_grid',space_order),('weather_time_step',time_order)]:
 if TIME_ONLY and scope=='horizontal_weather_grid':continue
 a=compare(names[0],names[1],names,scope.startswith('horizontal'));b=compare(names[1],names[2],names,scope.startswith('horizontal'))
 trend={}
 for key in a:
  x,y=a[key]['RMSE'],b[key]['RMSE'];p=math.log(x/y,2) if x>0 and y>0 else None
  trend[key]={'unit':units[key],'coarse_medium':a[key],'medium_fine':b[key],'successive_difference_decreased':y<x if x or y else None,'both_pairs_exact':x==0 and y==0,'observed_order':p,'interpretation':'Observed short-window refinement trend, not an observed truth error or full-period convergence guarantee.'}
 results[scope]={'cases':names,'metrics':trend}
alignment={}
for name in ([] if TIME_ONLY else space_order):
 coord=geo[name][0];n=coord['lat'].shape[-1]//75;area=cases[name][1][:1];lat,_=coarsen(coord['lat'][None],area,n);lon,_=coarsen(coord['lon'][None],area,n)
 reference=geo['grid6000_dt9'][0]
 alignment[name]={'maximum_latitude_center_offset_deg':float(np.max(abs(lat[0]-reference['lat']))),'maximum_longitude_center_offset_deg':float(np.max(abs(lon[0]-reference['lon'])))}
result={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'Common three-hour cold-start window; '+('three time-refinement' if TIME_ONLY else 'five space/time-refinement')+' actual native WRF trajectories','AGL_comparison_heights_m':AGL.tolist(),'horizontal_support':'Native common3km cells for time refinement; fixed area aggregation to6km cells for space refinement','validity':allvalid,'coarsened_grid_center_alignment':alignment,'comparisons':results,'not_established':['vertical-grid convergence','SO2 convergence under each refined weather trajectory','independent observed forecast accuracy','full360h convergence'],'analysis_wall_s':time.monotonic()-started}
(B/('time_analysis.json' if TIME_ONLY else 'analysis.json')).write_text(json.dumps(result,indent=2));(R/('weather_time_convergence_results.json' if TIME_ONLY else 'weather_convergence_results.json')).write_text(json.dumps(result,indent=2))
print(json.dumps({'state':'weather_convergence_analysis_complete','analysis_wall_s':result['analysis_wall_s'],'alignment':alignment,'contraction':{k:{v:x['successive_difference_decreased'] for v,x in d['metrics'].items()} for k,d in results.items()}}),flush=True)
