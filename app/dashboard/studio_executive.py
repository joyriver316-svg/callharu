"""Internal, aggregate-only monthly operating report, Korea time."""
from collections import defaultdict
from datetime import datetime

from fastapi import Request
from app.reports import studio_billing as billing
from app.reports.studio_performance import KST


def rate(n, d):
    return round(100*n/d, 2) if d else None


def report(db, now, cohort=None, movements=None):
    periods = billing.months(now)[::-1]
    users = {r[0] for r in db.execute('SELECT id FROM businesses')}
    joined = {}
    first = {}
    for uid, kind, ts in db.execute("SELECT uid,kind,first_at FROM trial_events WHERE first_at>0 AND first_at<=?", (now,)):
        month = datetime.fromtimestamp(ts, KST).strftime('%Y-%m')
        first[uid] = min(first.get(uid, month), month)
        if kind == 'join':
            joined[uid] = month

    accounts, usage = defaultdict(dict), defaultdict(dict)
    tiers, ever_paid = {}, set()
    for uid, month, tier, sales, cost in db.execute("""SELECT uid,period,tier,revenue,cost
            FROM billing_account WHERE period<=? ORDER BY period""", (periods[-1],)):
        if uid not in users:
            continue
        first[uid] = min(first.get(uid, month), month)
        if month < periods[0]:
            tiers[uid] = tier
            if tier:
                ever_paid.add(uid)
        else:
            accounts[month][uid] = tier, sales, cost
    for uid, month, calls, ms, answers in db.execute("""SELECT uid,period,calls,voice_ms,decisions
            FROM billing_usage WHERE period<=?""", (periods[-1],)):
        first[uid] = min(first.get(uid, month), month)
        if month >= periods[0]:
            usage[month][uid] = (calls, (ms+59999)//60000, answers)

    rows = []
    previous_revenue = {}
    paid = {uid for uid, tier in tiers.items() if tier}
    for month in periods:
        known = {uid for uid in users if first.get(uid, periods[-1]) <= month}
        prior = paid
        eligible = known - ever_paid
        cfg, revision = billing.tariff(db, month)
        totals = [0, 0, 0]
        entered_sales = estimated_sales = entered_cost = estimated_cost = 0
        estimates = paid_cost = 0
        revenues = {}
        for uid in known:
            before_sales = entered_sales + estimated_sales
            tier, revenue, cost = accounts[month].get(uid, (tiers.get(uid, 0), None, None))
            tiers[uid] = tier
            units = usage[month].get(uid, (0, 0, 0))
            for i, amount in enumerate(units):
                totals[i] += amount
            if revenue is not None:
                entered_sales += revenue
            elif tier:
                estimated_sales += billing.quote(cfg['plans'], units, tier)['prices'][tier]
            if movements is not None:
                revenues[uid] = entered_sales + estimated_sales - before_sales
            if cost is not None:
                entered_cost += cost
            else:
                estimated_cost += sum(n*c for n,c in zip(units, cfg['unit']))
            if tier:
                paid_cost += cost if cost is not None else sum(n*c for n,c in zip(units, cfg['unit']))
            estimates += int((tier and revenue is None) or (any(units) and cost is None))

        paid = {uid for uid in known if tiers[uid]}
        if movements is not None:
            # Partition the complete sales delta, including manual entries on free accounts.
            change = dict(new=0, returned=0, lost=0, continuing=0, other=0)
            for uid in revenues.keys() | previous_revenue.keys():
                if uid in paid and uid not in prior:
                    group = 'returned' if uid in ever_paid else 'new'
                elif uid in prior and uid not in paid:
                    group = 'lost'
                else:
                    group = 'continuing' if uid in paid else 'other'
                change[group] += revenues.get(uid,0) - previous_revenue.get(uid,0)
            movements[month] = change
            previous_revenue = revenues
        converted = len(paid - ever_paid)
        lost = len(prior - paid)
        kept = len(paid & prior)
        sales, cost = entered_sales + estimated_sales, entered_cost + estimated_cost
        first_month_paid = sum(joined.get(u)==month for u in paid-ever_paid)
        rows.append(dict(month=month,firstMonthPaid=first_month_paid,total=len(known),joined=sum(joined.get(u)==month for u in known),
            unknown=sum(u not in joined for u in known),free=len(known-paid),trial=len(eligible-paid),
            paid=len(paid),converted=converted,eligible=len(eligible),conversion=rate(converted,len(eligible)),
            returned=len((paid-prior)&ever_paid),prior=len(prior),lost=lost,kept=kept,
            churn=rate(lost,len(prior)),retention=rate(kept,len(prior)),
            sales=sales,cost=cost,profit=sales-cost,margin=rate(sales-cost,sales),
            complete=all(accounts[month].get(uid,(None,None))[1] is not None for uid in paid),
            enteredSales=entered_sales,enteredCost=entered_cost,estimatedSales=estimated_sales,
            estimatedCost=estimated_cost,estimates=estimates,example=not revision,
            units=totals,unitRates=cfg['unit'],paidCost=paid_cost))
        if cohort is not None and month==periods[-1]:
            cohort.update(paid=sorted(paid),trial=sorted(eligible-paid),joined=sorted(joined))
        ever_paid.update(paid)
    # Exclude the partial current month from trend estimates.
    recent = [r for r in rows[-4:-1] if r['total']]
    prior_count = sum(r['prior'] for r in recent)
    partial_cost = not any(r['paid'] for r in recent)
    cost_rows = [rows[-1]] if partial_cost else recent
    paid_months = sum(r['paid'] for r in cost_rows)
    cost = sum(r['paidCost'] for r in cost_rows)
    signups = sum(r['joined'] for r in recent)
    same_month = sum(r['firstMonthPaid'] for r in recent)
    base = dict(signups=signups,sameMonth=same_month,signupRate=rate(same_month,signups),
                month=periods[-1], history=[r['month'] for r in recent],
                plans=billing.NAMES[1:], prices=[plan[0] for plan in cfg['plans'][1:]],
                mix=[sum(tiers[u]==k for u in paid) for k in range(1,len(billing.NAMES))],
                example=not revision, paid=len(paid),
                new=round(sum(r['converted'] for r in recent)/len(recent),2) if recent else None,
                churn=rate(sum(r['lost'] for r in recent),prior_count),
                variable=round(cost/paid_months) if paid_months else None,
                partialCost=partial_cost,
                freeCost=round(sum(r['cost']-r['paidCost'] for r in cost_rows)/len(cost_rows)))
    return dict(rows=rows,now=now,forecast=base)


def install(portal):
    @portal.app.get('/api/executive')
    def dashboard(request: Request):
        portal.admin(request)
        with portal.database() as db:
            db.execute('BEGIN')
            return report(db, portal.now())
