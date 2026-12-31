"""Server-owned shop data. Keep the legacy shop_data version for existing accounts."""
import json
from functools import lru_cache
from fastapi import HTTPException
from scripts.start.local import local_learning, local_shop, local_semantic, dev_desk, dev_outbound


def install(p):
    class Shop(local_learning.Shop):
        def write(self, data, invalidate=True):
            raw = json.dumps(data, ensure_ascii=False)
            with p.database() as db:
                db.execute('BEGIN IMMEDIATE')
                if self.stamp is None:
                    result = db.execute('INSERT OR IGNORE INTO shop_data(uid,payload,version) VALUES(?,?,1)',
                                        (self.uid, raw))
                else:
                    result = db.execute('UPDATE shop_data SET payload=?,version=version+1 WHERE uid=? AND version=?',
                                        (raw, self.uid, self.stamp))
                if result.rowcount != 1:
                    raise HTTPException(409, '자료가 변경되었습니다. 새로고침 후 다시 시도하세요.')
            self.stamp = (self.stamp or 0) + 1
            self.data = data
            if invalidate:
                self.index()

    @lru_cache(maxsize=32)
    def cache(database, uid):
        return Shop.from_snapshot({})

    def get_shop(uid):
        # Called under local_shop.lock. A version change invalidates dialogue and feedback tickets.
        store = cache(p.DB, uid)
        with p.database() as db:
            row = db.execute('SELECT version,payload FROM shop_data WHERE uid=?', (uid,)).fetchone()
        version = row[0] if row else None
        if not hasattr(store, 'stamp') or store.stamp != version:
            store.uid, store.stamp = uid, version
            store.data = json.loads(row[1]) if row else {}
            store.index()
        return store

    class Models:
        @staticmethod
        def ready():
            return True

        @staticmethod
        def complete(payload):
            try:
                with p.engine():
                    return p.speech._complete(payload)
            except HTTPException:
                # A busy model must not prevent a manual review.
                return None

    def synthesize(text, voice, speed):
        with p.engine():
            return p.speech.audio(text, voice, speed)

    local_shop.install_routes(p, get_shop, local_semantic.Router(Models), synthesize)
    dev_desk.install(p, Models)
    dev_outbound.install(p)
    return get_shop
