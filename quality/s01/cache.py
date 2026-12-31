"""Local inspection and explicit rebuild of one published S01 answer."""
from contextlib import closing

from quality.s01 import fixed
from quality.s01 import shops
from quality.s01.fixed import require


def lookup(db, sector, shop, key):
    if shop:
        facts = shops.get_shop(db, sector, shop)
        revision, templates = shops.config(db, sector)
        text = shops.sentences(sector, templates, facts).get(key)
        require(text, '매장 항목을 다시 확인하세요.', 404)
        version = revision + ':' + shops.shops(db, sector)[shop]['version']
        return text, version
    row = fixed.entries(db, sector).get(key)
    require(row, '답변이 변경되었습니다.', 409)
    return row['text'], row['version']


def install(app):
    @app.get('/quality/cache')
    def listing(sector: str, shop: str = ''):
        require(sector in fixed.store.SECTORS, '업종을 확인하세요.')
        with closing(fixed.database()) as db:
            db.execute('BEGIN')
            stores = shops.shops(db, sector)
            if shop:
                facts = shops.get_shop(db, sector, shop)
                revision, templates = shops.config(db, sector)
                texts = shops.sentences(sector, templates, facts)
                existing = {k:(text,n) for k,text,n in db.execute(
                    'SELECT item,text,length(pcm) FROM s01_clips WHERE sector=? AND shop=?',(sector,shop))}
                rows = []
                for key,text in texts.items():
                    prior,size = existing.get(key,(None,0))
                    rows.append(dict(id=key,name=key,text=text,ready=bool(prior==text and size and size%2==0),
                                     version=revision+':'+stores[shop]['version']))
            else:
                rows = []
                for row in fixed.entries(db,sector).values():
                    pcm = fixed.audio(db,sector,row)
                    rows.append(dict(id=row['id'],name=row['name'],text=row['text'],version=row['version'],
                                     ready=bool(pcm and len(pcm)%2==0)))
            return dict(rows=rows,shops=[dict(id=k,name=v['name']) for k,v in stores.items()])

    @app.post('/quality/cache')
    def rebuild(data: dict):
        sector,shop,key,version = (data.get(k) for k in ('sector','shop','id','version'))
        require(sector in fixed.store.SECTORS and all(isinstance(x,str) for x in (shop,key,version)),
                '음성 항목을 확인하세요.')
        with closing(fixed.database()) as db:
            db.execute('BEGIN')
            text, current = lookup(db,sector,shop,key)
            require(version==current,'정보가 변경되었습니다. 새로고침하세요.',409)
        with fixed.render_lock:
            pcm = fixed.render_fresh(text)
            require(pcm and len(pcm)%2==0,'음성이 비어 있습니다.')
            fixed.render.cache_clear()
            with closing(fixed.database()) as db,db:
                db.execute('BEGIN IMMEDIATE')
                require(lookup(db,sector,shop,key)==(text,version),'합성 중 변경되었습니다. 새로고침하세요.',409)
                if shop:
                    db.execute('INSERT OR REPLACE INTO s01_clips VALUES(?,?,?,?,?)',(sector,shop,key,text,pcm))
                elif version=='0':
                    db.execute('INSERT OR REPLACE INTO s01_base_audio VALUES(?,?,?,?)',(sector,key,text,pcm))
                else:
                    db.execute('UPDATE fixed_answers SET pcm=? WHERE sector=? AND id=? AND version=?',
                               (pcm,sector,key,version))
        return dict(ok=True)
