"""Frame-clocked native audio. No MAME or recorded WAV required at runtime."""
from collections import deque
import csv
import wave
import numpy as np
from starforce_sound import Sequencer, Synth
RATE=44100
FRAME_CYCLES=384*264
VIDEO_CLOCK=6_000_000
MUSIC={0x0d,0x0e,0x0f,0x13,0x14,0x15,0x16,0x17,0x1d,0x1e,0x1f,0x22,0x24,0x25,0x28}
class AudioRuntime:
    def __init__(self,assets=None,trace=None,wav=None):
        self.assets=assets;self.frame=0;self.total_samples=0;self.tf=open(trace,'w',newline='') if trace else None
        self.writer=csv.writer(self.tf) if self.tf else None
        if self.writer:self.writer.writerow(['frame','sample','command_hex','accepted'])
        self.wav=wave.open(str(wav),'wb') if wav else None
        if self.wav:self.wav.setparams((1,2,RATE,0,'NONE','not compressed'))
        self.reset()
    def reset(self):
        self.seq=Sequencer.load(self.assets);self.seq.tick();self.synth=Synth(self.seq,RATE)
    def advance(self,commands=()):
        for cmd in commands:
            if cmd<0:continue
            accepted=self.seq.command(cmd)
            if self.writer:self.writer.writerow([self.frame,self.total_samples,f'{cmd:02X}',int(accepted)])
        self.frame+=1
        target=(self.frame*RATE*FRAME_CYCLES+VIDEO_CLOCK//2)//VIDEO_CLOCK
        pcm=self.synth.render(target-self.total_samples);self.total_samples=target
        if self.wav:self.wav.writeframesraw(pcm.tobytes())
        return pcm
    def close(self):
        if self.wav:self.wav.close()
        if self.tf:self.tf.close()

class Playback:
    """Main-thread SDL queue, 3 video frames per block (~51 ms).
    The game never waits on sound. Muting does not stop the sequencer.
    """
    def __init__(self,pygame,muted=False):
        self.pg=pygame;self.muted=muted;self.pending=deque();self.parts=[];self.warned=False
        self.channel=pygame.mixer.Channel(0); self.channel.set_volume(0 if muted else 1)
    def toggle(self):
        self.muted=not self.muted;self.channel.set_volume(0 if self.muted else 1)
    def pause(self,paused):
        if paused:self.channel.pause()
        else:self.channel.unpause()
    def reset(self):
        self.channel.stop();self.pending.clear();self.parts.clear()
    def push(self,pcm):
        self.parts.append(pcm)
        if len(self.parts)>=3:
            self.pending.append(self.pg.mixer.Sound(buffer=np.concatenate(self.parts).tobytes()));self.parts.clear()
        if len(self.pending)>4:
            self.pending.popleft()
            if not self.warned:print('Audio queue overrun: playback dropped a block; recording unaffected.');self.warned=True
        if self.pending:
            if not self.channel.get_busy():self.channel.play(self.pending.popleft())
            elif self.channel.get_queue() is None:self.channel.queue(self.pending.popleft())
