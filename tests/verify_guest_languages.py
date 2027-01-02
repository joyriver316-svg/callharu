"""Mobile booking UI with local fixtures, no network or messages."""
from playwright.sync_api import sync_playwright
from pathlib import Path
from urllib.parse import urlsplit
import re,time
root=Path(__file__).resolve().parents[1]
def route(r):
 path=urlsplit(r.request.url).path
 if path=='/':
  return r.fulfill(content_type="text/html",body=(root/'talk/index.html').read_text('utf8').replace('<script defer src="main.js">','<link rel="stylesheet" href="assets/roles.css"><script defer src="assets/roles.js"></script><script defer src="main.js">'))
 if path=='/api/member':return r.fulfill(json={'role':'guest'})
 if path=='/api/talk/phone':
  d=r.request.post_data_json
  shop='하루헤어 강남점'
  if d['action']=='list':
   return r.fulfill(json=dict(shops=[dict(code='9801',name=shop,demo=True,booking=True,questions=[])],languages=['ko','ja','en','zh-Hans','zh-Hant','vi','th']))
  if d['action']=='booking':
   op=d['op']
   slot=int(time.time())+86400
   row=dict(shop=shop,service='커트',demo=True,startAt=slot,status='confirmed',ticket='abc')
   b=dict(template='미용실',mode='auto',staff=[dict(name='기본',id='main',serviceIds=['visit'])],services=[dict(id='visit',name='커트')],today='2027-01-02',date='2027-01-03',time='')
   return r.fulfill(json={'start':dict(booking=b,conversation='test'),'slots':dict(slots=[slot]),'prepare':dict(requestKey='abc'),'confirm':dict(status='confirmed'),'code':dict(code='123456'),'mine':dict(bookings=[row]),'times':dict(slots=[slot+1800]),'move':dict(booking=dict(row,startAt=slot+1800)),'cancel':dict(booking=dict(row,status='cancelled',ticket=None))}[op])
 file=(root/'app/stores'/Path(path).name if path.startswith('/assets/store_') else root/'talk'/path.lstrip('/'))
 return r.fulfill(path=file) if file.is_file() else r.abort()
def exercise(page,i):
 q=page.locator
 page.goto('http://localhost/',wait_until='domcontentloaded')
 page.set_default_timeout(8500)
 q('[data-action="reserve:0"]').first.wait_for()
 q('[data-action=langs]').click()
 q('[data-action="lang:'+str(i)+'"]').click()
 assert q('[data-action="reserve:0"]').first.inner_text().strip()
 if i>=7:
  assert q('[data-action^="dial:"],[data-action^="voice:"],[data-action^="callback:"]').count()==0
  assert q('[data-action^="chat:"]').count()
  q('[data-action="shop:0"]').first.click()
  assert q('#sheet [data-action^="voice:"],#sheet [data-action^="dial:"],#sheet [data-action^="callback:"]').count()==0
  q('#sheet [data-action=close]').click()
 q('[data-action="reserve:0"]').first.click()
 q('[name=option]').select_option(value='기본')
 q('[name=time] option').nth(1).wait_for(state='attached')
 q('[name=time]').select_option(index=1)
 q('[name=customerName]').fill('Tester')
 q('[name=phone]').fill('visitor@example.test')
 def check(sel):
  text=q(sel).inner_text().replace('하루헤어 강남점','')
  assert 'undefined' not in text and (not i or not re.search('[가-힣]',text)),text
 check('#sheet')
 q('#guestIntake form button').click()
 q('#guestIntake section button.primary').wait_for()
 check('#sheet')
 q('#guestIntake section button.primary').click()
 q('#guestIntake > button').click()
 q('.guestMine input[name=phone]').fill('visitor@example.test')
 q('button[name=send]').click()
 q('[name=otp]').fill('123456')
 check('.guestMine')
 q('button[name=check]').click()
 q('.guestActions button').first.click()
 q('select[name=time] option').nth(1).wait_for(state='attached')
 check('.guestMine')
 q('select[name=time]').select_option(index=1)
 q('.guestMine form button[type=submit]').click()
 q('.guestMine article form').wait_for(state='detached')
 q('.guestActions button').last.click()
 check('.guestMine')
 q('.guestMine form button[type=submit]').click()
 q('.guestMine article form').wait_for(state='detached')
 check('.guestMine')
 print(i,q('.guestMine article b').inner_text(),flush=True)
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True)
 page=b.new_page(locale='ko-KR',viewport={'width':375,'height':812},service_workers='block')
 page.on('pageerror',lambda e:print(e,flush=True))
 page.route('**/*',route)
 try:
  for i in [9,10,*range(9)]:exercise(page,i)
 except Exception:
  print(page.locator('body').inner_text()[-480:])
  raise
 finally:b.close()
