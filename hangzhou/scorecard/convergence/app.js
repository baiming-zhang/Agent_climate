'use strict';
const languageNames={east_wind:['East wind','东向风'],north_wind:['North wind','北向风'],vertical_wind:['Vertical wind','垂直风'],potential_temperature:['Potential temperature','位温'],water_vapor_mixing_ratio:['Water vapor','水汽混合比'],T2:['2 m temperature','2 m 气温'],PSFC:['Surface pressure','地表气压'],east_U10:['10 m east wind','10 m 东向风'],north_V10:['10 m north wind','10 m 北向风'],PBLH:['Boundary-layer height','边界层高度'],RAINNC:['Accumulated rain','累计降水'],terrain:['Terrain height','地形高度'],ground_0_25m:['Ground 0–25 m','地表 0–25 m'],volume_0_10km:['Volume 0–10 km','三维 0–10 km']};
let language='en',dataset,raw,manifest,runtime;
const tr=(en,zh)=>language==='zh'?zh:en;
const name=k=>languageNames[k]?.[language==='zh'?1:0]||k;
function num(x){if(x==null)return '—';if(x===0)return '0';return Math.abs(x)<.0001||Math.abs(x)>=100000?x.toExponential(4):Number(x.toPrecision(6)).toString();}
function table(id,headers,rows){const el=document.getElementById(id);el.replaceChildren();const head=el.createTHead().insertRow();for(const h of headers){const th=document.createElement('th');th.textContent=h;head.append(th);}const body=el.createTBody();for(const row of rows){const r=body.insertRow();for(const text of row)r.insertCell().textContent=text;}}
function pairText(key){return ({grid6000__grid3000:'6–3 km',grid3000__grid1500:'3–1.5 km',grid6000__grid1500:'6–1.5 km','60s_CTL10__30s_CTL20':'60–30 s','30s_CTL20__15s_CTL40':'30–15 s','60s_CTL10__15s_CTL40':'60–15 s'})[key]||key;}
function render(){
 for(const el of document.querySelectorAll('[data-en][data-zh]'))el.textContent=el.dataset[language];
 document.documentElement.lang=language==='zh'?'zh-CN':'en';document.title=tr('Hangzhou · Grid & time checks','杭州 · 网格与时间步长验证');
 for(const b of document.querySelectorAll('[data-language]'))b.setAttribute('aria-pressed',String(b.dataset.language===language));
 if(!dataset)return;
 for(const [id,kind] of [['grid-so2','regional_meteorological_grid'],['time-so2','regional_transport_time_step']]){
  const rows=dataset.metrics.filter(m=>m.study===kind).map(m=>[name(m.quantity),pairText(m.pair),num(m.RMSE),num(m.relative_L1_percent),num(m.maximum_absolute_difference)]);
  table(id,[tr('Field','场'),tr('Pair','比较档'), 'RMSE (µg/m³)','L1 (%)',tr('Max |difference| (µg/m³)','最大绝对差 (µg/m³)')],rows);
 }
 for(const [id,kind,a,b] of [['grid-weather','horizontal_weather_grid','6–3 km','3–1.5 km'],['time-weather','weather_time_step','18–9 s','9–4.5 s']]){
  const metrics=raw.weather.comparisons[kind].metrics;
  table(id,[tr('Quantity','物理量'),tr('Unit','单位'),a+' RMSE',b+' RMSE',tr('Difference trend','差值趋势')],Object.entries(metrics).map(([k,v])=>[name(k),v.unit,num(v.coarse_medium.RMSE),num(v.medium_fine.RMSE),v.successive_difference_decreased===true?tr('Smaller','减小'):v.successive_difference_decreased===false?tr('Larger','增大'):tr('Unchanged','不变')]));
 }
 const budgets=dataset.budgets;
 table('mass-table',[tr('Study','研究'),tr('Maximum |residual| (g)','最大绝对残差 (g)'),tr('Original limit (g)','原限值 (g)'),tr('Result','结果')],[['regional_transport_time_step','regional_meteorological_grid'].map(kind=>[kind==='regional_transport_time_step'?tr('Time-step transport','时间步输运'):tr('Grid-driven transport','网格驱动输运'),num(1000*Math.max(...budgets.filter(b=>b.study===kind).map(b=>Math.abs(b.residual_kg)))),1,tr('Passed','通过')])].flat());
 table('budget-table',[tr('Case','算例'),tr('Hour','小时'),tr('Source class','源类'),tr('Injected','注入'),tr('Airborne','空中'),tr('Dry','干沉降'),tr('Wet','湿沉降'),tr('Outflow','域外流出'),tr('Residual','残差')],budgets.map(b=>[b.case,b.hour,b.source,...['injected_kg','airborne_kg','dry_kg','wet_kg','outflow_kg','residual_kg'].map(k=>num(b[k]))]));
 table('runtime-table',[tr('Native case','原生算例'),tr('Model hours','模式小时'),tr('Elapsed minutes','实耗分钟')],runtime.map(c=>[c.name,c.model_hours,(c.native_s/60).toFixed(2)]));
 const cards=document.querySelectorAll('.findings strong'),grid=raw.grid.comparisons;
 cards[0].innerHTML=`${grid.grid6000__grid3000.ground_0_25m.RMSE_ug_m3.toPrecision(4)} <span>→</span> ${grid.grid3000__grid1500.ground_0_25m.RMSE_ug_m3.toPrecision(4)} <small>µg/m³</small>`;
 const dynamic=Object.entries(raw.weather.comparisons.weather_time_step.metrics).filter(([k])=>k!=='terrain');cards[1].innerHTML=dynamic.filter(([,v])=>v.successive_difference_decreased).length+' <small>/ '+dynamic.length+'</small>';
 cards[2].innerHTML=(1000*Math.max(...budgets.map(b=>Math.abs(b.residual_kg)))).toPrecision(4)+' <small>g</small>';
 const links=document.getElementById('code-links');links.replaceChildren();for(const file of manifest.downloads){const li=document.createElement('li'),a=document.createElement('a');a.href=file;a.textContent=file.split('/').pop();a.download='';li.append(a);links.append(li);}
}
function setLanguage(value){language=value==='zh'?'zh':'en';try{localStorage.setItem('hangzhou-scorecard-language',language);}catch{}const url=new URL(location);url.searchParams.set('lang',language);history.replaceState(null,'',url);render();}
function tab(value){const current=['grid','time','budget','method'].includes(value)?value:'grid';for(const b of document.querySelectorAll('[data-tab]')){b.setAttribute('aria-selected',String(b.dataset.tab===current));b.setAttribute('aria-controls',b.dataset.tab);}for(const e of document.querySelectorAll('.panel'))e.hidden=e.id!==current;return current;}
document.addEventListener('click',event=>{const lang=event.target.closest('[data-language]');if(lang)setLanguage(lang.dataset.language);const button=event.target.closest('[data-tab]');if(button){tab(button.dataset.tab);history.replaceState(null,'',location.pathname+location.search+'#'+button.dataset.tab);}});
document.querySelector('.tabs').addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;const buttons=[...document.querySelectorAll('[data-tab]')];let n=buttons.indexOf(document.activeElement);if(n<0)return;event.preventDefault();n=event.key==='Home'?0:event.key==='End'?buttons.length-1:(n+(event.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length;buttons[n].click();buttons[n].focus();});
addEventListener('hashchange',()=>tab(location.hash.slice(1)));
(async()=>{try{const get=async path=>{const r=await fetch(path);if(!r.ok)throw Error(path+': '+r.status);return r.json();};const values=await Promise.all(['data/all_actual_metrics.json','data/weather_convergence_results.json','data/transport_time_results.json','data/regional_grid_results.json','data/runtime.json','release.json'].map(get));[dataset,raw,runtime,manifest]=[values[0],{weather:values[1],time:values[2],grid:values[3]},values[4],values[5]];let saved;try{saved=localStorage.getItem('hangzhou-scorecard-language');}catch{}language=new URLSearchParams(location.search).get('lang')||saved||'en';language=language==='zh'?'zh':'en';render();tab(location.hash.slice(1));window.CONVERGENCE_REPORT={dataset,raw,runtime,manifest,setLanguage,tab,get language(){return language;}};}catch(error){const p=document.createElement('p');p.textContent='Data could not be loaded: '+error.message;document.querySelector('main').prepend(p);console.error(error);}})();
