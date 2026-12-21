/* Pure arithmetic. No network, product usage recommendation, or stored input. */
function planningResult(tool, values) {
  const invalid = 'Check inputs: enter finite values within the stated bounds.';
  const n = (key, min=0, max=100000000, integer=false) => {
    const raw = values[key];
    if (raw === undefined || raw === null || String(raw).trim() === '') throw new RangeError();
    const a = Number(raw);
    if (!Number.isFinite(a) || a < min || a > max || (integer && !Number.isSafeInteger(a))) throw new RangeError();
    return a;
  };
  const count = (key, max=1000000) => n(key, 1, max, true);
  const fmt = x => {
    if (!Number.isFinite(x)) throw new RangeError();
    return x.toFixed(2);
  };
  const unitCost = x => {
    if (!Number.isFinite(x)) throw new RangeError();
    return x.toFixed(4);
  };
  try {
    if (tool === 'pack-cost-comparison') {
      const a=n('pricea')/n('qtya',.000001), b=n('priceb')/n('qtyb',.000001);
      const lower = Math.abs(a-b)<.00000001 ? 'Equal entered unit costs' : a<b ? 'First pack has lower entered unit cost' : 'Second pack has lower entered unit cost';
      return 'First: '+unitCost(a)+' per unit; second: '+unitCost(b)+' per unit. '+lower+'.';
    }
    if (tool === 'reorder-point') {
      const point=n('daily')*n('lead',0,3650)+n('buffer'),stock=n('stock');
      return 'Reorder point: '+fmt(point)+'; quantity below threshold: '+fmt(Math.max(0,point-stock))+
             (stock<=point ? '; review purchasing requirements.' : '; above entered threshold.');
    }
    if (tool === 'carton-planner') {
      const units=count('units'), capacity=count('capacity'), cartons=Math.ceil(units/capacity);
      return 'Cartons: '+cartons+'; total slots: '+cartons*capacity+'; unused slots: '+(cartons*capacity-units);
    }
    if (tool === 'sample-kit-planner') {
      const kits=count('kits',100000),scents=count('scents',100),size=n('size',12,1000),buffer=n('buffer',0,100)/100;
      const each=kits*size,total=each*scents;
      return 'Bottles: '+kits*scents+'; per scent: '+fmt(each)+' ml; total fill: '+fmt(total)+' ml; estimated material incl. allowance: '+fmt(total*(1+buffer))+' ml';
    }
    if (tool === 'component-cost') {
      const cost=n('mass',.000001)*n('price')/1000,units=count('units');
      return 'Component cost: '+fmt(cost)+'; component cost per saleable unit: '+unitCost(cost/units);
    }
    if (tool === 'labor-cost') {
      const cost=count('workers',10000)*n('minutes',.01,1000000)/60*n('rate'),units=count('units');
      return 'Direct labour cost: '+fmt(cost)+'; cost per saleable unit: '+unitCost(cost/units);
    }
    if (tool === 'weighted-unit-cost') {
      const qa=n('qtya'),qb=n('qtyb'),a=n('costa'),b=n('costb'),total=qa+qb;
      if(total<=0)return 'Enter a positive total quantity.';
      const cost=qa*a+qb*b;
      return 'Total quantity: '+fmt(total)+'; total entered cost: '+fmt(cost)+'; weighted unit cost: '+unitCost(cost/total);
    }
    if (tool === 'repeatability-summary') {
      const a=n('first'),b=n('second'),c=n('third'),mean=(a+b+c)/3,range=Math.max(a,b,c)-Math.min(a,b,c);
      return 'Mean: '+fmt(mean)+'; range: '+fmt(range)+'; relative range: '+(mean>0?fmt(100*range/mean)+'%':'undefined (zero mean)');
    }
  } catch (error) {
    if(error instanceof RangeError)return invalid;
    throw error;
  }
  return null;
}
if (typeof module !== 'undefined' && module.exports) module.exports={planningResult};
