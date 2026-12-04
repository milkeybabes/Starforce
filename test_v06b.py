"""Persistent score rows, independent of scrolling and attract phase."""
import unittest
import numpy as np
from cabinet import Cabinet
from starforce import Assets, Game, Renderer, rgb_palette
from test_starforce import ASSETS

class HudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.assets=Assets(ASSETS)
    def game(self,n=1,cycle=None):
        g=Game(self.assets,cycle=cycle);g.player_number=n;return g
    def test_initial_hud_and_demo_transition(self):
        c=Cabinet(self.game);r=Renderer(self.assets)
        canvas=np.zeros((224,256),np.uint16)
        r.text(canvas,0x93a0,bytes.fromhex('23 0c 0d 0e 0f 10 11 19 23 23 12 13 14 15 16 17 11 10 23 23 0c 0d 0e 0f 10 11 1a 23'),4)
        r.text(canvas,0x93a1,bytes.fromhex('23 23 23 23 23 23 18 18 23 23 23 23 23 1d 18 21 18 18 23 23 23 23 23 23 23 18 18 23'))
        expected=np.rot90(rgb_palette(c.g.palette)[canvas],-1)[:16]
        np.testing.assert_array_equal(c.render(r,(True,True,True))[:16],expected)
        c.start_demo()
        for _ in range(5000):
            c.tick()
            if c.mode=='scores':break
        self.assertEqual(c.mode,'scores')
        for _ in range(240):
            np.testing.assert_array_equal(c.render(r,(True,True,True))[:16],expected)
            c.tick()
        self.assertEqual(c.mode,'title')
        np.testing.assert_array_equal(c.render(r,(True,True,True))[:16],expected)
    def test_score_persistence_and_single_player_visibility(self):
        c=Cabinet(self.game);r=Renderer(self.assets);c.coin();c.start(1)
        c.g.score=128500;c.hiscore=128500;c.g.hiscore=128500
        expected=c.render(r,(True,True,True))[:16].copy()
        c.phase('scores');np.testing.assert_array_equal(c.render(r,(True,True,True))[:16],expected)
        c.start_demo();np.testing.assert_array_equal(c.render(r,(True,True,True))[:16],expected)
        self.assertEqual(c.g.score,0)
        self.assertEqual(c.hud_scores(),(128500,128500,None))
    def test_two_player_heading_and_scores(self):
        c=Cabinet(self.game);r=Renderer(self.assets);c.coin();c.coin();c.start(2)
        c.players[0].score=3500;c.players[1].score=1200
        expected=c.render(r,(True,True,True))[:16].copy()
        c.phase('scores');np.testing.assert_array_equal(c.render(r,(True,True,True))[:16],expected)
        c.start_demo();np.testing.assert_array_equal(c.render(r,(True,True,True))[:16],expected)

if __name__=='__main__':unittest.main()
