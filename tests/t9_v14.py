# Synthetic-only checks for extra rounds past the daily goal, and for word audio. Run: python tests/t9_v14.py
import json, tempfile
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright
BASE=Path(__file__).resolve().parent.parent
OUT=Path(tempfile.mkdtemp(prefix='tuvung-v14-'))
T0=datetime(2026,10,25,9,0,tzinfo=ZoneInfo('America/Los_Angeles'))
WORDS=['đi bộ','cà phê','học sinh','cảm ơn','đồng hồ','bệnh viện','gia đình','ăn cơm','điện thoại','buổi sáng','bạn bè','thư viện']
def deck(n=24):
 return {'format':'tuvung-words','version':3,'words':[{'id':f'w{i}','vi':WORDS[i%len(WORDS)]+f' {i}','en':f'synthetic meaning {i}','s':'learn','sent':{'vi':'Tôi chọn '+WORDS[i%len(WORDS)]+f' {i} hôm nay.','blank':WORDS[i%len(WORDS)]+f' {i}','en':f'I choose synthetic word {i} today.'}} for i in range(n)],'groups':[{'n':1,'title':'Synthetic test'}],'grammar':[{'id':f'g{i}','group':1,'pattern':'đang + V','explain':'Synthetic present progressive','distractors':['đã','sẽ'],'items':[{'vi':'Tôi [đang] học tiếng Việt.','en':'I am learning Vietnamese.'}]} for i in range(4)]}
(OUT/'synthetic-words.json').write_text(json.dumps(deck(),ensure_ascii=False))
CHECKS=[]
def chk(label,ok):
 CHECKS.append({'test':label,'pass':bool(ok)});print(('PASS ' if ok else 'FAIL ')+label,flush=True)
 if not ok:raise AssertionError(label)
SPEECH=r'''
window.__speechLog=[];
window.__voices=[];
window.__voiceLive=null;
const ss={
 paused:false,speaking:false,pending:false,
 getVoices(){return window.__voiceLive!=null?window.__voiceLive:(window.__voices||[])},
 addEventListener(type,fn){window.__speechLog.push('on:'+type);ss['on'+type]=fn},
 cancel(){window.__speechLog.push('cancel');this.speaking=false;this.pending=false},
 resume(){window.__speechLog.push('resume');this.paused=false},
 pause(){window.__speechLog.push('pause');this.paused=true},
 speak(u){window.__speechLog.push({speak:String(u.text),lang:u.lang,rate:u.rate,voice:u.voice&&u.voice.lang||null});this.speaking=true}
};
Object.defineProperty(window,'speechSynthesis',{configurable:true,writable:true,value:ss});
window.SpeechSynthesisUtterance=function(text){this.text=text;this.lang='';this.rate=1;this.voice=null;this.volume=1};
window.__clips=[];
window.__clipMode='ok';
window.__cachePuts=[];
window.__fetches=[];
function FakeAudio(){this.playsInline=false;this.preload='';this.src='';this.referrerPolicy='';this.style={};this.onerror=null}
FakeAudio.prototype.setAttribute=function(k,v){this[k]=v};
FakeAudio.prototype.pause=function(){};
FakeAudio.prototype.play=function(){
  window.__clips.push({src:this.src,referrer:this.referrerPolicy,playsInline:!!this.playsInline,preload:this.preload});
  if(window.__clipMode==='reject'||window.__clipMode==='error'){
    const self=this,err=new Error('play failed');
    if(window.__clipMode==='error')queueMicrotask(function(){if(typeof self.onerror==='function')self.onerror(new Event('error'))});
    return Promise.reject(err);
  }
  return Promise.resolve();
};
window.Audio=FakeAudio;
window.fetch=function(url){
  window.__fetches.push(String(url));
  const bytes=new Uint8Array(240);bytes[0]=255;bytes[1]=243;bytes[2]=132;
  const blob=new Blob([bytes],{type:'audio/mpeg'});
  return Promise.resolve({ok:true,status:200,headers:{get:function(n){return String(n).toLowerCase()==='content-type'?'audio/mpeg':null}},blob:function(){return Promise.resolve(blob)}});
};
window.caches={
  open:function(){return Promise.resolve({put:function(req){window.__cachePuts.push(String(req.url||req));return Promise.resolve()},keys:function(){return Promise.resolve([])},match:function(){return Promise.resolve(undefined)}})},
  match:function(){return Promise.resolve(undefined)},
  keys:function(){return Promise.resolve([])}
};
'''
def open_page(browser):
 ctx=browser.new_context(viewport={'width':390,'height':844},device_scale_factor=2,is_mobile=True,has_touch=True,locale='en-US',timezone_id='America/Los_Angeles',service_workers='block')
 ctx.add_init_script(SPEECH+"localStorage.setItem('tuvung-safe','1');")
 ctx.route('**/*',lambda route:route.fulfill(status=200,content_type='text/html' if route.request.url.split('?')[0].endswith('/') else 'application/javascript' if '.js' in route.request.url else 'application/json',body=(BASE/('index.html' if route.request.url.split('?')[0].endswith('/') else route.request.url.split('?')[0].rsplit('/',1)[-1])).read_bytes()) if route.request.url.split('?')[0].rsplit('/',1)[-1] in ['','app.js','sw.js','manifest.webmanifest'] else route.fulfill(status=404,body=''))
 pg=ctx.new_page();pg.set_default_timeout(8000);pg.clock.install(time=T0)
 pg.goto('http://vocab-audit.test/');pg.wait_for_function('window.__app')
 pg.set_input_files('#seedFile',str(OUT/'synthetic-words.json'));pg.wait_for_function('__app.S&&Object.keys(__app.S.cards).length===24')
 pg.clock.run_for(1600)
 return ctx,pg
