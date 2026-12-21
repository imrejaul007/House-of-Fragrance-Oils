const form=document.getElementById('calculator');
if(form){form.addEventListener('submit',e=>{
e.preventDefault();if(!form.reportValidity())return;
const f=new FormData(form),n=k=>Number(f.get(k)),t=form.dataset.tool,out=document.getElementById('result'),fmt=x=>x.toFixed(2);
let r='';
if(t==='batch'||t==='spray'){const m=n('mass'),l=n('load');r='Fragrance: '+fmt(m*l/100)+' g; remaining material: '+fmt(m*(100-l)/100)+' g';}
else if(t==='blend'){const a=[1,2,3,4].map(i=>n('r'+i));r=Math.abs(a.reduce((x,y)=>x+y,0)-100)>0.000001?'Ratios must total 100%.':a.map((v,i)=>'Component '+(i+1)+': '+fmt(n('mass')*v/100)+' g').join('\n');}
else if(t==='base-load'){const b=n('base'),f=b*n('load')/100;r='Fragrance mass: '+fmt(f)+' g; finished mass: '+fmt(b+f)+' g; finished fragrance concentration: '+fmt(100*f/(b+f))+'%';}
else if(t==='yield'){const net=n('units')*n('fill'),gross=net/(1-n('loss')/100);r='Net required: '+fmt(net)+' g; starting batch: '+fmt(gross)+' g';}
else if(t==='dilution'){const m=n('mass'),i=n('initial'),g=n('target');r=g>i?'Target must not exceed initial concentration.':'Add '+fmt(m*i/g-m)+' g of fragrance-free compatible diluent; final mass '+fmt(m*i/g)+' g';}
else if(t==='scale'){r=n('component')>n('original')?'Component cannot exceed original batch.':'Scaled component: '+fmt(n('component')*n('target')/n('original'))+' g';}
else if(t==='density'){const a=n('amount'),d=n('density');r=f.get('direction')==='volume'?'Mass: '+fmt(a*d)+' g':'Volume: '+fmt(a/d)+' ml';}
else if(t==='pack-planner'){const need=n('need'),pack=n('pack'),count=Math.max(n('minimum'),Math.ceil(need/pack));r=Number.isSafeInteger(count)?'Packs: '+count+'; total quantity: '+fmt(count*pack)+'; extra quantity: '+fmt(Math.max(0,count*pack-need)):'Quantity exceeds calculator range.';}
else if(t==='retail-margin'){const cost=n('unitcost'),sell=n('selling');r='Unit profit: '+fmt(sell-cost)+'; gross margin: '+fmt(100*(sell-cost)/sell)+'%'+(cost>0?'; markup: '+fmt(100*(sell-cost)/cost)+'%':'; markup undefined at zero cost');}
else if(t==='evaporation'){const a=n('initialmass'),b=n('currentmass');r=b>a?'Mass increased; check the recorded conditions and measurements.':'Observed mass loss: '+fmt(a-b)+' g; average loss: '+fmt((a-b)/n('days'))+' g/day';}
else if(t==='mixed-strength'){const a=n('massa'),b=n('massb'),m=a*n('strengtha')/100+b*n('strengthb')/100;r='Combined mass: '+fmt(a+b)+' g; constituent mass: '+fmt(m)+' g; combined concentration: '+fmt(100*m/(a+b))+'%';}
else if(t==='break-even'){const contribution=n('revenue')-n('variable'),fixed=n('fixed');r=contribution<=0?'Non-positive contribution; no finite break-even for positive fixed costs at these inputs.':'Contribution per unit: '+fmt(contribution)+'; whole units to break even: '+Math.ceil(fixed/contribution);}
else if(t==='landed-cost'){const total=n('goods')+n('freight')+n('clearance')+n('tax')+n('other');r='Entered total: '+fmt(total)+'; cost per usable unit: '+fmt(total/n('saleable'));}
else if(t==='stock-planner'){const needed=n('perbatch')*n('batches')*(1+n('buffer')/100),short=Math.max(0,needed-n('stock')),count=Math.ceil(short/n('pack'));r=Number.isSafeInteger(count)?'Total requirement: '+fmt(needed)+'; additional quantity: '+fmt(short)+'; packs to order: '+count:'Quantity exceeds calculator range.';}
else if(t==='fill-yield'){const net=n('availablemass')*(1-n('loss')/100),count=Math.floor(net/n('fillmass'));r='Estimated usable mass: '+fmt(net)+' g; whole units: '+count+'; remainder: '+fmt(Math.max(0,net-count*n('fillmass')))+' g';}
else if(t==='cost'){const c=n('cost')/n('units');r='Unit cost: '+fmt(c)+'; target selling price: '+fmt(c/(1-n('margin')/100));}
else if(typeof planningResult==='function'){r=planningResult(t,Object.fromEntries(f))||'Calculator not available.';}
out.textContent=r;});}
