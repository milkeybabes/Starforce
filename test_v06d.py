"""Original high-score character RAM layout and area glyphs."""
import unittest
import numpy as np
from cabinet import Cabinet
from starforce import Assets, Game, Renderer, rgb_palette
from test_starforce import ASSETS

class ScoreGlyphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.assets=Assets(ASSETS)
    def game(self,n=1,cycle=None): return Game(self.assets,cycle=cycle)
    def test_original_area_glyphs(self):
        c=Cabinet(self.game);r=Renderer(self.assets);c.phase('scores');c.demo_score_backdrop=True
        img=c.render(r,(False,False,False))
        canvas=np.zeros((224,256),np.uint16)
        for i,area in enumerate((6,2,7,7,2,4,5,2,5,4)):
            addr=0x9108+2*i; code=0x5f+4*(area-1)
            for a,k in ((addr,code),(addr-1,code-1),(addr-32,code-2),(addr-33,code-3)):
                r.text(canvas,a,bytes([k]))
        expected=np.rot90(rgb_palette(c.g.palette)[canvas],-1)
        # Both columns of Greek characters, all ten two-row letters.
        # raw rows 48..63 map to output columns 160..175.
        np.testing.assert_array_equal(img[56:216,160:176],expected[56:216,160:176])
        self.assertGreater(expected.sum(),0)
    def test_area_addresses_and_infinity(self):
        c=Cabinet(self.game);r=Renderer(self.assets);c.phase('scores');c.demo_score_backdrop=True
        c.records[0].area=27;c.records[1].area=12
        calls=[];text=r.text
        def record(canvas,addr,data,attr=0):
            calls.append((addr,data));return text(canvas,addr,data,attr)
        r.text=record;c.render(r,(False,False,False))
        for item in [(0x9108,b'\xbf'),(0x9107,b'\xbe'),(0x90e8,b'\xbd'),(0x90e7,b'\xbc'),(0x90c8,b'//'),(0x90ca,b'12'),(0x92e8,b'   50800'),(0x91a8,b'S.F'),(0x937a,b'10TH')]:
            self.assertIn(item,calls)
