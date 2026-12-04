import tempfile, unittest, wave
from pathlib import Path
import numpy as np
from audio_runtime import AudioRuntime, FRAME_CYCLES, VIDEO_CLOCK, RATE
from starforce import Assets, Game, Avi, W, H
from cabinet import Cabinet
from test_starforce import ASSETS

class AudioRuntimeTests(unittest.TestCase):
    def test_exact_frame_sample_clock(self):
        a=AudioRuntime(ASSETS)
        total=0
        for _ in range(600):total+=len(a.advance())
        self.assertEqual(total,round(600*FRAME_CYCLES*RATE/VIDEO_CLOCK))
        self.assertLessEqual(abs(a.seq.tick_number-a.synth.origin_tick-total*2_000_000/(22528*RATE)),1)
        a.close()
    def test_record_and_reset(self):
        with tempfile.TemporaryDirectory() as d:
            wav=Path(d)/'audio.wav'; trace=Path(d)/'audio.csv'
            a=AudioRuntime(ASSETS,trace,wav); blocks=[a.advance([3])]
            for _ in range(10):blocks.append(a.advance())
            a.reset();blocks.append(a.advance([0x28]));a.close()
            with wave.open(str(wav)) as w:self.assertEqual(w.readframes(w.getnframes()),np.concatenate(blocks).tobytes())
            self.assertIn('03,1',trace.read_text());self.assertIn('28,1',trace.read_text())
            self.assertGreater(np.max(blocks[0]),0)
    def test_cabinet_events(self):
        assets=Assets(ASSETS); c=Cabinet(lambda n,cycle:Game(assets,cycle=cycle))
        c.coin();self.assertEqual(c.audio_events,[0x11]);c.start(1);c.tick();self.assertEqual(c.g.last_sound,0x0d)
        c.g.score=100000;c.pending=[c.g];c.next_entry();self.assertEqual(c.audio_events[-1],0x0e)
        c.phase('entry_done');self.assertEqual(c.audio_events[-1],0)
    def test_avi_pcm_chunk(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.avi';a=Avi(p,audio_rate=RATE);x=np.arange(745,dtype='<i2');a.add(np.zeros((H,W,3),np.uint8),x);a.close();data=p.read_bytes()
            self.assertIn(b'auds',data);self.assertIn(b'01wb'+len(x.tobytes()).to_bytes(4,'little')+x.tobytes(),data)
if __name__=='__main__':unittest.main()
