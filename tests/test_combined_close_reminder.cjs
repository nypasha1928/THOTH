
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {JSDOM}=require('jsdom');
const source=fs.readFileSync('/review/web/combined-exit-controls.js','utf8');
new vm.Script(source);
const marker='// Saved account settings, independent of unsaved settings-form edits.';
assert.equal(source.split(marker).length,2);
const dom=new JSDOM('<div id="pnlTrailingStatus"></div>',{runScripts:'outside-only'});
const w=dom.window;
w.renderPnLTrailingStatus=function(){
  w.document.getElementById('pnlTrailingStatus').innerHTML=
    '<p>Combined Open LIVE P&L · waiting for activation</p>';
};
w.formDraft={pnl_trailing_close_scope:'profitable'};
w.eval(source.slice(source.indexOf(marker)));
const panel=w.document.getElementById('pnlTrailingStatus');
let checks=0;
function render(settings,expected){
  w.renderPnLTrailingStatus({},settings);
  const reminders=panel.querySelectorAll('[data-combined-close-reminder]');
  assert.equal(reminders.length,1); checks++;
  assert.equal(reminders[0].textContent,expected); checks++;
  assert.equal(panel.lastElementChild,reminders[0]); checks++;
}
render({pnl_trailing_close_scope:'all'},
       'Positions to close: all positions.');
render({pnl_trailing_close_scope:'profitable'},
       'Positions to close: positive positions only.');
render({pnl_trailing_close_scope:'gain_threshold',pnl_trailing_min_gain_percent:50},
       'Positions to close: price gain greater than 50% only. Positions at or below 50% remain open.');
render({pnl_trailing_close_scope:'gain_threshold',pnl_trailing_min_gain_percent:25},
       'Positions to close: price gain greater than 25% only. Positions at or below 25% remain open.');
render({},'Positions to close: all positions.');
console.log('PASS: '+checks+' saved-choice reminder checks; no account requests.');
dom.window.close();
