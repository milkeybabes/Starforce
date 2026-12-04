import unittest, os, io, csv
import numpy as np
from starforce_sound import *
ASSETS=Path(__file__).resolve().parent/'assets'
def ready(trace=None):
    s=Sequencer.load(ASSETS,trace); s.tick(); return s
class SoundTest(unittest.TestCase):
    def test_tables(self):
        s=ready(); self.assertEqual([s.word(SN_PERIOD+2*i) for i in range(12)],[956,902,851,804,758,716,676,638,600,568,536,506]); self.assertEqual(s.word(LENGTH+30),512)
        self.assertEqual(len(s.prom),32)
    def test_startup(self):
        s=ready(); self.assertTrue(all(c.flags==2 for c in s.channels)); self.assertEqual(s.dac_volume,0); self.assertTrue(all(a==15 for chip in s.atten for a in chip))
    def test_first_shot(self):
        s=ready(); s.command(3); self.assertEqual(s.periods[0][2],9); self.assertEqual(s.periods[1][0],10); self.assertEqual(s.atten[0][2],4); s.tick(); self.assertEqual(s.periods[0][2],17)
    def test_lock(self):
        s=ready(); s.command(0xd); self.assertFalse(s.command(3)); self.assertTrue(s.command(2)); s.command(0x10); self.assertFalse(s.command(7)); self.assertTrue(s.command(3));
    def test_music_and_effect(self):
        s=ready(); s.command(0x28); old=[s.channels[i].pc for i in [0,1,4,9]]; s.command(3); self.assertEqual(old,[s.channels[i].pc for i in [0,1,4,9]])
    def test_every_command(self):
        for i in range(42):
            with self.subTest(command=f'{i:02X}'):
                s=ready(); s.command(i)
                for t in range(6000): s.tick()
                self.assertEqual(bool(s.warnings),i==0x25)
    def test_pcm(self):
        s=ready(); s.command(0x28); sy=Synth(s); a=sy.render(44100); self.assertEqual(len(a),44100); self.assertEqual(s.tick_number-sy.origin_tick,88); self.assertGreater(np.max(np.abs(a)),100)
    def test_chunking(self):
        s=ready(); s.command(0x13); a=Synth(s).render(44100)
        s=ready(); s.command(0x13); sy=Synth(s); b=np.concatenate([sy.render(400),sy.render(43600),sy.render(100)])
        self.assertLessEqual(np.mean(np.abs(a.astype(int)-b.astype(int))),5)
if __name__=='__main__': unittest.main()
