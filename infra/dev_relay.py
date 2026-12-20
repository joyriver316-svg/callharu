"""Development relay (container answerly-dev): hands calls for /phone-dev/stream to a developer's PC.

The server's firewall lets no container reach the host, so an ordinary reverse SSH tunnel is
invisible to nginx. Instead the PC connects outwards (infra/dev_agent.py, through SSH) to the
Unix socket below and keeps a few connections waiting; each call nginx sends to port 8017 is
joined to one of them. Only the phone stream is passed on, never the PC's management pages.
"""
import asyncio
import os
from contextlib import suppress
from pathlib import Path

SOCKET = Path(os.getenv("CG_DEV_SOCKET", "/run/answerly-dev/agent.sock"))
PORT = 8017
ALLOWED = b"GET /phone/stream"
waiting = []  # (reader, writer, watch): connections from the PC that no call uses yet


def log(text):
    print(text, flush=True)


async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        with suppress(Exception):
            writer.close()


async def agent(reader, writer):
    # A waiting PC sends nothing, so anything read here means it went away.
    watch = asyncio.create_task(reader.read(1))
    entry = (reader, writer, watch)
    waiting.append(entry)
    if len(waiting) == 1:
        log("A developer PC is connected.")
    try:
        await watch
    except asyncio.CancelledError:
        return  # taken for a call
    if entry in waiting:
        waiting.remove(entry)
        if not waiting:
            log("The developer PC disconnected.")
    with suppress(Exception):
        writer.close()


async def claim():
    while waiting:
        reader, writer, watch = waiting.pop(0)
        watch.cancel()
        result = (await asyncio.gather(watch, return_exceptions=True))[0]
        if isinstance(result, asyncio.CancelledError):
            return reader, writer
        with suppress(Exception):
            writer.close()
    return None


async def refuse(writer, status, text):
    with suppress(Exception):
        body = text.encode()
        writer.write(f"HTTP/1.1 {status}\r\nContent-Type: text/plain\r\nContent-Length: {len(body)}\r\n"
                     "Connection: close\r\n\r\n".encode() + body)
        await writer.drain()
        writer.close()


async def caller(reader, writer):
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n"), 10)
    except Exception:
        with suppress(Exception):
            writer.close()
        return
    if not head.startswith(ALLOWED):
        return await refuse(writer, "404 Not Found", "Only the phone stream is forwarded.")
    pc = await claim()
    if not pc:
        log("A call arrived but no developer PC is connected.")
        return await refuse(writer, "503 Service Unavailable", "No developer PC is connected.")
    log("Call forwarded to the developer PC.")
    pc[1].write(head)
    await asyncio.gather(pipe(reader, pc[1]), pipe(pc[0], writer))


async def main():
    SOCKET.parent.mkdir(exist_ok=True)
    with suppress(FileNotFoundError):
        SOCKET.unlink()
    old = os.umask(0o177)  # the socket belongs to the deploying account alone
    try:
        agents = await asyncio.start_unix_server(agent, SOCKET)
    finally:
        os.umask(old)
    calls = await asyncio.start_server(caller, "0.0.0.0", PORT)
    log(f"Waiting for a developer PC on {SOCKET} and for calls on port {PORT}.")
    async with agents, calls:
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
