// Measurements only: no exhaustion score, filter, or trading action.
function stretchNumber(value,digits=2){return value!=null&&Number.isFinite(Number(value))?Number(value).toFixed(digits):'Not recorded'}
function stretchValue(value,unit='',digits=2){return value==null?'Not recorded':stretchNumber(value,digits)+unit}
function signalStretchSummary(m){if(!m)return 'Not recorded';return 'Range '+stretchValue(m.range_atr14,'× ATR14')+' · opposing wick '+stretchValue(m.opposing_wick_pct,'%',1)+' · '+(m.provisional?'snapshot→fill ':'close→fill ')+(m.close_to_fill_pct==null?'not recorded':(m.close_to_fill_pct>=0?'+':'')+stretchNumber(m.close_to_fill_pct,3)+'%')}
function signalStretchText(m){
 if(!m)return 'Not recorded';
 const tf=({'1':'1m','5':'5m','15':'15m','30':'30m','60':'1h','240':'4h','D':'Daily'})[m.timeframe]||'1h';
 const lines=[signalStretchSummary(m),(m.provisional?'Forming ':'')+tf+' signal candle · '+m.atr_basis,'ATR14: '+stretchNumber(m.atr14,8),m.provisional?'Qualification: forming candle snapshot':'Close→qualification: '+stretchValue(m.qualification_after_close_seconds,'s',1),(m.provisional?'Snapshot→fill observed: ':'Close→fill observed: ')+stretchValue(m.provisional?m.snapshot_to_fill_observed_seconds:m.close_to_fill_observed_seconds,'s',1),(m.provisional?'Snapshot→fill: ':'Close→fill: ')+'positive = worse entry; negative = better entry. Fill time is when THOTH observed the fill.'];
 for(const r of m.references||[])lines.push(r.label+' · '+r.kind.replaceAll('_',' ')+' '+Number(r.price).toPrecision(8)+(m.provisional?' · snapshot distance ':' · close distance ')+stretchNumber(r.close_distance_pct,3)+'% · entry distance '+stretchValue(r.entry_distance_pct,'%',3));
 lines.push('Reference distances: positive = beyond boundary in signal direction; negative = inside. Formation edges are not breakout levels. Missing measurements are not zero. These measurements do not predict exhaustion.');
 if(m.sma200_direction)lines.push('1h SMA200: '+m.sma200_direction.value+' · checked price '+m.sma200_direction.price+' · '+m.sma200_direction.reason+' · '+m.sma200_direction.basis);return lines.join('\n');
}
function signalStretchCell(m){const cell=document.createElement('div');cell.className='signal-stretch';if(!m){cell.textContent='Not recorded';return cell}const details=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('p');summary.textContent=signalStretchSummary(m);text.textContent=signalStretchText(m);text.style.whiteSpace='pre-line';details.append(summary,text);cell.append(details);return cell}

