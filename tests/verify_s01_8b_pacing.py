"""S01 local-only sender regression. No model, microphone or database needed."""
import asyncio
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import mic_voice as voice


async def measure(mode):
    frames=[]
    class Socket:
        async def send_json(self,msg):
            if 'audio' in msg:
                if len(frames)==5:
                    await asyncio.sleep(.8)
                frames.append((time.monotonic(),msg['audio']))

    queue=asyncio.Queue()
    pcm=b''.join(bytes([i])*320 for i in range(60))
    queue.put_nowait(('test',time.monotonic(),pcm))
    queue.put_nowait(None)
    timing=dict(qwenMode=mode,answer=None)
    await voice.play(Socket(),queue,timing,fixed=pcm)
    assert len(frames)==60
    peak=max(sum(0<=t-start<.08 for t,_ in frames) for start,_ in frames)
    print(mode,'peak frames per 80ms',peak,'max lag ms',timing['sendLag'])
    return peak,[x for _,x in frames]


async def main():
    before,pcm=await measure('base')
    after,output=await measure('fast')
    assert pcm==output
    assert before>4096//160 and after<10


if __name__=='__main__':
    asyncio.run(main())
