// Public list prices per million tokens, gpt-realtime-2.1, 2026-12-18.
// Compute costs in tenths of a microdollar; round only when displaying.
const Costs=(()=>{
 const prices={inputText:4,inputAudio:32,cached:0.4,outputText:24,outputAudio:64}
 const source='https://developers.openai.com/api/docs/models/gpt-realtime-2.1'
 function price(u){
  const i=u?.input_token_details,o=u?.output_token_details
  if(!i||!o||i.image_tokens||o.image_tokens)return null
  const cached=i.cached_tokens??0,c=i.cached_tokens_details
  if(cached&&(!c||(c.text_tokens??0)+(c.audio_tokens??0)!==cached))return null
  const tokens={inputText:i.text_tokens-(c?.text_tokens??0),inputAudio:(i.audio_tokens??0)-(c?.audio_tokens??0),
   cached,outputText:o.text_tokens,outputAudio:o.audio_tokens??0}
  if(Object.values(tokens).some(x=>!Number.isSafeInteger(x)||x<0)||
   tokens.inputText+tokens.inputAudio+cached!==u.input_tokens||tokens.outputText+tokens.outputAudio!==u.output_tokens)return null
  return {tokens,units:Object.keys(prices).reduce((sum,k)=>sum+tokens[k]*(prices[k]*10),0)}
 }
 function bill(rows){
  let units=0,cs=0,prediction=0,unknown=0,requests=0
  const seen=new Set(),tokens=Object.fromEntries(Object.keys(prices).map(k=>[k,0]))
  for(const r of rows){
   const id=r.response_id||r.number
   if(seen.has(id))continue
   seen.add(id)
   const p=Number.isSafeInteger(r.units)&&r.units>=0?{units:r.units,tokens:{}}:price(r.usage)
   if(!p){unknown++;continue}
   units+=p.units;requests++
   if(r.role===0)cs+=p.units
   if(r.source==='prediction')prediction+=p.units
   for(const k in tokens)tokens[k]+=p.tokens[k]??0
  }
  return {usd:units/1e7,cs:cs/1e7,caller:(units-cs)/1e7,prediction:prediction/1e7,tokens,requests,unknown}
 }
 function forecast(b,seconds,mode,calls,minutes,fx,carrier,fixed){
  if(!seconds||b.unknown)return null
  const perMinute=(mode==='cs'?b.cs:b.usd)*fx*60/seconds
  const api=perMinute*calls*minutes,telecom=carrier*calls*minutes
  return {perMinute,api,telecom,fixed,total:api+telecom+fixed}
 }
 const won=(v,d=1)=>v==null?'—':v.toLocaleString('ko-KR',{maximumFractionDigits:d})+'원'
 const usd=v=>'$'+v.toFixed(5)
 const defaults={fx:1400,calls:10000,minutes:3,carrier:0,local:0,openai:0,hybrid:0,scope:'cs'}
 function read(){
  try{return {...defaults,...JSON.parse(localStorage.getItem('cg-cost-v1'))}}catch{return {...defaults}}
 }
 function remember(o){try{localStorage.setItem('cg-cost-v1',JSON.stringify(o))}catch{}}
 function describe(b){
  const t=b.tokens
  return '토큰 수 · 입력 텍스트 '+t.inputText+' · 음성 '+t.inputAudio+' · 캐시 '+t.cached+' · 출력 텍스트 '+t.outputText+' · 음성 '+t.outputAudio
 }
 function note(){
  return '<a href="'+source+'" target="_blank" rel="noopener">OpenAI 공개 단가 ↗</a> · 2026.12.18 기준 100만 토큰당 텍스트 입력 $4 / 출력 $24, 음성 입력 $32 / 출력 $64, 캐시 입력 $0.40. 추론 토큰은 출력에 포함됩니다. 계약 할인·세금·환전 수수료를 제외한 추정액입니다.'
 }
 return {price,bill,forecast,won,usd,read,remember,describe,note,prices,source}
})()
if(typeof module!=='undefined')module.exports=Costs