// Saved signal-status updates. Alerts are observations, not order/fill receipts.
let signalAlertOffset=0,signalAlertTotal=0,signalAlertRequest=0,signalAlertBusy=false;
let signalAlertNewest=null,signalAlertAudio=null;
function signalAlertsMarkup(){return `<section class="card"><h2>Signal alerts</h2><p class="note">Signals and their entry outcomes only. Routine no-signal checks are under Analysis → Candle checks.</p>
<p class="note">Saved signal-status updates for your selected trading strategy and coins, including skipped signals during managed pauses. Linked signals show their latest known outcome; queued does not mean filled. Historical chart arrows are not backfilled. Latest 5,000 updates retained. New standalone 1h Bar Close entries include candle stretch and entry distance measurements; these do not predict exhaustion or change trading.</p>
<label>Coin<input id="signalAlertSymbol" type="search" placeholder="All coins or JCTUSDT" aria-label="Signal alert coin"></label>
<div class="row"><button id="refreshSignalAlerts" type="button">Refresh alerts</button><button id="copyAllSignalAlerts" type="button">Copy all signal alerts</button><label><input id="signalAlertSound" type="checkbox"> Sound for new updates</label></div>
<p class="note">Sound works while THOTH is open and visible and the browser permits audio. This is not phone push notification delivery.</p>
<p id="signalAlertStatus" role="status" aria-live="polite"></p><p id="signalAlertCopyStatus" role="status"></p><textarea id="signalAlertCopyFallback" readonly hidden aria-label="Signal alerts report to copy"></textarea>
<div class="table-scroll"><table><thead><tr><th>Signal time (New York)</th><th>Coin</th><th>Direction</th><th>Source / crossing</th><th>Strategy</th><th>Status</th><th>Signal candle / entry distance</th></tr></thead><tbody id="signalAlertRows"></tbody></table></div>
<div class="row"><button id="signalAlertsPrevious" type="button">← Newer</button><span id="signalAlertsPage"></span><button id="signalAlertsNext" type="button">Older →</button></div></section>`}
function bindSignalAlerts(){
 $('copyAllSignalAlerts').onclick=copyAllSignalAlerts;
 $('refreshSignalAlerts').onclick=()=>{signalAlertOffset=0;loadSignalAlerts()};
 $('signalAlertsPrevious').onclick=()=>{signalAlertOffset=Math.max(0,signalAlertOffset-50);loadSignalAlerts()};
 $('signalAlertsNext').onclick=()=>{signalAlertOffset+=50;loadSignalAlerts()};
 let timer;$('signalAlertSymbol').oninput=()=>{clearTimeout(timer);signalAlertNewest=null;signalAlertOffset=0;timer=setTimeout(loadSignalAlerts,300)};
 $('signalAlertSound').onchange=async()=>{if(!$('signalAlertSound').checked)return;try{const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)throw Error('Audio unavailable');signalAlertAudio=signalAlertAudio||new Audio();await signalAlertAudio.resume()}catch{$('signalAlertSound').checked=false;$('signalAlertStatus').textContent='Sound unavailable in this browser; saved alerts remain available.'}};
 setInterval(()=>{if(location.hash==='#alerts'&&!document.hidden&&signalAlertOffset===0&&!signalAlertBusy&&state)loadSignalAlerts()},5000);
}
async function copyAllSignalAlerts(){
 const button=$('copyAllSignalAlerts'),status=$('signalAlertCopyStatus'),fallback=$('signalAlertCopyFallback');
 button.disabled=true;fallback.hidden=true;fallback.value='';status.textContent='Preparing all retained signal alerts across all coins and pages…';
 try{
  const data=await api('live/signal-alerts/export');
  if(!data.items.length){status.textContent='No saved signal alerts to copy.';return}
  const clean=value=>String(value instanceof Node?value.textContent:value??'—').replace(/[\t\r\n]+/g,' ');
  const lines=['THOTH · All retained signal alerts · All coins and strategies',
   'Exported: '+new Date().toISOString(),
   'Alerts: '+data.items.length+' · Unique coins: '+new Set(data.items.map(item=>item.symbol)).size,
   'Latest known outcomes for retained alerts; previously pruned updates and undetected signals are unavailable. A qualifying signal is not proof of an order or fill.',
   ['Signal time (New York)','Coin','Direction','Source / crossing','Strategy','Latest status','Original recorded reason','Execution phase','Signal candle / entry distance','Qualification diagnostics','Alert key'].join('\t')];
  for(const item of data.items)lines.push([tradeTimestamp(item.signal_time??item.observed_at??item.time),item.symbol,signalAlertDirection(item),signalAlertSources(item),strategyName(item.strategy),item.reason,item.original_reason,item.execution_phase,signalStretchText(item.signal_stretch),item.diagnostic?JSON.stringify(item.diagnostic):'Not recorded',item.alert_key].map(clean).join('\t'));
  const report=lines.join('\n');
  try{await navigator.clipboard.writeText(report);status.textContent='Copied all '+data.items.length+' retained signal alerts. Paste them into the chat.'}
  catch{fallback.value=report;fallback.hidden=false;fallback.focus();fallback.select();status.textContent='Clipboard unavailable. Copy the selected report below.'}
 }catch(error){status.textContent='Could not copy signal alerts: '+error.message}
 finally{button.disabled=false}
}
function signalAlertSources(item){
 if(item.source_status==='no_qualifying_signal')return 'No qualifying S/R or RSI signal';
 const d=item.diagnostic||{},names={static30_up:'RSI over 30',static30_down:'RSI below 30',static70_up:'RSI over 70',static70_down:'RSI below 70',ml_long_up:'RSI over Long',ml_long_down:'RSI below Long',ml_short_up:'RSI over Short',ml_short_down:'RSI below Short'};
 const recorded=(item.entry_sources||[]).map(source=>{
  if(source.startsWith('htf:')){const [,frame,...parts]=source.split(':');return ({'1':'1-minute','5':'5-minute','15':'15-minute','30':'30-minute','60':'1-hour','240':'4-hour','D':'Daily'}[frame]||frame)+' '+signalAlertSources({entry_sources:[parts.join(':')]});}
  if(source.startsWith('sma50:'))return source.includes('bullish')?'Bullish price / SMA50 · first CLOSED4h rejection':'Bearish price / SMA50 · first CLOSED4h rejection';
  if(source.startsWith('ob:'))return ({bullish_second_rejection:'Bullish Order Block · second CLOSED4h rejection',bearish_second_rejection:'Bearish Order Block · second CLOSED4h rejection',bullish_formed:'Bullish Order Block formed',bearish_formed:'Bearish Order Block formed',supply_breakout:'Breakout Above Supply',demand_breakdown:'Breakdown Below Demand'})[source.slice(3)]||source;
  if(source.startsWith('volume_delta:'))return ({bullish_strong:'Volume Delta Strong Bullish (Up)',bullish_weak:'Volume Delta Weak Bullish (Up-)',bullish_all:'Volume Delta All Bullish',bearish_strong:'Volume Delta Strong Bearish (Down)',bearish_weak:'Volume Delta Weak Bearish (Down+)',bearish_all:'Volume Delta All Bearish'})[source.split(':')[1]]||source;
  if(source.startsWith('rsi:'))return names[source.slice(4)]||source;
  if(source==='price_sma:50')return 'Closed price crossed SMA50';
  if(source.startsWith('sma:'))return 'SMA '+source.slice(4).replace('_','/')+' crossover';
  const [prefix,key]=source.split(':');if(['sr','inverse_sr','sr_bounce','sr_rejection'].includes(prefix)&&key){const [term,side,grade]=key.split('_');return (prefix==='sr_bounce'?'S/R Bounce · ':prefix==='sr_rejection'?'S/R Rejection · ':prefix==='inverse_sr'?'Inverse S/R ':'S/R ')+(term==='long'?'long-term':'short-term')+' '+grade+' '+side+(prefix==='inverse_sr'&&item.source_signal?' · '+item.source_signal+' signal → '+item.signal+' position':'');}
  return source;
 });
 const parts=recorded.length?recorded:[...(d.rsi_events||[]).map(k=>names[k]||k),...(d.sr_levels||[]).map(k=>'S/R '+k.replaceAll('_',' '))];
 if(parts.length)return parts.join(' · ');
 const candidates=[...new Set((d.source_checks||[]).map(check=>check.label).filter(Boolean))];
 if(candidates.length)return 'Candidate (not qualified): '+candidates.join(' · ');
 if(item.strategy==='sr_rsi_30m_delayed')return 'Major S/R / six RSI signals · source not recorded';
 if(item.strategy?.startsWith('order_block_sr_')||['ob_sr_hour_gate','ob_sr_windows_two_direction','ob_sr_30m_close_two_direction','ob_sr_30m_delayed','ob_sr_minute_hourly'].includes(item.strategy))return 'Order Block / Major S/R · source not recorded';
 return item.strategy?.startsWith('sr_')?'S/R / strategy signal':item.strategy?.startsWith('sma')?'SMA crossover':item.strategy==='rsi_hourly_intrabar'?'RSI / strategy signal':'Source not recorded';
}
function signalAlertDirection(item){
 if(item.signal)return item.signal==='Long'?'Bullish / Long':item.signal==='Short'?'Bearish / Short':item.signal;
 const d=item.diagnostic||{},sides=new Set();
 for(const key of d.rsi_events||[])sides.add(key.endsWith('_up')?'Long':'Short');
 for(const key of d.sr_levels||[])sides.add(key.includes('resistance')?'Long':'Short');
 return sides.size===1?(sides.has('Long')?'Bullish / Long':'Bearish / Short'):sides.size?'Mixed / conflicting':'—';
}
async function loadSignalAlerts(){
 const request=++signalAlertRequest,symbol=$('signalAlertSymbol').value.trim().toUpperCase(),offset=signalAlertOffset;
 if(symbol&&!/^[A-Z0-9]{1,30}USDT$/.test(symbol)){$('signalAlertStatus').textContent='Enter a complete symbol, for example JCTUSDT.';return}
 signalAlertBusy=true;
 try{
  const data=await api('live/signal-alerts?limit=50&offset='+offset+(symbol?'&symbol='+encodeURIComponent(symbol):''));
  if(request!==signalAlertRequest)return;
  signalAlertTotal=data.total;
  const newest=data.items[0]?.id;
  if(offset===0&&newest!=null){
   signalAlertNewest=newest;
  }
  $('signalAlertRows').replaceChildren();
  for(const item of data.items){
   const row=document.createElement('tr'),time=document.createElement('td');time.append(tradeTimestamp(item.signal_time??item.observed_at??item.time));row.append(time);
   for(const value of [item.symbol,signalAlertDirection(item),signalAlertSources(item),strategyName(item.strategy),item.reason]){const cell=document.createElement('td');cell.textContent=value;row.append(cell)}
   const metrics=document.createElement('td');metrics.append(signalStretchCell(item.signal_stretch));row.append(metrics);
   $('signalAlertRows').append(row);
  }
  $('signalAlertStatus').textContent=data.total?data.total+' saved signal alerts · latest updates first · refreshes every 5 seconds on the latest page':'No saved signal alerts yet. New detections and decisions will appear here.';
  $('signalAlertsPage').textContent='Page '+(Math.floor(offset/50)+1)+' of '+Math.max(1,Math.ceil(data.total/50));
  $('signalAlertsPrevious').disabled=offset===0;$('signalAlertsNext').disabled=offset+50>=data.total;
 }catch(e){if(request===signalAlertRequest)$('signalAlertStatus').textContent='Signal alerts unavailable: '+e.message}
 finally{if(request===signalAlertRequest)signalAlertBusy=false}
}

