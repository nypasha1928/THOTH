(() => {
'use strict';
const profiles={
 combined_sma_trend_30m:{tf:'30',name:'SMA cross + Trend Alignment'},
 combined_sma_trend_15m:{tf:'15',name:'SMA cross + Trend Alignment'},
 combined_sweep_choch_30m:{tf:'30',name:'Sweep → CHoCH → Retest'}
};
const clocks={'5':['1','15'],'15':['3','60'],'30':['5','60'],'60':['15','240'],'240':['60','D']};
const active=()=>profiles[$('strategyLogic').value];
const signalDefaults={fast:50,slow:200,trend:200,pivot_bars:3,sweep_bars:6,expiry_bars:8,schedule_enabled:true,trend_filter_enabled:true,sma_entry_mode:'cross'};
const riskDefaults={position_value:50,max_positions:10,stop_dollars:.5,coin_pnl_trailing_enabled:true,
 coin_pnl_trailing_action:'fixed',coin_pnl_trailing_activation_dollars:2,coin_pnl_trailing_drop_dollars:.1,pnl_trailing_enabled:false,
 coin_breakeven_enabled:false,take_profit_enabled:false,trailing_enabled:false};
const pretty=value=>value==='D'?'Daily':value==='60'?'1h':value==='240'?'4h':value+'m';
function values(){
 const value={...(formDraft?.entry_profile||signalDefaults)};
 if($('profile_fast'))for(const key of Object.keys(signalDefaults))value[key]=$('profile_'+key).type==='checkbox'?$('profile_'+key).checked:key==='sma_entry_mode'?$('profile_'+key).value:Number($('profile_'+key).value);
 return value;
}
function sync(){
 const profile=active(),panel=$('entryProfileSettings');if(panel)panel.hidden=!profile;
 for(const option of $('strategyTf').options)option.hidden=!!profile&&!clocks[option.value];
 if(!profile)return;
 $('strategyTf').disabled=symbolsLocked();
 $('strategyTf').closest('label').firstChild.textContent='Setup timeframe (editable)';
 $('oppositeAction').value='close_only';$('oppositeAction').disabled=true;
 for(const key of ['sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled'])if($(key)){$(key).checked=false;$(key).disabled=true;$(key).dataset.cryptoStrengthLock='1';}
 const tf=$('strategyTf').value,clock=clocks[tf]||clocks[profile.tf],sweep=$('strategyLogic').value==='combined_sweep_choch_30m',p=values();
 if(panel){
  for(const key of ['fast','slow','trend','trend_filter_enabled','sma_entry_mode'])$('profile_'+key).closest('label').hidden=sweep;
  for(const key of ['pivot_bars','sweep_bars'])$('profile_'+key).closest('label').hidden=!sweep;
  $('profile_expiry_bars').closest('label').hidden=!sweep&&p.sma_entry_mode!=='pullback';
 }
 if($('profile_trend'))$('profile_trend').disabled=symbolsLocked()||!p.trend_filter_enabled;
 const signal=sweep?'CLOSED '+pretty(tf)+' structure, then CLOSED '+pretty(clock[0])+' rejection retest. '+p.pivot_bars+' left/right pivot bars, prior '+p.sweep_bars+'-bar sweep, '+p.expiry_bars+'-bar setup expiry. Opposite confirmed CHoCH closes only.':'CLOSED '+pretty(tf)+' SMA'+p.fast+'/'+p.slow+(p.sma_entry_mode==='pullback'?' cross, then a later SMA'+p.fast+' pullback and rejection candle (within '+p.expiry_bars+' setup bars).':' cross entry.')+(p.trend_filter_enabled?' with CLOSED '+pretty(clock[1])+' price direction and SMA'+p.trend+' slope alignment.':' without the optional higher-timeframe trend filter.')+' Opposite setup-timeframe cross closes only, independently of alignment.';
 $('strategyDescription').textContent='Experimental · '+signal+' '+(!sweep&&p.sma_entry_mode==='pullback'?'Pullback timing is new and has not been profitability-backtested. ':'')+(p.schedule_enabled?'60 New York entry hours/week by default: Wed/Thu all day; Mon/Tue/Fri 16:00–16:59 and 21:00–21:59; Sat/Sun 04:00–04:59, 08:00–08:59 and 23:00–23:59.':'Custom: the 60-hour profile gate is OFF; saved account windows still apply.')+' Existing exits remain active outside entry hours. Default $50 notional / 10 positions / $0.50 gross stop / $2 activation and $0.10 giveback trailing. Parameters, clocks, risk and supported coins are editable. Custom settings are not covered by the default research results. Saving never enables trading; protected existing positions keep their original exits.';
 if($('openEntryProfileChart'))$('openEntryProfileChart').textContent='Open '+pretty(tf)+' setup chart';
 if($('profileClocks'))$('profileClocks').textContent='Signal clocks: '+pretty(tf)+(sweep?' structure + '+pretty(clock[0])+' retest':' crossover + '+pretty(clock[1])+' trend')+'. Chart interval is display only.';
}
function panel(){
 $('entryProfileSettings')?.remove();
 const group=document.createElement('fieldset');group.id='entryProfileSettings';
 const legend=document.createElement('legend');legend.textContent='Combined strategy · editable signal defaults';group.append(legend);
 const note=document.createElement('p');note.className='note';note.textContent='Research presets, not verified future returns. Change coins and settings together, then Save settings & coins. No automatic save or activation. Changed signal parameters/timeframes retain protected positions on their original rules.';group.append(note);
 const timing=document.createElement('label');timing.textContent='SMA entry timing';
 const modes=document.createElement('select');modes.id='profile_sma_entry_mode';
 for(const [value,text] of [['cross','Confirmed cross'],['pullback','After cross: SMA pullback + rejection']]){const option=document.createElement('option');option.value=value;option.textContent=text;modes.append(option);}
 modes.value=formDraft.entry_profile?.sma_entry_mode||'cross';modes.disabled=symbolsLocked();timing.append(modes);group.append(timing);
 const clock=document.createElement('p');clock.id='profileClocks';clock.className='note';group.append(clock);
 const p={...signalDefaults,...formDraft.entry_profile};
 for(const [key,label,min,max]of [['fast','Fast SMA period',2,499],['slow','Slow SMA period',3,500],['trend','Higher-timeframe SMA period',2,500],['pivot_bars','Confirmed pivot bars on each side',1,10],['sweep_bars','Prior sweep lookback (setup bars)',1,30],['expiry_bars','Setup expiry (setup bars)',1,64]])group.append(field(label,'profile_'+key,p[key],'number',{min:String(min),max:String(max),step:'1'}));
 group.append(field('Use higher-timeframe trend alignment filter','profile_trend_filter_enabled',p.trend_filter_enabled,'checkbox'));
 group.append(field('Use the 60-hour New York entry schedule','profile_schedule_enabled',p.schedule_enabled,'checkbox'));
 const button=document.createElement('button');button.type='button';button.id='restoreEntryProfile';button.textContent='Restore this profile’s defaults';button.disabled=symbolsLocked();button.onclick=loadDefaults;group.append(button);
 const chartButton=document.createElement('button');chartButton.type='button';chartButton.id='openEntryProfileChart';chartButton.onclick=()=>{$('tf').value=$('strategyTf').value;location.hash='chart';loadChart();};group.append(chartButton);
 $('fields').prepend(group);sync();
}
function loadDefaults(){
 if(!active()||symbolsLocked()||!formDraft)return;
 formDraft.saved_symbol_lists[formDraft.active_symbol_list]=[...formDraft.symbols];
 formDraft.active_symbol_list='crypto_ob_all50_candidates';formDraft.symbols=[...cryptoVolSymbols];
 formDraft.entry_profile={...signalDefaults,sma_entry_mode:'pullback'};formDraft.entry_profile_preset_applied=true;formDraft.retain_open_positions=true;
 $('strategyTf').value=active().tf;
 for(const [key,value]of Object.entries(riskDefaults)){formDraft[key]=value;if($(key)){if($(key).type==='checkbox')$(key).checked=value;else $(key).value=value;}}
 for(const [key,value]of Object.entries(formDraft.entry_profile))if($('profile_'+key)){if($('profile_'+key).type==='checkbox')$('profile_'+key).checked=value;else $('profile_'+key).value=value;}
 if($('retainOpenPositions'))$('retainOpenPositions').checked=true;
 dirty=true;$('coin_pnl_trailing_enabled').dispatchEvent(new Event('input',{bubbles:true}));
 renderSymbolLists();renderWatchlist();renderScope();renderStrategyDescription();syncSettingsSaveButtons();
}
const baseCollect=collect;
collect=function(...args){const cfg=baseCollect(...args);if(active())cfg.entry_profile=values();return cfg;};
const baseDescription=renderStrategyDescription;
renderStrategyDescription=function(...args){const r=baseDescription(...args);sync();return r;};
const baseRender=renderSettings;
renderSettings=function(...args){const r=baseRender(...args);panel();syncSettingsSaveButtons();return r;};
$('strategyLogic').addEventListener('change',()=>{if(active()){loadDefaults();panel();}});
})();
