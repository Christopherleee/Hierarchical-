'use strict';
(() => {
  const $=id=>document.getElementById(id), all=sel=>Array.from(document.querySelectorAll(sel));
  const {plans,deposit,version}=window.LUX_CATALOG;
  const cash=n=>n.toLocaleString('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0});
  const state={plan:'voice',cycle:'monthly',demo:'voice',role:'employee',used:new Set([0]),pick:1};
  const audio=$('sample'), dialog=$('dialog');
  const say=(id,value)=>{$(id).textContent=value;};
  function add(node,tag,txt,cls='') {
    const el=document.createElement(tag); el.className=cls; el.textContent=txt; node.append(el); return el;
  }
  function button(node,label,fn,cls='slot') {
    const el=add(node,'button',label,cls);el.type='button';el.addEventListener('click',fn);return el;
  }
  function open(title) {
    const box=$('modal'); box.replaceChildren();add(box,'h3',title);
    if (!dialog.open) dialog.showModal();
    return box;
  }
  $('close').onclick=()=>dialog.close();
  $('priv-btn').onclick=()=>{
    const box=open('Your information');
    add(box,'p','The sample call uses synthetic voices. The practice desk uses fictional examples. Neither uses your microphone or connects to your calendar.');
    add(box,'p','This preview builds your brief on this device. It does not send your entries to Lux, analytics services or AI models. Opening an email draft transfers the brief to your email app. You choose the recipient and whether to send it.');
    add(box,'p','Use only business details. Your downloaded file, clipboard and email drafts may remain on your device. No payment details are requested.');
  };
  $('menu').onclick=()=>{
    const on=$('nav').classList.toggle('open');$('menu').setAttribute('aria-expanded',String(on));
  };
  function closeMenu(){$('nav').classList.remove('open');$('menu').setAttribute('aria-expanded','false');}
  $('nav').onclick=closeMenu;
  document.addEventListener('keydown',e=>{if(e.key==='Escape')closeMenu();});
  const turns = [{"speaker": "Lux", "text": "Thanks for calling Northstar Heating. I’m Lux, the virtual receptionist. How can I help?", "start": 0, "end": 5.255}, {"speaker": "Caller", "text": "Hi, could I book a furnace tune-up for Friday afternoon?", "start": 5.255, "end": 8.925}, {"speaker": "Lux", "text": "I have two thirty or four o’clock. Which works better?", "start": 8.925, "end": 12.735}, {"speaker": "Caller", "text": "Two thirty, please.", "start": 12.735, "end": 14.625}];
  const waves=Array.from({length:55},(_,i)=>{
    const bar=add($('wave'),'i','');
    bar.style.height=(4+Math.round(15*Math.abs(Math.cos(i*1.73)*Math.sin(.31*i))))+'px'; return bar;
  });
  const clock=n=>'0:'+String(Math.max(0,Math.round(n))).padStart(2,'0');
  function meter(){
    const d=Number.isFinite(audio.duration)?audio.duration:14.625;
    say('elapsed',clock(audio.paused&&(!audio.currentTime||audio.ended)?d:audio.currentTime));
    waves.forEach((b,i)=>b.classList.toggle('hit',!audio.ended && i < 55*audio.currentTime/d));
  }
  function playback(active){
    $('listen').setAttribute('aria-label',active?'Pause sample call':'Play sample call');
    $('listen').querySelector('path').setAttribute('d',active?'M5 3H10V21H5ZM14 3H19V21H14Z':'M6 3 21 12 6 21Z');
    say('listen-label',active?'Northstar Heating':'Hear a sample call');meter();
  }
  audio.onloadedmetadata=meter;audio.ontimeupdate=meter;
  audio.onpause=()=>playback(false);audio.onplay=()=>playback(true);
  audio.onended=()=>{playback(false);say('listen-label','Replay sample call');};
  $('listen').onclick=async()=>{if(audio.paused){try{await audio.play();}catch{transcript();}}else audio.pause();};
  function transcript(){
    const box=open('Sample call');
    add(box,'p','A 15-second simulation with synthetic voices.','smalltxt');
    turns.forEach(t=>{const p=add(box,'p','');add(p,'strong',t.speaker+' — ');p.append(t.text);});
    button(box,'Try confirming 2:30 pm',()=>{dialog.close();audio.pause();setDemo('voice');location.hash='demo';},'btn');
  }
  $('transcript').onclick=transcript;meter();

  function reply(prompt,response,status,held=false){
    const msg=$('messages');msg.replaceChildren();
    if(prompt)add(msg,'div',prompt,'bubble you');
    add(msg,'div',response,'bubble');
    say('result',status);$('result').classList.toggle('hold',held);
  }
  const demoInfo={
    voice:['A tune-up for Friday.','Choose a time. Try the slot that’s already taken, then pick one that’s open.','Northstar Heating','The example checks availability again when you confirm.'],
    support:['A question lands in the inbox.','Try a routine request or a situation that calls for a person.','Customer support','Refund requests go to a reviewer. Lux never moves money here.'],
    docs:['Find a reliable answer.','Change roles and ask the same question. Access varies by document.','Team library','This simulation uses three sample documents and two roles.']
  };
  function setDemo(mode){
    state.demo=mode;state.used=new Set([0]);state.pick=1;state.role='employee';
    all('[data-demo]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.demo===mode)));
    ['task-title','task-detail','scene-brand','workflow-hint'].forEach((id,i)=>say(id,demoInfo[mode][i]));
    say('choose-demo','Plan a '+plans[mode].name+' pilot');
    const panel=$('sample-input');panel.replaceChildren();
    const choices=()=>add(panel,'div','','choices');
    if(mode==='voice'){
      const times=choices();
      function renderSlots(){
        times.replaceChildren();
        Lux.slots.forEach((t,i)=>{
          const b=button(times,t,()=>{
            state.pick=i;
            Array.from(times.children).forEach((item,j)=>item.setAttribute('aria-pressed',String(i===j)));
            confirm.disabled=false;
            reply('Could we try '+t+'?',state.used.has(i)?'That slot is already taken. I can check again or offer a different time.':'Let me check Friday at '+t+' one more time before I book it.','Ready to check');
          });
          b.setAttribute('aria-pressed',String(i===state.pick));add(b,'small',state.used.has(i)?'Taken':'Open');
        });
      }
      const confirm=button(panel,'Confirm sample booking',()=>{
        const booked=Lux.book(state.used,state.pick);
        reply('Friday, '+Lux.slots[state.pick]+', please.',booked.text,booked.ok?'Sample booking confirmed':'Time conflict · Nothing booked',!booked.ok);
        confirm.disabled=true;renderSlots();
      },'btn');
      renderSlots();reply('A furnace tune-up on Friday, please.','I have 2:30 or 4 o’clock. Which works better?','Waiting for your choice');
    }else if(mode==='support'){
      const items=choices();
      Lux.tickets.forEach(([q,a,s],i)=>button(items,q,()=>reply(q,a,s,i!==0)));
      reply('','How can I help you today?','Pick an incoming message');
    }else{
      const roles=choices();
      for(const role of ['employee','manager']){
        const b=button(roles,role==='employee'?'Employee':'Manager',()=>{
          state.role=role;
          Array.from(roles.children).forEach(item=>item.setAttribute('aria-pressed',String(item===b)));
          reply('','What would you like to look up?','Viewing as '+role);
        });
        b.setAttribute('aria-pressed',String(state.role===role));
      }
      const docs=choices();
      Lux.articles.forEach((a,i)=>button(docs,a.title,()=>{
        const [text,status]=Lux.ask(state.role,i);
        reply(a.title,text,status,status==='Held for review'||status.startsWith('Restricted'));
      }));
      reply('','What would you like to look up?','Viewing as employee');
    }
  }
  all('[data-demo]').forEach(b=>b.onclick=()=>setDemo(b.dataset.demo));
  $('restart').onclick=()=>setDemo(state.demo);
  $('choose-demo').onclick=()=>select(state.demo,state.cycle);
  setDemo('voice');

  function options(id){for(const [key,p] of Object.entries(plans))add($(id),'option',p.name).value=key;}
  options('plan');options('calc-plan');
  const rates={voice:[10,120,10],support:[30,30,25],docs:[40,40,25],bundle:[30,180,10]};
  function recalc(){
    const nums=['volume','profit','capture'].map(k=>$(k).valueAsNumber);
    const p=plans[state.plan], a=Lux.estimate(p,state.cycle,deposit,...nums);
    const numbers=$('numbers');numbers.replaceChildren();say('rate',nums[2]+'%');
    if(!a){say('year','—');say('assumption','Enter whole numbers within range.');return;}
    rates[state.plan]=nums;
    say('year',cash(a.annual));
    const line=(label,value)=>{const group=add(numbers,'div','');add(group,'dt',label);add(group,'dd',value);};
    line('Estimated value per month',cash(a.benefit/12));
    line('Effective monthly price',cash(a.rate));
    line('Value after monthly price',cash(a.monthly));
    line('One-time setup',cash(p.setup));
    line('To break even in year one',a.breakEven===null?'No payback at $0':a.breakEven+' '+p.unit+'/mo');
    say('assumption','Illustration using 52 weeks, rounded to dollars. Excludes tax and usage fees. The deposit is credited once. '+(state.plan==='bundle'?'Only the booking benefit is counted.':''));
  }
  function select(key,cycle){
    state.plan=key;state.cycle=cycle;
    $('calc-plan').value=key;$('plan').value=key;$('period').value=cycle;
    const annual=cycle==='annual';
    all('[data-cycle]').forEach(b=>b.setAttribute('aria-pressed',String(cycle===b.dataset.cycle)));
    say('cadence',annual?'Prices show the monthly equivalent. Pay the full year up front only if you choose to continue.':'One setup fee, then a monthly service price. Start with a free conversation.');
    $('cards').replaceChildren();$('bundle').replaceChildren();
    for(const [id,p] of Object.entries(plans)){
      const q=Lux.quote(p,cycle,deposit), full=id==='bundle';
      const box=full?$('bundle'):add($('cards'),'article','','card'+(key===id?' chosen':''));
      const title=full?add(box,'div',''):box;
      add(title,'h3',p.name);
      if(!full){
        add(box,'p',p.value);
        const amount=add(box,'div','','price');add(amount,'strong',cash(q.rate));amount.append('/ month');
        add(box,'div',(annual?cash(q.upfront)+' billed yearly · ':'')+cash(p.setup)+' setup'+(annual?' · Save '+cash(q.savings)+'/year':''),'fine');
        const list=add(box,'ul','','features');
        for(const t of [p.scope,p.limit,'14-day pilot with one target']){
          const li=add(list,'li','');add(li,'i','✓');li.append(t);
        }
      }else{
        add(title,'p',cash(q.rate)+'/month'+(annual?' · '+cash(q.upfront)+' billed yearly':'')+' · '+cash(p.setup)+' setup');
        add(title,'p','All three plans and their usage terms. Save '+cash(['voice','support','docs'].reduce((n,k)=>n+Lux.quote(plans[k],cycle,deposit).rate,0)-q.rate)+'/month and $999 on setup vs. buying separately.');
      }
      const link=add(box,'a','Choose '+(full?'the suite':{voice:'Voice',support:'Support',docs:'Docs'}[id]),'btn');
      link.href='#pilot';link.onclick=()=>select(id,state.cycle);
    }
    const p=plans[key],q=Lux.quote(p,cycle,deposit),v=p.unit==='completed jobs';
    say('unit-note',v?'Use the profit left after each job’s direct costs. Reduce the capture rate to see when the plan stops paying for itself.':'Count only hours your team can genuinely put to other work. The value of time saved is not a cash saving by itself.');
    say('vol-label',v?'Missed calls per week':'Hours spent on this work per week');
    say('profit-label',v?'Profit per completed job ($)':'Value per hour saved ($)');
    say('capture-label',v?'Share that become completed jobs':'Share of hours saved');
    ['volume','profit','capture'].forEach((k,i)=>$(k).value=rates[key][i]);
    $('metric').placeholder='Example — '+p.target;
    say('quote','Today $0. Agreed pilot $500. If you continue, '+cash(q.setupDue)+' setup remains, plus '+cash(q.upfront)+' per '+(annual?'year':'month')+'.'+(q.credit?' Your extra $1 credits the first service invoice.':''));
    recalc();
  }
  $('period').onchange=e=>select(state.plan,e.target.value);
  $('plan').onchange=$('calc-plan').onchange=e=>select(e.target.value,state.cycle);
  all('[data-cycle]').forEach(b=>b.onclick=()=>select(state.plan,b.dataset.cycle));
  ['volume','profit','capture'].forEach(k=>$(k).oninput=recalc);
  select('voice','monthly');

  function build(){
    const p=plans[state.plan],q=Lux.quote(p,state.cycle,deposit);
    const values=['company','email','metric'].map(k=>$(k).value.trim());
    if(!values[0]||values[2].length<8){say('form-msg','Enter a business name and a measurable goal.');return;}
    say('form-msg','');
    const forecast=Lux.estimate(p,state.cycle,deposit,...rates[state.plan]);
    const brief=['Lux Agents · Pilot conversation request',values[0],values[1],'',p.name+' · '+state.cycle,
      p.scope,p.limit,'Proposed target — '+values[2],
      'Illustrative year-one value after base fees '+cash(forecast.annual)+' (before tax and usage).',
      'Inputs — '+rates[state.plan][0]+' weekly '+(p.unit==='completed jobs'?'missed calls':'hours')+', '+cash(rates[state.plan][1])+' per '+(p.unit==='completed jobs'?'completed job':'hour')+', '+rates[state.plan][2]+'% captured.','', 'Free consultation. 14-day pilot only after written agreement.',
      'Deposit $500. Fully refundable if the agreed goal is missed or launch is impossible.',
      'If the goal is met and I stop, the deposit pays for the pilot.',
      'If I continue, '+cash(q.setupDue)+' setup remains and '+cash(q.upfront)+' per '+(state.cycle==='annual'?'year':'month')+' applies.'+(q.credit?' $1 credits the first service invoice.':''),
      'No automatic renewal. US dollars before tax. No order placed.','Quote reference '+version].join('\n');
    const box=open('Your pilot brief');
    add(box,'pre',brief);
    const message=add(box,'p','Nothing has been sent. Choose how to save your brief.','smalltxt');message.setAttribute('role','status');
    const controls=add(box,'div','','actions');
    button(controls,'Download .txt',()=>{
      const url=URL.createObjectURL(new Blob([brief],{type:'text/plain;charset=utf-8'}));
      const a=add(box,'a','');a.href=url;a.download='Lux-Pilot-Brief.txt';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);
    },'btn');
    button(controls,'Copy brief', async()=>{try{await navigator.clipboard.writeText(brief);message.textContent='Brief copied.';}catch{message.textContent='Select the text above to copy, or use Download.';}},'plain');
    const email=add(controls,'a','Draft email','plain');email.href='mailto:?subject='+encodeURIComponent('Lux 15-minute pilot conversation')+'&body='+encodeURIComponent(brief);
  }
  $('brief').onsubmit=e=>{e.preventDefault();build();};
})();
