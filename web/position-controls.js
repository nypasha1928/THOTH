(() => {
'use strict';
const moneyValue = n => Number(n).toLocaleString('en-US',{maximumFractionDigits:4});
let updateDefaults=null;
const option = (value,text) => {const node=document.createElement('option');node.value=value;node.textContent=text;return node;};
function modeOf(price,dollar,action='fixed') {return price&&dollar?'legacy':price?'percentage':dollar?(action==='atr'?'atr':'dollars'):'off';}
function defaults() {
    const group=document.createElement('fieldset');group.id='unifiedTrailing';
    const title=document.createElement('legend');title.textContent='Trailing T/P · defaults for new positions';group.append(title);
    const label=document.createElement('label');label.textContent='Method';
    const select=document.createElement('select');select.id='trailingMethod';
    for (const [v,t] of [['off','Off'],['percentage','Percentage'],['dollars','Fixed amount (USDT)'],['atr','ATR · Dynamic Action']])select.append(option(v,t));
    const existing=modeOf($('trailing_enabled').checked,$('coin_pnl_trailing_enabled').checked,$('coin_pnl_trailing_action')?.value??formDraft.coin_pnl_trailing_action??'fixed');
    if (existing==='legacy') select.append(option('legacy','Both · existing configuration (preserved)'));
    select.value=existing;label.append(select);group.append(label);
    const percentage=document.createElement('div');percentage.id='percentageTrailingFields';
    for (const id of ['trailing_activation_pct','trailing_distance_pct','trailingActivationBasis','trailingBasis'])percentage.append($(id).closest('label'));
    percentage.append($('trailingDescription'));
    group.append(percentage);
    const dollars=document.createElement('div');dollars.id='dollarTrailingFields';
    for (const id of ['coin_pnl_trailing_activation_dollars','coin_pnl_trailing_drop_dollars']) dollars.append($(id).closest('label'));
    group.append(dollars);
    $('trailing_enabled').closest('label').hidden=true;
    $('coin_pnl_trailing_enabled').closest('fieldset').hidden=true;
    const note=document.createElement('p');note.className='note';note.textContent='Defaults apply to new positions only. Existing positions retain their own method, values and peaks. Use Edit in Positions to review a change for one position. Percentage and ATR Dynamic Action tighten a verified exchange stop; fixed-dollar trailing is server-monitored. Fixed T/P and combined account trailing stay separate. Fees and slippage can reduce realized profit.';group.append(note);
    const actionInput=document.createElement('input');actionInput.type='hidden';actionInput.id='coin_pnl_trailing_action';actionInput.value=formDraft.coin_pnl_trailing_action??'fixed';group.append(actionInput);
    const atr=document.createElement('div');atr.id='atrTrailingFields';
    const tfLabel=document.createElement('label');tfLabel.textContent='ATR calculation timeframe';const tf=document.createElement('select');tf.id='coin_atr_timeframe';
    for(const [v,t] of [['1','1 minute'],['5','5 minutes'],['15','15 minutes'],['30','30 minutes'],['60','1 hour']])tf.append(option(v,t));
    tf.value=formDraft.coin_atr_timeframe??'1';tfLabel.append(tf);atr.append(tfLabel);
    atr.append(field('ATR period','coin_atr_period',formDraft.coin_atr_period??14,'number',{min:'2',max:'200',step:'1'}));
    atr.append(field('ATR multiplier','coin_atr_multiplier',formDraft.coin_atr_multiplier??2.5,'number',{min:'.01',max:'20',step:'.01'}));
    const atrNote=document.createElement('p');atrNote.className='note';atrNote.textContent='At the profit trigger, follow the highest/lowest observed price by ATR × multiplier. The stop only tightens and is verified on the exchange. Uses completed ATR candles; the timeframe does not change entry signals. No automatic early breakeven or $2 stage. Candle outages keep the last verified stop. Activation does not lock the trigger amount; a wide ATR can leave the stop below entry. Gaps and slippage can reduce realized profit.';atr.append(atrNote);group.append(atr);
    $('fields').prepend(group);
    const display=()=>{
        const mode=select.value;
        percentage.hidden=!['percentage','legacy'].includes(mode);dollars.hidden=!['dollars','atr','legacy'].includes(mode);atr.hidden=mode!=='atr';
        $('coin_pnl_trailing_drop_dollars').closest('label').hidden=mode==='atr';
        $('trailingDescription').hidden=percentage.hidden;
        for (const id of ['trailing_activation_pct','trailing_distance_pct','trailingActivationBasis','trailingBasis'])$(id).closest('label').hidden=percentage.hidden;
    };
    select.onchange=()=>{
        if (select.value!=='legacy') {$('trailing_enabled').checked=select.value==='percentage';$('coin_pnl_trailing_enabled').checked=['dollars','atr'].includes(select.value);actionInput.value=select.value==='atr'?'atr':'fixed';}
        if(select.value==='atr'){$('coin_pnl_trailing_activation_dollars').value='1';tf.value='1';$('coin_atr_period').value='14';$('coin_atr_multiplier').value='2.5';}
        dirty=true;renderTrailingDescription();display();syncSettingsSaveButtons();
    };
    group.addEventListener('input',()=>{renderTrailingDescription();display();});
    updateDefaults=()=>{
        const mode=modeOf($('trailing_enabled').checked,$('coin_pnl_trailing_enabled').checked,$('coin_pnl_trailing_action')?.value??formDraft.coin_pnl_trailing_action??'fixed');
        if(mode==='legacy'&&!select.querySelector('[value=legacy]'))select.append(option('legacy','Both · existing configuration (preserved)'));
        select.value=mode;display();
    };
    display();
}
$('strategyLogic').addEventListener('change',()=>{if($('coin_pnl_trailing_action'))$('coin_pnl_trailing_action').value='fixed';updateDefaults?.();});
const originalCollect=collect;
collect=function(...args){const cfg=originalCollect(...args);if($('coin_pnl_trailing_action')){cfg.coin_pnl_trailing_action=$('coin_pnl_trailing_action').value;cfg.coin_atr_timeframe=$('coin_atr_timeframe').value;cfg.coin_atr_period=Number($('coin_atr_period').value);cfg.coin_atr_multiplier=Number($('coin_atr_multiplier').value);}return cfg;};
const originalRenderSettings=renderSettings;
renderSettings=function(...args){
    // These two controls originate outside dynamic fields; retain their nodes
    // before the original form renderer replaces its generated fields.
    for(const id of ['trailingActivationBasis','trailingBasis'])if($(id)?.closest('#unifiedTrailing'))$('settingsGroup').append($(id).closest('label'));
    if($('trailingDescription')?.closest('#unifiedTrailing'))$('settingsGroup').append($('trailingDescription'));
    originalRenderSettings(...args);defaults();
};
$('settings').addEventListener('input',event=>{if(event.target.id!=='trailingMethod')updateDefaults?.();});

const dialog=document.createElement('dialog');dialog.id='positionActionDialog';
dialog.innerHTML=`<h2 id="positionActionTitle"></h2><p id="positionActionIntro"></p>
<fieldset id="positionTrailingFields"><label>Method<select id="positionMethod"><option value="off">Off</option><option value="percentage">Percentage</option><option value="dollars">Fixed amount (USDT)</option><option value="atr">ATR · Dynamic Action</option></select></label>
<div data-method="percentage"><label>Activation (%)<input id="positionActivationPct" type="number" min="0" max="10000" step="0.01"></label>
<label>Activation basis<select id="positionActivationBasis"><option value="price">Price move (%)</option><option value="margin">Initial-margin P&amp;L (%)</option></select></label>
<label>Pullback distance (%)<input id="positionDistancePct" type="number" min="0.001" max="99.999" step="0.001"></label>
<label>Distance basis<select id="positionDistanceBasis"><option value="price">Best price (%)</option><option value="margin">Initial margin (%)</option></select></label></div>
<div data-method="dollars atr"><label>Activate at profit (USDT)<input id="positionActivationDollars" type="number" min="0.001" max="1000000" step="0.001"></label>
<label>Drop from peak profit (USDT)<input id="positionDropDollars" type="number" min="0.001" max="1000000" step="0.001"></label></div><div data-method="atr"><label>ATR calculation timeframe<select id="positionAtrTimeframe"><option value="1">1 minute</option><option value="5">5 minutes</option><option value="15">15 minutes</option><option value="30">30 minutes</option><option value="60">1 hour</option></select></label><label>ATR period<input id="positionAtrPeriod" type="number" min="2" max="200" step="1"></label><label>ATR multiplier<input id="positionAtrMultiplier" type="number" min="0.01" max="20" step="0.01"></label></div></fieldset>
<p id="positionActionReview" class="note"></p><p id="positionActionError" role="status"></p>
<button id="positionActionSubmit" type="button" class="primary">Review change</button> <button id="positionActionCancel" type="button">Cancel</button>`;
document.body.append(dialog);
let action=null;
function showFields() {
    for(const panel of dialog.querySelectorAll('[data-method]'))panel.hidden=!panel.dataset.method.split(' ').includes($('positionMethod').value);
    $('positionDropDollars').closest('label').hidden=$('positionMethod').value==='atr';
}
$('positionMethod').onchange=()=>{if($('positionMethod').value==='atr'){$('positionActivationDollars').value='1';$('positionAtrTimeframe').value='1';$('positionAtrPeriod').value='14';$('positionAtrMultiplier').value='2.5';}showFields();$('positionActionReview').textContent='';$('positionActionSubmit').textContent='Review change';if(action)action.reviewed=null;};
dialog.addEventListener('input',()=>{if(action){action.reviewed=null;$('positionActionSubmit').textContent='Review change';$('positionActionReview').textContent='';}});
$('positionActionCancel').onclick=()=>dialog.close();
function openAction(p,type) {
    action={position:p,type,reviewed:null};$('positionActionError').textContent='';$('positionActionReview').textContent='';
    $('positionActionTitle').textContent=(type==='close'?'Close position · ':'Trailing T/P · ')+p.symbol;
    $('positionActionIntro').textContent=type==='close'?`Close only this ${p.side} ${p.symbol} position with a reduce-only market order. Other positions are not selected. New-entry permissions remain unchanged.`:'Change this position only. A new trailing cycle starts; its existing verified Bybit stop is retained, even when selecting Off. Defaults and other positions stay unchanged.';
    $('positionTrailingFields').hidden=type==='close';$('positionActionSubmit').textContent=type==='close'?'Close this position':'Review change';
    if(type==='trailing') {
        $('positionMethod').querySelector('[value=legacy]')?.remove();
        const price=p.trailing||{},dollar=p.dollar_trailing||{};
        const method=modeOf(price.enabled,dollar.enabled,dollar.action);
        if(method==='legacy')$('positionMethod').append(option('legacy','Both active · select a method to change'));
        $('positionMethod').value=method;
        for(const [id,value] of Object.entries({positionActivationPct:price.activation_pct??10,positionDistancePct:price.distance_pct??1,positionActivationBasis:price.activation_basis??'price',positionDistanceBasis:price.distance_basis??'price',positionActivationDollars:dollar.activation??2,positionDropDollars:dollar.drop??.1,positionAtrTimeframe:dollar.atr_timeframe??'1',positionAtrPeriod:dollar.atr_period??14,positionAtrMultiplier:dollar.atr_multiplier??2.5}))$(id).value=value;
        showFields();
    }
    dialog.showModal();
}
function editPayload(p) {
    const method=$('positionMethod').value;
    if(method==='legacy')throw Error('Choose Percentage, Dollar amount or Off before reviewing.');
    const payload={position_id:p.position_id,revision:p.trailing_revision??0,method};
    const fields=method==='percentage'?{activation_pct:'positionActivationPct',distance_pct:'positionDistancePct'}:method==='dollars'?{activation_dollars:'positionActivationDollars',drop_dollars:'positionDropDollars'}:method==='atr'?{activation_dollars:'positionActivationDollars',atr_period:'positionAtrPeriod',atr_multiplier:'positionAtrMultiplier'}:{};
    for(const [key,id] of Object.entries(fields)) {
        const input=$(id);
        if(!input.checkValidity()||input.value==='')throw Error('Enter valid activation and pullback values.');
        payload[key]=Number(input.value);
    }
    if(method==='percentage'){payload.activation_basis=$('positionActivationBasis').value;payload.distance_basis=$('positionDistanceBasis').value;}
    if(method==='atr')payload.atr_timeframe=$('positionAtrTimeframe').value;
    return payload;
}

$('positionActionSubmit').onclick=async()=>{
    const button=$('positionActionSubmit');
    try {
        if(!action)return;
        const {position:p,type}=action;
        if(type==='trailing'&&!action.reviewed) {
            action.reviewed=editPayload(p);const v=action.reviewed;
            const summary=v.method==='atr'?`ATR Dynamic Action: activate at +${v.activation_dollars} USDT, ATR${v.atr_period} × ${v.atr_multiplier} on ${v.atr_timeframe}m completed candles`:v.method==='off'?'Trailing off':v.method==='dollars'?`Dollar trailing: activate at +${v.activation_dollars} USDT, pullback ${v.drop_dollars} USDT`:`Percentage trailing: activate ${v.activation_pct}% (${v.activation_basis==='price'?'price move':'initial-margin P&L'}), pullback ${v.distance_pct}% (${v.distance_basis==='price'?'best price':'initial margin'})`;
            $('positionActionReview').textContent=p.symbol+' · '+summary+'. Existing exchange stop retained. Reset this position’s trailing cycle only.';
            button.textContent='Apply to this position';return;
        }
        button.disabled=true;$('positionActionError').textContent='Submitting; exchange confirmation may follow in Activity…';
        const response=await api('live/positions/'+encodeURIComponent(p.symbol)+(type==='close'?'/close':'/trailing'),type==='close'?'POST':'PUT',type==='close'?{position_id:p.position_id}:action.reviewed);
        updateAccount(response);render();dialog.close();
        $('positionNote').textContent=type==='close'?p.symbol+': close requested. Watch Activity for confirmed settlement.':p.symbol+': Trailing T/P updated; existing exchange stop retained.';
    }catch(error){$('positionActionError').textContent=error.message;}finally{button.disabled=false;}
};
function enhanceRow(row,p) {
    const price=p.trailing||{},dollar=p.dollar_trailing||{},state=p.coin_pnl_trailing||{};
    const cell=row.children[7];cell.replaceChildren();
    const method=modeOf(price.enabled,dollar.enabled,dollar.action);
    const label=document.createElement('strong');label.textContent=({legacy:'Both · retained existing setup',percentage:'Percentage',dollars:'Fixed amount',atr:'ATR · Dynamic Action',off:'Off'})[method];cell.append(label);
    const add=text=>{const line=document.createElement('div');line.textContent=text;cell.append(line);};
    if(price.enabled)add(`Activate ${moneyValue(price.activation_pct)}% (${price.activation_basis==='price'?'price':'margin'}); pullback ${moneyValue(price.distance_pct)}% (${price.distance_basis==='price'?'price':'margin'}) · ${price.active?'active':'waiting'}`);
    if(dollar.enabled){
        const isATR=dollar.action==='atr';
        add(`Activate +${moneyValue(dollar.activation)} USDT${isATR?`; ATR${dollar.atr_period} × ${dollar.atr_multiplier} · ${dollar.atr_timeframe}m`:`; drop ${moneyValue(dollar.drop)} USDT`} · ${state.triggered?'closing':state.active?'active':'waiting'}`);
        if(isATR){if(state.stop_price)add('ATR stop price '+marketPrice(state.stop_price));if(state.distance_dollars)add('ATR distance '+moneyValue(state.distance_dollars)+' USDT · '+moneyValue(state.distance_pct)+'%');if(state.status==='waiting_data')add(state.data_error||'ATR data unavailable; existing stop retained');}
        const number=value=>value===null||value===undefined||value===''?NaN:Number(value);
        const current=number(state.current),peak=number(state.peak),floor=number(state.threshold);
        const trigger=number(dollar.activation),drop=isATR?(Number.isFinite(peak)&&Number.isFinite(floor)?Math.max(0,peak-floor):NaN):number(dollar.drop);
        const meter=document.createElement('progress');meter.className='coin-trailing-meter';meter.max=100;
        meter.style.width='100%';meter.style.minWidth='110px';meter.style.accentColor='#c5f47a';
        if(state.active||state.triggered){
            if(Number.isFinite(peak))add('Peak +'+moneyValue(peak)+' USDT');
            if(Number.isFinite(floor))add('Close floor '+moneyValue(floor)+' USDT');
            meter.setAttribute('aria-label','Per-coin trailing giveback used');
            if(state.triggered)meter.value=100;
            else if(Number.isFinite(current)&&Number.isFinite(peak)&&drop>0)meter.value=Math.max(0,Math.min(100,100*(peak-current)/drop));
            const note=document.createElement('div');note.className='coin-trailing-meter-note';
            note.textContent=state.triggered?'Close requested · awaiting settlement':Number.isFinite(current)&&Number.isFinite(peak)?'Giveback '+moneyValue(Math.max(0,peak-current))+' / '+moneyValue(drop)+' USDT':'Active · awaiting server sample';
            cell.append(meter,note);
        }else{
            meter.setAttribute('aria-label','Per-coin trailing activation progress');
            if(Number.isFinite(current)&&trigger>0)meter.value=Math.max(0,Math.min(100,100*current/trigger));
            cell.append(meter);
        }
    }
    if(!price.enabled&&price.stop)add((method==='atr'?'Verified exchange stop ':'Existing exchange stop retained at ')+marketPrice(price.stop));
    if(p.coin_breakeven?.active)add('Breakeven floor '+moneyValue(p.coin_breakeven.action)+' USDT');
    const edit=document.createElement('button');edit.type='button';edit.textContent='Edit';edit.disabled=!p.position_id||p.close_pending||!lv.management;
    edit.onclick=event=>{event.stopPropagation();openAction(p,'trailing');};cell.append(edit);cell.onclick=event=>event.stopPropagation();
    row.children[8].remove();
    const actions=document.createElement('td'),close=document.createElement('button');close.type='button';close.className='red';close.textContent=p.close_pending?'Closing…':'Close position';close.disabled=!p.position_id||p.close_pending||!lv.management;
    close.onclick=event=>{event.stopPropagation();openAction(p,'close');};actions.append(close);actions.onclick=event=>event.stopPropagation();row.append(actions);
}
const header=$('positions').closest('table').querySelector('thead tr');header.children[6].textContent='Fixed T/P';header.children[7].textContent='Trailing T/P';header.children[8].remove();const actions=document.createElement('th');actions.textContent='Actions';header.append(actions);
window.THOTHPositionControls={enhanceRow};
})();
