// Manual daily budget reset only: paused entries, flat and settled account.
(()=>{
 const budget=document.getElementById('dailyBudget');if(!budget)return;
 const card=budget.closest('section');
 const button=document.createElement('button');button.id='resetDailyAllowance';button.type='button';button.textContent='Reset daily allowance';
 const note=document.createElement('p');note.className='note';note.setAttribute('role','status');
 note.textContent='Reset requires paused entries and all positions/orders settled. Automatic reset remains at 00:00 UTC.';
 const dialog=document.createElement('dialog');dialog.setAttribute('aria-label','Reset daily allowance');
 const heading=document.createElement('h2');heading.textContent='Reset daily allowance?';
 const detail=document.createElement('p'),warning=document.createElement('p');warning.className='note';
 warning.textContent='This grants a fresh loss allowance from current equity. Previous losses and trade history remain. New entries stay paused.';
 const confirm=document.createElement('button');confirm.type='button';confirm.className='primary';confirm.textContent='Confirm reset';
 const cancel=document.createElement('button');cancel.type='button';cancel.textContent='Cancel';
 dialog.append(heading,detail,warning,confirm,cancel);card.append(button,note,dialog);
 const legacy=document.getElementById('baseline');if(legacy)legacy.hidden=true;
 let pending=false,review=null;
 async function request(path,data){const r=await fetch('/api/live/daily-allowance/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const value=await r.json();if(!r.ok)throw Error(typeof value.detail==='string'?value.detail:'Daily reset unavailable');return value}
 const amount=n=>Number(n).toFixed(2)+' USDT';
 button.onclick=async()=>{if(pending)return;pending=true;button.disabled=true;
  try{review=await request('preview',{});detail.textContent='New baseline: '+amount(review.current_equity)+' · Daily limit: '+review.daily_loss_pct+'% · New allowance: '+amount(review.new_allowance)+'.';confirm.disabled=false;dialog.showModal()}
  catch(e){note.textContent=e.message}finally{pending=false;refresh()}};
 cancel.onclick=()=>{review=null;dialog.close()};
 confirm.onclick=async()=>{if(pending||!review)return;pending=true;confirm.disabled=true;
  try{const state=await request('reset',{token:review.token});if(typeof updateAccount==='function')updateAccount(state);if(typeof render==='function')render();note.textContent='Daily allowance reset. Entries remain paused; automatic UTC rollover is unchanged.';review=null;dialog.close()}
  catch(e){note.textContent='Reset not confirmed: '+e.message+' Refresh account state before trying again.';dialog.close()}
  finally{pending=false;refresh()}};
 function refresh(){const state=typeof lv==='undefined'?null:lv;button.disabled=pending||!state||state.entries||!state.management||Boolean(state.positions?.length)||state.closing;}
 refresh();setInterval(refresh,1000);
})();
