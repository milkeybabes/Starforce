"""Regression coverage for the two attract presentation corrections."""
import unittest
import numpy as np
from cabinet import Cabinet
from starforce import Assets, Game, Renderer, rgb_palette
from test_starforce import ASSETS

class AttractPresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets=Assets(ASSETS)
    def game(self,n=1,cycle=None):
        g=Game(self.assets,cycle=cycle);g.player_number=n;return g
    def test_demo_game_over_red(self):
        c=Cabinet(self.game);c.start_demo();r=Renderer(self.assets)
        mask=np.zeros((224,256),np.uint16)
        r.text(mask,0x926c,b'GAME OVER',5)
        pixels=np.rot90(mask,-1);glyph=pixels!=0
        frame=r.render(c.g,(False,False,False))
        np.testing.assert_array_equal(frame[glyph],rgb_palette(c.g.palette)[pixels[glyph]])
        self.assertTrue(np.any(np.all(frame[glyph]==[255,0,0],axis=1)))
    def test_score_backdrop_continuity(self):
        c=Cabinet(self.game);r=Renderer(self.assets);c.start_demo()
        for _ in range(5000):
            c.tick()
            if c.mode=='scores':break
        self.assertEqual(c.mode,'scores');self.assertTrue(c.demo_score_backdrop)
        g=c.g;before={n:(p,p.scroll,p.side,p.strips_drawn) for n,p in g.planes.items()}
        # With all layers enabled, non-text pixels must equal the exact composite
        # of the old map planes, not a newly generated or star-only background.
        def assert_composite():
            backdrop=np.zeros((224,256),np.uint16)
            for n in ('star','land','bldg'):
                a=r.background(g.planes[n]);np.copyto(backdrop,a,where=a!=0)
            text_only=c.render(r,(False,False,False));blank=np.all(text_only==0,axis=2)
            backdrop[:,:16]=0;backdrop[:,248:]=0  # opaque fixed HUD bands
            expected=np.rot90(rgb_palette(g.palette)[backdrop],-1)
            np.testing.assert_array_equal(c.render(r,(True,True,True))[blank],expected[blank])
        assert_composite();logic=g.logic_frame
        for _ in range(32):c.tick()
        self.assertIs(c.g,g);self.assertEqual(g.logic_frame,logic)
        for n,(p,scroll,side,strips) in before.items():
            self.assertIs(g.planes[n],p);self.assertEqual(p.side,side)
            step=16 if n=='star' else 32
            self.assertEqual(p.scroll,(scroll-step)&255)
            self.assertEqual(p.strips_drawn,strips+step//16)
        assert_composite()
        for _ in range(208):c.tick()
        self.assertEqual(c.mode,'title');self.assertFalse(c.demo_score_backdrop)
        np.testing.assert_array_equal(c.render(r,(True,True,True)),c.render(r,(False,False,False)))

if __name__=='__main__':unittest.main()
