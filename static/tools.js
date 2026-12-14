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
else if(t==='cost'){const c=n('cost')/n('units');r='Unit cost: '+fmt(c)+'; target selling price: '+fmt(c/(1-n('margin')/100));}
out.textContent=r;});}
