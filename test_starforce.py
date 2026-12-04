import os, unittest, zipfile
from pathlib import Path
import numpy as np
from starforce import Assets,Game,Renderer,rgb_palette,decode_planes
ASSETS=Path(__file__).resolve().parent/'assets'
class StarForceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.assets=Assets(ASSETS)
    def game(self):
        g=Game(self.assets,enemies=False);g.start();g.start_timer=0;g.active=True;return g
    def test_graphics(self):
        self.assertEqual(self.assets.gfx['fg'].shape,(512,8,8));self.assertEqual(self.assets.gfx['star'].shape,(128,16,16));self.assertEqual(self.assets.gfx['sprites'].shape,(512,16,16));self.assertEqual(self.assets.gfx['big'].shape,(128,32,32));self.assertEqual(decode_planes([b'\x80'+b'\0'*7,b'\0'*8,b'\0'*8],8)[0,0,0],4)
    def test_palette(self):
        self.assertEqual(rgb_palette([0xff,0xc3,0xc0]).tolist(),[[255,255,255],[255,0,0],[0,0,0]])
    def test_initial_map(self):
        g=self.game();p=g.planes['land'];self.assertEqual(p.chunk,0x38);self.assertEqual(p.strips_drawn,16)
        for j in range(20):
            idx=p.chunks[0x38*32+j//10];self.assertEqual(p.vram[0x19f-16*j],p.strips[idx*10+j%10])
    def test_scroll(self):
        g=self.game()
        for _ in range(32):g.tick()
        self.assertEqual((g.planes['bldg'].scroll,g.planes['star'].scroll),(224,240));self.assertEqual((g.planes['bldg'].strips_drawn,g.planes['star'].strips_drawn),(18,17))
    def test_side_and_player(self):
        g=self.game();g.tick(right=True);g.tick(right=True);self.assertEqual(g.x,123);self.assertEqual(g.planes['bldg'].side,127);self.assertEqual(g.planes['star'].side,128)
    def test_bullet_timing(self):
        g=self.game();g.tick(fire=True);self.assertIsNotNone(g.bullets[0]);self.assertEqual(g.bullets[0].y,202);self.assertEqual(g.fire_anim,4)
        for _ in range(14):g.tick(fire=True)
        self.assertIsNone(g.bullets[1]);g.tick(fire=True);self.assertIsNotNone(g.bullets[1])
    def test_all_maps(self):
        g=self.game()
        for _ in range(65_000):g.tick()
        self.assertEqual(g.planes['bldg'].strips_drawn,16+65000//16);self.assertEqual(g.planes['star'].strips_drawn,16+65000//32)
    def test_render(self):
        g=self.game();r=Renderer(self.assets);rgb=r.render(g);self.assertEqual(rgb.shape,(256,224,3));self.assertEqual(rgb.dtype,np.uint8);self.assertGreater(np.count_nonzero(rgb),100)
        for _ in range(1000):g.tick()
        self.assertFalse(np.array_equal(rgb,r.render(g)))
if __name__=='__main__':unittest.main()
