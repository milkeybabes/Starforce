"""Area transition and boss translation from update_boss, draw_tile_strip,
check_lightening, boss_movement, hit_boss and bonus_countdown.
Sprite slot ownership and bonus HUD are expressed as native objects.
"""
from enemies import Enemy, signed

PLATFORM=(0xeb,0xab,0x6b,0x2b,0xd6,0x96,0x56,0x16,0xc1,0x81,0x41,1)
BOSS_COLOURS=(0x8f,0x4f,0x0f,0xca,0x8a,0x4a,0x0a,0xc5,0x85,0x45,5,0)
BOSS_PALETTES=bytes.fromhex('00 15 95 2a aa 3f ff c3 00 00 55 d5 6a ea bf 83 00 00 15 95 2a aa 7f 43 00 00 00 55 d5 6a 3f 03 00 00 00 15 95 2a ea c2 00 00 00 00 55 d5 aa 82 00 00 00 00 15 95 6a 42 00 00 00 00 00 55 2a 02 00 00 00 00 00 15 d5 c1 00 00 00 00 00 00 95 81 00 00 00 00 00 00 55 41 00 00 00 00 00 00 15 01')
GUARD_TIMERS=((0x58,0xb0),(0x48,0x90),(0x38,0x70),(0x30,0x60),(0x28,0x50),(0x20,0x40),(0x18,0x30),(0x14,0x28))
LAND_ROWS=[(0xc6,0xc6)]*6+[(0,0)]*16+[(0x95+i*2,0x96+i*2) for i in range(5)]+[(0,0)]*16+[(0x7d,0x7d)]*5
AREA_NAMES=('ALPHA','BETA','GAMMA','DELTA','EPSILON','ZETA','ETA','THETA','IOTA','KAPPA','LAMBDA','MU','NU','XI','OMICRON','PI','RHO','SIGMA','TAU','UPSILON','PHI','CHI','PSI','OMEGA','INFINITY')