let floatingAlertNewest=null,floatingAlertBusy=false,floatingAlertWatchOffset=0;
const dismissedSignalAlerts=new Set();
function setupFloatingSignalAlerts(){
 const stack=document.createElement('aside');stack.id='floatingSignalAlerts';stack.className='floating-signal-alerts';stack.setAttribute('aria-label','New signal alerts');stack.setAttribute('aria-live','polite');document.body.append(stack);
 const closeAll=document.createElement('button');closeAll.id='closeAllSignalAlerts';closeAll.type='button';closeAll.textContent='Close all alerts';closeAll.hidden=true;
 closeAll.onclick=()=>{for(const box of [...stack.children]){dismissedSignalAlerts.add(box.dataset.alertId);box.remove()}closeAll.hidden=true};
 stack.before(closeAll);new MutationObserver(()=>{closeAll.hidden=!stack.children.length}).observe(stack,{childList:true});
 setInterval(pollFloatingSignalAlerts,5000);pollFloatingSignalAlerts();
}
async function pollFloatingSignalAlerts(){
 if(!state||document.hidden||floatingAlertBusy)return;
 floatingAlertBusy=true;
 try{
  const cards=[...$('floatingSignalAlerts').children],ids=cards.map(box=>box.dataset.alertId);
  if(floatingAlertWatchOffset>=ids.length)floatingAlertWatchOffset=0;
  const watched=ids.slice(floatingAlertWatchOffset,floatingAlertWatchOffset+200);floatingAlertWatchOffset+=200;
  const data=await api('live/signal-alerts?limit=50&offset=0'+(watched.length?'&watch_ids='+watched.join(','):''));
  const newest=data.items.length?Math.max(...data.items.map(item=>item.update_id??item.id)):null;
  for(const item of [...data.items,...(data.updates||[])]){
   const box=cards.find(box=>box.dataset.alertId===String(item.id));
   if(box)box.querySelector('p').textContent=signalAlertSources(item)+' · '+item.reason+(item.signal_stretch?' · '+signalStretchSummary(item.signal_stretch):'');
  }
  if(floatingAlertNewest===null){floatingAlertNewest=newest??0;return}
  const fresh=data.items.filter(item=>(item.update_id??item.id)>floatingAlertNewest);
  floatingAlertNewest=Math.max(floatingAlertNewest,newest??0);
  if(!fresh.length)return;
  if($('signalAlertSound').checked&&signalAlertAudio?.state==='running'){
   const tone=signalAlertAudio.createOscillator(),gain=signalAlertAudio.createGain();tone.connect(gain);gain.connect(signalAlertAudio.destination);gain.gain.value=.04;tone.frequency.value=660;tone.start();tone.stop(signalAlertAudio.currentTime+.15);
  }
  const stack=$('floatingSignalAlerts');
  for(const item of fresh.slice().reverse()){
   if(dismissedSignalAlerts.has(String(item.id))||[...stack.children].some(box=>box.dataset.alertId===String(item.id)))continue;
   const box=document.createElement('div');box.className='signal-toast';box.dataset.alertId=String(item.id);
   const dismiss=()=>{dismissedSignalAlerts.add(String(item.id));box.remove()};
   const title=document.createElement('strong');title.textContent=item.symbol+' · '+signalAlertDirection(item);
   const text=document.createElement('p');text.textContent=signalAlertSources(item)+' · '+item.reason+(item.signal_stretch?' · '+signalStretchSummary(item.signal_stretch):'');
   const link=document.createElement('a');link.href='#alerts';link.textContent='View signal alerts';link.onclick=dismiss;
   const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label','Dismiss signal alert');close.onclick=dismiss;
   box.append(title,close,text,link);stack.append(box);
  }
 }catch{/* Read failures never change trading state; Alerts page shows fetch errors. */}
 finally{floatingAlertBusy=false}
}

