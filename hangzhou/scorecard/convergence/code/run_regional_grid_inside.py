"""Same regional FLEX model under three independently integrated WRF grids.

The physical release/handoff boundary is frozen to isolate meteorological-grid
effects. This does not claim end-to-end near-plume grid convergence.
"""
from pathlib import Path
import asyncio,ctypes as ct,datetime,hashlib,json,math,os,shutil,tempfile,time,re
ROOT=Path('/work/convergence-validation-v1/regional_grid')
WEATHER=Path('/work/convergence-validation-v1/weather_suite')
ORIGINAL=Path('/work/flex08/lead13-resolution')
SOURCE=Path('/work/flex08/case-13-768-weighted')
started=time.monotonic();state={'state':'preparing','started_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'controller_pid':os.getpid(),'cases':[]}
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
 q=p.with_suffix('.tmp');q.write_text(json.dumps(x,indent=2)+'\n');q.replace(p)
def status():state.update(updated_UTC=utc(),elapsed_s=time.monotonic()-started);save(ROOT/'status.json',state)
def source_rows():
 lines=(SOURCE/'flexwrf.input').read_text().splitlines()
 i=next(i for i,l in enumerate(lines) if l.strip().isdigit() and len(lines)==i+1+13*int(l))
 header=lines[:i];rows=[lines[i+1+13*k:i+1+13*(k+1)] for k in range(int(lines[i]))]
 selected=[r for r in rows if r[0]<'20261124 090000']
 assert all(r[0]==r[1] for r in selected)
 return header,selected
HEADER,ROWS=source_rows()
async def build_capacity():
 # The original primary wind-array250x190 cannot hold the real300x240 grid.
 # Only capacity is enlarged; an actual same-input native control must be exact.
 model=ROOT/'model';model.mkdir()
 with tempfile.TemporaryDirectory(prefix='hz-grid-capacity-') as temp:
  build=Path(temp);hashes={}
  for p in ORIGINAL.iterdir():
   if p.is_file() and (p.suffix.lower() in ('.f90','.f','.inc','.h') or p.name=='makefile.mom'):
    shutil.copy2(p,build/p.name);hashes[p.name]=sha(p)
  p=build/'par_mod.f90';s=p.read_text();needle='integer,parameter :: nxmax=250,nymax=190,nuvzmax=61,nwzmax=61,nzmax=61';assert s.count(needle)==1
  p.write_text(s.replace(needle,'integer,parameter :: nxmax=320,nymax=260,nuvzmax=61,nwzmax=61,nzmax=61'))
  with (model/'build.log').open('wb') as log:
   q=await asyncio.create_subprocess_exec('make','-f','makefile.mom','serial','GNU_FFLAGS=-O2 -mcmodel=medium -fallow-argument-mismatch -fallow-invalid-boz -fconvert=little-endian -finit-local-zero -fno-range-check',cwd=build,stdout=log,stderr=asyncio.subprocess.STDOUT)
   rc=await q.wait()
  assert rc==0,('capacity-only build failed',rc)
  for name in hashes:shutil.copyfile(build/name,model/name)
  binary=model/'flexwrf33_gnu_serial';shutil.copyfile(build/binary.name,binary)
  changed=[name for name,h in hashes.items() if sha(model/name)!=h];assert changed==['par_mod.f90'],changed
  save(model/'capacity_patch.json',{'original_binary_sha256':sha(ORIGINAL/binary.name),'private_binary_sha256':sha(binary),'changed_source_files':changed,'change':'Primary meteorological array capacity250x190->320x260; particle, turbulence, deposition and interpolation equations untouched','source_hashes':hashes,'same_input_control_required':True})
 return binary
async def wait_weather(name):
 while True:
  try:d=json.loads((WEATHER/'status.json').read_text())
  except (FileNotFoundError,json.JSONDecodeError):
   # A dependency publishes through rename on the cross-OS filesystem. A
   # temporarily absent/incomplete status is a wait, never a physics replay.
   await asyncio.sleep(60);continue
  item=next((c for c in d['cases'] if c['name']==name),None)
  if item and item['state']=='completed_pending_fullfield_analysis':return WEATHER/name
  if item and item['state'] in ('failed','completion_check_failed'):raise RuntimeError('Weather predecessor failed: '+name)
  if d['state']=='weather_cases_finished_pending_analysis':raise RuntimeError('Required weather case was not completed: '+name)
  await asyncio.sleep(60)
def prepare(name,weather):
 case=ROOT/name;case.mkdir();(case/'out').mkdir();header=HEADER.copy();header[1:4]=[str(case/'out')+'/',str(weather)+'/',str(case/'AVAILABLE')];header[8]='20261124 090000'
 (case/'flexwrf.input').write_text('\n'.join(header+[str(len(ROWS))]+[v for row in ROWS for v in row])+'\n')
 lines=['x','x','x']
 for hour in range(6,10):lines.append(f"20261124 {hour:02d}0000 'wrfout_d02_2026-11-24_{hour:02d}:00:00' ' '")
 (case/'AVAILABLE').write_text('\n'.join(lines)+'\n')
 for f in ('surfdata.t','surfdepo.t'):(case/f).symlink_to(SOURCE/f)
 return case
async def run_case(name,weather,binary):
 case=prepare(name,weather);item={'name':name,'state':'running','started_UTC':utc(),'weather':weather.name,'binary_sha256':sha(binary),'input_sha256':sha(case/'flexwrf.input')};state['cases'].append(item);status();t=time.monotonic()
 with (case/'run.log').open('wb') as log:
  p=await asyncio.create_subprocess_exec(str(binary),cwd=case,stdout=log,stderr=asyncio.subprocess.STDOUT,env={**os.environ,'OMP_NUM_THREADS':'1','GFORTRAN_UNBUFFERED_PRECONNECTED':'1'});item['pid']=p.pid;status();rc=await p.wait()
 log=(case/'run.log').read_text(errors='replace');item.update(returncode=rc,native_wall_s=time.monotonic()-t,actual_3h_marker='10800 SECONDS SIMULATED' in log,completed_UTC=utc());item['state']='completed_pending_analysis' if rc==0 and item['actual_3h_marker'] else 'native_failed';status()
 if item['state']!='completed_pending_analysis':raise RuntimeError('Regional native run failed: '+name)
 return case
def same_fields(a,b):
 fa=sorted((a/'out').glob('flxout*.nc'));fb=sorted((b/'out').glob('flxout*.nc'));assert len(fa)==len(fb)
 lib=ct.CDLL('libnetcdf.so')
 def data(path,key):
  nc=ct.c_int();assert lib.nc_open(str(path).encode(),0,ct.byref(nc))==0
  try:
   var=ct.c_int();assert lib.nc_inq_varid(nc,key.encode(),ct.byref(var))==0
   nd=ct.c_int();assert lib.nc_inq_varndims(nc,var,ct.byref(nd))==0
   ids=(ct.c_int*nd.value)();assert lib.nc_inq_vardimid(nc,var,ids)==0
   shape=[]
   for dim in ids:
    n=ct.c_size_t();assert lib.nc_inq_dimlen(nc,dim,ct.byref(n))==0;shape.append(n.value)
   arr=(ct.c_double*math.prod(shape))();assert lib.nc_get_var_double(nc,var,arr)==0
   return shape,bytes(arr)
  finally:lib.nc_close(nc)
 result={};exact=True
 for pa,pb in zip(fa,fb):
  for key in ('CONC','DRYDEP','WETDEP'):
   sx,x=data(pa,key);sy,y=data(pb,key);ok=sx==sy and x==y;exact=exact and ok;result[pa.name+':'+key]={'exact':ok,'shape':sx}
 return {'all_numeric_fields_exact':bool(exact),'fields':result}
async def grid_case(name,weather_name,binary):
 weather=await wait_weather(weather_name);return await run_case(name,weather,binary)
async def main():
 reuse=ROOT.exists()
 if reuse:
  previous=json.loads((ROOT/'status.json').read_text())
  assert previous['state']=='recovery_prepared_after_external_interruption',previous['state']
  assert not previous['cases'],'No regional physical case had started before interruption'
  patch=json.loads((ROOT/'model/capacity_patch.json').read_text())
  binary=ROOT/'model/flexwrf33_gnu_serial'
  assert sha(binary)==patch['private_binary_sha256']
  assert sha(ORIGINAL/binary.name)==patch['original_binary_sha256']
  state.update(recovery_from=previous.get('recovery_from'),capacity_build_reused=True)
 else:
  ROOT.mkdir(exist_ok=False)
  save(ROOT/'plan.frozen.json',{'created_UTC':utc(),'scope':'Common3h regional source-only transport; meteorological mesh is varied, thermal-plume handoff boundary held fixed','physical_horizon_h':3,'grid_m':[6000,3000,1500],'meteorological_parent_dt_s':9,'meteorological_child_dt_s':3,'native_transport_sync_s':60,'CTL':10,'IFINE':10,'physical_source_rows':len(ROWS),'source_rows_sha256':hashlib.sha256(json.dumps(ROWS).encode()).hexdigest(),'source_AGL_coordinates_masses_counts_unchanged':True,'output_grid':[100,75,15],'original_met_capacity':[250,190],'required_finest_met_grid':[300,240],'private_capacity':[320,260],'original_model_read_only':True,'no_claim':['full coupled thermal-plume grid convergence','full15-day convergence','vertical-grid convergence','observed concentration accuracy'],'resource_limits':'Only OS/hardware limits; no custom stop thresholds'})
 try:
  if not reuse:
   state['state']='building_private_array_capacity';status();binary=await build_capacity()
  state['state']='waiting_for_medium_weather';status();medium=await wait_weather('grid3000_dt9')
  state['state']='same_input_capacity_control_running';status()
  old,new=await asyncio.gather(run_case('control_original_capacity',medium,ORIGINAL/'flexwrf33_gnu_serial'),run_case('grid3000',medium,binary))
  control=same_fields(old,new);save(ROOT/'model/capacity_control.json',control);assert control['all_numeric_fields_exact'],'Capacity-only same-input control differs; do not admit new binary'
  state['state']='remaining_regional_grid_cases_running_or_waiting';status()
  await asyncio.gather(grid_case('grid6000','grid6000_dt9',binary),grid_case('grid1500','grid1500_dt9',binary))
  state['state']='regional_grid_cases_complete_pending_analysis';status();print(json.dumps(state),flush=True)
 except Exception as e:state.update(state='failed',error=repr(e));status();raise
asyncio.run(main())
