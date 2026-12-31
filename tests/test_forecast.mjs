import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const source=readFileSync(new URL('../app/reports/forecast.js',import.meta.url))
const {project,churnLimit}=await import('data:text/javascript;base64,'+source.toString('base64'))
const base={prices:[30000,60000,90000],mix:[3,1,0],paid:4,month:'2026-12'}
const data={prices:[40000,60000,90000],saving:20,afterChurn:25,churn:25,
 new:1,afterNew:1,variable:10000,freeCost:10000,marketing:30000,fixed:100000}
const a=project(base,data,false), b=project(base,data,true)
assert.equal(a.arpu,37500)
assert.equal(b.arpu,45000)
assert.equal(b.variable,8000)
assert.equal(a.rows[0].period,'2027-01')
assert.equal(b.rows[11].period,'2027-12')
for(const n of [3,6,12]){
 assert.equal(a.rows[n-1].sales,150000*n)
 assert.equal(b.rows[n-1].profit,8000*n)
 const limit=churnLimit(base,data,n,a.rows[n-1].profit)
 assert.ok(limit>25&&limit<100)
 const income=c=>project(base,{...data,afterChurn:c},true).rows[n-1].profit
 assert.ok(income(limit)>=a.rows[n-1].profit)
 assert.ok(income(limit+.01)<a.rows[n-1].profit)
}
assert.equal(a.target,6)
assert.equal(b.target,4)
assert.equal(b.cac,30000)
assert.equal(b.ltv,148000)
assert.equal(b.payback,30000/37000)
assert.equal(churnLimit(base,data,3,1e10),null)
assert.equal(churnLimit(base,data,3,-1e10),100)
const no=project({...base,paid:0,mix:[0,0,0]},
 {...data,afterChurn:0,afterNew:0,marketing:null,saving:0,variable:50000},true)
assert.equal(no.ltv,null)
assert.equal(no.cac,null)
assert.equal(no.target,null)
assert.equal(no.rows[11].profit,-110000*12)
console.log('Forecast math PASS')

const {reverseGoal}=await import('data:text/javascript;base64,'+source.toString('base64'))
const goal={paid:10,target:200000,months:1,price:30000,cost:10000,fixed:0,freeCost:0,
 organic:1,cpa:10000,churn:10,conversion:10,days:4}
const g=reverseGoal(goal)
assert.equal(g.added,1)
assert.equal(g.required,10)
assert.equal(g.trials,10)
assert.equal(g.daily,3)
assert.equal(g.limit,10)
assert.equal(g.maxBudget,0)
const paidGoal=reverseGoal({...goal,target:220000})
assert.equal(paidGoal.added,3)
assert.equal(paidGoal.budget,20000)
assert.equal(paidGoal.required,12)
assert.equal(paidGoal.path.at(-1).profit,220000)
assert.equal(reverseGoal({...goal,target:10,conversion:0}).added,0)
for(const change of [{cost:31000},{conversion:0},{target:220000,cpa:20000}]){
 assert.ok(reverseGoal({...goal,...change}).error)
}
for(const months of [1,3,6,12]){
 for(const churn of [0,.01,2.5,9,50,100]){
  for(const cpa of [0,10000,40000]){
   const v={...goal,months,churn,cpa,target:1234567,conversion:7.31}
   const r=reverseGoal(v)
   function forward(k,loss){
    let clients=v.paid
    for(let m=0;m<months;m++)clients=clients*(1-loss/100)+k
    return clients*(v.price-v.cost)-v.fixed-v.freeCost-cpa*Math.max(0,k-v.organic)
   }
   if(r.error){
    assert.ok(forward(100000,churn)<v.target)
    continue
   }
   assert.ok(forward(r.added,churn)>=v.target-1e-6)
   assert.ok(forward(r.added-1,churn)<v.target)
   assert.ok(r.maxBudget>=r.budget)
   assert.ok(r.trials*v.conversion/100>=r.added-1e-6)
   assert.ok(forward(r.added,r.limit)>=v.target-1e-6)
   if(r.limit<100)assert.ok(forward(r.added,r.limit+.01)<v.target)
  }
 }
}
console.log('Business goal reverse and forward checks PASS')
