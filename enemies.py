"""Native opening-wave translation. No CPU emulator. See README for scope."""
from dataclasses import dataclass
import late_enemies as late

def signed(v):
    v &= 65535
    return v-65536 if v&32768 else v

@dataclass
class Enemy:
    kind:int; code:int; attr:int; xf:int; yf:int; vx:int; vy:int; damp:int=0
    bombs:int=0; bomb_timer:int=0; reload:int=0; leeway:int=25; follow:int=0
    phase:int=0; timer:int=32; turn:int=10; anim:int=4; reverse:bool=False
    exploding:bool=False; bomb:bool=False
    focus:int=120; focus_y:int=0; origin_right:bool=False; speed:int=1; bounce:int=0; internal:int=0
    hits:int=0; pending:bool=False; partner:int=-1; bottom:bool=False
    @property
    def x(self):return (self.xf>>8)&255
    @property
    def y(self):return (self.yf>>8)&255
    def move_x(self):self.xf=(self.xf+self.vx)&65535
    def move_y(self):self.yf=(self.yf+self.vy)&65535

@dataclass
class Wave:
    delay:int; busy:int; kind:int; hook:int; interval:int; count:int; bombs:int; reload:int; bomb_timer:int; vy:int; damp:int
    allowed:bool=False; ready:bool=False; inter_ready:bool=False; inter:int=0; coords:tuple|None=None; trail_index:int=0; trail_reverse:bool=False; trail_negative:bool=False
    @classmethod
    def decode(cls,b):
        a,k,i,n,t,v=b
        return cls(a&240,a&15,k&31,(k>>5)&3,i,n>>4,n&15,(t&15)*2,(t>>4)*8,((v>>5)<<8)|((v&28)<<3),8+(v&3),inter=i)

