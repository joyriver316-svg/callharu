import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const source=readFileSync(new URL('../portal/forecast.js',import.meta.url))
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
