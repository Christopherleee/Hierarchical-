'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path'), fs = require('node:fs'), vm=require('node:vm');
const web = p=>path.resolve(__dirname,'../web',p);
const read = p=>fs.readFileSync(web(p),'utf8');
const lux = require(web('logic.js'));
const {plans,deposit} = JSON.parse(read('catalog.json'));
test('catalog embedded unchanged',()=>{
  const bag={window:{}};
  vm.runInNewContext(read('catalog.js'),bag);
  assert.equal(JSON.stringify(bag.window.LUX_CATALOG),JSON.stringify(JSON.parse(read('catalog.json'))));
});
test('four quoted tiers and annual bills',()=>{
  assert.equal(deposit,500);
  assert.deepEqual(Object.values(plans).map(p=>[p.setup,p.month,p.annual,lux.quote(p,'annual',500).upfront]),
    [[499,299,249,2988],[1500,499,416,4992],[2500,999,832,9984],[3500,1499,1249,14988]]);
});
test('no lost deposit dollar and no negative setup',()=>{
  for(const p of Object.values(plans)){
    const q=lux.quote(p,'monthly',500);
    assert.equal(500+q.setupDue-q.credit,p.setup);
    assert(q.setupDue>=0);
  }
  assert.equal(lux.quote(plans.voice,'monthly',500).credit,1);
});
test('bundle comparisons depend on billing cadence',()=>{
  const rows=Object.values(plans);
  for(const [k,expected] of [['setup',999],['month',298],['annual',248]]){
    assert.equal(rows.slice(0,3).reduce((a,b)=>a+b[k],0)-plans.bundle[k],expected);
  }
});
test('first year uses 52 weeks and one setup',()=>{
  const r=lux.estimate(plans.voice,'monthly',500,10,120,10);
  assert.equal(r.annual,2153);assert.equal(r.monthly,221);assert.equal(r.breakEven,3);
});
test('zero and invalid scenarios',()=>{
  const r=lux.estimate(plans.voice,'annual',500,5,0,0);
  assert.equal(r.annual,-3487);assert.equal(r.breakEven,null);
  for(const v of [-1,NaN,Infinity,1.3,10001])assert.equal(lux.estimate(plans.voice,'monthly',500,v,10,2),null);
});
test('booking refuses occupied, duplicate and invalid times',()=>{
  const used=new Set([0]);
  assert(!lux.book(used,0).ok);assert(lux.book(used,1).ok);assert(!lux.book(used,1).ok);
  assert(!lux.book(used,4).ok);assert(!lux.book(used,'2').ok);
});
test('financial example requires sample manager role',()=>{
  assert(!lux.ask('employee',1).join(' ').includes('480,000'));
  assert(!lux.ask('unknown',1).join(' ').includes('480,000'));
  assert(lux.ask('manager',1).join(' ').includes('480,000'));
  assert.equal(lux.ask('manager',2)[1],'Held for review');
});
test('requests for refunds are referred to humans',()=>assert.match(lux.tickets[1][2],/No money moved/));
test('sample page references existing assets, unique nodes and real anchors',()=>{
  const s=read('index.html');
  const ids=[...s.matchAll(/\sid="([^"]+)"/g)].map(m=>m[1]);
  assert.equal(ids.length,new Set(ids).size);
  for(const [,path] of s.matchAll(/(?:href|src)="([^"]+)"/g)){
    assert(path.startsWith('#')?ids.includes(path.slice(1)):fs.existsSync(web(path)),path);
  }
  for(const [,id] of read('site.js').matchAll(/\$\('([^']+)'\)/g))assert(ids.includes(id),id);
  assert(!/\bfetch\(|localStorage|innerHTML|sendBeacon|XMLHttpRequest/.test(read('site.js')));
  assert.equal((read('style.css').match(/{/g)||[]).length,(read('style.css').match(/}/g)||[]).length);
});
// Lightweight event harness checks the app's own bindings without a browser.
class Element {
  constructor(){this.children=[];this.dataset={};this.style={};this.value='';this.events={};this.classList={toggle(){},remove(){}};}
  setAttribute(k,v){this[k]=v;}
  append(...args){this.children.push(...args);}
  replaceChildren(){this.children=[];}
  addEventListener(event,f){this.events[event]=f;}
  get valueAsNumber(){return Number(this.value);}
  showModal(){this.open=true;}
  close(){this.open=false;}
}
function loadPage(){
  const markup=read('index.html'), els={}, document={
    getElementById:id=>els[id],addEventListener(){},createElement:()=>new Element(),
    querySelectorAll:selector=>groups[selector]||[]
  };
  const groups={};
  for(const [,id] of markup.matchAll(/\sid="([^"]+)"/g))els[id]=new Element();
  for(const [,name,val] of markup.matchAll(/data-(cycle|demo)="([^"]+)"/g)){
    const e=new Element();e.dataset[name]=val;
    (groups['[data-'+name+']']??=[]).push(e);
  }
  const context=vm.createContext({window:{},document,location:{},console});
  for(const f of ['catalog.js','logic.js','site.js'])vm.runInContext(read(f),context);
  return {els,groups};
}
test('pricing state updates the pilot brief and calculator together',()=>{
  const {els,groups}=loadPage();
  assert.equal(els.year.textContent,'$2,153');
  assert.equal(els.cards.children.length,3);
  groups['[data-cycle]'][1].onclick();
  els.plan.onchange({target:{value:'support'}});
  assert.equal(els['calc-plan'].value,'support');
  assert.equal(els.period.value,'annual');
  assert.match(els.quote.textContent,/4,992/);
});
test('rendered demo supports booking then conflict, escalation and role changes',()=>{
  const {els,groups}=loadPage();const input=els['sample-input'];
  input.children[1].events.click();assert.match(els.result.textContent,/confirmed/);
  input.children[0].children[1].events.click();
  input.children[1].events.click();assert.match(els.result.textContent,/conflict/);
  groups['[data-demo]'][1].onclick();input.children[0].children[1].events.click();
  assert.match(els.result.textContent,/approval/);
  groups['[data-demo]'][2].onclick();input.children[1].children[1].events.click();
  assert.match(els.result.textContent,/Restricted/);
  input.children[0].children[1].events.click();input.children[1].children[1].events.click();
  assert.match(els.result.textContent,/Q3 finance/);
});
test('brief places untrusted strings in text and requires user action to export',()=>{
  const {els}=loadPage();els.company.value='<test company>';els.email.value='demo';els.metric.value='5 completed jobs';
  els.brief.onsubmit({preventDefault(){}});
  assert(els.dialog.open);assert.match(els.modal.children[1].textContent,/<test company>/);
  assert.equal(els.modal.children[3].children[2].href.startsWith('mailto:?'),true);
});
