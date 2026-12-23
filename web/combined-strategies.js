(() => {
'use strict';
const strategy='combined_ob1h_sma50200_30m';
const description='CLOSED 1h OB Strength + CLOSED 30m SMA50/200 cross share one account and a default maximum of 10 positions; one position per coin. Entry source owns its exits. Opposite OB at 32/33 of its entry minimum or an opposite SMA cross closes only its own position; no reversal. Conflicting simultaneous entries skip; agreement takes one OB-owned position. New entries: 60 New York hours/week (DST aware): Wednesday/Thursday all day; Monday/Tuesday/Friday 16:00–16:59 and 21:00–21:59; Saturday/Sunday 04:00–04:59, 08:00–08:59 and 23:00–23:59. Open positions remain managed outside these hours. Default $50 market value, $0.50 gross stop, per-coin P&L trailing $2 activation / $0.10 giveback; editable risk settings. Fixed trailing is the default; optional ATR Dynamic Action can be selected in Trailing T/P. Research results are not a profit guarantee.';
const base=renderStrategyDescription;
renderStrategyDescription=function(...args){
 const result=base(...args);
 $('strategyLogic').title=$('strategyLogic').selectedOptions[0]?.textContent||'';
 const combined=$('strategyLogic').value===strategy;
 $('strategyTf').closest('label').firstChild.textContent=combined?'Signal timeframes':'Strategy timeframe';
 $('strategyTf').querySelector('[value="60"]').textContent=combined?'OB 1h + SMA 30m':'1 hour';
 if($('strategyLogic').value!==strategy)return result;
 $('strategyDescription').textContent=description;
 $('strategyTf').value='60';$('strategyTf').disabled=true;
 $('oppositeAction').value='close_only';$('oppositeAction').disabled=true;
 for(const id of ['sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled']){
  if($(id)){$(id).checked=false;$(id).disabled=true;$(id).dataset.cryptoStrengthLock='1';}
 }
 return result;
};
$('strategyLogic').addEventListener('change',()=>{
 if(symbolsLocked()||!formDraft)return;
 // A strategy switch always offers preservation, including switches away.
 formDraft.retain_open_positions=true;
 if($('retainOpenPositions'))$('retainOpenPositions').checked=true;
 if($('strategyLogic').value!==strategy)return;
 formDraft.saved_symbol_lists[formDraft.active_symbol_list]=[...formDraft.symbols];
 formDraft.active_symbol_list='crypto_ob_all50_candidates';
 formDraft.symbols=[...cryptoVolSymbols];
 const defaults={position_value:50,max_positions:10,stop_dollars:.5,
  coin_pnl_trailing_enabled:true,coin_pnl_trailing_action:'fixed',coin_pnl_trailing_activation_dollars:2,coin_pnl_trailing_drop_dollars:.1,
  pnl_trailing_enabled:false,coin_breakeven_enabled:false,take_profit_enabled:false,trailing_enabled:false};
 for(const [key,value] of Object.entries(defaults)){
  formDraft[key]=value;
  if($(key)){$(key).disabled=false;if($(key).type==='checkbox')$(key).checked=value;else $(key).value=value;}
 }
 formDraft.combined_ob_sma_preset_applied=true;dirty=true;
 $('coin_pnl_trailing_enabled').dispatchEvent(new Event('input',{bubbles:true}));
 renderSymbolLists();renderWatchlist();renderScope();renderStrategyDescription();syncSettingsSaveButtons();
});
})();
