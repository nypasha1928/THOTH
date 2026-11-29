// Separate entry-only profile. Loading/selecting never saves or activates orders.
const obRetestStrategy='ob_4h_second_rejection_close';
const rejectionPresets={'ob_4h_second_rejection_close':{flag:'ob_second_rejection_preset_applied',trigger:2.5},'ob_4h_second_rejection_trailing175':{flag:'ob_second_rejection175_preset_applied',trigger:1.75},'sma50_4h_first_rejection_close':{flag:'sma50_first_rejection_preset_applied',trigger:2}};
const obRetestOff=['sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled','trailing_enabled','coin_breakeven_enabled','take_profit_enabled'];
function resetOBRetestLocks(){
 for(const input of document.querySelectorAll('[data-ob-retest-lock]')){input.disabled=false;delete input.dataset.obRetestLock;}
 const active=Boolean(rejectionPresets[$('strategyLogic').value]),option=$('oppositeAction').querySelector('option[value="ignore"]');
 if(option){option.hidden=!active;option.disabled=!active;}
 if(!active&&$('oppositeAction').value==='ignore')$('oppositeAction').value='reverse';
}
function syncOBRetestSettings(){
 let section=$('obRetestSettings');
 if(!section){section=document.createElement('details');section.id='obRetestSettings';section.innerHTML='<summary>Order Block · Second CLOSED4h rejection</summary><p class="note"></p><button type="button" id="applyOBRetestPreset">Apply tested protection preset to draft</button><p id="obRetestPresetStatus" class="note" role="status"></p>';$('fields').append(section);}
 const active=Boolean(rejectionPresets[$('strategyLogic').value]);section.hidden=!active;
 if(!active)return;
 section.open=true;
 const preset=rejectionPresets[$('strategyLogic').value],isSMA=$('strategyLogic').value==='sma50_4h_first_rejection_close';
 section.querySelector('p').textContent='The OB must first form on a completed 4h candle. Track its original frozen bounds. First return touches the zone; then at least one later completed 4h candle must be entirely clear above demand / below supply before a separate SECOND return. The FIRST touching candle of that second visit must close above demand high for Long / below supply low for Short. Closing inside does not qualify. A far-edge wick break invalidates the zone. No formation-candle entry, SMA7/50, SMA200, per-coin strength, volume, RSI or special entry-hour filter. Opposite entry signals are ignored while holding: no signal exit or reversal. Strategy exits use configured hard stop / per-coin P&L trailing; manual and account-level risk/schedule controls remain active. Tested first-save preset: $50 position notional, maximum 10 positions, $0.50 gross stop, per-coin trailing $'+preset.trigger.toFixed(2)+' activation / $0.10 fixed drop, breakeven and combined OFF. Size, stop and P&L trailing remain editable after the preset; changes depart from the tested settings. No candidate list is loaded automatically. Pause before saving; changing strategy requires a flat, reconciled account. Deployment does not enable orders. Historical results are not a guarantee.';
 if(isSMA)section.querySelector('p').textContent='SMA50 is the average of the last 50 COMPLETED4h closes, including the deciding candle. Long: approach from above, touch SMA50 and close above. Short: approach from below, touch and close below. The prior close must remain on the same SMA side; crossing/equality candles cannot enter. A wholly clear completed candle arms the FIRST return. Consecutive touches are one visit; later returns cannot enter until a closing-side change/equality resets the cycle. No OB, SMA7/50, SMA200, RSI or volume-MA entry filter. No opposite-signal exit or reversal; hard stop and per-coin P&L trailing manage exits. Preset: $50 notional, max10, $0.50 stop, trailing $2 trigger/$0.10 fixed drop; BE/combined OFF. Controls remain editable after the one-time preset. Selected markets, leverage and account limits are retained. Pause and have a flat reconciled account before switching. Nothing is saved or activated by selection.';
 section.querySelector('summary').textContent=isSMA?'Price / SMA50 · First CLOSED4h rejection':'Order Block · Second CLOSED4h rejection';
 const lock=(id,value,checkbox=false)=>{const input=$(id);if(!input)return;if(checkbox)input.checked=value;else input.value=value;input.disabled=true;input.dataset.obRetestLock='1';};
 lock('strategyTf','240');lock('oppositeAction','ignore');
 for(const id of obRetestOff)lock(id,false,true);
 if($('rsiSettings'))$('rsiSettings').hidden=true;
 $('strategyDescription').textContent='CLOSED4h Order Block · SECOND separate revisit + close rejection · NO SMA or strength filters · Original frozen zones · Protection-only exits; no reversal. Entry references appear as R2 on the 4h chart; E/X marks fills. Save explicitly to apply.';
 if(isSMA)$('strategyDescription').textContent='CLOSED4h Price / SMA50 · FIRST rejection · Completed SMA50 includes deciding close · Protection-only exits; no reversal · Default per-coin trailing $2 / $0.10. P1 references on the4h chart; E/X marks fills. Review and save explicitly.';
 else if(preset.trigger===1.75)$('strategyDescription').textContent+=' Default per-coin trailing $1.75 trigger / $0.10 fixed drop.';
 $('applyOBRetestPreset').disabled=symbolsLocked();$('applyOBRetestPreset').onclick=applyOBRetestPresetDraft;
}
function applyOBRetestPresetDraft(){
 if(symbolsLocked()||!formDraft||!rejectionPresets[$('strategyLogic').value])return;
 const preset=rejectionPresets[$('strategyLogic').value];
 for(const [id,value] of Object.entries({position_value:50,max_positions:10,stop_dollars:.5,coin_pnl_trailing_activation_dollars:preset.trigger,coin_pnl_trailing_drop_dollars:.1}))$(id).value=value;
 $('coin_pnl_trailing_enabled').checked=true;$('pnl_trailing_enabled').checked=false;$('coin_breakeven_enabled').checked=false;
 formDraft[preset.flag]=true;dirty=true;
 $('obRetestPresetStatus').textContent='Draft only: $50 notional · maximum 10 · $0.50 stop · per-coin trailing $'+preset.trigger.toFixed(2)+' / $0.10 · combined and breakeven OFF. Review and save to apply; this does not enable entries.';
}
$('strategyLogic').addEventListener('change',()=>{
 if(!rejectionPresets[$('strategyLogic').value]||!formDraft||symbolsLocked())return;
 syncOBRetestSettings();
 if(!formDraft[rejectionPresets[$('strategyLogic').value].flag])applyOBRetestPresetDraft();
});
