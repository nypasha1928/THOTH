(() => {
'use strict';
const strategy='combined_ob1h_sma50200_30m',hybrid='combined_ob_sma_72h_cake_ena';
const isCombined=()=>[strategy,hybrid].includes($('strategyLogic').value);
const exceptionBox=document.createElement('label');exceptionBox.id='hybrid72Exceptions';exceptionBox.hidden=true;
exceptionBox.append('All-week coins (must also be selected in your watchlist)');
const exceptions=document.createElement('input');exceptions.id='hybrid72AllWeekSymbols';exceptions.type='text';exceptions.placeholder='CAKEUSDT, ENAUSDT';exceptionBox.append(exceptions);
$('strategyDescription').after(exceptionBox);
const components=document.createElement('p');components.id='combinedEntryComponents';components.className='note';
exceptionBox.after(components);
exceptions.addEventListener('input',()=>{if(!formDraft)return;formDraft.hybrid72_all_week_symbols=exceptions.value.split(/[\s,]+/).filter(Boolean).map(s=>s.toUpperCase());dirty=true;syncSettingsSaveButtons();});
const hybridDescription='CLOSED 1h OB Strength entries only. Original 60 New York hours plus Tuesday/Friday 17:00–21:00 and 22:00–24:00: 72 hours/week, DST aware. Selected all-week exception coins may enter outside those hours; defaults CAKEUSDT and ENAUSDT. They share the default 10-position limit and all account risk, pause, cooldown and custom trading-window controls. Removing a coin from the watchlist prevents new entries. Source-owned exits stay active all week. Default $50 market value, $0.50 gross stop, fixed $1 trailing activation / $0.10 giveback. Risk settings and all-week list are editable; optional ATR in Trailing T/P. Existing protected positions retain their original management when switching strategies. Historical research is not a profit guarantee.';
const description='CLOSED 1h OB Strength entries only; default maximum of 10 positions and one position per coin. Opposite OB at 32/33 of its entry minimum closes its own position only; no reversal. Existing SMA-owned positions keep their original exits and protection. New entries: 60 New York hours/week (DST aware): Wednesday/Thursday all day; Monday/Tuesday/Friday 16:00–16:59 and 21:00–21:59; Saturday/Sunday 04:00–04:59, 08:00–08:59 and 23:00–23:59. Open positions remain managed outside these hours. Default $50 market value, $0.50 gross stop, per-coin P&L trailing $2 activation / $0.10 giveback; editable risk settings. Fixed trailing is the default; optional ATR Dynamic Action can be selected in Trailing T/P. Research results are not a profit guarantee.';
const base=renderStrategyDescription;
renderStrategyDescription=function(...args){
 const result=base(...args);
 $('strategyLogic').title=$('strategyLogic').selectedOptions[0]?.textContent||'';
 const combined=isCombined();
 components.hidden=!combined;
 components.textContent=formDraft?.combined_sma_entries_enabled===true?'Saved legacy settings still include SMA entries. Pause entries, then save these OB-only settings before enabling again. Existing positions retain their exits.':'OB entries only. SMA entries are separate strategies; selecting this profile does not add them. Existing positions keep their original exits and protection.';
 exceptionBox.hidden=$('strategyLogic').value!==hybrid;
 exceptions.disabled=symbolsLocked();
 if(document.activeElement!==exceptions)exceptions.value=(formDraft?.hybrid72_all_week_symbols||['CAKEUSDT','ENAUSDT']).join(', ');
 $('strategyTf').closest('label').firstChild.textContent=combined?'Signal timeframe':'Strategy timeframe';
 $('strategyTf').querySelector('[value="60"]').textContent=combined?'OB 1h':'1 hour';
 if(!isCombined())return result;
 $('strategyDescription').textContent=$('strategyLogic').value===hybrid?hybridDescription:description;
 $('strategyTf').value='60';$('strategyTf').disabled=true;
 $('oppositeAction').value='close_only';$('oppositeAction').disabled=true;
 for(const id of ['sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled']){
  if($(id)){$(id).checked=false;$(id).disabled=true;$(id).dataset.cryptoStrengthLock='1';}
 }
 return result;
};
const baseSettings=renderSettings;
renderSettings=function(...args){
 const result=baseSettings(...args);
 if(isCombined()&&formDraft&&!symbolsLocked()&&(formDraft.combined_sma_entries_enabled||!formDraft.combined_ob_entries_enabled)){
  formDraft.combined_ob_entries_enabled=true;formDraft.combined_sma_entries_enabled=false;dirty=true;syncSettingsSaveButtons();
 }
 renderStrategyDescription();return result;
};
const baseCollect=collect;
collect=function(...args){const cfg=baseCollect(...args);if(isCombined()){cfg.combined_ob_entries_enabled=true;cfg.combined_sma_entries_enabled=false;}return cfg;};
$('strategyLogic').addEventListener('change',()=>{
 if(symbolsLocked()||!formDraft)return;
 // A strategy switch always offers preservation, including switches away.
 formDraft.retain_open_positions=true;
 if($('retainOpenPositions'))$('retainOpenPositions').checked=true;
 if(!isCombined())return;
 formDraft.saved_symbol_lists[formDraft.active_symbol_list]=[...formDraft.symbols];
 formDraft.active_symbol_list='crypto_ob_all50_candidates';
 formDraft.symbols=[...cryptoVolSymbols];
 const defaults={combined_ob_entries_enabled:true,combined_sma_entries_enabled:false,position_value:50,max_positions:10,stop_dollars:.5,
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
