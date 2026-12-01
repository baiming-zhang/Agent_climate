"""Same final native FLEXPART equations, 60/30/15 s sync and 10/20/40 CTL.

The existing complete 60 s / CTL10 run is retained as the baseline. All release
rows, masses, handoff coordinates, meteorology and the compiled binary are fixed.
No resource-triggered termination and no automatic replay of failed physics.
"""
from pathlib import Path
import asyncio,datetime,hashlib,json,os,time,shutil

ROOT=Path('/work/convergence-validation-v1/transport_time')
SOURCE=Path('/work/flex08/case-13-768-weighted')
BINARY=Path('/work/flex08/lead13-resolution/flexwrf33_gnu_serial')
started=time.monotonic()
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):
 q=p.with_suffix('.tmp');q.write_text(json.dumps(d,indent=2)+'\n');q.replace(p)
state={'state':'preparing','started_UTC':utc(),'controller_pid':os.getpid(),'cases':[],'baseline':str(SOURCE),'new_weather_steps':0,'new_transport_integrations':2}
def status():
 state['updated_UTC']=utc();state['elapsed_s']=time.monotonic()-started;save(ROOT/'status.json',state)

async def case_run(dt,ctl):
 case=ROOT/f'sync{dt:02d}_ctl{ctl:02d}';case.mkdir(exist_ok=False);(case/'out').mkdir()
 lines=(SOURCE/'flexwrf.input').read_text().splitlines();original=lines.copy()
 command=next(i for i,l in enumerate(lines) if 'FORMER COMMAND FILE' in l)+1
 assert int(lines[command+7].split()[0])==60 and float(lines[command+8].split()[0])==10
 lines[1]=str(case/'out')+'/'
 lines[command+7]=str(dt);lines[command+8]=str(ctl)
 assert all(a==b for i,(a,b) in enumerate(zip(original,lines)) if i not in (1,command+7,command+8))
 (case/'flexwrf.input').write_text('\n'.join(lines)+'\n')
 for name in ('surfdata.t','surfdepo.t'):(case/name).symlink_to(SOURCE/name)
 item={'name':case.name,'sync_seconds':dt,'CTL_input':ctl,'IFINE_input':int(lines[command+9].split()[0]),'input_sha256':sha(case/'flexwrf.input'),'state':'starting','started_UTC':utc()}
 state['cases'].append(item);status()
 with (case/'run.log').open('wb') as log:
  p=await asyncio.create_subprocess_exec(str(BINARY),cwd=case,stdout=log,stderr=asyncio.subprocess.STDOUT,env={**os.environ,'OMP_NUM_THREADS':'1','GFORTRAN_UNBUFFERED_ALL':'0','GFORTRAN_UNBUFFERED_PRECONNECTED':'1'})
  item.update(pid=p.pid,state='running');status();print(json.dumps({'started':item}),flush=True)
  t=time.monotonic();rc=await p.wait();item.update(returncode=rc,native_wall_s=time.monotonic()-t,completed_UTC=utc())
 logtext=(case/'run.log').read_text(errors='replace')
 item['actual_13h_marker']='46800 SECONDS SIMULATED' in logtext
 if rc==0 and item['actual_13h_marker']:
  files=sorted((case/'out').glob('flxout*.nc'))
  with (case/'field-check.txt').open('wb') as log:
   q=await asyncio.create_subprocess_exec('/work/flex08/audit13-detail','production',*[str(f) for f in files],stdout=log,stderr=asyncio.subprocess.STDOUT)
   item['field_check_returncode']=await q.wait()
  item['native_output_files']=[{'name':f.name,'bytes':f.stat().st_size} for f in files]
  item['state']='native_complete_pending_comparison' if item['field_check_returncode']==0 else 'field_validity_check_failed'
 else:item['state']='native_failed'
 status();print(json.dumps({'completed':item}),flush=True)

async def main():
 ROOT.mkdir(exist_ok=False,parents=True)
 plan={'created_UTC':utc(),'horizon_hours':13,'adjustment_hours':10,'reporting_hours':3,'source_input_sha256':sha(SOURCE/'flexwrf.input'),'native_binary_sha256':sha(BINARY),'unchanged':['all source release rows and masses','all physical source/handoff coordinates','fixed serial RNG implementation','meteorology','NoahMP4 forcing lineage','output grid and output averaging','species and dry/wet deposition','compiled transport equations'],'parameters':[{'sync_s':60,'CTL':10,'case':str(SOURCE),'reuse_existing':True},{'sync_s':30,'CTL':20},{'sync_s':15,'CTL':40}],'interpretation':'Adaptive integer particle timesteps are refined through the native CTL and synchronization parameters; actual path differences include stochastic sampling. No claim of uniform dt for every particle.','evaluation':['finite and nonnegative native fields','original mass accounting','hourly 0-25m and full 3D concentration RMSE/relative L1','airborne/dry/wet/outflow budget changes','refinement trend compared with retained particle-sampling noise'],'hardware_limits':'OS/hardware limits only; no custom wall/RAM/disk stop threshold'}
 save(ROOT/'plan.frozen.json',plan);status();state['state']='running_time_refinement';status()
 await asyncio.gather(case_run(30,20),case_run(15,40))
 state['state']='native_cases_complete_pending_analysis' if all(c['state']=='native_complete_pending_comparison' for c in state['cases']) else 'one_or_more_native_cases_failed'
 status();print(json.dumps(state),flush=True)

asyncio.run(main())
