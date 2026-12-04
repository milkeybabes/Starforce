"""Native translation of Star Force's sound sequence interpreter (not a Z80 emulator).
Reads music bytecode and DAC waveform data from decoded assets.
Timing is at CTC tick granularity, not CPU instruction granularity.
"""
from dataclasses import dataclass
from pathlib import Path
import argparse, csv, json, math, struct, wave
import numpy as np

CLOCK=2_000_000
TICK_CYCLES=16*8*176
TICK_HZ=CLOCK/TICK_CYCLES
SN_PERIOD=0x6D2; DAC_PERIOD=0x6FA; LENGTH=0x712; ENV=0x732; COMMAND=0x768
ASSET_DIR=Path(__file__).resolve().parent/'assets'

@dataclass
class Channel:
    flags:int=2
    octave:int=0
    pc:int=0
    start:int=0
    loop:int=0
    loop_count:int=0
    ret:int=0
    env_start:int=0
    env_pc:int=0
    env_timer:int=0
    note_timer:int=0
    period:int=0
    slide_delta:int=0
    slide_end:int=0
    slide_time:int=0

class Sequencer:
    def __init__(self, sequence_data, prom, trace=None):
        self.sequence_data=sequence_data; self.prom=prom; self.trace=trace
        self.channels=[Channel() for _ in range(10)]
        self.tick_number=0; self.lock_a=False; self.lock_b=False; self.a_timer=0; self.b_timer=0
        self.periods=[[0]*3 for _ in range(3)]; self.atten=[[15]*4 for _ in range(3)]
        self.noise=[0]*3; self.noise_generation=[0]*3; self.latch=[0]*3
        self.dac_tc=256; self.dac_volume=0; self.dac_generation=0; self.warnings=[]
        self.command(0)
    @classmethod
    def load(cls,path=None,trace=None):
        path=Path(path) if path is not None else ASSET_DIR
        data=json.loads((path/'sound_data.json').read_text())
        if data['base']!=SN_PERIOD: raise ValueError('Unexpected sequence data base')
        return cls(bytes(data['sequence_data']),bytes(data['dac_waveform']),trace)
    def byte(self,p):
        i=p-SN_PERIOD
        if 0<=i<len(self.sequence_data): return self.sequence_data[i]
        raise ValueError(f'Outside sound data: {p:04X}')
    def word(self,p): return self.byte(p)|(self.byte(p+1)<<8)
    def record(self,i,device,value):
        if self.trace is not None: self.trace.writerow((self.tick_number,i,device,f'{value:02X}'))
    def sn(self,i,value):
        chip=i//3; value&=255; self.record(i,f'{0x8000+chip*0x1000:04X}',value)
        if value&128:
            reg=(value>>4)&7; self.latch[chip]=reg
            if reg&1: self.atten[chip][reg//2]=value&15
            elif reg==6: self.noise[chip]=value&7; self.noise_generation[chip]+=1
            else: self.periods[chip][reg//2]=(self.periods[chip][reg//2]&0x3f0)|(value&15)
        else:
            reg=self.latch[chip]
            if reg&1: self.atten[chip][reg//2]=value&15
            elif reg==6: self.noise[chip]=value&7; self.noise_generation[chip]+=1
            else: self.periods[chip][reg//2]=(self.periods[chip][reg//2]&15)|((value&63)<<4)
    def write_period(self,i,c):
        if i==9:
            self.record(i,'CTC2',0x17); self.record(i,'CTC2',c.period&255)
            self.dac_tc=(c.period&255) or 256; self.dac_generation+=1
        else:
            self.sn(i,0x80+0x20*(i%3)+(c.period&15)); self.sn(i,(c.period>>4)&63)
    def write_volume(self,i,a,noise=False):
        if i==9: self.dac_volume=15-a; self.record(i,'D000',(~a)&255)
        else: self.sn(i,(0xf0 if noise else 0x90+0x20*(i%3))+a)
    def command(self,n):
        if not 0<=n<42: raise ValueError('Command must be 00..29 hex')
        self.record(-1,'COMMAND',n)
        if n==0x0d: self.lock_a=True; self.a_timer=(self.a_timer&255)|512
        elif self.lock_a:
            if n==2: self.lock_a=False
            elif n!=0: return False
        if not self.lock_b:
            if n in (0x10,0x26,0x27,0x29): self.lock_b=True; self.b_timer=(self.b_timer&255)|256
        elif n in (6,7,0x0a,9,0x18): return False
        p=self.word(COMMAND+2*n)
        for _ in range(64):
            q=self.word(p); p+=2
            if not q: break
            # 25h has an anomalous FF 00 terminator in the source.
            # Stop at it instead of modelling writes outside the channel array.
            if n==0x25 and q==0xff:
                self.warnings.append('25h: nonzero list terminator FF 00 guarded'); break
            i=self.byte(q)
            if i>=10: raise ValueError(f'Bad channel {i} in command {n:02X}')
            c=self.channels[i]; c.flags|=1; c.octave=0; c.start=q+1
        else: raise ValueError('Unterminated command list')
        self.poll(); return True
    def fetch(self,c):
        a=self.byte(c.pc); c.pc+=1; return a
    def fetch_word(self,c):
        a=self.word(c.pc); c.pc+=2; return a
    def slide_step(self,i,c):
        prev=c.period; c.period=(prev+c.slide_delta)&0xffff
        # The original compares unsigned old/new to infer the direction.
        if (c.period>=prev and c.period>c.slide_end) or (c.period<prev and c.period<c.slide_end):
            c.flags&=~8; return
        c.note_timer=c.slide_time; self.write_period(i,c)
    def sequence(self,i,c):
        if c.flags&1: c.flags&=~(1|2|8); c.pc=c.start; c.note_timer=0
        for _ in range(4096):
            if c.flags&2 or c.note_timer: return
            if c.flags&8:
                self.slide_step(i,c); continue
            op=self.byte(c.pc)
            if op<0xf0:
                if c.flags&16: c.period=self.fetch_word(c)
                else:
                    a=self.fetch(c); c.flags=(c.flags&~64)|(64 if a&15==12 else 0)
                    c.period=self.word((DAC_PERIOD if i==9 else SN_PERIOD)+2*(a&15))>>(((a>>4)+c.octave)&255)
                self.write_period(i,c); c.note_timer=self.word(LENGTH+2*(self.fetch(c)&15)); c.flags|=4; return
            c.pc+=1
            if op==0xf0:
                c.env_start=c.env_pc=self.word(ENV+2*self.fetch(c))
            elif op==0xf1: c.pc=self.fetch_word(c)
            elif op==0xf2: c.loop_count=self.fetch(c); c.loop=c.pc
            elif op==0xf3:
                c.loop_count=(c.loop_count-1)&255
                if c.loop_count: c.pc=c.loop
            elif op==0xf4:
                target=self.fetch_word(c); c.ret=c.pc; c.pc=target
            elif op==0xf5: c.pc=c.ret
            elif op==0xf6:
                c.period=self.fetch_word(c); c.slide_end=self.fetch_word(c); c.slide_delta=self.fetch_word(c); c.slide_time=self.fetch(c); c.flags|=12
                # The ROM's raw-mode flag takes precedence in chan_play_event.
                if c.flags&16:
                    c.period=self.fetch_word(c); self.write_period(i,c); c.note_timer=self.word(LENGTH+2*(self.fetch(c)&15)); c.flags|=4
                else: self.slide_step(i,c)
            elif op==0xf7: c.flags|=32; self.sn(i,self.fetch(c)); self.sn(i,0xdf)
            elif op==0xf8: c.flags&=~32; self.sn(i,0xff)
            elif op==0xf9: c.flags|=16
            elif op==0xfa: c.flags&=~16
            elif op==0xfb: c.octave=self.fetch(c)
            elif op==0xff: self.write_volume(i,15); c.flags=2; return
            else: raise ValueError(f'Unused FX {op:02X} at {c.pc-1:04X}')
        raise ValueError(f'Zero-time sequence loop in channel {i}')
    def envelope(self,i,c):
        if c.flags&2: return
        if c.flags&4: c.flags&=~4; c.env_pc=c.env_start
        elif c.env_timer: return
        # FF is a 255-tick hold, not an explicit terminator in the actual code.
        a=self.byte(c.env_pc)&15
        if c.flags&64: a=15
        self.write_volume(i,a,bool(c.flags&32))
        c.env_timer=self.byte(c.env_pc+1); c.env_pc+=2
    def poll(self):
        for i,c in enumerate(self.channels):
            self.sequence(i,c); self.envelope(i,c)
            # A zero duration envelope can be consumed in another main-loop pass.
            for _ in range(256):
                if c.flags&2 or c.env_timer: break
                self.envelope(i,c)
            else: raise ValueError('Zero-time envelope loop')
    def tick(self):
        self.tick_number+=1
        for c in self.channels:
            c.note_timer=max(0,c.note_timer-1); c.env_timer=max(0,c.env_timer-1)
        if self.a_timer: self.a_timer-=1
        else: self.lock_a=False
        if self.b_timer: self.b_timer-=1
        else: self.lock_b=False
        self.poll()

class Synth:
    """Native PSG/DAC PCM at tick granularity. Box-average square waves.
    Gain ratios from MAME senjyo.cpp (0.5 per PSG, 0.05 DAC).
    Not cycle-accurate or a reproduction of MAME's output resampler.
    """
    def __init__(self,seq,rate=44100):
        self.s=seq; self.rate=rate; self.phase=np.zeros((3,3)); self.noise_phase=[0.]*3
        self.lfsr=[0x10000]*3; self.noise_gen=[-1]*3; self.dac_phase=0.
        self.samples=0; self.origin_tick=seq.tick_number; self.next_tick=round(rate/TICK_HZ)
        self.gain=np.array([int(8191*10**(-a/10))*.5 if a<15 else 0 for a in range(16)])
        self.wave=np.frombuffer(seq.prom[:16],dtype=np.uint8).astype(float)
        # R2R DAC centered around midscale; relative level set by the board gain.
        self.wave=(self.wave-128)/128*32768*.05
    @staticmethod
    def square_integral(x):
        return np.floor(x)*.5+np.minimum(x%1,.5)
    def chunk(self,n):
        s=self.s; x=np.arange(n+1); out=np.zeros(n)
        for chip in range(3):
            for ch in range(3):
                p=s.periods[chip][ch] or 1024; step=CLOCK/(32*p*self.rate)
                phase=self.phase[chip,ch]+x*step
                v=self.gain[s.atten[chip][ch]]
                if v: out+=np.diff(self.square_integral(phase))*(v/step)
                self.phase[chip,ch]=(self.phase[chip,ch]+n*step)%1
            if self.noise_gen[chip]!=s.noise_generation[chip]:
                self.noise_gen[chip]=s.noise_generation[chip]; self.lfsr[chip]=0x10000
            ctl=s.noise[chip]; mode=ctl&3; p=(16,32,64)[mode] if mode<3 else s.periods[chip][2] or 1024
            step=CLOCK/(32*p*self.rate); a=self.noise_phase[chip]; l=self.lfsr[chip]; v=self.gain[s.atten[chip][3]]
            # Advance the LFSR even when its output is muted. A noise write
            # resets the register, but not the divider phase.
            indices=np.floor(a+x[1:]*step).astype(np.int64)
            count=int(indices[-1]); levels=np.empty(count+1,dtype=np.float64); levels[0]=l&1
            for j in range(count):
                bit=((l>>2)^(l>>3))&1 if ctl&4 else (l>>2)&1
                l=(l>>1)|(bit<<16);levels[j+1]=l&1
            if v:out+=levels[indices]*v
            self.noise_phase[chip]=(a+n*step)%1; self.lfsr[chip]=l
        step=CLOCK/(16*s.dac_tc*self.rate)
        out+=self.wave[((self.dac_phase+x[:-1]*step).astype(np.int64))%16]*(s.dac_volume/15)
        self.dac_phase=(self.dac_phase+n*step)%16
        return np.clip(np.rint(out),-32768,32767).astype('<i2')
    def render(self,n):
        result=[]
        while n:
            size=min(n,self.next_tick-self.samples)
            if size: result.append(self.chunk(size)); self.samples+=size; n-=size
            if self.samples==self.next_tick:
                self.s.tick(); self.next_tick=round((self.s.tick_number-self.origin_tick+1)*self.rate*TICK_CYCLES/CLOCK)
        return np.concatenate(result) if result else np.empty(0,dtype='<i2')

def parse_hex(s): return int(s,16)
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--assets',type=Path,default=ASSET_DIR); p.add_argument('--command',type=parse_hex,default=0x0d); p.add_argument('--seconds',type=float,default=12); p.add_argument('--wav'); p.add_argument('--trace'); p.add_argument('--play',action='store_true'); p.add_argument('--list',action='store_true'); a=p.parse_args()
    if a.seconds<=0: p.error('--seconds must be positive')
    f=open(a.trace,'w',newline='') if a.trace else None
    try:
        w=csv.writer(f) if f else None
        if w: w.writerow(['tick','channel','device','value_hex'])
        s=Sequencer.load(a.assets,w)
        if a.list:
            for i in range(42):
                ptr=s.word(COMMAND+2*i); chans=[]
                for _ in range(64):
                    q=s.word(ptr); ptr+=2
                    if not q or (i==0x25 and q==255): break
                    chans.append(str(s.byte(q)))
                print(f'{i:02X}: channels {", ".join(chans)}')
            return
        s.tick(); s.command(a.command); sy=Synth(s); pcm=sy.render(round(a.seconds*sy.rate))
        if a.wav:
            with wave.open(a.wav,'wb') as out: out.setparams((1,2,sy.rate,0,'NONE','not compressed')); out.writeframes(pcm.tobytes())
        if a.play:
            import pygame
            pygame.mixer.pre_init(sy.rate,-16,1,512); pygame.mixer.init(); sound=pygame.mixer.Sound(buffer=pcm.tobytes()); ch=sound.play()
            try:
                while ch.get_busy(): pygame.time.wait(20)
            except KeyboardInterrupt: ch.stop()
            pygame.mixer.quit()
        print(f'Command {a.command:02X}: {s.tick_number-sy.origin_tick} ticks, {len(pcm)} samples, peak {np.max(np.abs(pcm.astype(int)))}')
        for warning in s.warnings: print('Warning:',warning)
    finally:
        if f: f.close()
if __name__=='__main__': main()
