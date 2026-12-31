const assert=require('node:assert/strict')
const {bill,forecast,price}=require('../admin/billing/cost.js')
const usage={input_tokens:100,output_tokens:70,
 input_token_details:{text_tokens:70,audio_tokens:30,cached_tokens:20,cached_tokens_details:{text_tokens:5,audio_tokens:15}},
 output_token_details:{text_tokens:50,audio_tokens:20,reasoning_tokens:30}}
const row={response_id:'demo',role:0,usage,source:'prediction'}
const b=bill([row,row])
assert.equal(b.usd,(65*4+15*32+20*.4+50*24+20*64)/1e6)
assert.equal(b.cs,b.usd)
assert.equal(b.prediction,b.usd)
assert.equal(price({}),null)
assert.equal(forecast(bill([{number:1}]),30,'cs',1,1,1400,0,0),null)
assert.equal(forecast(bill([]),30,'both',2000,2,1400,10,120000).total,160000)
assert.equal(forecast(b,60,'cs',10000,3,1400,0,0).api,b.cs*1400*10000*3)
console.log('Cost tests passed')
