"""Owner-only booking metrics. No customer fields or free text leave the database."""
from datetime import datetime, timedelta
from math import ceil
from statistics import median

from fastapi import HTTPException

from core.bookings.store_schedule import SEOUL


def bucket(days):
    return dict(requests=0, confirmed=0, cancelled=0, declined=0, pending=0,
                completed=0, noShow=0, manual=0, daily=[0]*days, times=[],
                messages=dict(accepted=0, simulated=0, failed=0, unknown=0, waiting=0, skipped=0))


def report(db, uid, days, now):
    if days not in (7, 14, 30):
        raise HTTPException(422, '7일, 14일 또는 30일을 선택하세요.')
    today = datetime.fromtimestamp(now, SEOUL).replace(hour=0, minute=0, second=0, microsecond=0)
    first = today - timedelta(days=days-1)
    start = int(first.timestamp())
    channels = {key:bucket(days) for key in ('all','owner','web','phone')}

    def groups(source):
        yield channels['all']
        if source in ('owner','web','phone'):
            yield channels[source]

    # A later cancellation must not erase an earlier confirmation.
    rows = db.execute("""SELECT b.source,b.mode,b.created_at,b.status,
            MIN(CASE WHEN e.action IN ('confirm','confirm_external','decline','cancel','move','approve_change','reject_change')
                     THEN e.at END) AS first_action,
            MAX(CASE WHEN e.action IN ('confirm','confirm_external') THEN 1 ELSE 0 END) AS approved
        FROM store_bookings b LEFT JOIN store_booking_events e ON e.uid=b.uid AND e.booking_id=b.id
        WHERE b.uid=? AND b.created_at BETWEEN ? AND ?
        GROUP BY b.id,b.source,b.mode,b.created_at,b.status""", (uid,start,now))
    for row in rows:
        auto = row['mode']=='auto' and row['source'] in ('web','phone')
        confirmed = auto or row['approved'] or row['status'] in ('confirmed','completed','no_show')
        for group in groups(row['source']):
            group['requests'] += 1
            group['daily'][(row['created_at']-start)//86400] += 1
            group['confirmed'] += int(confirmed)
            group['manual'] += int(row['mode']=='naver_manual')
            group['pending'] += int(row['status']=='requested')
            group['cancelled'] += int(row['status']=='cancelled')
            group['declined'] += int(row['status']=='declined')
            if auto or row['first_action'] is not None:
                group['times'].append(0 if auto else max(0,row['first_action']-row['created_at']))

    # Visit results are grouped by appointment date, independently of intake date.
    for row in db.execute("""SELECT source,status,COUNT(*) AS n FROM store_bookings
            WHERE uid=? AND start_at BETWEEN ? AND ? AND status IN ('completed','no_show')
            GROUP BY source,status""",(uid,start,now)):
        for group in groups(row['source']):
            group['completed' if row['status']=='completed' else 'noShow'] += row['n']

    for row in db.execute("""SELECT b.source,j.state,COUNT(*) AS n FROM store_booking_outbox j
            JOIN store_bookings b ON b.uid=j.uid AND b.id=j.booking_id
            WHERE b.uid=? AND b.created_at BETWEEN ? AND ? AND j.recipient_role='customer'
            GROUP BY b.source,j.state""",(uid,start,now)):
        for group in groups(row['source']):
            key = 'waiting' if row['state'] in ('pending','claimed','sending') else row['state']
            if key in group['messages']:
                group['messages'][key] += row['n']

    for group in channels.values():
        times = sorted(group.pop('times'))
        group['processed'] = len(times)
        group['median'] = median(times) if times else None
        group['p90'] = times[ceil(len(times)*0.9)-1] if times else None
    return dict(start=first.date().isoformat(), end=today.date().isoformat(), channels=channels)
