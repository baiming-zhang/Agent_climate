"""Combine completed numerical differences without invented scores or data."""
from pathlib import Path
import csv,datetime,hashlib,json

R=Path(__file__).resolve().parents[2]/'execution/pollution_hangzhou_convergence_v1'
files=['weather_convergence_results.json','transport_time_results.json','regional_grid_results.json']
d={name:json.loads((R/name).read_text(encoding='utf-8')) for name in files}
rows=[]

for study,v in d['weather_convergence_results.json']['comparisons'].items():
 for quantity,item in v['metrics'].items():
  for pair,key in [('coarse_to_medium','coarse_medium'),('medium_to_fine','medium_fine')]:
   m=item[key]
   rows.append({'study':study,'quantity':quantity,'pair':pair,'unit':item['unit'],'RMSE':m['RMSE'],'relative_L1_percent':m['relative_L1_percent'],'MAE':m['MAE'],'maximum_absolute_difference':m['maximum_absolute_difference'],'successive_difference_decreased':item['successive_difference_decreased']})

for pair,v in d['transport_time_results.json']['comparisons'].items():
 for quantity,m in v['all_three_hours'].items():
  rows.append({'study':'regional_transport_time_step','quantity':quantity,'pair':pair,'unit':'ug/m3','RMSE':m['RMSE_ug_m3'],'relative_L1_percent':m['relative_L1_percent'],'MAE':None,'maximum_absolute_difference':None,'successive_difference_decreased':d['transport_time_results.json']['refinement_trend'][quantity]['successive_difference_decreased']})

for pair,v in d['regional_grid_results.json']['comparisons'].items():
 for quantity in ['ground_0_25m','volume_0_10km']:
  m=v[quantity]
  rows.append({'study':'regional_meteorological_grid','quantity':quantity,'pair':pair,'unit':'ug/m3','RMSE':m['RMSE_ug_m3'],'relative_L1_percent':m['relative_L1_percent'],'MAE':m['MAE_ug_m3'],'maximum_absolute_difference':m['maximum_absolute_difference_ug_m3'],'successive_difference_decreased':d['regional_grid_results.json']['refinement_trend'][quantity]['successive_difference_decreased']})

budgets=[]
for case,v in d['transport_time_results.json']['cases'].items():
 for hour,sources in v['budget'].items():
  for source,m in sources.items():
   budgets.append({'study':'regional_transport_time_step','case':case,'hour':hour,'source':source,**m})
for case,sources in d['regional_grid_results.json']['budgets'].items():
 for source,m in sources.items():
  budgets.append({'study':'regional_meteorological_grid','case':case,'hour':3,'source':source,'injected_kg':m['nominal_regional_injection_kg'],'airborne_kg':m['airborne_kg'],'dry_kg':m['dry_kg'],'wet_kg':m['wet_kg'],'outflow_kg':m['outflow_kg'],'residual_kg':m['nominal_residual_kg']})

for name,data in [('all_actual_differences.csv',rows),('all_actual_mass_budgets.csv',budgets)]:
 with (R/name).open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)

result={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'Post-release independent short-window numerical refinement; original prompt experiment unchanged','metrics':rows,'budgets':budgets,'source_SHA256':{name:hashlib.sha256((R/name).read_bytes()).hexdigest() for name in files},'meaning':'RMSE and L1 are numerical differences between actual calculations, not observed-truth error or a performance score.','not_established':['vertical-grid convergence','full360h convergence','end-to-end near-plume grid convergence','deterministic stochastic-transport convergence','observed forecast accuracy']}
(R/'all_actual_metrics.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'state':'actual_tables_assembled','metric_rows':len(rows),'budget_rows':len(budgets),'new_physical_steps':0}))
