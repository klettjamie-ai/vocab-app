# Synthetic-only checks for longer learned review spacing. Run: python tests/t10_v16.py
import json, tempfile
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright
BASE=Path(__file__).resolve().parent.parent
OUT=Path(tempfile.mkdtemp(prefix='tuvung-v16-'))
T0=datetime(2026,10,25,9,0,tzinfo=ZoneInfo('America/Los_Angeles'))
WORDS=['đi bộ','cà phê','học sinh','cảm ơn','đồng hồ','bệnh viện','gia đình','ăn cơm','điện thoại','buổi sáng','bạn bè','thư viện']
def deck(n=24):
 return {'format':'tuvung-words','version':3,'words':[{'id':f'w{i}','vi':WORDS[i%len(WORDS)]+f' {i}','en':f'synthetic meaning {i}','s':'learn','sent':{'vi':'Tôi chọn '+WORDS[i%len(WORDS)]+f' {i} hôm nay.','blank':WORDS[i%len(WORDS)]+f' {i}','en':f'I choose synthetic word {i} today.'}} for i in range(n)],'groups':[{'n':1,'title':'Synthetic test'}],'grammar':[{'id':f'g{i}','group':1,'pattern':'đang + V','explain':'Synthetic present progressive','distractors':['đã','sẽ'],'items':[{'vi':'Tôi [đang] học tiếng Việt.','en':'I am learning Vietnamese.'}]} for i in range(4)]}
(OUT/'synthetic-words.json').write_text(json.dumps(deck(),ensure_ascii=False))
(OUT/'learned-import.json').write_text(json.dumps({'format':'tuvung-words','version':3,'words':[{'id':'impL','vi':'từ đã thuộc','en':'already learned synthetic','s':'learned'}]},ensure_ascii=False))
CHECKS=[]
def chk(label,ok):
 CHECKS.append({'test':label,'pass':bool(ok)});print(('PASS ' if ok else 'FAIL ')+label,flush=True)
 if not ok:raise AssertionError(label)
def open_page(browser,state=None):
 ctx=browser.new_context(viewport={'width':390,'height':844},device_scale_factor=2,is_mobile=True,has_touch=True,locale='en-US',timezone_id='America/Los_Angeles',service_workers='block')
 ctx.route('**/*',lambda route:route.fulfill(status=200,content_type='text/html' if route.request.url.split('?')[0].endswith('/') else 'application/javascript' if '.js' in route.request.url else 'application/json',body=(BASE/('index.html' if route.request.url.split('?')[0].endswith('/') else route.request.url.split('?')[0].rsplit('/',1)[-1])).read_bytes()) if route.request.url.split('?')[0].rsplit('/',1)[-1] in ['','app.js','sw.js','manifest.webmanifest'] else route.fulfill(status=404,body=''))
 pg=ctx.new_page();pg.set_default_timeout(8000);pg.clock.install(time=T0)
 if state:pg.add_init_script("if(!localStorage.getItem('tuvung-state-v1'))localStorage.setItem('tuvung-state-v1',"+json.dumps(json.dumps(state))+");localStorage.setItem('tuvung-safe','1');")
 else:pg.add_init_script("localStorage.setItem('tuvung-safe','1');")
 pg.goto('http://vocab-audit.test/');pg.wait_for_function('window.__app')
 if not state:
  pg.set_input_files('#seedFile',str(OUT/'synthetic-words.json'));pg.wait_for_function('__app.S&&Object.keys(__app.S.cards).length===24')
 pg.clock.run_for(1600)
 return ctx,pg
def days_until(pg,due):
 return pg.evaluate('due=>Math.round((__app.dueInDays(due,0)-__app.dueInDays(Date.now(),0))/864e5)',due)
