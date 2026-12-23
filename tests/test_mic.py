"""The microphone in the page: what the music of this browser and the sound of the device do from the press to the answer."""
import json, shutil, subprocess, unittest
from harness import SRC

WORLD = r"""
const W=%s,log=[];let T=0,timers=[],id=0;
const note=(...x)=>log.push([Math.round(T),...x]);
globalThis.setTimeout=(f,ms)=>{timers.push([T+(ms||0),++id,f]);return id;};globalThis.clearTimeout=n=>{timers=timers.filter(t=>t[1]!==n);};
Object.defineProperty(globalThis,'performance',{value:{now:()=>T}});globalThis.requestAnimationFrame=()=>0;globalThis.cancelAnimationFrame=()=>{};
const later=setImmediate,settle=()=>new Promise(r=>later(()=>later(r)));
async function until(t){for(;;){await settle();const n=timers.filter(x=>x[0]<=t).sort((a,b)=>a[0]-b[0]||a[1]-b[1])[0];if(!n)break;T=Math.max(T,n[0]);timers=timers.filter(x=>x!==n);n[2]();}T=t;}
const after=(ms,v)=>new Promise(r=>setTimeout(()=>r(v),ms));
class Ctx{constructor(){this.state='running';this.destination={out:this};this.vol=1;}
 get currentTime(){return T/1000;}resume(){this.state='running';return Promise.resolve();}close(){this.state='closed';return Promise.resolve();}
 createGain(){const c=this,g={gain:{get value(){return c.vol;},set value(v){c.vol=v;c.set=v;},cancelScheduledValues(){},setValueAtTime(){},linearRampToValueAtTime(v,at){c.vol=v;note('level',v);}},connect(){}};return g;}
 createBufferSource(){return {connect:to=>{this.to=to;},start:at=>note('speaks',this.set===undefined?1:+this.set.toFixed(3)),stop(){note('hushed');}};}
 createAnalyser(){return {fftSize:4,getFloatTimeDomainData(){}};}createMediaStreamSource(){return {connect(){}};}
 decodeAudioData(){return Promise.resolve({duration:W.speech/1000});}}
const window={AudioContext:Ctx},AC=Ctx,IOS=W.device==='iPad',ACX=[null,null],actx=new Ctx();let want=W.here,listening=W.here,held=null;
let type=W.type;const ses={get type(){return type;},set type(t){type=t;note('sound',t);}};
Object.defineProperty(globalThis,'navigator',{value:{userAgent:W.device,audioSession:W.device==='Android'||W.device==='PC'?undefined:ses,mediaDevices:{getUserMedia:async()=>{
 note('microphone');await after(300);if(W.refused){const e=new Error();e.name='NotAllowedError';throw e;}return {getTracks:()=>[{stop:()=>note('microphone off')}]};}}}});
class MediaRecorder{constructor(){this.state='inactive';this.mimeType='x';}start(){this.state='recording';}stop(){this.state='inactive';this.ondataavailable({data:{size:9}});setTimeout(()=>this.onstop(),30);}}
window.MediaRecorder=MediaRecorder;globalThis.MediaRecorder=MediaRecorder;globalThis.location={protocol:'https:'};globalThis.Blob=class{constructor(p){this.size=p.length*9;}};
const el=()=>({classList:{toggle(){},add(){},remove(){}},style:{},children:Array.from({length:7},()=>({style:{}})),textContent:'',addEventListener(){}}),els={};
const $=n=>els[n]=els[n]||el();$('vol').textContent=W.volume;globalThis.document={addEventListener(){}};
globalThis.fetch=async(u,o)=>{note('asks',u.slice(5));const say=u.startsWith('/api/voicesay');await after(u==='/api/voice'?W.thinks:say?W.makes:5);
 const d=u==='/api/voice'?{say:'Playing jazz',said:'Play jazz',acts:['station/3'],k:'abc'}:say?(W.answer?{sound:'AAAA'}:{spoken:true}):{ok:true};return {json:async()=>d};};
const refresh=()=>{};
%s
%s
(async()=>{waTo(actx);const press=t=>until(t).then(()=>{voDown();});
 await press(1000);await until(1000+W.holds);voUp();if(W.again){await press(W.again);await until(W.again+1500);voUp();}
 await until(20000);console.log(JSON.stringify({log,level:actx.vol,type,left:VO.ses}));})();
"""


