(() => {
'use strict';
const base=renderSettings;
renderSettings=function(...args){
 const result=base(...args);
 let panel=$('strategyHandover');
 if(!panel){
  panel=document.createElement('fieldset');panel.id='strategyHandover';
  const legend=document.createElement('legend');legend.textContent='Strategy change · existing positions';
  const label=document.createElement('label'),input=document.createElement('input');
  input.type='checkbox';input.id='retainOpenPositions';
  input.oninput=()=>{formDraft.retain_open_positions=input.checked;dirty=true;};
  label.append(input,' Keep open positions on their original strategy');
  const note=document.createElement('p');note.className='note';
  note.textContent='Pause new entries before saving. Existing positions retain their original signal exits, stops, take profit and trailing. The selected strategy applies to new entries. A coin already held waits until flat. Account/basket risk controls remain shared and are preserved during the switch. Pending orders must settle and stops must be verified.';
  const status=document.createElement('p');status.id='retainedExitStatus';status.className='note';status.setAttribute('role','status');
  panel.append(legend,label,note,status);$('strategyLogic').closest('label').after(panel);
 }
 $('retainOpenPositions').checked=!!formDraft.retain_open_positions;
 $('retainOpenPositions').disabled=symbolsLocked();
 return result;
};
const originalRender=render;
render=function(...args){
 const result=originalRender(...args);
 const groups=lv?.retained_strategies||[],status=$('retainedExitStatus');
 if(status)status.textContent=groups.length?'Original-strategy exit monitoring: '+groups.map(g=>g.strategy+' · '+(g.health?.status||'pending')).join('; '):'No retained strategy positions.';
 for(const row of $('positions').querySelectorAll('tr')){
  const p=lv?.positions?.find(p=>row.cells[0]?.textContent.trim().startsWith(p.symbol));
  if(!p?.retained||row.querySelector('.retained-strategy'))continue;
  const note=document.createElement('small');note.className='retained-strategy';note.style.display='block';
  note.textContent='Original exit strategy retained';note.title=p.management_strategy||p.strategy||'';
  row.cells[0].append(note);
 }
 return result;
};
})();
