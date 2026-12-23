"""The wave of a song: the player bar shows the one of the player, made to fit."""
import json, shutil, subprocess, unittest
from harness import SRC


@unittest.skipUnless(shutil.which('node'), 'node is not here')
class Wave(unittest.TestCase):
    def draw(self, levels, played, *sizes):
        """What the page draws in the player and in the bar: for each line where it starts, how high, and whether it was played."""
        with open(SRC + '/radio-gui', encoding='utf-8') as f:
            page = f.read()
        js = page[page.index('function drawWave('):page.index("window.addEventListener('resize',()=>drawWave")]
        r = subprocess.run(['node', '-e', """
const canvas=([w,h])=>{const lines=[];let now=[];return {clientWidth:w,clientHeight:h,lines,getContext:()=>({setTransform(){},clearRect(){lines.length=0},
 beginPath(){now=[]},rect(x,y,a,b){now.push([x/w,b/h,Math.abs(y+b/2-h/2)<.01])},fill(){now.forEach(l=>lines.push([...l,this.globalAlpha===1]))},
 fillRect(x,y,a,b){lines.push([x/w,b/h,Math.abs(y+b/2-h/2)<.01,this.globalAlpha===1])}})};};
const [WV,f,...sizes]=%s,both=sizes.map(canvas),window={devicePixelRatio:2},document={},$=n=>both[n==='wave'?0:1];let wvF=0;
globalThis.getComputedStyle=()=>({getPropertyValue:()=>'#fff'});
%s
drawWave(f);console.log(JSON.stringify(both.map(c=>c.lines.sort((a,b)=>a[0]-b[0]))));""" % (json.dumps([levels, played, *sizes]), js)], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.stderr, '')
        return json.loads(r.stdout)

    def test_the_bar_has_the_shape_of_the_player(self):
        # silence, then loud with a quiet part, then a slow end: each on a scale of its own, they looked like two songs
        song = [-40.0] * 8 + [-9 - (i % 7) / 4 for i in range(150)] + [-16.0] * 40 + [-8 - (i % 11) / 5 for i in range(700)] + [-9 - i / 3 for i in range(102)]
        for bar in (90, 140, 250, 452, 730, 1500):
            top, small = self.draw(song, .4, (730, 44), (bar, 36))
            self.assertEqual(len(top), 200)
            self.assertGreater(len(small), 199)
            for i, (at, high, middle, _) in enumerate(small):
                self.assertAlmostEqual(at, (i + .15) / len(small))
                self.assertAlmostEqual(high, top[i * 200 // len(small)][1], delta=.002, msg=f'{bar} px wide, line {i}')
                self.assertTrue(middle)
            for lines in (top, small):
                self.assertEqual([p for *_, p in lines], [i < .4 * len(lines) for i in range(len(lines))])

    def test_in_a_wide_window_the_lines_stay_thin(self):
        self.assertEqual([len(self.draw([-9.0, -20.0] * 500, .4, (730, 44), (w, 36))[1]) for w in (140, 1500)], [200, 375])

    def test_a_player_that_is_closed(self):
        top, bar = self.draw([-9.0, -20.0] * 500, .4, (0, 0), (300, 36))
        self.assertEqual((len(top), len(bar)), (0, 200))


if __name__ == '__main__':
    unittest.main()