def secs(pg):
 return pg.evaluate('''()=>__app.sess?__app.sess.q.map(x=>{const c=x.c||__app.S.gram[x.g];return {s:c.s,g:!!x.g}}):null''')
def speaks(pg):
 return pg.evaluate('window.__speechLog.filter(x=>x&&x.speak)')
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);ctx,pg=open_page(b)
 # Root cause: the default allowance is still 0 after the goal, so buildQueue adds no new cards.
 pg.evaluate('''()=>{const S=__app.S;S.goal=5;S.doneDay=today();S.doneCount=5;S.sessN=10;S.gon=false;S.types={flash:true,pick:false,type:false};S.fdir="vi";Object.values(S.cards).forEach(c=>{c.s="learn";c.lv=0;c.due=0;c.seen=0;c.miss=0});Object.values(S.gram).forEach(c=>{c.s="learn";c.due=0;c.seen=0})}''')
 chk('allowance is 0 once the goal is met',pg.evaluate('Math.max(0,__app.S.goal-(__app.S.doneDay===today()?__app.S.doneCount:0))')==0)
 chk('default queue still adds no new cards past the goal',pg.evaluate('__app.buildQueue(20).length')==0)
 pg.evaluate('__app.startSession()')
 q=secs(pg)
 chk('extra round serves a full session of new words',q and len(q)==10 and all(x['s']=='learn' and not x['g'] for x in q))
 chk('extra round is marked so showCard keeps those words',pg.evaluate('__app.sess.extra===true&&__app.sess.i===0'))
 chk('extra round renders a card instead of ending',pg.evaluate('!$("card").hidden&&$("fvi").textContent.length>0&&$("fvi").textContent===__app.sess.q[0].c.vi'))
 # Due reviews still come first and are not crowded out.
 pg.evaluate('''()=>{const S=__app.S;Object.values(S.cards).forEach((c,i)=>{c.s=i<3?"practiced":"learn";c.lv=i<3?2:0;c.due=0;c.seen=i<3?4:0;c.miss=0});S.g.showMore=1;show("home")}''')
 chk('one more round is offered',pg.locator('#moreRound').is_visible())
 pg.click('#moreBtn')
 q=secs(pg)
 chk('one more round puts due reviews before new words',q and len(q)==10 and all(x['s']!='learn' for x in q[:3]) and all(x['s']=='learn' for x in q[3:]) and not any(x['g'] for x in q))
 pg.click('#quitBtn')
 pg.evaluate('''()=>{const S=__app.S;Object.values(S.cards).forEach(c=>{c.s="learn";c.due=0;c.seen=0;c.lv=0});show("home")}''')
 pg.click('#startBtn')
 q=secs(pg)
 chk('start study after the goal is not an empty session',q and len(q)==10 and all(x['s']=='learn' for x in q) and pg.evaluate('document.getElementById("v-study").classList.contains("on")'))
 # Nothing due and nothing new: still end the session, rather than inventing cards.
 pg.evaluate('''()=>{const S=__app.S;Object.values(S.cards).forEach(c=>{c.s="learned";c.due=__app.dueInDays(Date.now(),2)});Object.values(S.gram).forEach(c=>{c.s="learned";c.due=__app.dueInDays(Date.now(),2)});S.gon=false;show("home")}''')
 pg.click('#startBtn')
 chk('no invented cards when nothing is due',pg.evaluate('__app.sess===null') and pg.evaluate('document.getElementById("v-home").classList.contains("on")'))
 # A learn card scheduled tomorrow stays out; a due one is served.
 pg.evaluate('''()=>{const S=__app.S;Object.values(S.cards).forEach(c=>{c.s="learned";c.due=__app.dueInDays(Date.now(),2)});S.cards.w0.s="learn";S.cards.w0.seen=0;S.cards.w0.due=__app.dueInDays(Date.now(),1);S.gon=false;__app.startSession()}''')
 chk('extra round does not pull tomorrow’s new words',pg.evaluate('__app.sess===null'))
 pg.evaluate('''()=>{__app.S.cards.w0.due=0;__app.startSession()}''')
 chk('a due new word is served past the goal',pg.evaluate('__app.sess&&__app.sess.q.length===1&&__app.sess.q[0].c.id==="w0"'))
 # Until the goal is met, new cards still stop at the remaining allowance.
 pg.evaluate('''()=>{const S=__app.S;S.goal=10;S.doneCount=4;S.sessN=20;S.gon=false;Object.values(S.cards).forEach(c=>{c.s="learn";c.due=0;c.seen=0});__app.startSession()}''')
 chk('before the goal, new cards still stop at the allowance',pg.evaluate('__app.sess.q.length===6&&__app.sess.extra!==true&&__app.sess.q.every(x=>x.c&&x.c.s==="learn")'))
 # Grammar past the goal: due patterns first, then new ones. Not an empty session.
 pg.evaluate('''()=>{const S=__app.S;S.goal=5;S.doneCount=5;S.sessN=4;S.gon=true;Object.values(S.cards).forEach(c=>{c.s="learned";c.due=__app.dueInDays(Date.now(),4)});Object.values(S.gram).forEach((c,i)=>{c.s=i<2?"practiced":"learn";c.lv=i<2?1:0;c.due=0;c.seen=i<2?2:0});__app.startSession("gram")}''')
 q=secs(pg)
 chk('grammar past the goal still starts and reviews come first',q and len(q)==4 and all(x['g'] for x in q) and all(x['s']!='learn' for x in q[:2]) and all(x['s']=='learn' for x in q[2:]))
 # Answering in an extra round uses the same progress record and storage key.
 pg.evaluate('''()=>{const S=__app.S;S.goal=5;S.doneCount=5;S.doneDay=today();S.sessN=10;S.gon=false;S.types={flash:true,pick:false,type:false};S.fdir="vi";Object.values(S.cards).forEach(c=>{c.s="learn";c.lv=0;c.due=0;c.seen=0;c.ok=0;c.miss=0;delete c.last});show("home")}''')
 pg.click('#startBtn')
 wid=pg.evaluate('__app.sess.q[0].c.id')
 before_keys=pg.evaluate('id=>Object.keys(__app.S.cards[id]).sort()',wid)
 pg.click('#gradeRow button[data-g="2"]')
 after=pg.evaluate('''(id)=>({c:__app.S.cards[id],done:__app.S.doneCount,key:localStorage.getItem("tuvung-state-v1")!=null,extraOnS:"extra" in __app.S,extraOnC:"extra" in __app.S.cards[id]})''',wid)
 chk('extra-round answer keeps the card id and storage key',after['c']['id']==wid and after['c']['s']=='practiced' and after['c']['lv']==1 and after['c']['seen']==1 and after['done']==6 and after['key'] and not after['extraOnS'] and not after['extraOnC'])
 chk('card fields stay the saved shape',set(after['c'].keys())<=set(before_keys+['last']))
 pg.evaluate('__app.saveNow()');pg.reload();pg.wait_for_function('window.__app&&__app.S&&__app.S.cards.w0')
 chk('reload keeps extra-round progress',pg.evaluate('''(id)=>__app.S.cards[id].s==="practiced"&&__app.S.cards[id].lv===1&&__app.S.doneCount===6&&Object.keys(__app.S.cards).length===24''',wid))
 # showCard still refuses unseen new cards that were not chosen for an extra round.
 pg.evaluate('''()=>{const S=__app.S;S.goal=5;S.doneCount=5;S.doneDay=today();const c=S.cards.w1;c.s="learn";c.seen=0;c.due=0;c.lv=0;sess={q:[{c,t:"flash",d:"vi"}],i:0};showCard()}''')
 chk('non-extra queue still skips new cards after the goal',pg.evaluate('__app.sess===null'))
 pg.evaluate('''()=>{const c=__app.S.cards.w1;c.s="learn";c.seen=0;c.due=0;sess={q:[{c,t:"flash",d:"vi"}],i:0,extra:true};show("study");showCard()}''')
 chk('extra queue shows the new card',pg.evaluate('__app.sess&&__app.sess.i===0&&$("fvi").textContent===__app.S.cards.w1.vi'))
 # Audio: a clip is created and play()ed in the tap. Speech synthesis is only the fallback.
 def clips(pg):
  return pg.evaluate('window.__clips.slice()')
 def clear_audio(pg):
  pg.evaluate('window.__clips.length=0;window.__speechLog.length=0;$("toast").textContent="";$("toast").classList.remove("on","long")')
 def tts_for(pg,src,text):
  return pg.evaluate('''(o)=>!!(o.src&&o.src.includes("getvoice.php")&&o.src.includes("tl=vi")&&o.src.includes("t="+encodeURIComponent(o.text)))''',{'src':src,'text':text})
 def played(pg,src,text):
  return bool(src) and (src.startswith('blob:') or tts_for(pg,src,text))
 clear_audio(pg)
 pg.evaluate('''()=>{const c=__app.S.cards.w0;c.s="practiced";c.lv=2;c.seen=4;c.ok=3;c.miss=0;sess={q:[{c,t:"flash",d:"vi"}],i:0};show("study");showCard()}''')
 pg.click('#say1')
 said=clips(pg)
 word=pg.evaluate('__app.S.cards.w0.vi')
 chk('front speaker plays a Vietnamese clip once',len(said)==1 and tts_for(pg,said[0]['src'],word) and said[0]['referrer']=='no-referrer' and said[0]['playsInline'] and said[0]['preload']=='auto')
 chk('speaker tap does not flip the card',pg.evaluate('!$("card").classList.contains("flip")'))
 chk('a playing clip does not start speech synthesis',not speaks(pg))
 pg.click('#fvi')
 chk('tapping the word still flips',pg.evaluate('$("card").classList.contains("flip")'))
 clear_audio(pg)
 pg.click('#say2')
 back=clips(pg)
 chk('back speaker replays the cached clip and stays flipped',len(back)==1 and back[0]['src'].startswith('blob:') and pg.evaluate('document.getElementById("card").classList.contains("flip")'))
 # English front hides the front speaker; the back still speaks Vietnamese, not the gloss.
 pg.evaluate('''()=>{const c=__app.S.cards.w0;sess={q:[{c,t:"flash",d:"en"}],i:0};show("study");showCard()}''')
 chk('english front hides the speaker',pg.locator('#say1').is_hidden())
 pg.click('#card')
 clear_audio(pg)
 pg.click('#say2')
 en=clips(pg)
 chk('english-front card still speaks Vietnamese',len(en)==1 and played(pg,en[0]['src'],pg.evaluate('__app.S.cards.w0.vi')) and 'synthetic' not in en[0]['src'])
 # A swipe that starts on the speaker does not grade.
 swipe=pg.evaluate('''()=>{const c=__app.S.cards.w0;c.s="practiced";c.lv=2;c.seen=5;c.ok=4;c.miss=0;delete c.last;sess={q:[{c,t:"flash",d:"vi"}],i:0};show("study");showCard();const before=JSON.stringify(c);const el=$("say1");for(const [name,key,x] of [["touchstart","touches",220],["touchend","changedTouches",40]]){const e=new Event(name,{bubbles:true,cancelable:true});Object.defineProperty(e,key,{value:[{clientX:x,clientY:180}]});el.dispatchEvent(e)}return {same:JSON.stringify(c)===before,flip:$("card").classList.contains("flip")}}''')
 chk('speaker swipe does not grade or flip',swipe['same'] and not swipe['flip'])
 graded=pg.evaluate('''()=>{const c=__app.S.cards.w0;const before=c.s;const el=$("fvi");for(const [name,key,x] of [["touchstart","touches",220],["touchend","changedTouches",40]]){const e=new Event(name,{bubbles:true,cancelable:true});Object.defineProperty(e,key,{value:[{clientX:x,clientY:180}]});el.dispatchEvent(e)}return before==="practiced"&&c.s==="learn"}''')
 chk('swipe on the word still grades',graded)
 # Word list, pick reveal, type reveal, grammar reveal, grammar model.
 pg.click('nav button[data-v="words"]')
 pg.click('#wtabs button[data-s="learn"]')
 listed=pg.locator('#wlist .say').first
 listed_text=listed.get_attribute('data-say')
 clear_audio(pg)
 listed.click()
 got=clips(pg)
 chk('word list speaker',got and played(pg,got[0]['src'],listed_text) and listed_text)
 pg.evaluate('''()=>{const c=__app.S.cards.w3;c.s="learn";c.seen=0;c.due=0;sess={q:[{c,t:"pick"}],i:0,extra:true};show("study");showCard()}''')
 pg.locator('#pOpts button').first.click()
 prev=pg.locator('#pRev .say').get_attribute('data-say')
 clear_audio(pg)
 pg.click('#pRev .say')
 chk('pick reveal speaker',clips(pg) and played(pg,clips(pg)[0]['src'],prev) and 'hôm nay' in prev)
 pg.evaluate('''()=>{const c=__app.S.cards.w4;c.s="learn";c.seen=0;sess={q:[{c,t:"type"}],i:0,extra:true};show("study");showCard()}''')
 pg.fill('#tIn','zzzz qqqq');pg.click('#tCheck')
 tword=pg.locator('#tRev .say').get_attribute('data-say')
 clear_audio(pg)
 pg.click('#tRev .say')
 chk('typed-answer speaker',clips(pg) and played(pg,clips(pg)[0]['src'],tword) and tword==pg.evaluate('__app.S.cards.w4.vi'))
 pg.evaluate('''()=>{const c=__app.S.gram.g0;c.s="practiced";c.lv=1;c.due=0;sess={q:[{g:"g0",t:"choose"}],i:0,extra:true};show("study");showCard()}''')
 pg.locator('#gOpts button').first.click()
 gword=pg.locator('#gRev .say').get_attribute('data-say')
 clear_audio(pg)
 pg.click('#gRev .say')
 chk('grammar reveal speaker',clips(pg) and played(pg,clips(pg)[0]['src'],gword) and gword=='Tôi đang học tiếng Việt.')
 pg.evaluate('''()=>{sess={q:[{g:"g0",t:"build"}],i:0,extra:true};show("study");showCard()}''')
 pg.click('#gShow')
 clear_audio(pg)
 pg.click('#gRev .say')
 chk('grammar model speaker',clips(pg) and played(pg,clips(pg)[0]['src'],'Tôi đang học tiếng Việt.'))
 # Test sound, in-memory clip cache, and speech only after the clip fails.
 pg.click('nav button[data-v="more"]')
 chk('test sound button is on More',pg.locator('#testSnd').is_visible() and 'Test sound' in pg.locator('#testSnd').inner_text())
 clear_audio(pg)
 pg.click('#testSnd')
 chk('test sound plays a Vietnamese clip',len(clips(pg))==1 and tts_for(pg,clips(pg)[0]['src'],'xin chào') and not speaks(pg))
 cached=pg.evaluate('''async ()=>{
  window.__clips.length=0; window.__cachePuts.length=0; window.__fetches.length=0;
  __app.speak("alpha");
  const first=window.__clips[0].src;
  for(let i=0;i<12;i++)await Promise.resolve();
  window.__clips.length=0;
  __app.speak("alpha");
  return {first, second:window.__clips[0].src, fetches:window.__fetches.length, puts:window.__cachePuts.slice()};
 }''')
 chk('played clip is cached in memory and Cache API',cached['first'].startswith('https://') and 'getvoice.php' in cached['first'] and cached['second'].startswith('blob:') and cached['fetches']==1 and len(cached['puts'])==1 and 't=alpha' in cached['puts'][0])
 # Voice list: used only when the clip cannot play. Empty list is not “no Vietnamese voice”.
 pg.evaluate('window.__clipMode="reject"')
 matrix=pg.evaluate(r'''async ()=>{
  const ss=speechSynthesis, out={};
  const flush=async()=>{for(let i=0;i<8;i++)await Promise.resolve()};
  const reset=()=>{window.__speechLog.length=0;$("toast").textContent="";$("toast").classList.remove("on","long")};
  reset();
  const before=window.__speechLog.length;
  __app.speak("   ");
  await flush();
  out.blank=window.__speechLog.length===before&&$("toast").textContent==="";
  reset(); ss.paused=false; ss.speaking=false; ss.pending=false;
  __app.speak("alpha");
  await flush();
  out.empty={log:window.__speechLog.slice(),toast:$("toast").textContent,on:$("toast").classList.contains("on")};
  reset(); ss.paused=true; ss.speaking=false;
  __app.speak("beta");
  await flush();
  out.paused=window.__speechLog.slice();
  reset(); ss.paused=false; ss.speaking=true;
  __app.speak("gamma");
  await flush();
  out.stuck=window.__speechLog.slice();
  const origCancel=ss.cancel;
  ss.cancel=()=>{window.__speechLog.push("cancel");throw new Error("stuck")};
  reset(); ss.speaking=true;
  let threw=false; try{__app.speak("delta")}catch(e){threw=true}
  await flush();
  out.cancelThrew={threw,log:window.__speechLog.slice()};
  ss.cancel=origCancel; ss.speaking=false;
  const origVoices=ss.getVoices;
  ss.getVoices=()=>{throw new Error("no voices")};
  reset();
  try{__app.speak("epsilon")}catch(e){}
  await flush();
  out.voicesThrow={log:window.__speechLog.slice(),toast:$("toast").textContent};
  ss.getVoices=origVoices;
  window.__voiceLive=[{lang:"vi-VN",name:"Linh"}];
  ss.onvoiceschanged();
  window.__voiceLive=[];
  reset(); ss.paused=false; ss.speaking=false; ss.pending=false;
  __app.speak("zeta");
  await flush();
  out.cached={log:window.__speechLog.slice(),toast:$("toast").textContent,live:ss.getVoices().length};
  window.__voiceLive=[{lang:"en-US",name:"Sam"}];
  ss.onvoiceschanged();
  reset(); ss.paused=false; ss.speaking=false; ss.pending=false;
  __app.speak("eta");
  await flush();
  out.novi={log:window.__speechLog.slice(),toast:$("toast").textContent,long:$("toast").classList.contains("long")};
  window.__voiceLive=null;
  return out;
 }''')
 chk('blank text does not speak or warn',matrix['blank'])
 chk('empty voice list still speaks and does not warn',len(matrix['empty']['log'])>=1 and matrix['empty']['log'][0]['speak']=='alpha' and matrix['empty']['log'][0]['voice'] is None and matrix['empty']['toast']=='' and not matrix['empty']['on'] and 'cancel' not in matrix['empty']['log'])
 chk('paused engine is resumed before speak',matrix['paused'][0]=='resume' and matrix['paused'][1]['speak']=='beta' and 'cancel' not in matrix['paused'])
 chk('stuck engine is cancelled then spoken',matrix['stuck'][0]=='cancel' and matrix['stuck'][1]=='resume' and matrix['stuck'][2]['speak']=='gamma')
 chk('a throwing cancel still reaches speak',matrix['cancelThrew']['threw'] is False and any(x and x.get('speak')=='delta' for x in matrix['cancelThrew']['log'] if isinstance(x,dict)))
 chk('getVoices throwing still speaks when none are known',any(isinstance(x,dict) and x.get('speak')=='epsilon' for x in matrix['voicesThrow']['log']) and 'Spoken Content' not in matrix['voicesThrow']['toast'])
 cached_say=next(x for x in matrix['cached']['log'] if isinstance(x,dict) and x.get('speak'))
 chk('voice cached from voiceschanged is used when getVoices is empty again',matrix['cached']['live']==0 and cached_say['speak']=='zeta' and cached_say['voice']=='vi-VN' and cached_say['lang']=='vi-VN' and matrix['cached']['toast']=='' and 'cancel' not in matrix['cached']['log'])
 chk('clip and voice both failing explains internet and the iOS voice setting', 'Check your internet' in matrix['novi']['toast'] and 'Spoken Content' in matrix['novi']['toast'] and 'Vietnamese' in matrix['novi']['toast'] and matrix['novi']['long'] and not any(isinstance(x,dict) and x.get('speak') for x in matrix['novi']['log']))
 chk('voiceschanged is hooked up',pg.evaluate('typeof speechSynthesis.onvoiceschanged==="function"'))
 ctx.close();b.close()
js=(BASE/'app.js').read_text();html=(BASE/'index.html').read_text();sw=(BASE/'sw.js').read_text();manifest=(BASE/'manifest.webmanifest').read_text()
chk('version label and cache are v15','Offline-ready · v15' in js and 'tuvung-v15' in sw and 'app.js?v=15' in html and 'app.js?v=15' in sw and 'tuvung-v14' not in sw and 'tuvung-v14' not in html)
chk('service worker lets cross-origin audio through',"if(u.origin!==location.origin)return" in sw and sw.find('respondWith')>sw.find('u.origin!==location.origin') and "x!=='tuvung-audio'" in sw)
chk('voice hint is in the app','iOS Settings > Accessibility > Spoken Content > Voices > Vietnamese' in js)
chk('storage key unchanged','tuvung-state-v1' in js)
chk('theme stays black and white','content="#0A0A0A"' in html and '"theme_color":"#0A0A0A"' in manifest and '#fdf6ff' not in html)
(OUT/'v14-assertions.json').write_text(json.dumps(CHECKS,ensure_ascii=False,indent=2))
print('ALL PASS',len(CHECKS))
