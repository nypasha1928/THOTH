// Separate, bookmarkable PWA pages; navigation never changes trading settings.
const pageTitles={chart:'Markets & charts',positions:'Open positions',history:'Trade history',analysis:'Performance analysis',comparison:'Trailing comparison',alerts:'Signal alerts',settings:'Strategy & settings',security:'Account security'};
const pageIds=['chart','positions','history','analysis','comparison','alerts','settings','security'];
let historyOffset=0,historyTotal=0,historyRequest=0,historyLoading=false,historyRenderedKey=null,historyController=null,historyStartedAt=0;
function buildPages(){
 const grid=document.querySelector('.grid'),nav=document.createElement('nav');
 nav.className='page-nav';nav.setAttribute('aria-label','Trading desk pages');
 for(const [id,label] of [['chart','Chart'],['positions','Live positions'],['history','History'],['analysis','Analysis'],['comparison','Trailing comparison'],['alerts','Signal alerts'],['settings','Settings'],['security','Security']]){
  const link=document.createElement('a');link.href='#'+id;link.textContent=label;link.dataset.pageLink=id;nav.append(link);
 }
 document.querySelector('main').prepend(nav);
 const heading=document.createElement('div');heading.className='page-heading';
 heading.innerHTML='<span class="page-eyebrow">THOTH TRADING DESK</span><h1 id="activePageTitle"></h1>';
 nav.after(heading);
 nav.addEventListener('click',event=>{
  const link=event.target.closest('[data-page-link]');
  if(!link||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
  link.classList.remove('nav-clicked');void link.offsetWidth;link.classList.add('nav-clicked');
  setTimeout(()=>link.classList.remove('nav-clicked'),450);
  if(location.hash===link.getAttribute('href'))showPage();
 });
 const pages=Object.fromEntries(pageIds.map(id=>{const page=document.createElement('section');page.id='page-'+id;page.dataset.page=id;page.hidden=true;return [id,page]}));
 const positions=$('positions').closest('section'),account=$('accountStatus').closest('section'),activity=$('events').closest('section'),settings=$('settings').closest('aside');
 pages.chart.append($('chartCard'),activity);
 // Keep saved trading-symbol controls exclusively on Settings.
 pages.settings.append(document.querySelector('.trade-summary'),settings,$('symbolPanel'));
 // Readiness/status first, then account totals, then Daily Protection.
 const totals=document.querySelector('.account-stats');
 const protection=$('dailyCountdown').closest('section');
 $('smaDataStatus').after(totals,protection);
 pages.positions.append(positions,account);
 pages.history.innerHTML='<section class="card"><h2>Closed trade history</h2><p class="note">Confirmed Bybit realized P&amp;L for THOTH-managed trades. History includes retained older records; previously pruned records are unavailable. Fees and funding follow Bybit’s closed-P&amp;L reporting. Opening times show recorded entry-order creation, not a separate fill timestamp. New standalone 1h Bar Close trades include candle stretch and entry distance measurements. Earlier trades show Not recorded; no historical values are invented.</p><label>Trial minimum OB thickness / ATR14<input id="historyOBMinimum" type="number" min="0" step="0.01" value="0.25" placeholder="Enter a ratio" aria-label="Trial minimum OB thickness / ATR14"></label><p class="note">Provisional 0.25 ATR benchmark, not a validated cutoff. Comparison only; never changes live trading. This checks block thickness, not entry distance or future profit. Old trades need both recorded block boundaries. Mixed sources are checked separately; S/R may still independently qualify.</p><label>Filter by symbol<input id="historySymbol" type="search" placeholder="ETHUSDT" aria-label="History symbol"></label><p id="tradeHistoryStatus" role="status"></p><div class="table-scroll"><table><thead><tr><th>Opened (New York)</th><th>Closed (New York)</th><th>Symbol</th><th>Side</th><th>Entry / quantity</th><th>Realized P&amp;L</th><th>Reason</th><th>Strategy</th><th>Entry signal source</th><th>Signal candle / entry distance</th><th>OB strength / ATR · trial check</th></tr></thead><tbody id="historyRows"></tbody></table></div><div class="row"><button id="historyPrevious">← Newer</button><button id="historyRefresh">Refresh history</button><button id="historyCopyAll">Copy all trades</button><button id="historyNext">Older →</button></div><p id="historyCopyStatus" role="status"></p><textarea id="historyCopyFallback" hidden readonly aria-label="All trades report for manual copying" style="width:100%;min-height:180px"></textarea><nav id="historyPageButtons" class="history-pages" aria-label="History pages"></nav><form id="historyJump" class="history-jump"><label>Page<input id="historyPageNumber" type="number" min="1" step="1" value="1" aria-label="History page number"></label><span id="historyPageCount"></span><button>Go</button><span class="note">50 trades per page</span></form></section>';
 pages.analysis.innerHTML='<section class="card"><h2>Trade analysis</h2><p class="note">Based only on THOTH’s stored, confirmed closed trades. Includes retained older S/R records; previously pruned records and open P&amp;L are excluded. Win rate includes breakeven trades in the total. P&amp;L follows Bybit closed-P&amp;L reporting.</p><div class="analysis-filters"><label>Coin<input id="analysisSymbol" type="search" placeholder="All coins or ETHUSDT" aria-label="Analysis symbol"></label><label>Strategy<select id="analysisStrategy"><option value="">All strategies</option><option value="sr_breakout">S/R Breakout</option><option value="sma_cross">SMA 7/200</option><option value="trend_major_breakout_30m_close">Trend + Major Breakout · 1h / 30m Close</option><option value="major_pullback_30m_intrabar">Major Pullback · 30m Intrabar + 15m Close · No SMA</option><option value="trend_major_pullback_30m_close">Trend + Major Pullback · 1h / 30m Close</option><option value="crypto_ob_strength_sma200_hours">Crypto OB · 1h Close · SMA200 · 6-Hour Entry Block</option><option value="ob_4h_second_rejection_close">Order Block · 4h Close · Second Rejection · No Filters</option><option value="ob_4h_second_rejection_trailing175">Order Block · 4h Close · Second Rejection · $1.75 Preset</option><option value="sma50_4h_first_rejection_close">Price / SMA50 · 4h Close · First Rejection · $2 Preset</option><option value="crypto_ob_strength_daily_sma750_hours">Crypto OB · 1h Close · Daily SMA7/50 · 6-Hour Entry Block</option><option value="crypto_ob_strength_sma200_closeonly">Crypto OB · 1h Close · SMA200 · 3.03% Lower Exit</option><option value="crypto_ob_strength_1h_close">Crypto Order Block · 1h Close · Per-coin Strength · $0.50 Stop</option><option value="crypto_ob_strength_1h_all50_closeonly">Crypto OB · 1h Close · All 50 Strength · No SMA · 3% Lower Exit · $2 Preset</option><option value="price_sma50_30m_close">Price × SMA50 · 30m Bar Close</option><option value="sma_7_50">SMA 7/50</option><option value="sma_7_50_intrabar">SMA 7/50 · 4h Reversal · Order Block Exit</option><option value="sr_4h_daily_unfiltered">S/R · 4h + Daily · Intrabar · No Filters</option><option value="sr_volume_intrabar">S/R 4h/D · Volume MA · No SMA exit</option><option value="ob_sr_minute_hourly">Order Block + S/R · 1m · Once per Hour</option><option value="sr_rsi_30m_delayed">S/R + RSI · 30m Close · Delayed :07/:37</option><option value="ob_sr_30m_delayed">Order Block + S/R · 30m Close · Delayed :07/:37</option><option value="ob_sr_30m_close_two_direction">Order Block + S/R · 30m Close → 1m Close · Two Directions</option><option value="ob_sr_windows_two_direction">Order Block + S/R · 1h :28/:58 → 1m · Two Directions</option><option value="ob_sr_hour_gate">Order Block + S/R · 1h Close → 1m Entry / Exit</option><option value="order_block_sr_1h_early">Order Block + S/R · 1h · Early :55–:00</option><option value="order_block_sr_1h_close">Order Block + S/R · 1h · Bar Close</option><option value="order_block_sr_1h_inverted_close">Order Block + S/R · 1h · Inverted · Bar Close</option><option value="order_block_sr_1h">Order Block + S/R · 1h · Volume MA · TradFi</option><option value="order_block_sr_intrabar">Order Block + S/R · 4h · Volume MA</option><option value="order_block_intrabar">Order Block · 4h · Volume MA</option><option value="sr_order_block_gate">S/R 4h/D → Order Block 5m</option><option value="sr_rsi_volume_gate">S/R + RSI 4h/D → Volume Delta 1m</option><option value="volume_delta_1h_windows_no_sma_exit">Volume Delta · 1h · :28/:58 · No SMA Exit</option><option value="volume_delta_1h_windows_sma7_14_exit">Volume Delta · 1h · :28/:58 · Closed 1m SMA7/30 Exit</option><option value="volume_delta_1h_midpoint_sma7_exit">Volume Delta · 1h · :30 · Closed 1m SMA7 Exit</option><option value="volume_delta_1h_midpoint">Volume Delta · 1h · :30 Decision</option><option value="volume_delta_intrabar">Volume Delta intrabar · No SMA exit</option><option value="sr_inverse_intrabar">Inverse S/R 4h / Daily → Exit 1m</option><option value="sr_rsi_daily">S/R + RSI Daily → Exit 1m</option><option value="sr_sma_7_50">S/R + SMA 7/50</option><option value="sr_hourly_intrabar">S/R intrabar → Exit 1m</option><option value="rsi_hourly_intrabar">RSI intrabar → Exit 1m</option><option value="unknown">Unknown</option></select></label><label>Signal source<select id="analysisSource"><option value="">All signal sources</option></select></label><label>Group results by<select id="analysisTimeBasis"><option value="entry">Opening time</option><option value="exit">Closing time</option></select></label><button id="refreshAnalysis">Refresh analysis</button></div><p id="analysisStatus" role="status"></p><div id="analysisSummary" class="stats"></div><h3>Per coin</h3><div class="table-scroll"><table><thead><tr><th>Coin</th><th>Trades</th><th>Wins / losses / flat</th><th>Win rate</th><th>Realized P&amp;L</th><th>Average P&amp;L</th><th>Profit factor</th></tr></thead><tbody id="coinAnalysis"></tbody></table></div><h3>Strategy comparison per coin</h3><div class="table-scroll"><table><thead><tr><th>Coin</th><th>Strategy</th><th>Trades</th><th>Win rate</th><th>Realized P&amp;L</th><th>Profit factor</th></tr></thead><tbody id="strategyAnalysis"></tbody></table></div><p class="note">Profit factor = gross winning P&amp;L divided by absolute gross losing P&amp;L; shown as — when there are no losing trades. Small samples do not establish future performance.</p></section>';
 pages.analysis.insertAdjacentHTML('afterbegin',cryptoOBComparisonMarkup()+scanChecksMarkup()+trendPullbackMarkup()+volumeDeltaTimingMarkup()+lateHourMarkup());
 pages.analysis.querySelector('#analysisSummary').insertAdjacentHTML('afterend',timingMarkup());
 pages.analysis.insertAdjacentHTML('beforeend','<section class="card"><h3>Signal sources by hour and weekday</h3><p class="note">New York time (EST/EDT). Each trade’s full realized result is assigned to its selected opening or closing time. Best/worst refer only to observed periods; small samples are not reliable predictions. Choose a signal source above to inspect its hourly, weekday and date tables.</p><div class="table-scroll"><table><thead><tr><th>Signal source</th><th>Trades / timed / days</th><th>Best hour</th><th>Worst hour</th><th>Best weekday</th><th>Worst weekday</th></tr></thead><tbody id="sourceTimingAnalysis"></tbody></table></div></section><section class="card"><h3>Entry signal sources</h3><p class="note">Confirmed realized P&amp;L grouped by recorded entry source. Matching sources are grouped together; each trade is counted once. Older records may have no source.</p><div class="table-scroll"><table><thead><tr><th>Source</th><th>Trades</th><th>Wins / losses / flat</th><th>Win rate</th><th>Realized P&amp;L</th><th>Average P&amp;L</th></tr></thead><tbody id="sourceAnalysis"></tbody></table></div><h3>Entry sources per coin</h3><div class="table-scroll"><table><thead><tr><th>Coin</th><th>Source</th><th>Trades</th><th>Win rate</th><th>Realized P&amp;L</th></tr></thead><tbody id="coinSourceAnalysis"></tbody></table></div></section>');
 pages.analysis.insertAdjacentHTML('beforeend',watchlistReviewMarkup()+entryDiagnosticsMarkup()+fastMoversMarkup());
 pages.comparison.innerHTML=comparisonPage();
 pages.alerts.innerHTML=signalAlertsMarkup();
 grid.classList.add('paged-desk');grid.replaceChildren(...pageIds.map(id=>pages[id]));
 bindLateHourComparison();
 bindTrendPullback();
 bindVolumeDeltaTiming();
 bindCryptoOBComparison();
 bindEntryDiagnostics();
 bindWatchlistReview();
 bindComparison();
 bindSignalAlerts();
 bindScanChecks();
 setupFloatingSignalAlerts();
 $('historyCopyAll').onclick=copyAllHistory;
 $('historyOBMinimum').oninput=()=>{for(const cell of document.querySelectorAll('#historyRows .ob-strength-comparison'))cell.replaceChildren(blockStrengthCell(cell.stretch,historyOBMinimum(),cell.sources))};
 $('historyPrevious').onclick=()=>{historyOffset=Math.max(0,historyOffset-50);loadHistory()};
 $('historyNext').onclick=()=>{historyOffset+=50;loadHistory()};
 $('historyRefresh').onclick=()=>{historyOffset=0;loadHistory()};
 $('historyJump').onsubmit=e=>{e.preventDefault();goHistoryPage(Number($('historyPageNumber').value))};
 let filterTimer;$('historySymbol').oninput=()=>{clearTimeout(filterTimer);filterTimer=setTimeout(()=>{historyOffset=0;loadHistory()},300)};
 $('analysisTimeBasis').onchange=loadAnalysis;
 $('analysisSource').onchange=loadAnalysis;
 $('timingDatesPrevious').onclick=()=>{timingDateOffset=Math.max(0,timingDateOffset-50);renderTimingDates()};
 $('timingDatesNext').onclick=()=>{timingDateOffset+=50;renderTimingDates()};
 $('refreshAnalysis').onclick=loadAnalysis;$('analysisStrategy').onchange=loadAnalysis;
 let analysisTimer;$('analysisSymbol').oninput=()=>{clearTimeout(analysisTimer);analysisTimer=setTimeout(loadAnalysis,300)};
 showPage();
}
function showPage(){
 const requested=location.hash.slice(1),id=pageIds.includes(requested)?requested:'chart';
 document.body.dataset.activePage=id;
 document.title='THOTH · '+pageTitles[id];
 if($('activePageTitle'))$('activePageTitle').textContent=pageTitles[id];
 for(const page of document.querySelectorAll('[data-page]'))page.hidden=page.dataset.page!==id;
 for(const link of document.querySelectorAll('[data-page-link]')){if(link.dataset.pageLink===id)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current')}
 window.scrollTo({top:0});
 if(id==='alerts'&&state)loadSignalAlerts();
 if(id==='history'&&state)loadHistory();
 if(id==='analysis'&&state){loadAnalysis();loadEntryDiagnostics();loadWatchlistReview();loadLateHourComparison();loadVolumeDeltaTiming();loadTrendPullback()}
 if(id==='comparison'&&state)loadComparison();
 if(id==='chart'&&state)draw();
 if(id==='security'&&typeof loadAccountSecurity==='function')loadAccountSecurity();
}
function historyOBMinimum(){const input=$('historyOBMinimum');if(!input||input.value.trim()===''||!input.validity.valid)return null;const value=Number(input.value);return Number.isFinite(value)&&value>=0?value:null}
async function copyAllHistory(){
 const button=$('historyCopyAll'),status=$('historyCopyStatus'),fallback=$('historyCopyFallback');
 button.disabled=true;fallback.hidden=true;fallback.value='';status.textContent='Preparing all saved closed trades…';
 try{
  const minimum=historyOBMinimum();
  const data=await api('live/history/export');
  if(!data.items.length){status.textContent='No saved closed trades to copy.';return}
  const clean=value=>String(value instanceof Node?value.textContent:value??'—').replace(/[\t\r\n]+/g,' ');
  const lines=['THOTH · All retained closed trades · All coins and strategies',
   'Exported: '+new Date().toISOString(),
   'Trades: '+data.items.length+' · Unique traded coins: '+new Set(data.items.map(t=>t.symbol)).size,
   'Previously pruned records are unavailable. Rejected orders are not closed trades.',
   ['Opened (New York)','Closed (New York)','Symbol','Side','Entry','Quantity','Realized P&L (USDT)','Reason','Strategy','Entry signal source','Signal candle / entry distance','OB strength / ATR · trial check','Per-coin trailing diagnostics','Per-coin breakeven','Price/SMA50 cross evidence','4h/Daily S/R evidence','Trend + Major Pullback evidence','Trend + Major Breakout evidence','15m-confirmed Major Pullback evidence','Per-coin Order Block strength evidence','Second CLOSED4h OB rejection evidence','First CLOSED4h SMA50 rejection evidence'].join('\t')];
  for(const t of data.items)lines.push([tradeTimestamp(t.opened_at),tradeTimestamp(t.closed_at),t.symbol,t.side,t.entry,t.qty,t.pnl,t.reason,strategyName(t.strategy),t.entry_source_label||'Source not recorded',signalStretchText(t.signal_stretch),blockStrengthText(t.signal_stretch,minimum,t.entry_sources),t.trailing_diagnostics?JSON.stringify(t.trailing_diagnostics):'Not recorded',t.coin_breakeven?JSON.stringify(t.coin_breakeven):'Not recorded',t.price_sma_cross?JSON.stringify(t.price_sma_cross):'Not recorded',t.sr_unfiltered?JSON.stringify(t.sr_unfiltered):'Not recorded',t.trend_pullback?JSON.stringify(t.trend_pullback):'Not recorded',t.trend_breakout?JSON.stringify(t.trend_breakout):'Not recorded',t.major_pullback_intrabar?JSON.stringify(t.major_pullback_intrabar):'Not recorded',t.crypto_ob_strength?JSON.stringify(t.crypto_ob_strength):'Not recorded',t.ob_second_rejection?JSON.stringify(t.ob_second_rejection):'Not recorded',t.sma50_rejection?JSON.stringify(t.sma50_rejection):'Not recorded'].map(clean).join('\t'));
  const report=lines.join('\n');
  try{await navigator.clipboard.writeText(report);status.textContent='Copied all '+data.items.length+' closed trades. Paste them into the chat.'}
  catch(_){fallback.value=report;fallback.hidden=false;fallback.focus();fallback.select();status.textContent='Clipboard unavailable. Copy the selected report below.'}
 }catch(e){status.textContent='Could not copy trades: '+e.message}
 finally{button.disabled=false}
}
function goHistoryPage(page){const total=Math.max(1,Math.ceil(historyTotal/50));if(!Number.isInteger(page)||page<1||page>total)return;historyOffset=(page-1)*50;loadHistory();}
function renderHistoryPages(){
 const total=Math.max(1,Math.ceil(historyTotal/50)),current=Math.floor(historyOffset/50)+1,nav=$('historyPageButtons');nav.replaceChildren();
 const pages=new Set([1,total]);for(let page=Math.max(1,current-2);page<=Math.min(total,current+2);page++)pages.add(page);
 let last=0;for(const page of [...pages].sort((a,b)=>a-b)){
  if(last&&page>last+1){const gap=document.createElement('span');gap.textContent='…';nav.append(gap)}
  const button=document.createElement('button');button.type='button';button.textContent=page;button.setAttribute('aria-label','History page '+page);if(page===current)button.setAttribute('aria-current','page');button.onclick=()=>goHistoryPage(page);nav.append(button);last=page;
 }
 $('historyPageNumber').value=current;$('historyPageNumber').max=total;$('historyPageCount').textContent='of '+total;
}
function historyTrailingReason(reason,report,breakeven,cross,sr,pullback,breakout,intrabar,cryptoStrength,retest,smaRejection){
 const node=document.createElement('div');node.append(reason);
 const details=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('pre');
 summary.textContent='Per-coin trailing diagnostics'+(report?'':' · Not recorded');body.style.whiteSpace='pre-wrap';body.textContent=report?JSON.stringify(report,null,2):'No retained trailing diagnostic record for this trade. Older records cannot be reconstructed. If this trade closed after the diagnostics update was deployed, copy all trades and check the deployed server version.';
 details.append(summary,body);node.append(details);
 if(breakeven){const be=document.createElement('details'),title=document.createElement('summary'),text=document.createElement('pre');title.textContent='Per-coin breakeven';text.style.whiteSpace='pre-wrap';text.textContent=JSON.stringify(breakeven,null,2);be.append(title,text);node.append(be)}
 if(smaRejection){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='First CLOSED4h SMA50 rejection evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(smaRejection,null,2);d.append(s,p);node.append(d)}
 if(retest){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='Second CLOSED4h OB rejection evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(retest,null,2);d.append(s,p);node.append(d)}
 if(cryptoStrength){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='Per-coin Order Block strength evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(cryptoStrength,null,2);d.append(s,p);node.append(d)}
 if(cross){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='Price/SMA50 cross evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(cross,null,2);d.append(s,p);node.append(d)}
 if(sr){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='4h/Daily S/R entry evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(sr,null,2);d.append(s,p);node.append(d)}
 if(pullback){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='Trend + Major Pullback entry evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(pullback,null,2);d.append(s,p);node.append(d)}
 if(breakout){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='Trend + Major Breakout entry evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(breakout,null,2);d.append(s,p);node.append(d)}
 if(intrabar){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');s.textContent='15m-confirmed Major Pullback entry evidence';p.style.whiteSpace='pre-wrap';p.textContent=JSON.stringify(intrabar,null,2);d.append(s,p);node.append(d)}
 return node;
}
function historyBlockStrengthCell(trade){if(trade.ob_second_rejection||trade.sma50_rejection)return 'Not applicable: no OB strength filter';const node=document.createElement('div');node.className='ob-strength-comparison';node.stretch=trade.signal_stretch;node.sources=trade.entry_sources;node.append(blockStrengthCell(trade.signal_stretch,historyOBMinimum(),trade.entry_sources));return node}
async function loadHistory({background=false,reconnect=false}={}){
 if(background&&historyLoading&&!reconnect&&Date.now()-historyStartedAt<12000)return;
 // A suspended tab or stalled read must not hold the loading latch forever.
 historyController?.abort();
 const controller=new AbortController();historyController=controller;
 historyLoading=true;historyStartedAt=Date.now();
 const request=++historyRequest,symbol=$('historySymbol').value.trim().toUpperCase();
 if(symbol&&!/^[A-Z0-9]{2,30}USDT$/.test(symbol)){$('tradeHistoryStatus').textContent='Enter the complete Bybit symbol, such as ETHUSDT.';$('historyRows').replaceChildren();historyLoading=false;historyRenderedKey=null;return}
 if(!background)$('tradeHistoryStatus').textContent='Loading confirmed closed trades…';
 try{
  const data=await api('live/history?limit=50&offset='+historyOffset+(symbol?'&symbol='+encodeURIComponent(symbol):''),'GET',undefined,{controller,timeoutMs:12000,cache:'no-store'});if(request!==historyRequest)return;
  historyTotal=data.total;if(historyOffset>=historyTotal&&historyOffset>0){historyOffset=Math.max(0,(Math.ceil(historyTotal/50)-1)*50);loadHistory();return}
  const renderKey=JSON.stringify([symbol,historyOffset,data.items,historyOBMinimum()]);
  if(renderKey!==historyRenderedKey){$('historyRows').replaceChildren();
  for(const trade of data.items){const row=document.createElement('tr');row.classList.toggle('trade-loss',Number(trade.pnl)<0);row.classList.toggle('trade-win',Number(trade.pnl)>0);
   const symbolButton=document.createElement('button');symbolButton.type='button';symbolButton.textContent=trade.symbol;symbolButton.onclick=()=>openChartSymbol(trade.symbol);
   const reason=trade.reason==='Open P&L trailing stop'?'Combined Trailing Stop':/^(Inverse )?SMA 7 crossed (below|above) SMA 50 \(intrabar exit\)$/.test(trade.reason||'')?(trade.reason.startsWith('Inverse ')?'Inverse SMA 7/50 (EXIT)':'SMA 7/50 (EXIT)'):trade.reason||'—';
   const cells=[tradeTimestamp(trade.opened_at),tradeTimestamp(trade.closed_at,false,false),symbolButton,trade.side||'—',trade.entry!=null?marketPrice(trade.entry)+' / '+trade.qty:'—',money(trade.pnl),historyTrailingReason(reason,trade.trailing_diagnostics,trade.coin_breakeven,trade.price_sma_cross,trade.sr_unfiltered,trade.trend_pullback,trade.trend_breakout,trade.major_pullback_intrabar,trade.crypto_ob_strength,trade.ob_second_rejection,trade.sma50_rejection),strategyName(trade.strategy),trade.entry_source_label||'Source not recorded',signalStretchCell(trade.signal_stretch),historyBlockStrengthCell(trade)];
   for(const [index,value] of cells.entries()){const cell=document.createElement('td');if(index===6){cell.classList.add('reason-cell');cell.title=trade.reason||'';}if(index===5){if(Number(trade.pnl)<0)cell.classList.add('pnl-loss');else if(Number(trade.pnl)>0)cell.classList.add('pnl-win');}if(value instanceof Node)cell.append(value);else cell.textContent=value;row.append(cell)}$('historyRows').append(row);
  }
  historyRenderedKey=renderKey;}
  $('tradeHistoryStatus').textContent=data.total?(historyOffset+1)+'–'+Math.min(historyOffset+data.items.length,data.total)+' of '+data.total+' closed trades':'No confirmed closed trades'+(symbol?' for '+symbol:'')+'.';
  $('tradeHistoryStatus').textContent+=' · Updated '+new Date().toLocaleTimeString('en-US',{timeZone:'America/New_York',timeZoneName:'short'})+' · Auto-refresh every 15 seconds';
  renderHistoryPages();
  $('historyPrevious').disabled=historyOffset===0;$('historyNext').disabled=historyOffset+50>=data.total;
 }catch(e){if(request===historyRequest)$('tradeHistoryStatus').textContent='History unavailable: '+(e.name==='AbortError'?'Request timed out or connection interrupted':e.message)+' · Will retry automatically while this page is visible.'}
 finally{if(request===historyRequest){historyLoading=false;historyController=null}}
}
function refreshVisibleData({reconnect=false}={}){
 if(!state||document.hidden)return;
 if(location.hash==='#history')loadHistory({background:true,reconnect});
 if(location.hash==='#analysis'&&$('obComparePanel')?.open)loadCryptoOBComparison();
 if(location.hash==='#analysis'&&$('scanChecksPanel')?.open)loadScanChecks({background:true});
 if(location.hash==='#analysis'&&$('trendPullbackPanel')?.open)loadTrendPullback({background:true});
 if(location.hash==='#analysis'&&$('deltaTimingPanel')?.open&&!$('deltaTimingEnabled').disabled)loadVolumeDeltaTiming({background:true});
 if(location.hash==='#analysis'&&$('lateHourPanel')?.open&&!$('lateHourEnabled').disabled)loadLateHourComparison({background:true});
}
setInterval(refreshVisibleData,15000);
window.addEventListener('focus',()=>refreshVisibleData({reconnect:true}));
window.addEventListener('online',()=>refreshVisibleData({reconnect:true}));
document.addEventListener('visibilitychange',()=>refreshVisibleData({reconnect:true}));
window.addEventListener('hashchange',showPage);
buildPages();

let analysisRequest=0;
const strategyName=id=>window.thothStrategyLabels?.[id]|| (id==='crypto_ob_strength_1h_volatility5m'?'OB Strength 1h · 5m Volatility Filter':(["crypto_ob_strength_1h_all50_closeonly","ob_strength_1h_standalone"].includes(id))?'Crypto OB · 1h Close · All 50 Strength · No SMA · 3% Lower Exit · $2 Preset':id==='ob_4h_second_rejection_trailing175'?'Order Block · 4h Close · Second Rejection · $1.75 Preset':id==='sma50_4h_first_rejection_close'?'Price / SMA50 · 4h Close · First Rejection · $2 Preset':id==='ob_4h_second_rejection_close'?'Order Block · 4h Close · Second Rejection · No Filters':id==='crypto_ob_strength_daily_sma750_hours'?'Crypto OB · 1h Close · Daily SMA7/50 · 6-Hour Entry Block':id==='crypto_ob_strength_sma200_hours'?'Crypto OB · 1h Close · SMA200 · 6-Hour Entry Block':id==='crypto_ob_strength_sma200_closeonly'?'Crypto OB · 1h Close · SMA200 · 3.03% Lower Exit':id==='crypto_ob_strength_1h_close'?'Crypto Order Block · 1h Close · Per-coin Strength · $0.50 Stop':id==='major_pullback_30m_intrabar'?'Major Pullback · 30m Intrabar + 15m Close · No SMA':id==='trend_major_breakout_30m_close'?'Trend + Major Breakout · 1h / 30m Close':id==='trend_major_pullback_30m_close'?'Trend + Major Pullback · 1h / 30m Close':id==='sr_4h_daily_unfiltered'?'S/R · 4h + Daily · Intrabar · No Filters':id==='price_sma50_30m_close'?'Price × SMA50 · 30m Bar Close':id==='sr_rsi_30m_delayed'?'S/R + RSI · 30m Close · Delayed :07/:37':id==='ob_sr_30m_delayed'?'Order Block + S/R · 30m Close · Delayed :07/:37':id==='ob_sr_30m_close_two_direction'?'Order Block + S/R · 30m Close → 1m Close · Two Directions':id==='ob_sr_windows_two_direction'?'Order Block + S/R · 1h :28/:58 → 1m · Two Directions':id==='volume_delta_1h_windows_no_sma_exit'?'Volume Delta · 1h · :28/:58 · No SMA Exit':id==='volume_delta_1h_windows_sma7_14_exit'?'Volume Delta · 1h · :28/:58 · Closed 1m SMA7/30 Exit':id==='volume_delta_1h_midpoint_sma7_exit'?'Volume Delta · 1h · :30 · Closed 1m SMA7 Exit':id==='volume_delta_1h_midpoint'?'Volume Delta · 1h · :30 Decision':id==='ob_sr_minute_hourly'?'Order Block + S/R · 1m · Once per Hour':id==='ob_sr_hour_gate'?'Order Block + S/R · 1h Close → 1m Entry / Exit':id==='order_block_sr_1h_early'?'Order Block + S/R · 1h · Early :55–:00':id==='order_block_sr_1h_close'?'Order Block + S/R · 1h · Bar Close':id==='order_block_sr_1h_inverted_close'?'Order Block + S/R · 1h · Inverted · Bar Close':id==='order_block_sr_1h'?'Order Block + S/R · 1h · Volume MA · TradFi':id==='order_block_sr_intrabar'?'Order Block + S/R · 4h · Volume MA':id==='order_block_intrabar'?'Order Block · 4h · Volume MA':id==='sma_7_50_intrabar'?'SMA 7/50 · 4h Reversal · Order Block Exit':id==='sr_volume_intrabar'?'S/R 4h/D · Volume MA · No SMA exit':id==='sr_order_block_gate'?'S/R 4h/D → Order Block 5m':id==='sr_rsi_volume_gate'?'S/R + RSI 4h/D → Volume Delta 1m':id==='volume_delta_intrabar'?'Volume Delta intrabar · No SMA exit':id==='sr_inverse_intrabar'?'Inverse S/R 4h / Daily → Exit 1m':id==='sr_rsi_daily'?'S/R + RSI Daily → Exit 1m':id==='sma_7_50'?'SMA 7/50':id==='sr_sma_7_50'?'S/R + SMA 7/50':id==='rsi_hourly_intrabar'?'RSI intrabar → Exit 1m':id==='sr_hourly_intrabar'?'S/R intrabar → Exit 1m':id==='sma_cross'?'SMA 7/200':id==='sr_breakout'?'S/R Breakout':'Unknown');
async function loadAnalysis(){
 const request=++analysisRequest,symbol=$('analysisSymbol').value.trim().toUpperCase(),strategy=$('analysisStrategy').value;
 if(symbol&&!/^[A-Z0-9]{2,30}USDT$/.test(symbol)){$('analysisStatus').textContent='Enter a complete symbol such as ETHUSDT.';renderTiming(null);$('timingCoverage').textContent='Enter a complete symbol to analyze trading times.';return}
 $('analysisStatus').textContent='Loading recorded trade analysis…';$('timingCoverage').textContent='Loading trading times for this selection…';
 try{
  const params=new URLSearchParams();if(symbol)params.set('symbol',symbol);if(strategy)params.set('strategy',strategy);params.set('time_basis',$('analysisTimeBasis').value);if($('analysisSource').value)params.set('source',$('analysisSource').value);
  const data=await api('live/analysis?'+params);if(request!==analysisRequest)return;
  const selectedSource=$('analysisSource').value;$('analysisSource').replaceChildren(new Option('All signal sources',''));
  for(const option of data.source_options||[])$('analysisSource').append(new Option(option.label,option.value));
  if(selectedSource&&!Array.from($('analysisSource').options).some(option=>option.value===selectedSource))$('analysisSource').append(new Option('Selected source (no trades in this selection)',selectedSource));
  $('analysisSource').value=selectedSource;
  renderTiming(data.timing);
  $('analysisSummary').replaceChildren();
  for(const [label,value] of [['Closed trades',data.totals.trades],['Realized P&L',money(data.totals.realized_pnl)],['Win rate',data.totals.win_rate==null?'—':data.totals.win_rate.toFixed(1)+'%']]){const card=document.createElement('div');card.className='card';const title=document.createElement('small'),number=document.createElement('div');title.textContent=label;number.textContent=value;number.className='value';if(label==='Realized P&L'){if(data.totals.realized_pnl<0)number.classList.add('pnl-loss');else if(data.totals.realized_pnl>0)number.classList.add('pnl-win');}card.append(title,number);$('analysisSummary').append(card)}
  const percent=value=>value==null?'—':value.toFixed(1)+'%',factor=value=>value==null?'—':value.toFixed(2);
  for(const [id,records,combined] of [['coinAnalysis',data.by_symbol,false],['strategyAnalysis',data.by_symbol_strategy,true]]){
   $(id).replaceChildren();for(const record of records){const row=document.createElement('tr');row.classList.toggle('trade-loss',record.realized_pnl<0);row.classList.toggle('trade-win',record.realized_pnl>0);
    const values=combined?[record.symbol,strategyName(record.strategy),record.trades,percent(record.win_rate),money(record.realized_pnl),factor(record.profit_factor)]:[record.symbol,record.trades,record.wins+' / '+record.losses+' / '+record.breakeven,percent(record.win_rate),money(record.realized_pnl),money(record.average_pnl),factor(record.profit_factor)];
    for(const value of values){const cell=document.createElement('td');cell.textContent=value;row.append(cell)}$(id).append(row);
   }
  }
  for(const [id,records,coin] of [['sourceAnalysis',data.by_source||[],false],['coinSourceAnalysis',data.by_symbol_source||[],true]]){
   $(id).replaceChildren();for(const record of records){const row=document.createElement('tr');row.classList.toggle('trade-loss',record.realized_pnl<0);row.classList.toggle('trade-win',record.realized_pnl>0);
    const values=coin?[record.symbol,record.source,record.trades,percent(record.win_rate),money(record.realized_pnl)]:[record.source,record.trades,record.wins+' / '+record.losses+' / '+record.breakeven,percent(record.win_rate),money(record.realized_pnl),money(record.average_pnl)];
    for(const value of values){const cell=document.createElement('td');cell.textContent=value;row.append(cell)}$(id).append(row);
   }
  }
  $('sourceTimingAnalysis').replaceChildren();
  const timeBucket=bucket=>bucket?bucket.label+' · '+money(bucket.realized_pnl)+' · '+bucket.trades+' trades'+(bucket.limited_sample?' · limited sample':'')+(bucket.tied_buckets>1?' · tied':''):'No timed trades';
  for(const record of data.by_source_timing||[]){const row=document.createElement('tr');
   for(const value of [record.source,record.trades+' / '+record.included_trades+' / '+record.observed_days,timeBucket(record.hours.best),timeBucket(record.hours.worst),timeBucket(record.weekdays.best),timeBucket(record.weekdays.worst)]){const cell=document.createElement('td');cell.textContent=value;row.append(cell)}$('sourceTimingAnalysis').append(row);
  }
  $('analysisStatus').textContent=data.totals.trades?data.totals.trades+' confirmed closed trades in this selection':'No recorded closed trades in this selection.';
 }catch(e){if(request===analysisRequest){$('analysisStatus').textContent='Analysis unavailable: '+e.message;renderTiming(null);$('timingCoverage').textContent='Timing analysis unavailable for this selection.'}}
}
