(() => {
'use strict';
const strategy='combined_ob1h_sma50200_30m',hybrid='combined_ob_sma_72h_cake_ena';
const isCombined=()=>[strategy,hybrid].includes($('strategyLogic').value);
const exceptionBox=document.createElement('label');exceptionBox.id='hybrid72Exceptions';exceptionBox.hidden=true;
exceptionBox.append('All-week coins (must also be selected in your watchlist)');
const exceptions=document.createElement('input');exceptions.id='hybrid72AllWeekSymbols';exceptions.type='text';exceptions.placeholder='CAKEUSDT, ENAUSDT';exceptionBox.append(exceptions);
$('strategyDescription').after(exceptionBox);
const components=document.createElement('fieldset');components.id='combinedEntryComponents';
const legend=document.createElement('legend');legend.textContent='Entry components · choose independently';components.append(legend);
for(const [key,label] of [['combined_ob_entries_enabled','OB Strength · 1h entries'],['combined_sma_entries_enabled','SMA 50/200 · 30m entries']]){
 const row=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.id=key;
 row.append(input,document.createTextNode(label));components.append(row);
 input.addEventListener('input',()=>{if(!formDraft)return;formDraft[key]=input.checked;dirty=true;renderStrategyDescription();syncSettingsSaveButtons();});
}
const note=document.createElement('p');note.className='note';note.textContent='Select OB only, SMA only, or both. These are entry sources, not confirmation filters. Disabling a source stops its new entries; existing positions keep their original exits and protection. Pause entries before editing, then Save settings & coins. At least one source is required.';components.append(note);
const timingLabel=document.createElement('label');timingLabel.textContent='SMA entry timing';
const timing=document.createElement('select');timing.id='combinedSmaEntryMode';
for(const [value,text] of [['cross','Confirmed cross'],['pullback','After cross: SMA50 pullback + rejection']]){const option=document.createElement('option');option.value=value;option.textContent=text;timing.append(option);}
timingLabel.append(timing);components.append(timingLabel);
const expiryLabel=document.createElement('label');expiryLabel.textContent='SMA pullback expiry (30m bars)';
const expiry=document.createElement('input');expiry.id='combinedSmaRetestBars';expiry.type='number';expiry.min='1';expiry.max='64';expiry.step='1';expiryLabel.append(expiry);components.append(expiryLabel);
for(const [input,key] of [[timing,'combined_sma_entry_mode'],[expiry,'combined_sma_retest_bars']])input.addEventListener('input',()=>{if(!formDraft)return;formDraft[key]=input===timing?input.value:Number(input.value);dirty=true;renderStrategyDescription();syncSettingsSaveButtons();});
exceptionBox.after(components);
exceptions.addEventListener('input',()=>{if(!formDraft)return;formDraft.hybrid72_all_week_symbols=exceptions.value.split(/[\s,]+/).filter(Boolean).map(s=>s.toUpperCase());dirty=true;syncSettingsSaveButtons();});
const hybridDescription='CLOSED 1h OB Strength + CLOSED 30m SMA50/200. Original 60 New York hours plus Tuesday/Friday 17:00–21:00 and 22:00–24:00: 72 hours/week, DST aware. Selected all-week exception coins may enter outside those hours; defaults CAKEUSDT and ENAUSDT. They share the default 10-position limit and all account risk, pause, cooldown and custom trading-window controls. Removing a coin from the watchlist prevents new entries. Source-owned exits stay active all week. Default $50 market value, $0.50 gross stop, fixed $1 trailing activation / $0.10 giveback. Risk settings and all-week list are editable; optional ATR in Trailing T/P. Existing protected positions retain their original management when switching strategies. Historical research is not a profit guarantee.';
const description='CLOSED 1h OB Strength + CLOSED 30m SMA50/200 cross share one account and a default maximum of 10 positions; one position per coin. Entry source owns its exits. Opposite OB at 32/33 of its entry minimum or an opposite SMA cross closes only its own position; no reversal. Conflicting simultaneous entries skip; agreement takes one OB-owned position. New entries: 60 New York hours/week (DST aware): Wednesday/Thursday all day; Monday/Tuesday/Friday 16:00–16:59 and 21:00–21:59; Saturday/Sunday 04:00–04:59, 08:00–08:59 and 23:00–23:59. Open positions remain managed outside these hours. Default $50 market value, $0.50 gross stop, per-coin P&L trailing $2 activation / $0.10 giveback; editable risk settings. Fixed trailing is the default; optional ATR Dynamic Action can be selected in Trailing T/P. Research results are not a profit guarantee.';
const base=renderStrategyDescription;
renderStrategyDescription=function(...args){
 const result=base(...args);
 $('strategyLogic').title=$('strategyLogic').selectedOptions[0]?.textContent||'';
 const combined=isCombined();
 components.hidden=!combined;
 timing.value=formDraft?.combined_sma_entry_mode||'cross';timing.disabled=symbolsLocked()||formDraft?.combined_sma_entries_enabled===false;
 if(document.activeElement!==expiry)expiry.value=formDraft?.combined_sma_retest_bars??8;
 expiryLabel.hidden=timing.value!=='pullback';expiry.disabled=timing.disabled;
 for(const key of ['combined_ob_entries_enabled','combined_sma_entries_enabled']){$(key).checked=formDraft?.[key]??true;$(key).disabled=symbolsLocked();}
 exceptionBox.hidden=$('strategyLogic').value!==hybrid;
 exceptions.disabled=symbolsLocked();
 if(document.activeElement!==exceptions)exceptions.value=(formDraft?.hybrid72_all_week_symbols||['CAKEUSDT','ENAUSDT']).join(', ');
 $('strategyTf').closest('label').firstChild.textContent=combined?'Signal timeframes':'Strategy timeframe';
 $('strategyTf').querySelector('[value="60"]').textContent=combined?'OB 1h + SMA 30m':'1 hour';
 if(!isCombined())return result;
 $('strategyDescription').textContent=$('strategyLogic').value===hybrid?hybridDescription:description;
 const enabled=[...components.querySelectorAll('input:checked')].map(e=>e.id.includes('_ob_')?'OB 1h':'SMA 30m');
 $('strategyDescription').textContent='New entry sources: '+(enabled.join(' + ')||'none — select at least one before saving')+'. '+$('strategyDescription').textContent;
 $('strategyTf').querySelector('[value="60"]').textContent=enabled.join(' + ')||'Select an entry source';
 if(formDraft?.combined_sma_entries_enabled!==false&&timing.value==='pullback')$('strategyDescription').textContent='SMA entry waits for a later completed SMA50 pullback/rejection, expiry '+expiry.value+' bars; new timing is not profitability-backtested. '+$('strategyDescription').textContent;
 $('strategyTf').value='60';$('strategyTf').disabled=true;
 $('oppositeAction').value='close_only';$('oppositeAction').disabled=true;
 for(const id of ['sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled']){
  if($(id)){$(id).checked=false;$(id).disabled=true;$(id).dataset.cryptoStrengthLock='1';}
 }
 return result;
};
const baseSettings=renderSettings;
renderSettings=function(...args){const result=baseSettings(...args);if(!dirty)renderStrategyDescription();return result;};
$('strategyLogic').addEventListener('change',()=>{
 if(symbolsLocked()||!formDraft)return;
 // A strategy switch always offers preservation, including switches away.
 formDraft.retain_open_positions=true;
 if($('retainOpenPositions'))$('retainOpenPositions').checked=true;
 if(!isCombined())return;
 formDraft.saved_symbol_lists[formDraft.active_symbol_list]=[...formDraft.symbols];
 formDraft.active_symbol_list='crypto_ob_all50_candidates';
 formDraft.symbols=[...cryptoVolSymbols];
 const defaults={position_value:50,max_positions:10,stop_dollars:.5,
  coin_pnl_trailing_enabled:true,coin_pnl_trailing_action:'fixed',coin_pnl_trailing_activation_dollars:$('strategyLogic').value===hybrid?1:2,coin_pnl_trailing_drop_dollars:.1,
  pnl_trailing_enabled:false,coin_breakeven_enabled:false,take_profit_enabled:false,trailing_enabled:false};
 for(const [key,value] of Object.entries(defaults)){
  formDraft[key]=value;
  if($(key)){$(key).disabled=false;if($(key).type==='checkbox')$(key).checked=value;else $(key).value=value;}
 }
 if($('strategyLogic').value===hybrid){formDraft.hybrid72_preset_applied=true;formDraft.hybrid72_all_week_symbols=['CAKEUSDT','ENAUSDT'];}
 else formDraft.combined_ob_sma_preset_applied=true;dirty=true;
 $('coin_pnl_trailing_enabled').dispatchEvent(new Event('input',{bubbles:true}));
 renderSymbolLists();renderWatchlist();renderScope();renderStrategyDescription();syncSettingsSaveButtons();
});
})();
