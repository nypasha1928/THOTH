const cryptoVolStrategy='crypto_ob_strength_1h_volatility5m';
const cryptoVolSymbols=["1000BONKUSDT", "1000PEPEUSDT", "AAVEUSDT", "ADAUSDT", "ARBUSDT", "ARUSDT", "ATOMUSDT", "AVAXUSDT", "BNBUSDT", "BTCUSDT", "CAKEUSDT", "COMPUSDT", "DOGEUSDT", "DOTUSDT", "ENAUSDT", "ETHUSDT", "FILUSDT", "GALAUSDT", "GRTUSDT", "HBARUSDT", "ICPUSDT", "INJUSDT", "JASMYUSDT", "JUPUSDT", "KASUSDT", "LDOUSDT", "LINKUSDT", "LTCUSDT", "MNTUSDT", "NEARUSDT", "OPUSDT", "PAXGUSDT", "POLUSDT", "RENDERUSDT", "SANDUSDT", "SEIUSDT", "SHIB1000USDT", "SOLUSDT", "SUIUSDT", "TAOUSDT", "TRXUSDT", "UNIUSDT", "VETUSDT", "WIFUSDT", "WLDUSDT", "XAUTUSDT", "XLMUSDT", "XMRUSDT", "XRPUSDT", "ZECUSDT"];
const cryptoAll50Strategy='crypto_ob_strength_1h_all50_closeonly',cryptoAll50List='crypto_ob_all50_candidates';
let cryptoAll50Data=null;
// A separate strategy and saved candidate list. Selection is draft-only until Save.
const cryptoStrengthStrategy='crypto_ob_strength_1h_close';
const cryptoSMAStrategy='crypto_ob_strength_sma200_closeonly';
const cryptoHoursStrategy='crypto_ob_strength_sma200_hours';
const cryptoDailyStrategy='crypto_ob_strength_daily_sma750_hours';
const cryptoHoursList='crypto_ob_hours_candidates';
const cryptoPresetFlag=()=> $('strategyLogic').value===cryptoVolStrategy?'ob_volatility_preset_applied': [cryptoAll50Strategy,cryptoVolStrategy].includes($('strategyLogic').value)?'crypto_ob_all50_preset_applied':$('strategyLogic').value===cryptoDailyStrategy?'crypto_ob_daily_preset_applied':$('strategyLogic').value===cryptoHoursStrategy?'crypto_ob_hours_preset_applied':$('strategyLogic').value===cryptoSMAStrategy?'crypto_ob_sma200_preset_applied':'crypto_ob_exit_preset_applied';
const isCryptoStrength=()=>[cryptoVolStrategy,cryptoAll50Strategy,cryptoStrengthStrategy,cryptoSMAStrategy,cryptoHoursStrategy,cryptoDailyStrategy].includes($('strategyLogic').value);
let cryptoExitStrengthData=null,cryptoHoursData=null;
const formatCryptoExitStrength=value=>Number(Number(value).toPrecision(3)).toLocaleString('en-US',{useGrouping:false,maximumFractionDigits:20});
const cryptoStrengthList='crypto_ob_candidates';
const cryptoStrengthOff=['sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled','trailing_enabled','coin_breakeven_enabled','take_profit_enabled'];
let cryptoStrengthData=null,cryptoStrengthLoading=false;
function resetCryptoStrengthLocks(){for(const input of document.querySelectorAll('[data-crypto-strength-lock]')){input.disabled=false;delete input.dataset.cryptoStrengthLock;}}
function syncCryptoStrengthSettings(){
 const vol=$('strategyLogic').value===cryptoVolStrategy;
 const active=isCryptoStrength(),all50=[cryptoAll50Strategy,cryptoVolStrategy].includes($('strategyLogic').value),daily=$('strategyLogic').value===cryptoDailyStrategy,hours=daily||$('strategyLogic').value===cryptoHoursStrategy,relaxed=all50||hours||$('strategyLogic').value===cryptoSMAStrategy;
 let section=$('cryptoStrengthSettings');
 if(!section){section=document.createElement('details');section.id='cryptoStrengthSettings';section.innerHTML='<summary>Crypto Order Block · Per-coin strengths</summary><p class="note">Research candidates, not proven optimal settings. CLOSED 1h formations only; breaks, S/R, RSI, SMA and volume filters are not used. Opposite qualifying formation closes, reconciles, then reverses subject to risk checks. Fixed $0.50 gross hard stop; fees/slippage can increase loss. Agreed preset: per-coin P&amp;L trailing ON at $5 profit, with a fixed $0.10 drop from its peak; combined trailing OFF. Save settings to apply. Trailing controls remain editable. Breakeven, price trailing, take profit and SMA exits remain off. Saved position size, leverage, Maximum Positions, account protections, schedules and cooldowns remain active. Study used $50 per position. One strategy/list runs at a time.</p><button type="button" id="applyCryptoExitPreset">Apply agreed stop / trailing preset</button><p id="cryptoExitPresetStatus" class="note" role="status"></p><div id="cryptoStrengthValues"></div>';$('fields').append(section);}
 if($('applyCryptoExitPreset')){$('applyCryptoExitPreset').onclick=()=>applyCryptoStrengthExitPresetDraft();$('applyCryptoExitPreset').disabled=symbolsLocked();}
 section.hidden=!active;
 if(!active)return;
 section.open=true;
 section.querySelector('summary').textContent=relaxed?'Crypto OB · SMA200 · Entry / exit strengths':'Crypto Order Block · Per-coin strengths';
 if(!section.dataset.originalNote)section.dataset.originalNote=section.querySelector('p').textContent;
 section.querySelector('p').textContent=relaxed?'CLOSED 1h formed Order Blocks only. Entry needs the original per-coin strength and close above SMA200 for Long or below for Short. Equal price or fewer than 200 closed candles: no entry. Opposite formation closes only at 32/33 of entry strength (3.0303% lower); SMA200 does not block exits. No reversal from the exit signal. Price crossing SMA200 alone does not exit. GRT: entry 0.00033 / exit 0.00032. Fixed $0.50 hard stop; preset per-coin trailing $5 trigger / $0.10 fixed drop, combined OFF. Per-coin breakeven is optional and editable; its saved trigger and action apply when enabled. Saved sizing and account protections remain active. Pause entries before saving. Switching from the original Crypto OB Strength profile keeps protected open positions and their hard stops; pending entries or closes must settle first. Fresh opposite hourly formations use the lower exit strength. These thresholds are research settings, not a profit guarantee.':section.dataset.originalNote;
 if(hours)section.querySelector('p').textContent='Separate 48-entry-candidate profile. CLOSED 1h OB + SMA200 entry direction; opposite CLOSED 1h formation at 32/33 strength closes only. New entries blocked every day 05–06, 08–09, 10–11, noon–13, 21–22, 23–midnight New York, independently of the general trading-window switch. Exits, stops and trailing always remain active. Preset: $50 position value, maximum 10 positions, $0.50 gross stop, per-coin trailing $2.50 trigger / $0.10 fixed drop; breakeven and combined OFF. Saved leverage and account protections remain active. INJUSDT and WLDUSDT have zero minimum strength and cannot open new positions. Legacy selections may remain visible for existing exit management; load the 48-candidate list when safe to remove them. These hours were selected retrospectively; future profitability is unproven. Save settings to apply; this does not enable orders. Switching from the current SMA200 OB profile can keep protected positions and their original stops; pending entries/closes must settle. Unrelated strategy changes require a flat account.';
 const lock=(id,value,checkbox=false)=>{const input=$(id);if(!input)return;if(checkbox)input.checked=value;else input.value=value;input.disabled=true;input.dataset.cryptoStrengthLock='1';};
 lock('strategyTf','60');lock('oppositeAction',relaxed?'close_only':'reverse');if(!all50)lock('stop_dollars',.5);
 for(const id of cryptoStrengthOff){if(all50&&['coin_breakeven_enabled','take_profit_enabled','trailing_enabled'].includes(id))continue;if(relaxed&&!hours&&id==='coin_breakeven_enabled')continue;lock(id,false,true);}
 if($('rsiSettings'))$('rsiSettings').hidden=true;
 $('strategyDescription').textContent=relaxed?'Crypto OB · CLOSED 1h · SMA200 entry filter · Opposite exit minimum 3.03% lower (32/33), close only. Settings table lists each coin’s entry and exit strengths. $0.50 stop; preset per-coin trailing $5 trigger / $0.10 drop, combined OFF. Save to apply; does not enable orders.':'Crypto Order Block · CLOSED 1h · per-coin raw strength · $0.50 stop · opposite formation reversal. Select Crypto · OB Strength Candidates 15 (or a subset). No RSI, S/R or breaks. Agreed per-coin trailing: trigger $5 / fixed drop $0.10; combined OFF. Save to apply; trailing controls remain editable. Account limits remain active; this does not enable orders.';
 if(hours)$('strategyDescription').textContent='CLOSED 1h OB / SMA200 · 48 entry candidates · Six blocked New York entry hours: 05, 08, 10, 12, 21, 23. Exits stay active. Preset: $0.50 stop; per-coin trailing $2.50 / $0.10; breakeven and combined OFF. Save to apply; does not enable orders.';
 if(daily){
  section.querySelector('summary').textContent='Crypto OB · Daily SMA7/50 · Entry / exit strengths';
  section.querySelector('p').textContent='Separate 48-candidate strategy. Entry: CLOSED 1h formed Order Block at the listed minimum, confirmed by the last completed Daily SMA7 above SMA50 for Long or below for Short. No fresh Daily cross required. Equal, stale, missing or fewer than 50 consecutive completed Daily candles: no new entry. Daily candles close at 00:00 UTC. No hourly SMA200 filter. Opposite CLOSED 1h OB at 32/33 strength closes only, regardless of Daily direction or data availability. Six New York entry-hour blocks: 05–06, 08–09, 10–11, 12–13, 21–22, 23–00, independently of the general trading-window switch. Preset: $50 position value, maximum 10 positions, $0.50 gross hard stop, per-coin trailing $2.50 trigger / $0.10 fixed drop, breakeven and combined OFF. Trailing, sizing and position count remain editable. Leverage and account protections remain active. INJ/WLD zero minima cannot enter. Historical results are not a profit guarantee. Pause before saving; this does not enable orders. Switching from the six-hour SMA200 profile can retain protected positions and original hard stops; pending orders/closes must settle.';
  $('strategyDescription').textContent='CLOSED 1h OB · Daily SMA7/50 confirmation · No hourly SMA200 · 48 candidates · Six New York entry-hour blocks · Opposite closed-hour OB exit 3.03% lower. Preset: $0.50 stop; per-coin trailing $2.50 / $0.10. Save to apply; does not enable orders.';
 }
 if(all50){
  section.querySelector('summary').textContent='Crypto OB · All50 · No SMA · Entry / exit strengths';
  section.querySelector('p').textContent='Separate all50 research universe or any supported subset. CLOSED1h formed OB entries use each listed raw width; opposite CLOSED1h OB at entry minimum ×32/33 closes only and never reverses on the same signal. NO SMA200, Daily confirmation, SMA7/50, RSI, volume-MA or special hour block. General account protections and saved schedules remain active. INJ/WLD have zero minima: this profile intentionally includes them to match the all50 test; other positive-strength48 profiles do not. First-save defaults: $50 notional, max10, $0.50 stop, per-coin trailing ON $2 trigger/$0.10 fixed drop; BE/combined OFF. Position size, stop, maximum positions and P&L trailing are editable; changes are preserved after saving and depart from the test. Leverage/account limits remain yours. Selection edits the draft only. Pause before saving; enable Keep open positions to retain their original exits; otherwise switch when flat and reconciled. No automatic activation.';
  $('strategyDescription').textContent='CLOSED1h OB · ALL50 per-coin strengths · NO SMA/Daily/hour block · 3% Lower Exit · Close only · Editable defaults: $50 notional / max10 / $0.50 stop / per-coin trailing $2 trigger + $0.10 fixed drop. Review and save; does not enable orders.';
 }
 if(vol){
  section.querySelector('summary').textContent='OB Strength 1h · closed5m volatility permission';
  section.querySelector('p').textContent='CLOSED1h formed OB, exact frozen50 strengths, no SMA. Latest CLOSED5m ATR14% compared with preceding288 median: Low<=0.75x blocks; Normal/High permit. Missing/stale evidence blocks entry only. New York/DST: Wed/Thu all day; Mon/Tue/Fri16 and21; Sat/Sun04,08,23. Opposite32/33 exits close only regardless of these gates. Defaults: $50 notional, cap10, $1 stop, per-coin trailing$2/$0.10. Editable risk settings; custom settings are untested. No automatic order activation.';
  $('strategyDescription').textContent='OB Strength: CLOSED1h entry signal + CLOSED5m Normal/High volatility permission · 60 New York hours/week · Close only · Editable defaults.';
 }
 let controls=$('obVolatilityControls');
 if(vol&&!controls){
  controls=document.createElement('div');controls.id='obVolatilityControls';
  for(const [key,title] of [['ob_volatility_filter_enabled','Use closed5m volatility permission'],['ob_volatility_schedule_enabled','Use tested60-hour New York schedule']]){
   const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.id=key;
   input.oninput=()=>{formDraft[key]=input.checked;dirty=true;};label.append(input,title);controls.append(label);
  }
  section.append(controls);
 }
 if(controls){controls.hidden=!vol;for(const key of ['ob_volatility_filter_enabled','ob_volatility_schedule_enabled'])$(key).checked=formDraft?.[key]??true;}
 const thresholds=all50?cryptoAll50Data?.entry_thresholds:hours?cryptoHoursData?.entry_thresholds:cryptoStrengthData;
 if(thresholds){
  const box=$('cryptoStrengthValues');box.replaceChildren();
  const table=document.createElement('table');const caption=document.createElement('caption');caption.textContent='Minimum block high − low, in raw quote-price units'+(relaxed?'. Exit values rounded for display only; trading uses full precision.':'');table.append(caption);
  const header=document.createElement('tr');for(const title of (relaxed?['Coin','Entry minimum','Opposite exit minimum · 3.03% lower']:['Coin','Entry minimum'])){const cell=document.createElement('th');cell.scope='col';cell.textContent=title;header.append(cell);}table.append(header);
  for(const [symbol,width]of Object.entries(thresholds)){
   const row=document.createElement('tr'),exit=(all50?cryptoAll50Data?.exit_thresholds:hours?cryptoHoursData?.exit_thresholds:cryptoExitStrengthData)?.[symbol];
   const values=relaxed?[symbol,String(width),exit!=null?formatCryptoExitStrength(exit):'Unavailable']:[symbol,String(width)];
   values.forEach((value,index)=>{const cell=document.createElement('td');cell.textContent=value;if(relaxed&&index===2&&exit!=null){cell.title='Exact exit minimum: '+String(exit);if(Number(value)!==exit)cell.textContent='≈ '+value;}row.append(cell);});
   table.append(row);
  }box.append(table);
 }else if(!cryptoStrengthLoading){
  cryptoStrengthLoading=true;$('cryptoStrengthValues').textContent='Loading per-coin thresholds…';
  api('live/market-leaders').then(data=>{cryptoAll50Data=data.crypto_ob_all50;cryptoStrengthData=data.crypto_ob_strengths;cryptoHoursData=data.crypto_ob_hours;cryptoExitStrengthData=data.crypto_ob_sma200?.exit_thresholds;cryptoStrengthLoading=false;if(cryptoStrengthData)syncCryptoStrengthSettings();else $('cryptoStrengthValues').textContent='Threshold catalogue unavailable; refresh after deploying the matching server update.';}).catch(error=>{cryptoStrengthLoading=false;$('cryptoStrengthValues').textContent='Could not load thresholds: '+error.message;});
 }
}
$('strategyLogic').addEventListener('change',()=>{
 if(!isCryptoStrength()||symbolsLocked()||!formDraft)return;
 formDraft.saved_symbol_lists[formDraft.active_symbol_list]=[...formDraft.symbols];
 const target=[cryptoAll50Strategy,cryptoVolStrategy].includes($('strategyLogic').value)?cryptoAll50List:[cryptoHoursStrategy,cryptoDailyStrategy].includes($('strategyLogic').value)?cryptoHoursList:cryptoStrengthList;
 if($('strategyLogic').value===cryptoVolStrategy)formDraft.ob_volatility_preset_applied=false;
 formDraft.active_symbol_list=target;
 formDraft.symbols=$('strategyLogic').value===cryptoVolStrategy?[...cryptoVolSymbols]:[...(formDraft.saved_symbol_lists[target]||[])];
 dirty=true;renderSymbolLists();renderWatchlist();renderScope();renderStrategyDescription();stageCryptoStrengthExitPreset();
});

