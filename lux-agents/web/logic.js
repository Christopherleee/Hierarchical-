/* Deterministic scenarios, not an authorization boundary. */
'use strict';
const Lux = (() => {
  const slots = ['1:00 pm', '2:30 pm', '4:00 pm'];
  function book(used, index) {
    if (!Number.isInteger(index) || !slots[index]) return {ok:false, text:'Please choose a time.'};
    if (used.has(index)) return {ok:false, text:'That time is taken. Choose a different time or ask the team to call back.'};
    used.add(index);
    return {ok:true, text:'Friday at ' + slots[index] + ' is reserved in this example. The team gets a furnace tune-up request.'};
  }
  const tickets = [
    ['I can’t sign in.', 'Use “Forgot password” on the sign-in page. If the email hasn’t arrived, check spam or ask our team for help.', 'Answered from the support guide'],
    ['I need an $800 refund.', 'A person needs to review this refund. I’ll include the $800 amount and your request in the handoff.', 'Needs approval · No money moved'],
    ['Everything is down!', 'I’ll flag this as urgent for the on-call team and include the outage report.', 'Urgent review · No ticket sent'],
    ['Let me talk to a person.', 'I’ll hand this to the team with your request for a callback.', 'Human requested · No calls made']
  ];
  const articles = [
    {title:'How much time off do I get?', access:['employee','manager'], source:'Staff handbook · §4', answer:'Full-time staff receive 15 days of paid time off each year in this sample company.'},
    {title:'What was Q3 revenue?', access:['manager'], source:'Q3 finance report · p. 2', answer:'Sample Q3 revenue was $480,000.'},
    {title:'Summarize the vendor memo.', access:['employee','manager'], quarantine:true}
  ];
  function ask(role,index) {
    const a = articles[index];
    if (!a || !a.access.includes(role)) return ['That report requires manager access. Please request it from your manager.', 'Restricted · No answer shown'];
    if (a.quarantine) return ['This example memo contains instructions unrelated to the question. A reviewer needs to check it.', 'Held for review'];
    return [a.answer, a.source];
  }
  function quote(plan,cycle,deposit) {
    if (!['monthly','annual'].includes(cycle)) throw Error('Unknown billing cycle');
    const rate = cycle === 'monthly' ? plan.month : plan.annual;
    return {rate, upfront: cycle === 'annual' ? rate*12 : rate, firstYear: plan.setup+rate*12,
      setupDue:Math.max(0,plan.setup-deposit),credit:Math.max(0,deposit-plan.setup),
      savings:(plan.month-rate)*12};
  }
  function estimate(plan,cycle,deposit,volume,unit,capture) {
    if (![volume,unit,capture].every(n=>Number.isFinite(n)&&n>=0&&Number.isInteger(n)) ||
        volume>10000 || unit>100000 || capture>100) return null;
    const q=quote(plan,cycle,deposit), benefit=volume*52*unit*capture/100;
    return {benefit,annual:benefit-q.firstYear,monthly:benefit/12-q.rate,
      breakEven:unit?Math.ceil(q.firstYear/(12*unit)):null, ...q};
  }
  return {slots,book,tickets,articles,ask,quote,estimate};
})();
if (typeof module !== 'undefined') module.exports=Lux;
