import unittest
from starforce import Assets,Game,MapPlane,Renderer
from enemies import Wave
from cabinet import Cabinet
from test_starforce import ASSETS
class LifecycleTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.a=Assets(ASSETS)
 def game(self,n=1,cycle=None):
  g=Game(self.a,cycle=cycle);g.player_number=n;return g
 def test_checkpoint(self):
  g=self.game();g.start();g.start_timer=0;g.active=True;g.score=12300;g.area=3
  for p in g.planes.values():
   p.restart=5 if p.name!='star' else 0;p.next_chunk=12;p.scroll=93;p.side=145
  g.enemies.index=12;w=Wave.decode(self.a.tables['enemy_waves'][:6]);w.ready=True;w.count=3;g.enemies.wave=w
  g.death_frame=32;g.tick();self.assertEqual(g.lives,2);self.assertEqual(g.score,12300);self.assertEqual(g.area,3)
  self.assertEqual(g.enemies.index,12);self.assertIs(g.enemies.wave,w);self.assertEqual(w.inter,180);self.assertEqual(w.count,3)
  for p in g.planes.values():self.assertEqual((p.scroll,p.side,p.strips_drawn),(0,128,16))
 def test_checkpoint_boss(self):
  g=self.game();g.boss.begin();g.restart_life();self.assertEqual(g.ground.hits,128);self.assertFalse(g.boss.active)
 def test_extend(self):
  g=self.game();g.add_score(49900);self.assertEqual(g.lives,3);g.add_score(100);self.assertEqual(g.lives,4);g.add_score(100);self.assertEqual(g.lives,4)
  for i,expected in enumerate(([50000,200000,500000],[100000,300000,800000],[50000,200000],[100000,300000],[50000],[100000],[200000],[])):
   g.extend_setting=i;g.reset();self.assertEqual(g.extend_points,expected)
 def test_two_player(self):
  c=Cabinet(self.game);c.coin();self.assertFalse(c.start(2));c.coin();self.assertTrue(c.start(2));p1,p2=c.players
  p1.score=2600;p1.start_timer=0;p1.active=True;p1.death_frame=32;c.tick();self.assertIs(c.g,p2);self.assertEqual(p1.lives,2);self.assertEqual(p2.score,0)
  p2.score=500;p2.start_timer=0;p2.active=True;p2.death_frame=32;c.tick();self.assertIs(c.g,p1);self.assertEqual(p1.score,2600);self.assertEqual(p2.score,500)
  self.assertEqual(Renderer(self.a).render(p1).shape,(256,224,3))
 def test_attract(self):
  c=Cabinet(self.game);seen=[];last=None
  for _ in range(15000):
   c.tick()
   if c.mode=='demo':
    self.assertEqual(c.g.score,0)
    if c.cycle!=last:seen.append(c.cycle);last=c.cycle
   if len(seen)==6:break
  self.assertEqual(seen,[0,1,2,3,4,0]);self.assertEqual(len(self.a.tables['attract_controls']),310)
 def test_hiscore(self):
  c=Cabinet(self.game);c.coin();c.start(1);c.g.score=128500;c.g.game_over=True;c.phase('over',1);c.tick();self.assertEqual(c.mode,'entry');self.assertEqual(c.records[0].score,128500)
  c.tick(right=True);c.tick(fire=True)
  for _ in range(30):c.tick()
  c.tick(fire=True)
  for _ in range(30):c.tick()
  c.tick(fire=True);self.assertEqual(c.mode,'entry_done');self.assertEqual(c.records[0].name,'BAA')
 def test_screens(self):
  c=Cabinet(self.game);r=Renderer(self.a)
  for mode in ('title','insert','ready','scores'):
   c.phase(mode);img=c.render(r,(True,True,True));self.assertEqual(img.shape,(256,224,3));self.assertGreater(img.sum(),0)
if __name__=='__main__':unittest.main()
