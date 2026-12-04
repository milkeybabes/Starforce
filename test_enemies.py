import unittest
from starforce import Assets, Game, Bullet, Renderer
from enemies import Wave, Enemy
from test_starforce import ASSETS
class EnemyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.assets=Assets(ASSETS)
    def setUp(self):
        self.g=Game(self.assets);self.g.start();self.g.start_timer=0;self.g.active=True;self.q=self.g.enemies
    def test_wave_decode(self):
        w=Wave.decode(self.assets.tables['enemy_waves'][:6]);self.assertEqual((w.delay,w.busy,w.kind,w.hook,w.interval,w.count,w.bombs,w.vy,w.damp),(80,1,1,2,8,8,0,256,9))
    def test_opening_delay(self):
        for _ in range(88):self.q.tick(0)
        self.assertEqual(self.q.spawned,0);self.q.tick(0);e=self.q.slots[0];self.assertEqual((e.xf,e.yf,e.vx),(0xc605,0,8));self.assertEqual(self.q.spawned,1)
        for _ in range(9):self.q.tick(0)
        self.assertEqual(self.q.spawned,2)
    def test_wave_fixed_point(self):
        e=Enemy(1,15,0x32,0xc605,0,8,256,9);self.q.maintain(e);self.assertEqual((e.xf,e.vx,e.yf),(0xc5e5,-32,256))
    def test_ettori(self):
        e=Enemy(13,63,0x32,0x3000,0,128,512,8)
        for _ in range(32):self.q.maintain(e)
        self.assertEqual((e.phase,e.y,e.code),(1,64,0x40))
        for _ in range(10):self.q.maintain(e)
        self.assertEqual((e.phase,e.vx),(2,384))
    def test_titta(self):
        e=Enemy(14,5,0x34,100*256,0,768,768,11)
        for _ in range(59):self.q.maintain(e)
        self.assertEqual((e.phase,e.y,e.vy),(1,177,-768))
        for _ in range(7):self.q.maintain(e)
        self.assertEqual(e.phase,2)
    def test_bomb(self):
        e=Enemy(1,15,0x32,40*256,40*256,0,256);self.q.create_bomb(e);b=self.q.slots[0]
        self.assertTrue(b.bomb);self.assertLess(max(abs(b.vx),abs(b.vy)),768);self.assertGreater(b.vy,0)
        self.assertFalse(self.q.hit(Bullet(40,40)))
    def test_hit_and_explosion(self):
        e=Enemy(14,5,0x34,40*256,100*256,0,256);self.q.slots[0]=e
        self.assertTrue(self.q.hit(Bullet(40,100)));self.assertEqual(self.g.score,200);self.assertEqual(e.code,0x95)
        for _ in range(31):self.q.tick(0)
        self.assertIsNone(self.q.slots[0])
    def test_collision(self):
        self.q.slots[0]=Enemy(1,15,0x32,self.g.x*256,self.g.y*256,0,0)
        self.g.tick();self.assertEqual(self.g.death_frame,0);self.assertEqual(self.g.deaths,1)
        for _ in range(33):self.g.tick()
        self.assertEqual(self.g.lives,2);self.assertEqual(self.g.start_timer,211)
    def test_all_opening_records(self):
        types=set()
        for i in range(5000):
            self.q.tick(0)
            types.update(e.kind for e in self.q.slots if e and not e.bomb)
            if self.q.index==16:break
        self.assertEqual(types,{0,1,4,13,14});self.assertEqual(self.q.wave.kind,17);self.assertEqual(self.q.spawned,110);self.assertEqual(self.q.bombs_spawned,30)
    def test_difficulty(self):
        self.q.difficulty=5;self.q.tick(0);w=self.q.wave;self.assertEqual((w.busy,w.delay,w.bombs),(15,16,1))
if __name__=='__main__':unittest.main()
