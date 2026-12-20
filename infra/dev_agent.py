"""Runs on a developer's PC (scripts\Open-Answerly-DevPhone.cmd): receives the phone calls KAT sends to
wss://answerly.dplab.co.kr/phone-dev/stream and hands them to the Answerly running here.

It opens one SSH connection to the server and, through it, keeps a few connections waiting at
the relay (infra/dev_relay.py). No port is opened on this PC, the office router or the server.

  python infra/dev_agent.py [local port, default 8017]
"""
import asyncio
import subprocess
import sys
from contextlib import suppress

HOST = "knowlearn@175.126.146.186"
REMOTE = "/home/knowlearn/answerly/dev/agent.sock"
TUNNEL = 8018   # local end of the SSH connection
WAITING = 3     # calls that can arrive at the same moment
state = dict(up=None)


def say(text):
    print(text, flush=True)


def link(up):
    if state["up"] != up:
        state["up"] = up
        say("Connected. Calls to /phone-dev/stream now arrive on this PC." if up
            else "The server's relay is not reachable yet. Trying again...")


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


async def serve(first, reader, writer, port):
    try:
        local_reader, local_writer = await asyncio.open_connection("127.0.0.1", port)
    except OSError:
        say(f"A call arrived, but nothing answers on 127.0.0.1:{port}. Start Answerly on this PC first.")
        with suppress(Exception):
            writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
            writer.close()
        return
    say("Call received.")
    local_writer.write(first)
    await asyncio.gather(pipe(reader, local_writer), pipe(local_reader, writer))
    say("Call ended.")


async def slot(port):
    tasks = set()
    while True:
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", TUNNEL)
        except OSError:
            await asyncio.sleep(2)
            continue
        first = None
        try:
            first = await asyncio.wait_for(reader.read(65536), 3)
        except asyncio.TimeoutError:
            link(True)  # the relay kept the connection: it is waiting for a call
            with suppress(ConnectionError, OSError):
                first = await reader.read(65536)
        except (ConnectionError, OSError):
            pass
        if not first:
            link(False)
            with suppress(Exception):
                writer.close()
            await asyncio.sleep(2)
            continue
        task = asyncio.create_task(serve(first, reader, writer, port))
        tasks.add(task)
        task.add_done_callback(tasks.discard)


async def main(port):
    ssh = subprocess.Popen(["ssh", "-N", "-o", "StrictHostKeyChecking=yes", "-o", "ExitOnForwardFailure=yes",
                            "-o", "ServerAliveInterval=30", "-L", f"127.0.0.1:{TUNNEL}:{REMOTE}", HOST])
    say(f"Calls will be handed to 127.0.0.1:{port}. Close this window to stop.")
    try:
        slots = [asyncio.create_task(slot(port)) for _ in range(WAITING)]
        while ssh.poll() is None:
            await asyncio.sleep(1)
        say("The SSH connection closed.")
        for task in slots:
            task.cancel()
    finally:
        with suppress(Exception):
            ssh.terminate()


if __name__ == "__main__":
    try:
        asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8017))
    except KeyboardInterrupt:
        pass
