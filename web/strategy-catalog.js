// Organize choices without migrating saved settings or touching open positions.
(() => {
'use strict';
const labels={"ob_strength_72h_50":"OB Strength 1h \u00b7 72 Hours \u00b7 50 Positions","macd_daily_open_thursday":"MACD 30m + Daily Open \u00b7 Thursday","combined_ob_sma_72h_cake_ena": "OB Strength 1h \u00b7 72 Hours + CAKE/ENA All Week", "combined_sma_trend_30m": "SMA cross + Trend Alignment \u00b7 30m preset \u00b7 60h default", "combined_sma_trend_15m": "SMA cross + Trend Alignment \u00b7 15m preset \u00b7 60h default", "combined_sweep_choch_30m": "Sweep \u2192 CHoCH \u2192 Retest \u00b7 30m preset \u00b7 60h default", "combined_ob1h_sma50200_30m": "OB Strength 1h \u00b7 60 Hours/Week", "crypto_ob_strength_1h_volatility5m": "OB Strength 1h \u00b7 5m Volatility Filter", "sr_breakout": "S/R Breakout", "sma_cross": "SMA 7/200", "trend_major_breakout_30m_close": "Trend + Major Breakout \u00b7 1h / 30m Close", "major_pullback_30m_intrabar": "Major Pullback \u00b7 30m Intrabar + 15m Close \u00b7 No SMA", "trend_major_pullback_30m_close": "Trend + Major Pullback \u00b7 1h / 30m Close", "crypto_ob_strength_sma200_hours": "Crypto OB \u00b7 1h Close \u00b7 SMA200 \u00b7 6-Hour Entry Block", "ob_4h_second_rejection_close": "Order Block \u00b7 4h Close \u00b7 Second Rejection \u00b7 No Filters", "ob_4h_second_rejection_trailing175": "Order Block \u00b7 4h Close \u00b7 Second Rejection \u00b7 $1.75 Preset", "sma50_4h_first_rejection_close": "Price / SMA50 \u00b7 4h Close \u00b7 First Rejection \u00b7 $2 Preset", "crypto_ob_strength_daily_sma750_hours": "Crypto OB \u00b7 1h Close \u00b7 Daily SMA7/50 \u00b7 6-Hour Entry Block", "crypto_ob_strength_sma200_closeonly": "Crypto OB \u00b7 1h Close \u00b7 SMA200 \u00b7 3.03% Lower Exit", "crypto_ob_strength_1h_close": "Crypto Order Block \u00b7 1h Close \u00b7 Per-coin Strength \u00b7 $0.50 Stop", "crypto_ob_strength_1h_all50_closeonly": "Crypto OB \u00b7 1h Close \u00b7 All 50 Strength \u00b7 No SMA \u00b7 3% Lower Exit \u00b7 $2 Preset", "price_sma50_30m_close": "Price \u00d7 SMA50 \u00b7 30m Bar Close", "sma_7_50": "SMA 7/50", "sma_7_50_intrabar": "SMA 7/50 \u00b7 4h Reversal \u00b7 Order Block Exit", "sr_4h_daily_unfiltered": "S/R \u00b7 4h + Daily \u00b7 Intrabar \u00b7 No Filters", "sr_volume_intrabar": "S/R 4h/D \u00b7 Volume MA \u00b7 No SMA exit", "ob_sr_minute_hourly": "Order Block + S/R \u00b7 1m \u00b7 Once per Hour", "sr_rsi_30m_delayed": "S/R + RSI \u00b7 30m Close \u00b7 Delayed :07/:37", "ob_sr_30m_delayed": "Order Block + S/R \u00b7 30m Close \u00b7 Delayed :07/:37", "ob_sr_30m_close_two_direction": "Order Block + S/R \u00b7 30m Close \u2192 1m Close \u00b7 Two Directions", "ob_sr_windows_two_direction": "Order Block + S/R \u00b7 1h :28/:58 \u2192 1m \u00b7 Two Directions", "ob_sr_hour_gate": "Order Block + S/R \u00b7 1h Close \u2192 1m Entry / Exit", "order_block_sr_1h_early": "Order Block + S/R \u00b7 1h \u00b7 Early :55\u2013:00 \u00b7 SMA200", "order_block_sr_1h_close": "Order Block + S/R \u00b7 1h \u00b7 Bar Close", "order_block_sr_1h_inverted_close": "Order Block + S/R \u00b7 1h \u00b7 Inverted \u00b7 Bar Close", "order_block_sr_1h": "Order Block + S/R \u00b7 1h \u00b7 Volume MA \u00b7 TradFi", "order_block_sr_intrabar": "Order Block + S/R \u00b7 4h \u00b7 Volume MA", "order_block_intrabar": "Order Block \u00b7 4h \u00b7 Volume MA", "sr_order_block_gate": "S/R 4h/D \u2192 Order Block 5m", "sr_rsi_volume_gate": "S/R + RSI 4h/D \u2192 Volume Delta 1m", "volume_delta_1h_windows_no_sma_exit": "Volume Delta \u00b7 1h \u00b7 :28/:58 \u00b7 No SMA Exit", "volume_delta_1h_windows_sma7_14_exit": "Volume Delta \u00b7 1h \u00b7 :28/:58 \u00b7 Closed 1m SMA7/30 Exit", "volume_delta_1h_midpoint_sma7_exit": "Volume Delta \u00b7 1h \u00b7 :30 \u00b7 Closed 1m SMA7 Exit", "volume_delta_1h_midpoint": "Volume Delta \u00b7 1h \u00b7 :30 Decision", "volume_delta_intrabar": "Volume Delta intrabar \u00b7 No SMA exit", "sr_inverse_intrabar": "Inverse S/R 4h / Daily \u2192 Exit 1m", "sr_rsi_daily": "S/R + RSI Daily \u2192 Exit 1m", "sr_sma_7_50": "S/R + SMA 7/50", "sr_hourly_intrabar": "S/R intrabar \u2192 Exit 1m", "rsi_hourly_intrabar": "RSI intrabar \u2192 Exit 1m"};
const retired=new Set(["ob_sr_minute_hourly", "ob_sr_windows_two_direction", "ob_sr_hour_gate", "sr_rsi_volume_gate", "ob_sr_30m_close_two_direction", "volume_delta_intrabar", "volume_delta_1h_midpoint", "volume_delta_1h_midpoint_sma7_exit", "volume_delta_1h_windows_sma7_14_exit", "volume_delta_1h_windows_no_sma_exit", "sr_inverse_intrabar", "sr_rsi_daily", "sr_hourly_intrabar", "rsi_hourly_intrabar"]);
window.thothStrategyLabels=Object.freeze({...labels});
const select=$('strategyLogic'),tf=$('strategyTf');
const note=document.createElement('p');note.id='strategyCatalogNotice';note.className='note';
note.textContent='Strategies are grouped by setup and signal timeframe. Minute-based execution profiles are no longer offered for new selection. Existing positions and their original exit rules remain available.';
select.closest('label').after(note);
function savedStrategy(){return state?current().settings.strategy:null;}
function syncLegacy(){
 const saved=savedStrategy();
 const group=select.querySelector('[data-legacy-current]');
 if(group)group.remove();
 if(retired.has(saved)){
  const legacy=document.createElement('optgroup');legacy.label='Current saved strategy · legacy';legacy.dataset.legacyCurrent='true';
  const option=document.createElement('option');option.value=saved;option.textContent=labels[saved]+' · Current only';option.disabled=true;legacy.append(option);select.append(legacy);
 }
 const one=tf.querySelector('[value="1"]');if(one)one.remove();
 if(state&&current().settings.timeframe==='1'){
  const option=document.createElement('option');option.value='1';option.textContent='1 minute · Current saved setup only';option.disabled=true;tf.prepend(option);
 }
}
// The existing inverse-profile renderer resets timeframe option locks.
// Reapply the legacy-only lock after it finishes, without changing its rules.
const describe=renderStrategyDescription;
renderStrategyDescription=function(...args){
 const result=describe(...args),one=tf.querySelector('[value="1"]');
 if(one)one.disabled=true;
 return result;
};
const render=renderSettings;
renderSettings=function(...args){syncLegacy();return render(...args);};
select.addEventListener('change',()=>{
 if(select.value!==savedStrategy()){
  const option=tf.querySelector('[value="1"]');if(option)option.remove();
  if(!tf.value||tf.value==='1')tf.value='60';
  renderStrategyDescription();
 }
});
// History filters keep retired labels, so older results stay searchable.
const filter=$('analysisStrategy');
if(filter){
 const known=new Set([...filter.options].map(o=>o.value));
 for(const source of select.querySelectorAll('optgroup')){
  const group=document.createElement('optgroup');group.label=source.label;
  for(const entry of source.querySelectorAll('option'))if(!known.has(entry.value)){
   const option=new Option(labels[entry.value]||entry.textContent,entry.value);group.append(option);known.add(entry.value);
  }
  if(group.children.length)filter.append(group);
 }
}
if(state){syncLegacy();if(!dirty)renderSettings();}
})();