class EnemyEngine:
    supported={0:(8,0x32),1:(15,0x32),4:(25,0x32),13:(63,0x32),14:(5,0x34),5:(0x5d,0x31),17:(0x77,0x32),21:(0x34,0x31),**late.SPECS}
    def __init__(self,g,enabled=True,difficulty=0):
        self.g=g;self.enabled=enabled;self.difficulty=difficulty;self.slots=[None]*15;self.wave=None;self.index=0;self.blocked=-1;self.spawned=0;self.killed=0;self.bombs_spawned=0;self.attempted=0;self.updated_count=0;self.prev_count=0;self.updated=set();self.restart_delay=0
    def coords(self,w):
        def table(neg,i):
            x,f,v,h=self.g.assets.tables['enemy_xneg' if neg else 'enemy_xpos'][i*4:i*4+4]
            return (x*256+f,signed(h*256+v))
        if w.hook==0:
            r=self.g.rng.randrange(128);return table(r>=64,(r&63)//16)
        if w.hook in (1,2):
            if w.hook==2 and w.coords is not None:return w.coords
            w.coords=(0x3000,0x100) if self.g.x>=128 else (0xc605,8)
            return w.coords
        if w.coords is None:w.trail_negative=self.g.x<128;w.coords=(0,0)
        r=table(w.trail_negative,w.trail_index)
        # original trail advances through entry 9, then reverses; 8-byte rewind
        if w.trail_reverse:
            w.trail_index-=1
            if w.trail_index==0:w.trail_reverse=False
        else:
            w.trail_index+=1
            if w.trail_index==9:w.trail_reverse=True
        return r
    def free(self):
        start=5 if self.g.boss.letter or self.g.boss.base else 0
        end=6 if self.g.larios.assembling else 15
        return next((i for i in range(start,end) if self.slots[i] is None),None)
    def process_wave(self):
        if self.blocked>=0 or self.g.ground.cleo_requested or (self.g.boss.active and not self.g.demo):return
        if self.restart_delay:self.restart_delay-=1;return
        if self.wave is None:
            data=self.g.assets.tables['attract_waves' if self.g.demo else 'enemy_waves'];pos=self.index*6
            if data[pos:pos+2]==b'\0\0':self.index=0 if self.g.demo else self.g.assets.wave_restart;pos=self.index*6
            w=Wave.decode(data[pos:pos+6]);self.index+=1
            if w.kind not in self.supported:self.blocked=w.kind;return
            if self.difficulty in (1,2,4,5):w.busy=15
            if self.difficulty in (2,5):w.delay=16
            if self.difficulty in (3,4,5):w.bombs=max(1,w.bombs*2)
            self.wave=w;return
        w=self.wave
        if not w.allowed:
            if self.prev_count>=w.busy:return
            w.allowed=True
        if not w.ready:
            w.delay=(w.delay-1)&255
            if w.delay:return
            w.ready=True
        if self.g.larios.assembling:return
        if not w.inter_ready:
            w.inter=(w.inter-1)&255
            if not w.inter:w.inter_ready=True;w.inter=w.interval
            return
        w.inter_ready=False;self.attempted+=1
        xf,vx=self.coords(w);i=self.free()
        if w.kind==17:
            self.g.larios.start();self.spawned+=1;i=None
        if w.kind==21 and self.g.purser:i=None
        if w.kind==18:
            i=next((j for j in range(7) if self.prev_count<4 and all(self.slots[z] is None for z in (j,j+1,j+2,j+3,j+5,j+6,j+7,j+8))),None)
        if w.kind==19:
            i=next((j for j in range(1,14,2) if self.slots[j] is None and self.slots[j+1] is None),None)
        if i is not None:
            code,attr=self.supported[w.kind]
            if w.kind in (13,14):vx=(128,256,512,768)[w.damp-8]
            self.slots[i]=Enemy(w.kind,code,attr,xf,0,vx,w.vy,w.damp,w.bombs,w.bomb_timer,w.reload)
            if w.kind in late.SPECS:late.init(self,self.slots[i],w,i)
            self.spawned+=1;self.updated.add(i)
        w.count=(w.count-1)&255
        if not w.count:self.wave=None
    def update_spr_x_wave(self,e):
        diff=signed(0x7800-e.xf)>>e.damp
        e.code=self.g.assets.tables['galli_track' if e.kind==1 else 'zoff_track'][(diff>>2)&15]
        e.vx=signed(e.vx+diff);e.move_x()
    def create_bomb(self,e):
        i=self.free()
        if i is None:return
        dx=self.g.x-e.x;dy=self.g.y-e.y;x=abs(dx)*256;y=abs(dy)*256
        while max(x,y)>=768:x>>=1;y>>=1
        if x>>8==y>>8==2:x-=256;y-=256
        self.slots[i]=Enemy(-1,0x9b,0x33,e.x*256,e.y*256,-x if dx<0 else x,-y if dy<0 else y,leeway=1,bomb=True)
        self.bombs_spawned+=1;self.updated.add(i)
    def try_bombing(self,e):
        if not e.bombs:return
        e.bomb_timer=(e.bomb_timer-1)&255
        if e.bomb_timer:return
        e.bomb_timer=self.g.rng.randrange(16)+e.reload;e.bombs-=1;self.create_bomb(e)
    def maintain(self,e,i=None):
        if e.bomb:
            e.move_x();e.move_y();e.anim-=1
            if not e.anim:
                e.anim=4;e.code+=-1 if e.reverse else 1
                if e.code==0x9f:e.reverse=True
                elif e.code==0x9b:e.reverse=False
        elif e.kind in late.SPECS:late.maintain(self,e,i)
        elif e.kind in (0,1):self.update_spr_x_wave(e);e.move_y();self.try_bombing(e)
        elif e.kind==4:e.move_y();self.try_bombing(e)
        elif e.kind==21:
            e.vx=signed(e.vx+(signed(0x7800-e.xf)>>e.damp));e.move_x();e.move_y()
            if e.phase==1:e.phase=2;e.code=0x85;e.attr=0x30
            elif not e.phase:
                e.anim-=1
                if not e.anim:e.anim=6;e.code=0x34+(e.code-0x34+1)%8
        elif e.kind==5:
            if not e.phase:
                e.move_y()
                if e.y>self.g.y:
                    e.phase=1;e.vx=(128,256,512,768)[e.damp-8]*(1 if self.g.x>=e.x else -1);e.code=0x5e if e.vx>=0 else 0x5f
            else:e.move_x();self.try_bombing(e)
        elif e.kind==13:
            if e.phase in (1,3):
                self.try_bombing(e);e.code=0x43 if e.vx<0 else 0x41;e.turn-=1
                if not e.turn:
                    e.turn=10;e.phase=(e.phase+1)%4
                    if e.phase==2:
                        right=self.g.x>=e.x;e.vx=(256 if right else -256)+(e.vx&255);e.code=0x40 if right else 0x42
            else:
                if e.phase==0:e.move_y();e.code=0x3f
                else:e.move_x()
                e.timer-=1
                if not e.timer:
                    e.timer=32;e.phase+=1
                    if e.phase==1:e.code=0x40
        elif e.kind==14:
            if e.phase==0:
                e.move_y()
                if e.y>self.g.y-32:
                    e.phase=1;e.vy=-e.vy
                    if self.g.x<e.x:e.vx=-e.vx
            elif e.phase==1:
                e.move_y();e.move_x();self.try_bombing(e)
                if (e.vx<0 and self.g.x>=e.x) or (e.vx>=0 and self.g.x<e.x):e.phase=2;e.vy=256+(e.vy&255)
                elif e.vx<0:e.move_y() # original leftward branch falls through to titta_drop
            else:e.move_y()
    def remove(self,i):
        e=self.slots[i]
        if e and e.kind==19 and 0<=e.partner<15 and self.slots[e.partner] and self.slots[e.partner].kind==22:self.slots[e.partner]=None
        self.slots[i]=None
    def tick(self,side):
        if not self.enabled:return
        self.updated.clear()
        # Iterating live slots preserves same-tick updates of bombs created ahead of the current slot.
        for i in range(15):
            e=self.slots[i]
            if e is None:continue
            if e.kind==22:continue
            self.updated.add(i)
            if e.exploding:
                e.yf=(e.yf+256)&65535;e.anim-=1
                if not e.anim:
                    e.anim=6;e.code+=1
                    if e.code>=(0x100 if e.kind==19 and e.attr==0x37 else 0x9b):self.remove(i);self.g.ground.tally_air_hit()
                continue
            self.maintain(e,i)
            if self.slots[i] is None:continue
            if e.kind==19 or (e.kind==18 and e.y<32):continue
            if e.leeway:e.leeway-=1
            elif e.y>=248 or e.y<4:self.remove(i);continue
            if side:
                e.follow+=30
                if e.follow>=60:e.follow=0;e.xf=(e.xf-side*256)&65535
            if e.x>=240:self.remove(i)
        self.g.larios.tick();self.process_wave();self.updated_count=len(self.updated);self.prev_count=self.updated_count+len(self.g.larios.sprites())
    @staticmethod
    def overlap(e,x,y,r):return ((e.x+r)&255)>=x and ((x+r)&255)>=e.x and ((e.y+r)&255)>=y and ((y+r)&255)>=e.y
    def explode(self,e,collision=False):
        if not collision:self.g.stack_sound(7)
        self.g.add_score(late.score(e.code) if e.kind in late.SPECS else {0:100,1:100,4:100,13:100,14:200,5:100,21:500,22:0}[e.kind]);self.killed+=1
        e.exploding=True;e.code=0x95;e.attr=0x33;e.anim=8 if collision else 1
    def hit(self,b):
        if not self.enabled:return False
        for i,e in enumerate(self.slots):
            if e and not e.exploding and not e.bomb and self.overlap(e,b.x,b.y,16):
                if e.kind==21:
                    if e.phase:continue
                    e.phase=1;e.code=0x80;e.anim=4;self.g.stack_sound(7);return True
                if late.hit(self,e,i):return True
                self.explode(e);return True
        return False
    def collide(self):
        if not self.enabled:return False
        for i,e in enumerate(self.slots):
            if e and not e.exploding and self.overlap(e,self.g.x,self.g.y,8):
                if e.kind==21 and e.phase:
                    self.g.purser=True;self.slots[i]=None;self.g.stack_sound(0x24);continue
                if e.bomb:self.slots[i]=None
                elif e.kind==22:
                    if self.slots[e.partner]:self.explode(self.slots[e.partner],True)
                else:self.explode(e,True)
                return True
        return False
    def trace(self):
        return {'enemy_wave':self.index-1,'enemy_type':self.wave.kind if self.wave else -1,'enemy_remaining':self.wave.count if self.wave else 0,'enemy_blocked':self.blocked,'enemy_spawned':self.spawned,'enemy_killed':self.killed,'bombs_spawned':self.bombs_spawned,'enemy_slots':';'.join(f'{i}:{e.kind:02x}:{e.code:02x}:{e.xf:04x}:{e.yf:04x}' for i,e in enumerate(self.slots) if e)}