function applyCryptoStrengthExitPresetDraft(){
 if(symbolsLocked()||!formDraft||!isCryptoStrength())return;
 $('coin_pnl_trailing_enabled').checked=true;
 const all50=[cryptoAll50Strategy,cryptoVolStrategy].includes($('strategyLogic').value);
 const hours=[cryptoHoursStrategy,cryptoDailyStrategy].includes($('strategyLogic').value);
 $('coin_pnl_trailing_activation_dollars').value=all50?2:hours?2.5:5;
 if(hours||all50){$('position_value').value=50;$('max_positions').value=10;}
 if(all50){$('stop_dollars').value=$('strategyLogic').value===cryptoVolStrategy?1:.5;$('take_profit_enabled').checked=false;$('trailing_enabled').checked=false;}
 $('coin_pnl_trailing_drop_dollars').value=.1;
 $('pnl_trailing_enabled').checked=false;
 if($('strategyLogic').value!==cryptoSMAStrategy)$('coin_breakeven_enabled').checked=false;
 formDraft[cryptoPresetFlag()]=true;dirty=true;
 if($('strategyLogic').value===cryptoVolStrategy){formDraft.ob_volatility_filter_enabled=true;formDraft.ob_volatility_schedule_enabled=true;$('coin_pnl_trailing_enabled').dispatchEvent(new Event('input',{bubbles:true}));}
 $('cryptoExitPresetStatus').textContent=$('strategyLogic').value===cryptoVolStrategy?'Draft: $50 notional / cap10 / $1 stop / trailing$2/$0.10; volatility and60h gates ON. Editable; save does not enable orders.':all50?'Draft: $50 notional; max10; $0.50 stop; per-coin trailing $2 / $0.10; BE/combined OFF. Review and save; later edits stay editable.':hours?'Draft: $50 position value; maximum 10; $0.50 stop; per-coin trailing $2.50 / $0.10; breakeven and combined OFF. Save to apply.':'Draft: $0.50 stop; per-coin trailing ON · trigger $5.00 · fixed drop $0.10; combined OFF. Save settings to apply.';
}
function stageCryptoStrengthExitPreset(){
 if(formDraft&&isCryptoStrength()&&!formDraft[cryptoPresetFlag()]){
  if(symbolsLocked()){$('cryptoExitPresetStatus').textContent='Pause entries, then save settings to apply the selected stop / trailing preset.';return;}
  applyCryptoStrengthExitPresetDraft();
 }
}

