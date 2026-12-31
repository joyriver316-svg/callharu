import asyncio, json, base64, wave, io, sys
from pathlib import Path
from admin.monitoring.compare_calls import realtime, local
CONFIG=dict(scenario="refund",limit=2,context="")
async def main(name):
    turns=[]
    async for event in (local(CONFIG,adaptive=name=="auto") if name in ("auto","local") else realtime(CONFIG,hybrid=name=="hybrid")):
        turns.append(event)
        print(name,event['first_ms'],event['ms'],event['text'],flush=True)
    with wave.open("ab-"+name+".wav","wb") as w:
        for i,t in enumerate(turns):
            with wave.open(io.BytesIO(base64.b64decode(t["audio"]))) as a:
                if not i:w.setparams(a.getparams())
                w.writeframes(a.readframes(a.getnframes())+bytes(a.getframerate()//2))
    Path("ab-"+name+".json").write_text(json.dumps(turns,ensure_ascii=False),encoding="utf8")

if __name__=="__main__":
    if sys.argv[1]=="pack":
        Path("parking-four.json").write_text(json.dumps(dict(config=CONFIG,**{
            n:json.loads(Path("ab-"+n+".json").read_text(encoding="utf8")) for n in ("local","openai","hybrid","auto")}),ensure_ascii=False),encoding="utf8")
    elif sys.argv[1] in ("local","openai","hybrid","auto"):
        asyncio.run(main(sys.argv[1]))
