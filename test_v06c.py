"""Golden raster regression from supplied MAME attract recording, frames 166–699."""
import hashlib
import unittest
from cabinet import Cabinet
from starforce import Assets, Game, Renderer
from test_starforce import ASSETS

class AttractTransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.assets=Assets(ASSETS)
    def game(self,n=1,cycle=None):
        g=Game(self.assets,cycle=cycle);g.player_number=n;return g
    def test_534_reference_frames(self):
        c=Cabinet(self.game);r=Renderer(self.assets);h=hashlib.sha256()
        for t in range(534):
            h.update(c.render(r,(True,True,True)).tobytes())
            c.tick()
        self.assertEqual(h.hexdigest(),'2c43131c9569160eb624b2a1865e44d34ef35d6a97a6ca51223affaee4678be2')
    def test_intro_coin_interrupt(self):
        c=Cabinet(self.game)
        for _ in range(421):c.tick()
        self.assertEqual(c.mode,'demo_intro');self.assertEqual(c.g.logic_frame,0)
        c.coin();self.assertEqual(c.mode,'ready');self.assertTrue(c.start(1))
        self.assertEqual(c.mode,'play')
