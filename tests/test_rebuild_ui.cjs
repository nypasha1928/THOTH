const fs=require('fs'),assert=require('assert');
const {JSDOM}=require('jsdom');
const root='/review/web/';
const dom=new JSDOM(fs.readFileSync(root+'index.html','utf8'),
  {url:'http://localhost/',runScripts:'outside-only'});
const w=dom.window,d=w.document;
w.structuredClone=structuredClone;
w.fetch=()=>{throw Error('Network calls forbidden in UI tests')};
const errors=[];
w.addEventListener('error',e=>{errors.push(String(e.error||e.message));e.preventDefault()});
let checks=0;
function check(condition,message){assert.ok(condition,message);checks++}
const styles=()=>[...d.querySelectorAll('style,link[rel="stylesheet"]')]
  .map(e=>e.outerHTML).join('\n');
const originalStyles=styles();
const app=fs.readFileSync(root+'app.js','utf8');
const start=app.indexOf('function field('),end=app.indexOf('\nfunction ',start+1);
check(start>=0&&end>start,'Native field helper found');
w.eval(app.slice(start,end));
check(d.getElementById('strategyLogic'),'Existing strategy selector found');
const area=d.createElement('div');d.body.append(area);
w.formDraft={
 strategy:'combined_ob1h_sma50200_30m',timeframe:'60',
 symbols:['BTCUSDT'],saved_symbol_lists:{manual:['BTCUSDT']},active_symbol_list:'manual',
 position_value:50,max_positions:10,stop_dollars:.5,
 coin_pnl_trailing_activation_dollars:2,coin_pnl_trailing_drop_dollars:.1,
 pnl_trailing_drop_dollars:.1,entry_profile:{schedule_enabled:true}};
w.dirty=false;
w.savedSettings=structuredClone(w.formDraft);
w.current=()=>({settings:w.savedSettings});
const bridgeStart=app.indexOf('let settingsDraftOverride=null;');
const bridgeEnd=app.indexOf('function renderSettings(){',bridgeStart);
check(bridgeStart>=0&&bridgeEnd>bridgeStart,'Native draft rendering bridge exists');
const sourceExpression=app.slice(bridgeEnd).match(/const c=([^;]+);/)[1];
w.eval(app.slice(bridgeStart,bridgeEnd)+
 '\nwindow.__readDraftSource=()=>('+sourceExpression+');');
const numeric=['position_value','max_positions','stop_dollars',
 'coin_pnl_trailing_activation_dollars','coin_pnl_trailing_drop_dollars',
 'pnl_trailing_drop_dollars'];
w.collect=function(){
 const cfg=structuredClone(w.formDraft);
 cfg.strategy=d.getElementById('strategyLogic').value;
 for(const name of numeric){
  const element=d.getElementById(name);if(element)cfg[name]=Number(element.value);
 }
 cfg.saved_symbol_lists[cfg.active_symbol_list]=[...cfg.symbols];
 return cfg;
};
w.renderStrategyDescription=function(){};
w.syncSettingsSaveButtons=function(){w.collect()};
w.renderSettings=function(){
 const source=w.__readDraftSource();
 w.formDraft=structuredClone(source);
 w.dirty=false;
 area.replaceChildren();
 let tf=d.getElementById('strategyTf');
 if(!tf){const label=w.field('Signal timeframe','strategyTf',w.formDraft.timeframe);
   area.append(label);tf=label.querySelector('input')}
 tf.value=w.formDraft.timeframe;
 d.getElementById('strategyLogic').value=w.formDraft.strategy;
 for(const name of numeric){
  const label=w.field(name,name,w.formDraft[name]??0);
  label.querySelector('input').addEventListener('input',()=>{
   w.formDraft[name]=Number(label.querySelector('input').value)});
  area.append(label);
 }
};
w.renderPnLTrailingStatus=function(){};
w.renderSettings();
for(const name of ['combined-exit-controls.js','rebuild-presets-data.js','rebuild-presets.js'])
 w.eval(fs.readFileSync(root+name,'utf8'));
