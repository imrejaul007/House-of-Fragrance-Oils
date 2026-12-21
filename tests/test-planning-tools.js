const assert = require('node:assert/strict');
const {planningResult}=require('../static/planning-tools.js');
const cases=[
 ['pack-cost-comparison',{qtya:.5,pricea:50,qtyb:1,priceb:90},'second: 90.0000'],
 ['reorder-point',{daily:100,lead:8,buffer:200,stock:800},'Reorder point: 1000.00; quantity below threshold: 200.00'],
 ['carton-planner',{units:110,capacity:48},'Cartons: 3; total slots: 144; unused slots: 34'],
 ['sample-kit-planner',{kits:10,scents:6,size:12,buffer:10},'Bottles: 60; per scent: 120.00 ml; total fill: 720.00 ml; estimated material incl. allowance: 792.00 ml'],
 ['component-cost',{mass:300,price:80,units:100},'Component cost: 24.00; component cost per saleable unit: 0.2400'],
 ['labor-cost',{workers:2,minutes:90,rate:20,units:60},'Direct labour cost: 60.00; cost per saleable unit: 1.0000'],
 ['weighted-unit-cost',{qtya:10,costa:5,qtyb:30,costb:7},'weighted unit cost: 6.5000'],
 ['repeatability-summary',{first:9,second:10,third:11},'Mean: 10.00; range: 2.00; relative range: 20.00%']
];
for(const [key,values,expected] of cases) {
  assert.ok(planningResult(key,values).includes(expected),key);
  const missing={...values};delete missing[Object.keys(values)[0]];
  assert.match(planningResult(key,missing),/Check inputs/,key);
  const bad={...values,[Object.keys(values)[0]]:Infinity};
  assert.match(planningResult(key,bad),/Check inputs/,key);
}
assert.match(planningResult('pack-cost-comparison',{qtya:0,pricea:50,qtyb:1,priceb:90}),/Check inputs/);
assert.match(planningResult('carton-planner',{units:2.5,capacity:48}),/Check inputs/);
assert.match(planningResult('sample-kit-planner',{kits:10,scents:6,size:5,buffer:10}),/Check inputs/);
assert.match(planningResult('weighted-unit-cost',{qtya:0,costa:5,qtyb:0,costb:7}),/positive total quantity/);
assert.match(planningResult('repeatability-summary',{first:0,second:0,third:0}),/undefined/);
assert.equal(planningResult('unknown',{}),null);
console.log('Eight planning calculators and edge cases passed');
