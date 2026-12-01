"""Independent 3 h native WRF mesh/time refinement with frozen GFS/physics."""
from pathlib import Path
import asyncio,datetime,hashlib,json,os,re,shutil,time,traceback
ROOT=Path('/work/convergence-validation-v1/weather_suite')
ORIG=Path('/work/hangzhou-nested')
WRF=Path('/opt/weather-models/WRF-4.6.1')
WPS=Path('/opt/weather-models/WPS-4.6.0')
started=time.monotonic();state={'state':'preparing','controller_pid':os.getpid(),'started_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'cases':[]}
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(p,x):
 q=p.with_suffix('.tmp');q.write_text(json.dumps(x,indent=2)+'\n');q.replace(p)
def status():
 state.update(updated_UTC=utc(),elapsed_s=time.monotonic()-started);save(ROOT/'status.json',state)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def set_value(s,key,value,group=None):
 m=re.search(r'\b'+re.escape(key)+r'\s*=',s,re.I)
 if not m:
  assert group;g=re.search(r'&'+group+r'\b',s,re.I);return s[:g.end()]+'\n '+key+'='+str(value)+',\n'+s[g.end():]
 n=re.search(r'\b[a-zA-Z_]\w*\s*=|^\s*/',s[m.end():],re.M)
 assert n,key
 end=m.end()+n.start();return s[:m.end()]+' '+str(value)+',\n '+s[end:]
def model_namelist(grid,dt_num,dt_den=1):
 s=(ORIG/'namelist.input').read_text()
 dims={6000:(18000,46,41,76,61,11),3000:(9000,91,81,151,121,21),1500:(4500,181,161,301,241,41)}[grid]
 dx,nx,ny,cx,cy,corner=dims
 values={'run_days':0,'run_hours':3,'start_year':'2026,2026','start_month':'11,11','start_day':'24,24','start_hour':'06,06','end_year':'2026,2026','end_month':'11,11','end_day':'24,24','end_hour':'09,09','history_interval':'60,60','restart':'.false.','restart_interval':180,'time_step':dt_num,'max_dom':2,'e_we':f'{nx},{cx}','e_sn':f'{ny},{cy}','e_vert':'51,51','dx':dx,'dy':dx,'i_parent_start':f'1,{corner}','j_parent_start':f'1,{corner}','nproc_x':4,'nproc_y':2}
 for k,v in values.items():s=set_value(s,k,v)
 s=set_value(s,'time_step_fract_num',0 if dt_den==1 else 1,'domains')
 s=set_value(s,'time_step_fract_den',dt_den,'domains')
 return s
def wps_namelist(grid):
 s=(ORIG/'namelist.wps').read_text();dx,nx,ny,cx,cy,corner={6000:(18000,46,41,76,61,11),1500:(4500,181,161,301,241,41)}[grid]
 for k,v in {'start_date':"'2026-11-24_06:00:00','2026-11-24_06:00:00'",'end_date':"'2026-11-24_09:00:00','2026-11-24_09:00:00'",'dx':dx,'dy':dx,'e_we':f'{nx},{cx}','e_sn':f'{ny},{cy}','i_parent_start':f'1,{corner}','j_parent_start':f'1,{corner}'}.items():s=set_value(s,k,v)
 return s
def runtime_tables(case):
 for p in (WRF/'run').iterdir():
  if p.is_file() and not p.name.startswith(('namelist','wrfinput','wrfbdy','wrfout','wrfrst','rsl.')) and not (case/p.name).exists():(case/p.name).symlink_to(p)
async def command(argv,cwd,logname,item,stage):
 item.update(stage=stage,stage_started_UTC=utc());status();t=time.monotonic()
 with (cwd/logname).open('wb') as log:
  p=await asyncio.create_subprocess_exec(*map(str,argv),cwd=cwd,stdout=log,stderr=asyncio.subprocess.STDOUT,env={**os.environ,'OMP_NUM_THREADS':'1','OMP_DYNAMIC':'FALSE'})
  item['active_pid']=p.pid;status();rc=await p.wait()
 item.setdefault('completed_stages',[]).append({'stage':stage,'returncode':rc,'elapsed_s':time.monotonic()-t});item.pop('active_pid',None);status()
 if rc:raise RuntimeError(f'{stage} exited{rc}; see{cwd/logname}')
def mpi(exe,n=8):return ['/usr/bin/mpirun.openmpi','--allow-run-as-root','--mca','pml','ob1','--mca','btl','self,vader','-np',str(n),str(exe)]
async def prep_grid(grid):
 existing=next((c for c in state['cases'] if c['name']==f'prepare_grid_{grid:04d}'),None)
 if existing:
  assert existing['state']=='initialization_complete',existing
  case=ROOT/existing['name']
  assert all((case/f).stat().st_size>0 for f in ('wrfinput_d01','wrfinput_d02','wrfbdy_d01'))
  return case
 case=ROOT/f'prepare_grid_{grid:04d}';case.mkdir();item={'name':case.name,'state':'preparing','kind':'initialization','grid_m':grid};state['cases'].append(item);status()
 try:
  (case/'namelist.wps').write_text(wps_namelist(grid))
  for name in ('geogrid','metgrid'):(case/name).symlink_to(ORIG/'wps'/name)
  gfs=[p for p in (ORIG/'wps').glob('GFS:*') if p.name.endswith(('_06','_09')) and '2026-11-24' in p.name]
  assert len(gfs)==2,[p.name for p in gfs]
  for p in gfs:(case/p.name).symlink_to(p)
  await command(mpi(WPS/'geogrid.exe',2),case,'geogrid.stdout',item,'geogrid')
  await command(mpi(WPS/'metgrid.exe',2),case,'metgrid.stdout',item,'metgrid')
  (case/'namelist.input').write_text(model_namelist(grid,9));runtime_tables(case)
  await command(mpi(WRF/'main/real.exe'),case,'real.stdout',item,'native_real')
  for name in ('wrfinput_d01','wrfinput_d02','wrfbdy_d01'):assert (case/name).stat().st_size>0
  item.update(state='initialization_complete',completed_UTC=utc());status();return case
 except Exception as e:item.update(state='initialization_failed',error=str(e));status();raise

sem=asyncio.Semaphore(2)
async def run_case(name,grid,step,den=1,initialization=None):
 existing=next((c for c in state['cases'] if c['name']==name),None)
 if existing:
  assert existing['state']=='completed_pending_fullfield_analysis',existing
  assert 'SUCCESS COMPLETE WRF' in (ROOT/name/'rsl.error.0000').read_text(errors='replace')
  assert len(list((ROOT/name).glob('wrfout_d0*')))==8
  return
 if initialization is not None:initialization=await initialization
 async with sem:
  case=ROOT/name;case.mkdir();item={'name':name,'state':'running','kind':'weather','grid_m':grid,'parent_dt_s':step+(1/den if den>1 else 0),'child_dt_s':(step+(1/den if den>1 else 0))/3,'started_UTC':utc()};state['cases'].append(item);status()
  try:
   (case/'namelist.input').write_text(model_namelist(grid,step,den));runtime_tables(case)
   src=initialization or ORIG/'full'
   for f in ('wrfinput_d01','wrfinput_d02','wrfbdy_d01'):(case/f).symlink_to(src/f)
   await command(mpi(WRF/'main/wrf.exe'),case,'wrf.stdout',item,'native_wrf_3h')
   rsl=(case/'rsl.error.0000').read_text(errors='replace');item['success_marker']='SUCCESS COMPLETE WRF' in rsl
   files=[p.name for p in case.glob('wrfout_d0*')];item['outputs']=sorted(files)
   item['cfl_messages']=sum((p.read_text(errors='replace').count('cfl')+p.read_text(errors='replace').count('CFL')) for p in case.glob('rsl.error.*'))
   final=[p for p in files if '2026-11-24_09:00:00' in p]
   item['state']='completed_pending_fullfield_analysis' if item['success_marker'] and len(final)==2 else 'completion_check_failed'
   item['completed_UTC']=utc();status();print(json.dumps({'weather_completed':item}),flush=True)
  except Exception as e:item.update(state='failed',error=str(e),traceback=traceback.format_exc());status();print(json.dumps({'weather_failure':item}),flush=True)

async def main():
 if ROOT.exists():
  previous=json.loads((ROOT/'status.json').read_text())
  assert previous['state']=='recovery_prepared_after_external_interruption',previous['state']
  state.clear();state.update(previous)
  state.update(controller_pid=os.getpid(),started_UTC=utc(),original_started_UTC=previous.get('original_started_UTC',previous['started_UTC']))
 else:
  ROOT.mkdir(exist_ok=False)
  save(ROOT/'plan.frozen.json',{'created_UTC':utc(),'scope':'Three-hour numerical discretization check, not full15-day convergence','initialization_UTC':'2026-11-24T06:00:00Z','end_UTC':'2026-11-24T09:00:00Z','spatial_grids_child_m':[6000,3000,1500],'spatial_parent_dt_s':9,'spatial_child_dt_s':3,'temporal_parent_dt_s':[18,9,4.5],'temporal_child_dt_s':[6,3,1.5],'temporal_child_grid_m':3000,'MPI_layout':[4,2],'physics':'Original native NoahMP4/Thompson/YSU; all physics entries copied unchanged','forcing':'Same frozen GFS intermediate files','domain_extent':'Same original Lambert domain; all horizontal dimensions and nest origins scale together','vertical_layers':50,'comparison':['U/V/W/theta/QV at50/100/300/1000/3000mAGL','T2/U10/V10/PSFC/PBLH/RAINNC','full shared domain; fixed conservative coarsening for space comparison','RMSE, relative L1 and observed refinement ratio/order','finite fields, positive layer thickness, pressure and native success/CFL logs'],'not_established':['vertical-grid convergence','SO2 concentration convergence under refined weather','observation accuracy','15-day error bound'],'original_namelist_sha256':sha(ORIG/'namelist.input'),'native_wrf_sha256':sha(WRF/'main/wrf.exe'),'hardware_limits':'OS/hardware only; no agent-chosen RAM/RSS/reserved space/wall-time termination'})
 state['state']='running_native_weather_refinements';status()
 coarse=asyncio.create_task(prep_grid(6000));fine=asyncio.create_task(prep_grid(1500))
 await asyncio.gather(run_case('grid3000_dt18',3000,18),run_case('grid3000_dt9',3000,9),run_case('grid3000_dt4p5',3000,4,2),run_case('grid6000_dt9',6000,9,initialization=coarse),run_case('grid1500_dt9',1500,9,initialization=fine),return_exceptions=True)
 state['state']='weather_cases_finished_pending_analysis';status();print(json.dumps(state),flush=True)
asyncio.run(main())