function blockStrengthText(m,minimum=null,sources=[]){
 const refs=(m?.references||[]).filter(r=>r.source?.startsWith('ob:'));
 if(!refs.length){const recorded=[...(sources||[]),...(m?.references||[]).map(r=>r.source)];return recorded.length&&!recorded.some(s=>s?.includes('ob:'))?'Not applicable: no Order Block entry source':'Not recorded: full Order Block boundaries unavailable'}
 const trial=minimum!=null&&Number.isFinite(minimum)&&minimum>=0;
 const lines=[trial?'Trial minimum: '+minimum+' ATR14':'No trial minimum selected'];
 for(const r of refs){
  const ratio=r.block_width_atr14;
  const known=ratio!=null&&Number.isFinite(Number(ratio))&&Number(ratio)>=0&&r.block_high!=null&&r.block_low!=null;
  lines.push((r.label||r.source)+' · '+(known?'width '+Number(ratio).toFixed(3)+' ATR14 · raw '+Number(r.block_width).toPrecision(8)+' · high '+r.block_high+' / low '+r.block_low+(trial?' · '+(ratio>=minimum?'PASS':'BELOW MINIMUM'):' · choose a minimum to compare'):'Not recorded: both boundaries and ATR14 required'));
 }
 if([...(sources||[]),...(m?.references||[]).map(r=>r.source)].some(s=>s?.startsWith('sr:')))lines.push('Major S/R also contributed; an OB failure alone does not rule out the trade.');
 lines.push('Ratios are displayed rounded; comparisons use full precision. Width check only, not a full strategy replay or a prediction of profit. Break events use the zone width at signal time; original formation strength may differ. Live trading unchanged.');
 return lines.join('\n');
}
function blockStrengthCell(m,minimum,sources){
 const details=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('p');
 const report=blockStrengthText(m,minimum,sources),refs=(m?.references||[]).filter(r=>r.source?.startsWith('ob:'));
 const measured=refs.filter(r=>r.block_width_atr14!=null&&Number.isFinite(Number(r.block_width_atr14))&&Number(r.block_width_atr14)>=0&&r.block_high!=null&&r.block_low!=null);
 const trial=minimum!=null&&Number.isFinite(minimum)&&minimum>=0;
 if(!measured.length)summary.textContent=report.startsWith('Not applicable')?'Not applicable':'Not recorded';
 else if(measured.length===1&&refs.length===1)summary.textContent=Number(measured[0].block_width_atr14).toFixed(3)+' ATR · '+(trial?(measured[0].block_width_atr14>=minimum?'PASS':'BELOW MINIMUM'):'no trial cutoff');
 else {const passed=measured.filter(r=>r.block_width_atr14>=minimum).length;summary.textContent=trial?passed+' pass / '+(measured.length-passed)+' below minimum':measured.length+' block measurements';if(refs.length>measured.length)summary.textContent+=' · '+(refs.length-measured.length)+' not recorded';}
 text.textContent=report;text.style.whiteSpace='pre-line';text.style.maxWidth='40ch';details.append(summary,text);return details;
}