def grade_card(pg,wid,s,lv,g):
 return pg.evaluate('''({wid,s,lv,g})=>{const c=__app.S.cards[wid];c.s=s;c.lv=lv;c.due=Date.now();__app.grade(c,g);return JSON.parse(JSON.stringify(c))}''',{'wid':wid,'s':s,'lv':lv,'g':g})
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);ctx,pg=open_page(b)
 chk('learned first interval is 30 days',pg.evaluate('__app.learnedDays(0)')==30)
 chk('learned growth is ×3 then cap 180',pg.evaluate('[__app.learnedDays(1),__app.learnedDays(2),__app.learnedDays(3),__app.LEARNED_MAX/864e5]')==[90,180,180,180])
 # Learn / practiced grading stays on the old calendar.
 learn=grade_card(pg,'w0','learn',0,2)
 chk('learn success still becomes practiced tomorrow',learn['s']=='practiced' and learn['lv']==1 and days_until(pg,learn['due'])==1)
 p1=grade_card(pg,'w1','practiced',1,2)
 chk('practiced stage 1 still waits 2 days',p1['s']=='practiced' and p1['lv']==2 and days_until(pg,p1['due'])==2)
 p2=grade_card(pg,'w2','practiced',2,2)
 chk('practiced stage 2 still waits 4 days',p2['s']=='practiced' and p2['lv']==3 and days_until(pg,p2['due'])==4)
 promo=grade_card(pg,'w3','practiced',3,2)
 chk('practiced stage 3 still becomes learned',promo['s']=='learned' and promo['lv']==0)
 chk('newly learned first review is 30 days',days_until(pg,promo['due'])==30)
 # Successful learned reviews stretch further than the old 28/56/112/120 ladder.
 r0=grade_card(pg,'w4','learned',0,2)
 chk('first learned success waits 90 days',r0['s']=='learned' and r0['lv']==1 and days_until(pg,r0['due'])==90)
 r1=grade_card(pg,'w5','learned',1,2)
 chk('second learned success waits 180 days',r1['s']=='learned' and r1['lv']==2 and days_until(pg,r1['due'])==180)
 r2=grade_card(pg,'w6','learned',2,2)
 chk('later learned success stays at the 180-day cap',r2['s']=='learned' and r2['lv']==3 and days_until(pg,r2['due'])==180)
 # Missed and Kinda learned cards keep the old recovery behavior.
 miss=grade_card(pg,'w7','learned',2,0)
 chk('missed learned card still resets to learn now',miss['s']=='learn' and miss['lv']==0 and miss['due']<=pg.evaluate('Date.now()'))
 kinda=grade_card(pg,'w8','learned',1,1)
 chk('kinda on a learned card still retries tomorrow',kinda['s']=='learned' and kinda['lv']==1 and days_until(pg,kinda['due'])==1)
 # Manual move and a learned import use the new first interval.
 pg.evaluate("()=>{__app.S.cards.w9.s='learn';__app.S.cards.w9.lv=0}")
 pg.evaluate("move('w9','learned')")
 moved=pg.evaluate('JSON.parse(JSON.stringify(__app.S.cards.w9))')
 chk('moving a word to learned waits 30 days',moved['s']=='learned' and moved['lv']==0 and days_until(pg,moved['due'])==30)
 pg.click('nav button[data-v="more"]');pg.set_input_files('#impFile',str(OUT/'learned-import.json'));pg.clock.run_for(400)
 imported=pg.evaluate('JSON.parse(JSON.stringify(__app.S.cards.impL))')
 chk('importing a learned word waits 30 days',imported and imported['s']=='learned' and days_until(pg,imported['due'])==30)
 # Grammar uses the same learned scheduler.
 gpromo=pg.evaluate('''()=>{const c=__app.S.gram.g0;c.s='practiced';c.lv=3;c.due=Date.now();__app.grade(c,2);return JSON.parse(JSON.stringify(c))}''')
 chk('learned grammar first review is 30 days',gpromo['s']=='learned' and gpromo['lv']==0 and days_until(pg,gpromo['due'])==30)
 gnext=pg.evaluate('''()=>{const c=__app.S.gram.g0;c.s='learned';c.lv=0;c.due=Date.now();__app.grade(c,2);return JSON.parse(JSON.stringify(c))}''')
 chk('learned grammar then waits 90 days',gnext['lv']==1 and days_until(pg,gnext['due'])==90)
 # Session balance: due reviews still come first, and a not-yet-due learned card stays out.
 pg.evaluate('''()=>{const S=__app.S;S.goal=20;S.doneDay=today();S.doneCount=0;S.sessN=10;S.gon=false;Object.values(S.cards).forEach((c,i)=>{if(i<3){c.s='learned';c.lv=1;c.due=0}else if(i===3){c.s='learned';c.lv=0;c.due=__app.dueInDays(Date.now(),30)}else{c.s='learn';c.lv=0;c.due=0;c.seen=0;c.miss=0}})}''')
 q=pg.evaluate('__app.buildQueue(10).map(c=>({id:c.id,s:c.s}))')
 chk('due learned reviews still precede new words',len(q)==10 and all(x['s']=='learned' for x in q[:3]) and all(x['s']=='learn' for x in q[3:]))
 chk('a learned card scheduled 30 days out is not served early',not any(x['id']=='w3' for x in q))
 # Existing saved due dates are left alone on load.
 old_due=pg.evaluate('__app.dueInDays(Date.now(),14)')
 pg.evaluate('''(due)=>{const c=__app.S.cards.w10;c.s='learned';c.lv=0;c.due=due;c.seen=4;c.ok=4;c.miss=0;__app.saveNow()}''',old_due)
 before=pg.evaluate('JSON.parse(JSON.stringify(__app.S.cards.w10))')
 pg.reload();pg.wait_for_function('window.__app&&__app.S&&__app.S.cards.w10')
 after=pg.evaluate('JSON.parse(JSON.stringify(__app.S.cards.w10))')
 chk('reload keeps an already scheduled learned due date',after['s']=='learned' and after['lv']==0 and after['due']==before['due']==old_due and after['seen']==4)
 chk('saved learned card is not rewritten to the new interval',days_until(pg,after['due'])==14)
 ctx.close()
 # Booting v16 with a v15-shaped learned card keeps the old due date and stage.
 saved={'v':1,'goal':20,'sessN':20,'streak':0,'lastDay':None,'doneDay':'2026-10-25','doneCount':0,'cards':{'wL':{'id':'wL','vi':'từ cũ','en':'old learned synthetic','s':'learned','lv':2,'due':int(T0.timestamp()*1000)+14*86400000,'seen':6,'ok':5,'miss':1}}}
 ctx,pg=open_page(b,state=saved)
 kept=pg.evaluate('JSON.parse(JSON.stringify(__app.S.cards.wL))')
 chk('v15 learned progress is kept exactly',kept['s']=='learned' and kept['lv']==2 and kept['due']==saved['cards']['wL']['due'] and kept['seen']==6 and kept['ok']==5)
 ctx.close();b.close()
js=(BASE/'app.js').read_text();html=(BASE/'index.html').read_text();sw=(BASE/'sw.js').read_text();manifest=(BASE/'manifest.webmanifest').read_text()
chk('version label and cache are v16','Offline-ready · v16' in js and 'tuvung-v16' in sw and 'app.js?v=16' in html and 'app.js?v=16' in sw and 'tuvung-v15' not in sw)
chk('icons cache-busted to v16', all(s in html for s in ['favicon.ico?v=16','favicon-32.png?v=16','icon-180.png?v=16','icon-192.png?v=16','manifest.webmanifest?v=16']) and 'icon-192.png?v=16' in manifest)
chk('storage key unchanged','tuvung-state-v1' in js)
chk('practiced interval table unchanged','PRAC_IV=[10*MIN,1*DAY,2*DAY,4*DAY]' in js)
(OUT/'v16-assertions.json').write_text(json.dumps(CHECKS,ensure_ascii=False,indent=2))
print('ALL PASS',len(CHECKS))
