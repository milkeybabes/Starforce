import unittest
from starforce import Assets,Game,Bullet,Renderer
from enemies import Enemy
from test_starforce import ASSETS
class StageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.a=Assets(ASSETS)
 def game(self):
  g=Game(self.a);g.start();g.start_timer=0;g.active=True;return g
 def test_parallax(self):
  g=self.game();e=Enemy(4,25,0x32,100*256,100*256,0,0);g.enemies.slots[0]=e
  g.enemies.tick(1);g.enemies.tick(1);self.assertEqual(e.x,99)
  g.enemies.tick(-1);g.enemies.tick(-1);self.assertEqual(e.x,100)
 def test_direction(self):
  for score,sign in ((12300,-1),(12400,1)):
   g=self.game();g.score=score;g.boss.spawn();self.assertEqual(g.boss.letter.vx>0,sign>0)
 def test_boss_full(self):
  for killed in (True,False):
   g=self.game();g.ground.boss_requested=True;g.enemies.collide=lambda:False;g.boss.collide=lambda:False
   phases=set()
   for n in range(2500):
    g.tick();b=g.boss;phases.add(b.phase)
    if b.phase=='lighten':
     b.hit(Bullet(b.letter.x,b.letter.y));self.assertEqual(b.hits,0)
    if killed and b.phase=='moving' and not b.hits:
     for i in range(8):self.assertTrue(b.hit(Bullet(b.letter.x,b.letter.y)))
    if b.phase=='idle' and n:break
   self.assertLess(n,2499);self.assertTrue({'approach','darken','lighten','moving','restart'}<=phases);self.assertFalse(g.planes['bldg'].held)
   self.assertEqual(g.area,2 if killed else 1);self.assertEqual(g.score,21000 if killed else 0);self.assertEqual(g.ground.hits,0 if killed else 128)
   self.assertEqual(b.cleared,int(killed));self.assertEqual(b.escaped,int(not killed));self.assertEqual(Renderer(self.a).render(g).shape,(256,224,3))
 def test_larios_assembly(self):
  g=self.game();l=g.larios;l.start();phases=set()
  for n in range(700):
   l.tick();phases.add(l.phase)
   if l.phase=='complete':break
  self.assertEqual(n+1,256);self.assertEqual(phases,{'approach','cross','diag','complete'});self.assertEqual(l.center.code,0xc1)
  for _ in range(8):l.hit(Bullet(l.center.x,l.center.y))
  self.assertEqual(l.phase,'exploding');self.assertEqual(g.score,1000)
  for _ in range(37):l.tick()
  self.assertEqual(l.phase,'idle')
 def test_larios_debt_bonus(self):
  g=self.game();l=g.larios;l.start();l.hit(Bullet(120,0))
  for _ in range(128):l.tick()
  self.assertEqual(l.hits,255)
  for _ in range(8):l.hit(Bullet(120,64))
  self.assertEqual(l.hits,7);l.hit(Bullet(120,64));self.assertEqual(l.phase,'exploding');self.assertEqual(g.score,50000)
 def test_purser(self):
  g=self.game();e=Enemy(21,0x34,0x31,g.x*256,g.y*256,0,0,damp=10);g.enemies.slots[0]=e
  self.assertTrue(g.enemies.hit(Bullet(g.x,g.y)));g.enemies.maintain(e);self.assertEqual(e.code,0x85);self.assertFalse(g.enemies.collide());self.assertTrue(g.purser)
  g.update_bullets(True,0);self.assertEqual(g.bullets[0].speed,8)
 def test_air_hit_threshold(self):
  g=self.game();g.ground.hits=249;g.ground.tally_air_hit();self.assertTrue(g.ground.boss_requested)
if __name__=='__main__':unittest.main()
