const fs=require('fs'),assert=require('assert'),vm=require('vm');
const {JSDOM}=require('jsdom');
const source=fs.readFileSync('/review/web/chart.js','utf8');
new vm.Script(source,{filename:'chart.js'});
const dom=new JSDOM('<canvas id="chart"></canvas><button id="outside">Outside</button>',
 {runScripts:'outside-only'});
const w=dom.window,d=w.document,canvas=d.getElementById('chart');
w.$=id=>d.getElementById(id);
w.chartRows=[{}];w.chartGeometry={W:100,R:80};
w.chartPriceZoom=1;
let draws=0,pointers=0,checks=0;
w.draw=()=>draws++;
canvas.getBoundingClientRect=()=>({left:0,top:0,width:100,height:100});
canvas.hasPointerCapture=()=>false;
canvas.addEventListener('pointerdown',()=>pointers++);
const start=source.indexOf("$('chart').addEventListener('wheel'");
const tail=source.slice(start).match(/passive\s*:\s*false\s*\}\s*\);/);
assert(start>=0&&tail);
const wheel=source.slice(start,start+tail.index+tail[0].length);
const marker=source.indexOf('// Click-to-interact focus for the chart surface.');
assert(marker>=0);
w.eval('let chartInteractionEnabled=false;\n'+wheel+'\n'+source.slice(marker));
function check(value,message){assert.ok(value,message);checks++}
function scroll(){
 const event=new w.WheelEvent('wheel',{deltaY:-120,clientX:99,bubbles:true,cancelable:true});
 canvas.dispatchEvent(event);return event;
}
function pointer(target,type){
 const event=new w.Event('pointerdown',{bubbles:true,cancelable:true});
 Object.defineProperties(event,{pointerType:{value:type},button:{value:0},pointerId:{value:1}});
 target.dispatchEvent(event);return event;
}
check(!scroll().defaultPrevented,'Page scrolling stays available before chart activation');
check(draws===0,'Inactive wheel does not zoom');
const touch=pointer(canvas,'touch');
check(pointers===0,'Inactive touch does not start native chart dragging');
check(!touch.defaultPrevented,'Inactive touch retains browser default behavior');
canvas.click();
check(scroll().defaultPrevented,'Click enables native chart wheel handling');
check(draws===1&&w.chartPriceZoom<1,'Native chart zoom executes after activation');
pointer(d.getElementById('outside'),'mouse');
check(!scroll().defaultPrevented,'Outside click releases chart interaction');
pointer(canvas,'mouse');
check(pointers===1,'Intentional mouse press reaches native chart handler');
check(scroll().defaultPrevented,'Intentional mouse press activates chart');
canvas.hasPointerCapture=()=>true;
canvas.dispatchEvent(new w.Event('pointerleave'));
check(scroll().defaultPrevented,'Captured dragging retains activation');
canvas.hasPointerCapture=()=>false;
canvas.dispatchEvent(new w.Event('pointerleave'));
check(!scroll().defaultPrevented,'Leaving chart releases interaction');
canvas.click();
d.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
check(!scroll().defaultPrevented,'Escape releases interaction');
canvas.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}));
check(scroll().defaultPrevented,'Keyboard can activate chart');
w.dispatchEvent(new w.Event('scroll'));
check(!scroll().defaultPrevented,'Page scrolling releases chart interaction');
canvas.click();
w.dispatchEvent(new w.Event('blur'));
check(!scroll().defaultPrevented,'Window blur releases interaction');
console.log('PASS: '+checks+' chart interaction checks; no account requests');
dom.window.close();
