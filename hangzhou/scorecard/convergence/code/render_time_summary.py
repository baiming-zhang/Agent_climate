"""Static English scientific summary from completed actual time-refinement data."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

R=Path('/mnt/c/Users/ASUS/Desktop/Agent_contact/execution/pollution_hangzhou_convergence_v1')
w=json.loads((R/'weather_time_convergence_results.json').read_text())
t=json.loads((R/'transport_time_results.json').read_text())
O=R/'figures';O.mkdir(exist_ok=True)
blue='#145c9e';light='#73acdc';gray='#84919f';orange='#bd6540'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.labelcolor':'#26384b','text.color':'#152b43','axes.edgecolor':'#c0cad4','axes.titleweight':'bold','axes.titlesize':12,'figure.facecolor':'white','savefig.facecolor':'white'})
fig,axes=plt.subplots(2,2,figsize=(14,9.2),gridspec_kw={'width_ratios':[1.15,1]})
fig.suptitle('Time-step refinement',x=.06,y=.98,ha='left',fontsize=23,fontweight='bold')
fig.text(.06,.937,'WRF: 3 h cold start  |  FLEXPART: 10 h adjustment + 3 h report',fontsize=11,color='#52667a')

names={'east_wind':'East wind','north_wind':'North wind','vertical_wind':'Vertical wind','potential_temperature':'Potential temperature','water_vapor_mixing_ratio':'Water vapor','T2':'2 m temperature','PSFC':'Surface pressure','east_U10':'10 m east wind','north_V10':'10 m north wind','PBLH':'Boundary-layer height','RAINNC':'Accumulated rain'}
m=w['comparisons']['weather_time_step']['metrics'];keys=list(names)
ratios=[m[k]['medium_fine']['RMSE']/m[k]['coarse_medium']['RMSE'] for k in keys]
ax=axes[0,0];y=np.arange(len(keys))
ax.barh(y,ratios,color=[blue if v<1 else orange for v in ratios],height=.68)
ax.set_yticks(y,list(names.values()));ax.invert_yaxis();ax.axvline(1,color='#596e82',ls='--',lw=1)
ax.set_xlim(0,1.3);ax.set_xlabel('Fine-pair / coarse-pair RMSE');ax.set_title('A  Weather differences',loc='left',pad=14)
for i,v in enumerate(ratios):ax.text(v+.02,i,f'{v:.3f}',va='center',fontsize=9)
ax.text(0,-.21,'Below 1: differences decrease',transform=ax.transAxes,fontsize=9,color='#52667a')

pairs=['60s_CTL10__30s_CTL20','30s_CTL20__15s_CTL40'];labels=['60 → 30 s','30 → 15 s'];support=['ground_0_25m','volume_0_10km'];x=np.arange(2);width=.32
ax=axes[0,1]
for i,(pair,label,color) in enumerate(zip(pairs,labels,[blue,light])):
 vals=[t['comparisons'][pair]['all_three_hours'][s]['RMSE_ug_m3'] for s in support]
 xpos=x+(i-.5)*width;ax.bar(xpos,vals,width,label=label,color=color)
 for xx,v in zip(xpos,vals):ax.text(xx,v*1.14,f'{v:.4f}',ha='center',fontsize=9)
ax.set_yscale('log');ax.set_ylim(.001,.12);ax.set_xticks(x,['Ground 0–25 m','Volume 0–10 km']);ax.set_ylabel('Concentration RMSE (µg/m³)');ax.set_title('B  Transport differences',loc='left',pad=14);ax.legend(frameon=False,loc='upper right')

ax=axes[1,0];width=.25;noise=t['particle_noise_reference']
values=[[t['comparisons'][p]['all_three_hours'][s]['relative_L1_percent'] for s in support] for p in pairs]
values.append([100*max(v['area_0_25m']['relative_L1'] for v in noise.values()),100*max(v['volume_3D']['relative_L1'] for v in noise.values())])
for i,(vals,label,color) in enumerate(zip(values,labels+['N vs 2N: hourly maximum'],[blue,light,gray])):
 xpos=x+(i-1)*width;ax.bar(xpos,vals,width,label=label,color=color)
 for xx,v in zip(xpos,vals):ax.text(xx,v+.32,f'{v:.2f}',ha='center',fontsize=9)
ax.set_xticks(x,['Ground 0–25 m','Volume 0–10 km']);ax.set_ylim(0,20);ax.set_ylabel('Relative L1 difference (%)');ax.set_title('C  Sampling context',loc='left',pad=14);ax.legend(frameon=False,fontsize=9,loc='upper right')

ax=axes[1,1];vals=[]
for case in t['cases'].values():vals.append(1000*max(abs(s['residual_kg']) for h in case['budget'].values() for s in h.values()))
xx=np.arange(3);ax.bar(xx,vals,color=[gray,blue,light],width=.5)
for pos,v in zip(xx,vals):ax.text(pos,v*1.17,f'{v:.4f}',ha='center',fontsize=9)
ax.axhline(1,ls='--',color='#596e82',lw=1);ax.text(2.5,1.08,'Original 1 g limit',ha='right',fontsize=9,color='#52667a');ax.set_yscale('log');ax.set_ylim(.01,2);ax.set_xticks(xx,['60 s','30 s','15 s']);ax.set_ylabel('Maximum absolute mass residual (g)');ax.set_title('D  Mass closure',loc='left',pad=14)

fig.text(.06,.025,'Numerical differences, not errors against observations. Single stochastic realizations do not establish deterministic convergence.',fontsize=10,color='#52667a')
fig.subplots_adjust(left=.17,right=.975,top=.88,bottom=.12,hspace=.49,wspace=.42)
for suffix in ['png','svg']:fig.savefig(O/('time_refinement_summary.'+suffix),dpi=180)
plt.close(fig)
print(json.dumps({'figure':str(O/'time_refinement_summary.png'),'source_results':['weather_time_convergence_results.json','transport_time_results.json'],'new_physical_steps':0}))
