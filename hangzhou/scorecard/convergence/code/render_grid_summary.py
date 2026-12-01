"""English plots from completed native grid refinements; no interpolated physics."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
R=Path('/mnt/c/Users/ASUS/Desktop/Agent_contact/execution/pollution_hangzhou_convergence_v1')
w=json.loads((R/'weather_convergence_results.json').read_text());g=json.loads((R/'regional_grid_results.json').read_text())
O=R/'figures';O.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#b9cad7','axes.titleweight':'bold','text.color':'#152b43','axes.labelcolor':'#26384b'})
fig,axes=plt.subplots(2,2,figsize=(14,9.2));fig.suptitle('Horizontal-grid refinement',x=.06,y=.98,ha='left',fontsize=23,fontweight='bold');fig.text(.06,.938,'6 / 3 / 1.5 km WRF grids  |  Same 3 h, physics and physical source handoff',fontsize=11,color='#52667a')
names={'east_wind':'East wind','north_wind':'North wind','vertical_wind':'Vertical wind','potential_temperature':'Potential temperature','water_vapor_mixing_ratio':'Water vapor','T2':'2 m temperature','PSFC':'Surface pressure','east_U10':'10 m east wind','north_V10':'10 m north wind','PBLH':'Boundary-layer height','RAINNC':'Accumulated rain'}
metrics=w['comparisons']['horizontal_weather_grid']['metrics'];ratio=[metrics[k]['medium_fine']['RMSE']/metrics[k]['coarse_medium']['RMSE'] for k in names]
ax=axes[0,0];yy=np.arange(len(names));ax.barh(yy,ratio,color='#145c9e',height=.68);ax.set_yticks(yy,list(names.values()));ax.invert_yaxis();ax.axvline(1,color='#596e82',ls='--',lw=1);ax.set_xlim(0,1.15);ax.set_xlabel('Fine-pair / coarse-pair RMSE');ax.set_title('Weather differences',loc='left',pad=14)
for y,v in enumerate(ratio):ax.text(v+.02,y,f'{v:.3f}',va='center',fontsize=9)
pairs=['grid6000__grid3000','grid3000__grid1500'];labels=['6 → 3 km','3 → 1.5 km'];supports=['ground_0_25m','volume_0_10km'];xx=np.arange(2)
for ax,key,title,ylabel,log in [(axes[0,1],'RMSE_ug_m3','Regional SO₂ differences','Concentration RMSE (µg/m³)',True),(axes[1,0],'relative_L1_percent','Residual grid sensitivity','Relative L1 difference (%)',False)]:
 for i,(p,label,color) in enumerate(zip(pairs,labels,['#145c9e','#73acdc'])):
  vals=[g['comparisons'][p][s][key] for s in supports];pos=xx+(i-.5)*.32;ax.bar(pos,vals,.32,color=color,label=label)
  for x,v in zip(pos,vals):ax.text(x,v*(1.14 if log else 1)+ (0 if log else 1.1),f'{v:.4f}' if log else f'{v:.2f}',ha='center',fontsize=10)
 ax.set_xticks(xx,['Ground 0–25 m','Volume 0–10 km']);ax.set_title(title,loc='left',pad=14);ax.set_ylabel(ylabel);ax.legend(frameon=False,loc='upper right')
 if log:ax.set_yscale('log');ax.set_ylim(.003,.4)
 else:ax.set_ylim(0,72)
ax=axes[1,1];vals=[1000*max(abs(v['nominal_residual_kg']) for v in g['budgets'][case].values()) for case in ['grid6000','grid3000','grid1500']];xx=np.arange(3);ax.bar(xx,vals,color=['#84919f','#145c9e','#73acdc'],width=.5)
for x,v in zip(xx,vals):ax.text(x,v*1.18,f'{v:.5f}',ha='center',fontsize=10)
ax.axhline(1,color='#596e82',ls='--',lw=1);ax.text(2.5,1.08,'Original 1 g limit',ha='right',fontsize=9,color='#52667a');ax.set_yscale('log');ax.set_ylim(.003,2);ax.set_xticks(xx,['6 km','3 km','1.5 km']);ax.set_ylabel('Maximum absolute mass residual (g)');ax.set_title('Regional mass closure',loc='left',pad=14)
fig.text(.06,.025,'Decreasing differences show a refinement trend. Full-period and end-to-end plume convergence remain unverified.',fontsize=10,color='#52667a')
fig.subplots_adjust(left=.17,right=.975,top=.88,bottom=.12,hspace=.47,wspace=.42)
for suffix in ['png','svg']:fig.savefig(O/('grid_refinement_summary.'+suffix),dpi=180,facecolor='white')
print(json.dumps({'png':str(O/'grid_refinement_summary.png'),'new_physical_steps':0}))