@unittest.skipUnless(shutil.which('node'), 'node is not here')
class Mic(unittest.TestCase):
    def hold(self, device, **how):
        with open(SRC + '/radio-gui', encoding='utf-8') as f:
            page = f.read()
        music = page[page.index('const WAG=new WeakMap()'):page.index('function waKill()')]
        voice = page[page.index("const VOB=[$('vob')"):page.index('/* the side menu: which items')]
        w = {'device': device, 'here': True, 'type': 'playback' if how.get('here', True) else 'auto', 'refused': False, 'answer': True, 'volume': '100%',
             'holds': 2500, 'thinks': 600, 'makes': 100, 'speech': 1500, 'again': 0, **how}
        r = subprocess.run(['node', '-e', WORLD % (json.dumps(w), music, voice)], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.stderr, '')
        d = json.loads(r.stdout)
        self.log = d['log']
        self.assertEqual((d['level'], d['type'], d['left']), (1, w['type'], None), self.log)  # in the end all is as it was
        return self.log

    def at(self, *what, n=0):
        found = [t for t, *x in self.log if x[:len(what)] == list(what)]
        self.assertGreater(len(found), n, (what, self.log))
        return found[n]

    def not_there(self, *what):
        self.assertEqual([x for x in self.log if x[1:1 + len(what)] == list(what)], [])

    def test_ipad_that_plays(self):
        """Silent before the phone sound begins, and nothing is heard until it is over."""
        self.hold('iPad')
        self.assertLess(self.at('level', 0) + 100, self.at('sound', 'play-and-record'))
        self.assertLessEqual(self.at('sound', 'play-and-record'), self.at('microphone'))
        off, usual = self.at('microphone off'), self.at('sound', 'playback')
        self.assertGreaterEqual(usual, off)
        self.assertEqual([t for t, k, *_ in self.log if k == 'level' and self.at('level', 0) < t < usual + 600], [])
        self.assertGreaterEqual(self.at('level', 1), usual + 600)
        self.assertGreaterEqual(self.at('speaks'), usual + 600)
        self.at('asks', 'voiceon?here=1')
        self.at('asks', 'voicesay?ok=1&at=here&k=abc')

    def test_the_answer_waits_for_the_usual_sound(self):
        self.hold('iPad', thinks=5, makes=5)
        self.assertGreaterEqual(self.at('speaks'), self.at('sound', 'playback') + 600)
        self.assertLessEqual(self.at('level', .126), self.at('speaks'))  # the music is down for the answer
        self.assertGreaterEqual(self.at('level', 1, n=1), self.at('speaks') + 1500)

    def test_android_that_plays(self):
        self.hold('Android')
        self.assertLess(self.at('level', 0) + 100, self.at('microphone'))
        self.assertGreaterEqual(self.at('level', 1), self.at('microphone off') + 600)

    def test_computer_that_plays(self):
        """It goes down as on a speaker, at once, and comes back at once."""
        self.hold('PC')
        self.not_there('level', 0)
        self.assertGreaterEqual(self.at('level', .126), self.at('microphone'))
        self.assertLess(self.at('level', 1) - self.at('microphone off'), 50)
        self.assertLessEqual(self.at('level', .126, n=1), self.at('speaks'))

    def test_the_answer_is_as_loud_as_the_music(self):
        for volume, gain in (('100%', 1), ('50%', .125), ('30%', .027), ('', 1)):
            self.assertEqual([x[2] for x in self.hold('iPad', volume=volume) if x[1] == 'speaks'], [gain])

    def test_music_that_plays_somewhere_else(self):
        """The server lowers it, wherever it plays. Here only the sound of the device changes, and changes back."""
        for device in ('iPad', 'Mac', 'PC'):
            self.hold(device, here=False)
            self.not_there('level')
            self.at('asks', 'voiceon')
            self.at('asks', 'voicesay?ok=1&k=abc')
            self.not_there('asks', 'voiceon?here=1')
        self.hold('iPad', here=False)
        self.assertLess(self.at('sound', 'playback'), self.at('speaks'))
        self.assertGreaterEqual(self.at('sound', 'auto'), self.at('speaks') + 1500)

    def test_no_answer_is_spoken(self):
        self.hold('iPad', answer=False)
        self.not_there('speaks')
        self.assertEqual([x[2] for x in self.log if x[1] == 'level'], [0, 1])

    def test_let_go_too_soon_and_refused(self):
        for how in ({'holds': 50}, {'holds': 200}, {'holds': 600}, {'refused': True}):
            for device in ('iPad', 'PC'):
                self.hold(device, **how)
                self.not_there('asks', 'voice')

    def test_again_while_it_speaks(self):
        self.hold('iPad', speech=4000, again=6000)
        self.assertEqual(self.at('hushed'), 6000)
        second = [t for t, *x in self.log if x == ['level', 0]][1]
        self.assertLess(second, self.at('microphone', n=1))
        back = [t for t, *x in self.log if x == ['level', 1] and t > second]
        self.assertGreaterEqual(back[0], self.at('microphone off', n=1) + 600)


if __name__ == '__main__':
    unittest.main()