const id=name=>d.getElementById(name);
function edit(name,value){
 const e=id(name);check(e,'Control exists: '+name);
 if(e.type==='checkbox')e.checked=value;else e.value=String(value);
 e.dispatchEvent(new w.Event('input',{bubbles:true}));
 e.dispatchEvent(new w.Event('change',{bubbles:true}));
}
async function choose(strategy){
 const select=id('strategyLogic');select.value=strategy;
 select.dispatchEvent(new w.Event('change',{bubbles:true}));
 await new Promise(resolve=>setTimeout(resolve,0));
 check(errors.length===0,errors.join('\n'));
 check(w.collect().strategy===strategy,'Strategy selected');
}
(async()=>{
 w.renderSettings();
 check(id('pnl_trailing_close_scope').options.length===3,'Three basket choices');
 await choose('ob_strength_72h_50');
 let c=w.collect();
 check(w.formDraft.strategy==='ob_strength_72h_50','Draft strategy survives rendering');
 check(w.savedSettings.strategy==='combined_ob1h_sma50200_30m','Saved account settings remain unchanged');
 check(c.position_value===100&&c.max_positions===50&&c.stop_dollars===.5,'OB defaults');
 check(c.symbols.length===50&&!c.combined_sma_entries_enabled,'OB-only and fifty coins');
 check(c.coin_pnl_trailing_activation_dollars===2&&c.coin_pnl_trailing_drop_dollars===.1,'OB trailing');
 edit('position_value',75);edit('stop_dollars',.75);
 c=w.collect();check(c.position_value===75&&c.stop_dollars===.75,'Risk edits collected');
 w.formDraft.symbols=['BTCUSDT','ETHUSDT'];
 edit('pnl_trailing_close_scope','profitable');
 check(!id('pnl_trailing_fee_bps').closest('label').hidden,'Profit cost controls visible');
 edit('pnl_trailing_fee_bps',10);
 check(w.collect().pnl_trailing_fee_bps===10,'Fee estimate editable');
 edit('pnl_trailing_close_scope','gain_threshold');
 check(!id('pnl_trailing_min_gain_percent').closest('label').hidden,'Gain threshold visible');
 edit('pnl_trailing_min_gain_percent',65);
 check(w.collect().pnl_trailing_min_gain_percent===65,'Gain threshold editable');
 check(w.collect().symbols.length===2,'Edited coin selection retained');
 await choose('macd_daily_open_thursday');
 c=w.collect();
 check(c.position_value===50&&c.max_positions===10,'MACD risk defaults');
 check(c.macd_fast===12&&c.macd_slow===26&&c.macd_signal===9,'MACD periods');
 edit('macd_fast',8);edit('macd_slow',21);edit('macd_signal',5);
 edit('macd_daily_open_filter',false);edit('rebuild_macd_schedule_enabled',false);
 c=w.collect();
 check(c.macd_fast===8&&c.macd_slow===21&&c.macd_signal===5,'Edited MACD periods collected');
 check(!c.macd_daily_open_filter&&!c.entry_profile.schedule_enabled,'Filter switches collected');
 id('rebuildRestoreDefaults').click();
 c=w.collect();
 check(c.macd_fast===12&&c.macd_daily_open_filter&&c.entry_profile.schedule_enabled,'Restore defaults');
 for(let i=0;i<3;i++)w.renderSettingsDraft(w.collect());
 check(d.querySelectorAll('#macd_fast').length===1,'No duplicated period controls');
 check(d.querySelectorAll('#pnl_trailing_close_scope').length===1,'No duplicated basket controls');
 await choose('ob_strength_72h_50');
 check(!id('macd_fast'),'MACD controls removed for OB profile');
 check(styles()===originalStyles,'Stylesheets and colors unchanged');
 check(errors.length===0,errors.join('\n'));

 const beforeStandalone={
   ...w.collect(),symbols:['ETHUSDT'],
   position_value:75,max_positions:8,stop_dollars:.75,
   coin_pnl_trailing_activation_dollars:1.5,
   coin_pnl_trailing_drop_dollars:.2
 };
 w.renderSettingsDraft(beforeStandalone);
 await choose('ob_strength_1h_standalone');
 c=w.collect();
 check(c.strategy==='ob_strength_1h_standalone','Standalone profile selected');
 check(c.position_value===75&&c.max_positions===8&&c.stop_dollars===.75,
       'Standalone selection preserves edited risk values');
 check(c.coin_pnl_trailing_activation_dollars===1.5&&c.coin_pnl_trailing_drop_dollars===.2,
       'Standalone selection preserves edited trailing');
 check(JSON.stringify(c.symbols)===JSON.stringify(['ETHUSDT']),
       'Standalone selection preserves chosen coins');
 check(!c.combined_ob_entries_enabled&&!c.combined_sma_entries_enabled,
       'Standalone selection has no combined entry dependency');
 check(!c.ob_volatility_filter_enabled&&!c.ob_volatility_schedule_enabled,
       'Standalone selection has no volatility permission');
 const visibleStandalone=[...id('strategyLogic').options].filter(
   o=>o.value==='ob_strength_1h_standalone'&&!o.hidden&&!o.disabled);
 check(visibleStandalone.length===1&&visibleStandalone[0].textContent==='OB Strength 1h',
       'One replacement with exact displayed name');
 check(![...id('strategyLogic').options].some(
   o=>o.value==='ob_strength_1h_60h'&&!o.hidden&&!o.disabled),
       'Retired profile unavailable for new selection');
 check(styles()===originalStyles,'Standalone selection leaves colors unchanged');
console.log('PASS: '+checks+' UI control checks; no account requests');
 dom.window.close();
})().catch(error=>{console.error(error.stack);dom.window.close();process.exitCode=1});