function validateCryptoStrengthSymbols(cfg){
 if(!isCryptoStrength())return;
 const all50=[cryptoAll50Strategy,cryptoVolStrategy].includes(cfg.strategy),hours=[cryptoHoursStrategy,cryptoDailyStrategy].includes(cfg.strategy);
 const thresholds=all50?cryptoAll50Data?.entry_thresholds:hours?cryptoHoursData?.entry_thresholds:cryptoStrengthData;
 if(!thresholds)return; // Server remains authoritative when catalogue is unavailable.
 const unsupported=cfg.symbols.filter(s=>!(s in thresholds));
 if(unsupported.length)throw Error('This strategy has no configured strength for: '+unsupported.join(', ')+'. '+(all50?'Choose All 50 OB Strength Candidates or a supported subset.':'For the tested broader universe, choose Crypto OB · 1h Close · All 50 Strength · No SMA, or choose this strategy’s supported candidate list.'));
}

// The base renderer assigns formDraft after creating indicator controls.
// Refresh this profile's switches from the initialized saved draft, not a
// provisional default while the first asynchronous render is in progress.
const cryptoVolRenderSettings=renderSettings;
renderSettings=function(...args){
 const result=cryptoVolRenderSettings(...args);
 if(formDraft?.strategy===cryptoVolStrategy)syncCryptoStrengthSettings();
 return result;
};