let scanChecksOffset=0,scanChecksBusy=false,scanChecksRequest=0;
function scanChecksMarkup(){return `<details class="card" id="scanChecksPanel"><summary>Candle checks · Analysis only</summary><p class="note">Routine checks with no qualifying signal belong here. They do not enter the trade queue or produce signal alerts. Missing historical diagnostics cannot be reconstructed.</p><div class="row"><button id="scanChecksRefresh">Refresh checks</button><button id="scanChecksCopy">Copy all checks</button></div><p id="scanChecksStatus" role="status"></p><div class="table-scroll"><table><thead><tr><th>Observed (New York)</th><th>Coin</th><th>Strategy</th><th>Check result</th><th>Evidence</th></tr></thead><tbody id="scanChecksRows"></tbody></table></div><div class="row"><button id="scanChecksPrevious">← Newer</button><span id="scanChecksPage"></span><button id="scanChecksNext">Older →</button></div><textarea id="scanChecksFallback" hidden readonly aria-label="Candle checks to copy"></textarea></details>`}
function bindScanChecks(){
 $('scanChecksRefresh').onclick=()=>{scanChecksOffset=0;loadScanChecks()};
 $('scanChecksPrevious').onclick=()=>{scanChecksOffset=Math.max(0,scanChecksOffset-50);loadScanChecks()};
 $('scanChecksNext').onclick=()=>{scanChecksOffset+=50;loadScanChecks()};
 $('scanChecksPanel').ontoggle=()=>{if($('scanChecksPanel').open)loadScanChecks()};
 $('scanChecksCopy').onclick=async()=>{try{const data=await api('live/scan-checks/export'),text=JSON.stringify(data,null,2);try{await navigator.clipboard.writeText(text);$('scanChecksStatus').textContent='Copied retained candle checks for analysis.'}catch{const box=$('scanChecksFallback');box.value=text;box.hidden=false;box.focus();box.select()}}catch(error){$('scanChecksStatus').textContent=error.message}};
}
async function loadScanChecks({background=false}={}){
 if(background&&scanChecksBusy)return;scanChecksBusy=true;const request=++scanChecksRequest;
 try{const data=await api('live/scan-checks?limit=50&offset='+scanChecksOffset);if(request!==scanChecksRequest)return;$('scanChecksRows').replaceChildren();
  for(const item of data.items){const row=document.createElement('tr'),details=document.createElement('details'),title=document.createElement('summary'),text=document.createElement('pre');title.textContent='Show check details';text.style.whiteSpace='pre-wrap';text.textContent=JSON.stringify(item.diagnostic||{},null,2);details.append(title,text);
   for(const value of [tradeTimestamp(item.observed_at??item.time),item.symbol,strategyName(item.strategy),item.reason,details]){const cell=document.createElement('td');if(value instanceof Node)cell.append(value);else cell.textContent=value;row.append(cell)}$('scanChecksRows').append(row)}
  $('scanChecksStatus').textContent=data.total+' retained checks · Analysis only; these are not trading signals.';$('scanChecksPage').textContent='Page '+(Math.floor(scanChecksOffset/50)+1)+' of '+Math.max(1,Math.ceil(data.total/50));$('scanChecksPrevious').disabled=scanChecksOffset===0;$('scanChecksNext').disabled=scanChecksOffset+50>=data.total;
 }catch(error){if(request===scanChecksRequest)$('scanChecksStatus').textContent='Candle checks unavailable: '+error.message}
 finally{if(request===scanChecksRequest)scanChecksBusy=false}
}
