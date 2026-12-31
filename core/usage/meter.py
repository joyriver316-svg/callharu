"""Forward only billing metadata, including speculative and interrupted responses."""
import asyncio
import contextlib
import json


class Meter:
    def __init__(self, ws, track=False):
        self.track=track
        self.exhausted=False
        self.ws = ws
        self.sequence = 0
        self.active = {}

    def local_only(self):
        if self.track and not self.exhausted:
            from admin.models import ai_gateway
            self.exhausted=ai_gateway.blocked()
        return self.exhausted

    def account(self,row):
        if self.track:
            from admin.models import ai_gateway
            self.exhausted=ai_gateway.record(row)
            row["budget_reached"]=self.exhausted

    async def trial_usage(self,provider,units):
        import uuid
        self.sequence+=1
        row=dict(type="usage",number=self.sequence,role=0,source=provider,status="done",
                 response_id=uuid.uuid4().hex,units=units)
        self.account(row)
        await self.ws.send_json(row)

    async def start(self, peer, role, source):
        self.sequence += 1
        row = dict(type="usage", number=self.sequence, role=role, source=source, status="pending")
        self.active[peer] = row
        await self.ws.send_json(row.copy())

    async def observe(self, peer, event):
        row = self.active.get(peer)
        if row is None:
            return
        response = event.get("response") or {}
        if event.get("type") == "response.created":
            row["response_id"] = response.get("id")
        elif event.get("type") == "response.done":
            self.active.pop(peer)
            row.update(response_id=response.get("id"), status=response.get("status", "done"),
                       usage=response.get("usage"))
            self.account(row)
            await self.ws.send_json(row.copy())

    async def cancel(self, peer):
        row = self.active.get(peer)
        if row is None:
            return
        # The server can report usage for cancelled outputs too. Never assume zero.
        with contextlib.suppress(Exception):
            async with asyncio.timeout(1.3):
                request = {"type":"response.cancel"}
                if row.get("response_id"):
                    request["response_id"] = row["response_id"]
                await peer.send(json.dumps(request))
                while peer in self.active:
                    await self.observe(peer, json.loads(await peer.recv()))
        if self.active.pop(peer, None):
            self.account(row)
            with contextlib.suppress(Exception):
                await self.ws.send_json(dict(row, status="unconfirmed"))