class Boss:
    def __init__(self,g):
        self.g=g;self.phase='idle';self.land_rows=0;self.building_rows=0;self.land_special=False;self.building_special=False
        self.timer=0;self.palette_index=0;self.glow_index=-1;self.glow_timer=0;self.hits=0;self.cleared=0;self.escaped=0
        self.letter=None;self.base=None;self.guards=[];self.bonus_remaining=0;self.bonus_values=(0,0);self.missed=(0,0);self.cleared_area=0;self.bonus_wait=0;self.bonus_tick=0
    @property
    def active(self):return self.phase!='idle'
    @property
    def frozen(self):return self.active and 22<=self.land_rows<44
    def override_row(self,p):
        if not self.active or p.name=='star' or self.land_rows>=48:return None
        if p.name=='bldg':
            if not self.building_special and p.row<16:return None
            self.building_special=True;self.building_rows+=1
            if self.building_rows>=16:p.held=True
            return (0,0)
        if not self.land_special and p.row<16:return None
        if self.land_rows>=48:return None
        self.land_special=True;pair=LAND_ROWS[self.land_rows];self.land_rows+=1
        if self.land_rows==22:
            for name in ('land','bldg'):self.g.planes[name].side=0x88
        if self.land_rows==28:
            p.held=True;self.phase='darken';self.timer=4;self.palette_index=0
        if self.land_rows==43 and self.phase not in ('restart','idle'):p.held=True
        if self.land_rows==48:
            self.land_special=self.building_special=False;self.g.planes['bldg'].held=False
        return pair
    def begin(self):
        self.phase='approach';self.land_rows=self.building_rows=0;self.land_special=self.building_special=False;self.hits=0;self.g.stack_sound(0x14)
    def spawn(self):
        g=self.g;odd=(g.score//100)%2;area=g.area
        self.letter=Enemy(24,0xa0+min(area-1,24),0x32,0x7835 if odd else 0x788e,0x2800 if odd else 0x2880,-497 if odd else 499,128,11)
        self.base=Enemy(25,min(0xf4,0xc6+2*(area-1)),0x35,0x7000,0x2000,0,0)
        t,r=GUARD_TIMERS[area-1] if area<=8 else (16,32)
        self.guards=[Enemy(4,0xbe,0x35,x*256,0x3000,0,0,bombs=48,bomb_timer=bt,reload=r) for x,bt in ((48,t),(192,1))]
        # The original owns enemy slots 0-4 from this point; avoid stale objects there.
        for i in range(5):g.enemies.slots[i]=None
        g.palette[360:368]=0;g.palette[342]=0;self.phase='lighten';self.timer=6;self.palette_index=11
    def sprites(self):return [e for e in [self.base,*self.guards,self.letter] if e is not None]
    def hit(self,b):
        from enemies import EnemyEngine
        if self.letter is None or not EnemyEngine.overlap(self.letter,b.x,b.y,16):return False
        if self.phase!='moving':return True
        self.hits+=1;self.g.stack_sound(0x0a);self.g.palette[367]=(-(self.letter.vx&255))&255
        if self.hits==8:
            self.g.palette[367]=0xc3;self.g.stack_sound(7);self.g.add_score(1000)
            self.letter=None;self.base.code=0xf9;self.base.attr=0x33;self.base.anim=1;self.phase='exploding';self.g.stack_sound(0x1d)
            for e in self.guards:e.code=0x95;e.attr=0x33;e.anim=1;e.exploding=True
            for i,e in enumerate(self.g.enemies.slots):
                if e is not None:self.g.enemies.slots[i]=None
        return True
    def collide(self):
        from enemies import EnemyEngine
        return any(EnemyEngine.overlap(e,self.g.x,self.g.y,8) for e in ([self.letter]+self.guards) if e and not e.exploding)
    def begin_bonus(self):
        g=self.g;self.cleared+=1;self.cleared_area=g.area
        self.missed=tuple((s-h)&255 for s,h in zip(g.bonus_seen,g.ground.b_hits));values=(10,5,3,2,1)
        self.bonus_values=tuple(values[m] if m<5 else 0 for m in self.missed);self.bonus_remaining=sum(self.bonus_values)
        g.bonus_seen=[0,0];g.ground.b_hits=[0,0];g.area=min(99,g.area+1);g.set_building_palette();g.bullets=[None]*3;g.ground.explosions=[None]*4;g.enemies.slots=[None]*15
        self.guards=[];self.base=None;self.phase='bonus';self.bonus_wait=256;self.bonus_tick=96 if self.bonus_remaining else 120;g.stack_sound(0x15)
    def bonus_step(self):
        if self.bonus_wait:self.bonus_wait-=1;return
        if self.bonus_remaining:
            self.bonus_tick-=1
            if self.bonus_tick==0:
                self.g.add_score(1000);self.g.stack_sound(0x18);self.bonus_remaining-=1;self.bonus_tick=4
                if not self.bonus_remaining:self.bonus_tick=120
            return
        self.bonus_tick-=1
        if self.bonus_tick<=0:self.restart()
    def restart(self):
        self.phase='restart';self.timer=240;self.letter=self.base=None;self.guards=[];self.g.planes['land'].held=False;self.g.stack_sound(0x28 if self.g.purser else 0x13)
    def abort(self):
        if self.active:
            self.g.ground.hits=128;self.g.ground.boss_requested=False
            for p in self.g.planes.values():p.held=False
            self.__init__(self.g)
    def tick(self):
        g=self.g
        if self.phase=='idle':
            if g.ground.boss_requested and g.enemies.enabled:self.begin()
            return
        if self.phase=='darken':
            self.timer-=1
            if not self.timer:
                g.palette[151]=PLATFORM[self.palette_index];self.palette_index+=1;self.timer=6
                if self.palette_index==11:self.spawn()
        elif self.phase=='lighten':
            for e in self.guards:g.enemies.try_bombing(e)
            self.timer-=1
            if not self.timer:
                i=self.palette_index;g.palette[360:368]=list(BOSS_PALETTES[i*8:i*8+8]);g.palette[342]=BOSS_COLOURS[i];self.palette_index-=1;self.timer=3
                if self.palette_index<0:
                    self.phase='moving';self.glow_index=11;self.glow_timer=1;g.planes['land'].held=False
                    for e in self.guards:e.vy=256
        elif self.phase=='moving':
            if self.glow_index>=0:
                self.glow_timer-=1
                if not self.glow_timer:g.palette[151]=PLATFORM[self.glow_index];self.glow_index-=1;self.glow_timer=3
            e=self.letter;e.vx=signed(e.vx+(signed(0x7800-e.xf)>>11));e.move_x();e.move_y()
            self.base.xf=((e.x-8)&255)*256;self.base.yf=((e.y-8)&255)*256
            if self.base.y>=240:self.base.code=min(0xf4,0xc6+2*(g.area-1))+1
            for e in self.guards[:]:
                e.move_y();g.enemies.try_bombing(e)
                if e.y>=248:self.guards.remove(e)
            if self.base.y>=248:
                self.escaped+=1;g.ground.hits=128
                for i in range(2):
                    missed=(g.bonus_seen[i]-g.ground.b_hits[i])&255
                    if not missed:g.bonus_seen[i]=g.ground.b_hits[i]=0
                    else:g.bonus_seen[i]=min(missed,7)
                self.restart()
        elif self.phase=='exploding':
            self.base.yf=(self.base.yf+256)&65535;self.base.anim-=1
            if not self.base.anim:
                self.base.anim=6;self.base.code+=1
                if self.base.code>=256:self.begin_bonus()
            for e in self.guards[:]:
                e.yf=(e.yf+256)&65535;e.anim-=1
                if not e.anim:
                    e.anim=6;e.code+=1
                    if e.code>=0x9b:self.guards.remove(e)
        elif self.phase=='restart':
            self.timer-=1
            if self.timer<=0 and self.land_rows>=48:
                self.phase='idle';g.ground.boss_requested=False
                # End-of-area source retains the current wave, not a fresh opening.
                self.land_rows=self.building_rows=0
    def trace(self):return dict(boss_phase=self.phase,boss_hits=self.hits,boss_land_rows=self.land_rows,boss_x=self.letter.x if self.letter else -1,boss_y=self.letter.y if self.letter else -1,boss_cleared=self.cleared,boss_escaped=self.escaped,area=self.g.area,area_bonus=self.bonus_remaining)
