import unittest
from starforce import Assets,Game,Bullet,Renderer
from enemies import Enemy,Wave
import late_enemies as late
from test_starforce import ASSETS

class LaterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.assets=Assets(ASSETS)
    def setUp(self):
        self.g=Game(self.assets);self.g.start();self.g.start_timer=0;self.g.active=True;self.q=self.g.enemies
    def test_all_rom_records_supported(self):
        b=self.assets.tables['enemy_waves'];self.assertEqual(len(b),1754)
        self.assertEqual({Wave.decode(b[i:i+6]).kind for i in range(0,len(b)-2,6)},set(range(22)))
        self.assertEqual(set(self.q.supported),set(range(22)))
    def test_obsess_split(self):
        e=Enemy(20,0x4e,0x34,120*256,100*256,0,0);self.q.slots[0]=e
        self.assertTrue(self.q.hit(Bullet(120,100)));self.assertEqual(self.g.score,500)
        self.q.maintain(e,0);self.assertEqual(sorted(n.vx for n in self.q.slots if n),[-512,-256,256,512]);self.assertTrue(all(n.phase==1 and n.code==0x66 for n in self.q.slots if n))
        self.q.hit(Bullet(120,100));self.assertEqual(self.g.score,500)
    def test_topper_four_hits(self):
        e=Enemy(16,0x54,0x32,120*256,100*256,0,0,damp=11);self.q.slots[0]=e
        for damp in (9,7,5):
            self.q.hit(Bullet(e.x,e.y));self.q.maintain(e,0);self.assertEqual(e.damp,damp);self.assertFalse(e.exploding)
        self.q.hit(Bullet(e.x,e.y));self.assertTrue(e.exploding);self.assertEqual(self.g.score,1000)
    def test_girard_smart_bomb(self):
        e=Enemy(15,0x78,0x31,120*256,100*256,0,0,damp=10);self.q.slots[0]=e;self.q.slots[1]=Enemy(0,8,0x32,50*256,60*256,0,0)
        for _ in range(8):self.q.hit(Bullet(e.x,e.y))
        self.assertTrue(self.q.slots[1].exploding);self.assertEqual(self.g.score,1000)
    def test_splitta_partners(self):
        w=Wave(16,4,18,0,1,1,0,0,0,384,8);e=Enemy(18,0x20,0x32,0,0,0,0);self.q.slots[0]=e;late.init(self.q,e,w,0)
        self.assertEqual(e.partner,5);self.assertTrue(self.q.slots[5].bottom)
        e.yf=self.q.slots[5].yf=100*256;self.q.hit(Bullet(e.x,e.y));self.q.maintain(e,0)
        self.assertEqual(e.hits,1);self.assertEqual(self.q.slots[5].phase,1)
    def test_full_wave_stream(self):
        last=-1;seen=set();g=self.g;q=self.q
        for n in range(100000):
            q.tick(0)
            if q.wave:seen.add(q.wave.kind)
            if n%30==0:
                for e in q.slots:
                    if e and not e.bomb and not e.exploding and e.kind!=22:q.hit(Bullet(e.x,e.y))
            if q.index<last:break
            last=q.index
        self.assertLess(n,99999);self.assertEqual(last,292);self.assertEqual(q.index,104);self.assertEqual(q.blocked,-1);self.assertEqual(seen,set(range(22)))
    def test_render_later_wave(self):
        self.q.index=30
        for _ in range(250):self.q.tick(0)
        self.assertTrue(any(e and e.kind==20 for e in self.q.slots));self.assertEqual(Renderer(self.assets).render(self.g).shape,(256,224,3))
