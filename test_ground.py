import unittest
from test_starforce import ASSETS
from starforce import Assets,Game,Bullet,Renderer
from ground import Explosion

class GroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.assets=Assets(ASSETS)
    def setUp(self):
        self.g=Game(self.assets,enemies=False);self.g.start();self.g.start_timer=0;self.g.active=True
        self.p=self.g.planes['bldg'];self.p.vram.fill(0);self.q=self.g.ground
        self.addr=0x108
    def hit(self,tile=None,addr=None):
        addr=self.addr if addr is None else addr
        if tile is not None:self.p.vram[addr]=tile
        x=(-(addr//16*16+7-self.p.side)-8)&255
        y=((addr&15)*16+5-self.p.scroll)&255
        return self.q.bullet_to_building(Bullet(x,y))
    def test_arrow_four_hits(self):
        self.p.vram[self.addr]=0xb2
        for i in range(3):
            self.assertTrue(self.hit());self.assertEqual(self.q.arrow_hits,i+1);self.assertEqual(self.g.score,0)
            self.assertTrue(all(e is None for e in self.q.explosions));self.assertEqual(self.g.sound_stack[-1],0x0a)
        self.assertTrue(self.hit());self.assertEqual(self.q.arrow_hits,0);self.assertEqual(self.g.score,1000)
        self.assertEqual(self.p.vram[self.addr],0xc5);self.assertEqual(self.q.hits,8)
        self.assertEqual(self.q.explosions[0].code,0x95)
    def test_shared_counter(self):
        self.hit(0xb2);self.hit();self.hit();self.hit(0xa8,self.addr+1)
        self.assertEqual(len(self.q.reveals),1);self.assertEqual(self.q.arrow_hits,0)
        for _ in range(19):self.q.service_reveals()
        self.assertEqual(self.p.vram[self.addr+1],0xaf);self.assertEqual(self.g.lives,4)
        self.assertEqual(self.g.score,0);self.assertEqual(self.g.sound_stack[-1],0x10)
    def test_unlucky_reveal(self):
        for _ in range(4):self.hit(0xa0)
        for _ in range(18):self.q.service_reveals()
        self.assertEqual(self.p.vram[self.addr],0xa6)
        self.q.service_reveals();self.assertEqual(self.p.vram[self.addr],0xa7)
        self.assertEqual(self.g.lives,3);self.assertEqual(self.q.reveals,[])
    def test_hidden_h(self):
        self.hit(0xb4);self.assertEqual(self.p.vram[self.addr],0xb8)
        self.q.service_reveals();self.assertEqual(self.p.vram[self.addr],0xb9)
        self.hit();self.assertEqual(self.g.score,0)
        for _ in range(36):self.q.service_reveals()
        self.assertEqual(self.p.vram[self.addr],0xbf);self.assertTrue(self.hit());self.assertEqual(self.g.score,2000)
    def test_cleo(self):
        self.p.vram[self.addr]=0xb5
        for _ in range(15):self.hit()
        self.assertEqual(self.p.vram[self.addr],0xb5);self.hit();self.assertEqual(self.p.vram[self.addr],0xb3)
        for _ in range(16):self.hit()
        self.assertTrue(self.q.cleo_requested);self.assertEqual(self.p.vram[self.addr],0xc5);self.assertEqual(self.g.score,0)
        for _ in range(256):self.q.service_reveals()
        self.assertEqual(self.g.score,0);self.q.service_reveals();self.assertEqual(self.g.score,1000000)
        for _ in range(360):self.q.service_reveals()
        self.assertFalse(self.q.cleo_requested);self.assertEqual(self.q.cleo_awards,1)
    def test_great_bonus(self):
        a=self.addr
        for _ in range(16):
            self.p.vram[a]=0xb2
            for j in range(4):self.assertTrue(self.hit(addr=a))
            a=self.q.up(a)
        self.assertEqual(self.g.score,96000);self.assertEqual(self.q.great_bonuses,1)
        self.assertEqual(self.q.hits,128);self.assertEqual(self.g.lives,4)
        for _ in range(309):self.q.update_bonus_scroll()
        self.assertEqual(self.q.bonus_flags,0)
    def test_bonus_b(self):
        self.hit(0xb0);self.hit(0xb1,self.addr+1);self.assertEqual(self.q.b_hits,[1,1]);self.assertEqual(self.g.score,1000)
    def test_large_all_quadrants(self):
        for tile in range(0x14,0x18):
            self.p.vram.fill(0)
            self.p.vram[self.addr]=0x17;self.p.vram[self.addr-1]=0x16
            self.p.vram[self.addr-16]=0x15;self.p.vram[self.addr-17]=0x14
            self.p.vram[self.addr-32]=0xc9;self.p.vram[self.addr-33]=0xc8
            addr=self.addr-(0 if tile&2 else 16)-(0 if tile&1 else 1)
            self.assertTrue(self.hit(addr=addr))
            self.assertEqual([int(self.p.vram[i]) for i in (self.addr,self.addr-1,self.addr-16,self.addr-17,self.addr-32,self.addr-33)],[0xc3,0xc2,0xc1,0xc0,0,0])
            self.assertEqual(self.q.explosions[2].code,0xf9)
        self.assertEqual(self.g.score,1200)
    def test_explosion_lifetime(self):
        self.hit(1);e=self.q.explosions[0];y=e.y
        for _ in range(3):self.q.update_building_explosions(1)
        self.assertEqual((e.code,e.y),(0x96,y+3));self.assertEqual(e.side_acc,30)
        for _ in range(15):self.q.update_building_explosions(0)
        self.assertIsNone(self.q.explosions[0])
        self.hit(0x17)
        for _ in range(21):self.q.update_building_explosions(0)
        self.assertIsNone(self.q.explosions[2])
    def test_original_slot_copy_quirk(self):
        for x in (1,2,3,4):self.q.allocate_explosion(x,80,False,False)
        self.assertEqual([e.x for e in self.q.explosions],[4,1,3,1])
    def test_boss_tally_nonlethal(self):
        self.q.hits=248;self.hit(0xb2)
        self.assertTrue(self.q.boss_requested);self.assertEqual(self.q.hits,0);self.assertEqual(self.g.score,0)
    def test_reveal_offscreen(self):
        self.q.start_reveal(self.addr,0xa8,247);self.q.service_reveals();self.assertEqual(self.q.reveals,[])
    def test_shadow_bug_preserved(self):
        self.p.vram[self.addr-16]=0xc5;self.hit(1);self.assertEqual(self.p.vram[self.addr-16],0)
    def test_collision_neighbour_and_empty(self):
        self.assertFalse(self.hit());self.p.vram[self.addr-16]=0xb2
        x=(-(self.addr//16*16+4-self.p.side)-8)&255
        self.assertTrue(self.q.bullet_to_building(Bullet(x,133)));self.assertEqual(self.q.arrow_hits,1)
    def test_render_and_fire_lab(self):
        g=Game(self.assets,target_lab=True);g.start();g.active=True;g.start_timer=0;g.x=104
        r=Renderer(self.assets)
        for _ in range(100):g.tick(fire=True)
        self.assertGreater(g.ground.absorbed,0);self.assertEqual(r.render(g).shape,(256,224,3))

if __name__=='__main__':unittest.main()
