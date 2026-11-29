// Separate entry-only profile. Loading/selecting never saves or activates orders.
const obRetestStrategy='ob_4h_second_rejection_close';
const obRetestOff=['sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled','trailing_enabled','coin_breakeven_enabled','take_profit_enabled'];
function resetOBRetestLocks(){
 for(const input of document.querySelectorAll('[data-ob-retest-lock]')){input.disabled=false;delete input.dataset.obRetestLock;}
 const active=$('strategyLogic').value===obRetestStrategy,option=$('oppositeAction').querySelector('option[value="ignore"]');
 if(option){option.hidden=!active;option.disabled=!active;}
 if(!active&&$('oppositeAction').value==='ignore')$('oppositeAction').value='reverse';
}
function syncOBRetestSettings(){
 let section=$('obRetestSettings');
 if(!section){section=document.createElement('details');section.id='obRetestSettings';section.innerHTML='<summary>Order Block · Second CLOSED4h rejection</summary><p class="note"></p><button type="button" id="applyOBRetestPreset">Apply tested protection preset to draft</button><p id="obRetestPresetStatus" class="note" role="status"></p>';$('fields').append(section);}
 const active=$('strategyLogic').value===obRetestStrategy;section.hidden=!active;
 if(!active)return;
 section.open=true;
 section.querySelector('p').textContent='The OB must first form on a completed 4h candle. Track its original frozen bounds. First return touches the zone; then at least one later completed 4h candle must be entirely clear above demand / below supply before a separate SECOND return. The FIRST touching candle of that second visit must close above demand high for Long / below supply low for Short. Closing inside does not qualify. A far-edge wick break invalidates the zone. No formation-candle entry, SMA7/50, SMA200, per-coin strength, volume, RSI or special entry-hour filter. Opposite entry signals are ignored while holding: no signal exit or reversal. Strategy exits use configured hard stop / per-coin P&L trailing; manual and account-level risk/schedule controls remain active. Tested first-save preset: $50 position notional, maximum 10 positions, $0.50 gross stop, per-coin trailing $2.50 activation / $0.10 fixed drop, breakeven and combined OFF. Size, stop and P&L trailing remain editable after the preset; changes depart from the tested settings. No candidate list is loaded automatically. Pause before saving; changing strategy requires a flat, reconciled account. Deployment does not enable orders. Historical results are not a guarantee.';
 const lock=(id,value,checkbox=false)=>{const input=$(id);if(!input)return;if(checkbox)input.checked=value;else input.value=value;input.disabled=true;input.dataset.obRetestLock='1';};
 lock('strategyTf','240');lock('oppositeAction','ignore');
 for(const id of obRetestOff)lock(id,false,true);
 if($('rsiSettings'))$('rsiSettings').hidden=true;
 $('strategyDescription').textContent='CLOSED4h Order Block · SECOND separate revisit + close rejection · NO SMA or strength filters · Original frozen zones · Protection-only exits; no reversal. Entry references appear as R2 on the 4h chart; E/X marks fills. Save explicitly to apply.';
 $('applyOBRetestPreset').disabled=symbolsLocked();$('applyOBRetestPreset').onclick=applyOBRetestPresetDraft;
}
function applyOBRetestPresetDraft(){
 if(symbolsLocked()||!formDraft||$('strategyLogic').value!==obRetestStrategy)return;
 for(const [id,value] of Object.entries({position_value:50,max_positions:10,stop_dollars:.5,coin_pnl_trailing_activation_dollars:2.5,coin_pnl_trailing_drop_dollars:.1}))$(id).value=value;
 $('coin_pnl_trailing_enabled').checked=true;$('pnl_trailing_enabled').checked=false;$('coin_breakeven_enabled').checked=false;
 formDraft.ob_second_rejection_preset_applied=true;dirty=true;
 $('obRetestPresetStatus').textContent='Draft only: $50 notional · maximum 10 · $0.50 stop · per-coin trailing $2.50 / $0.10 · combined and breakeven OFF. Review and save to apply; this does not enable entries.';
}
$('strategyLogic').addEventListener('change',()=>{
 if($('strategyLogic').value!==obRetestStrategy||!formDraft||symbolsLocked())return;
 syncOBRetestSettings();
 if(!formDraft.ob_second_rejection_preset_applied)applyOBRetestPresetDraft();
});
