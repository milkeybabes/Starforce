"""Native translation of Star Force ground-target routines.
Source names: bullet_to_building, destroy_tile, check_zmuda_column,
small_bldg_explosion, update_building_explosions, service_reveals.
No CPU emulation. Bonus presentation and boss state machine are separate work.
"""
from dataclasses import dataclass, replace

@dataclass
class Reveal:
    addr:int
    y:int
    end:int
    frames:int=1

@dataclass
class Explosion:
    x:int
    y:int
    code:int
    large:bool=False
    frames:int=0
    side_acc:int=0

class Ground:
    def __init__(self,game):
        self.g=game
        self.arrow_hits=0; self.cleo_hits=0
        self.last_arrow=None; self.consecutive=0
        self.b_hits=[0,0]; self.hits=0; self.boss_requested=False
        self.cleo_requested=False; self.great_bonuses=0
        self.reveals=[]; self.explosions=[None]*4
        self.last_tile=-1; self.last_addr=-1
        self.destroyed=0; self.absorbed=0
        self.bonus_flags=0;self.bonus_frame=0;self.cleo_frame=0;self.cleo_awards=0
    @property
    def tiles(self): return self.g.planes['bldg'].vram
    @staticmethod
    def up(addr): return (addr&~15)|((addr-1)&15)
    def score(self,points): self.g.add_score(points)
    def sound(self,code): self.g.stack_sound(code)
    def single_ruin(self,addr):
        self.tiles[addr]=0xc5
        # Original >= C0 test, deliberately including a neighbouring ruin.
        if addr>=16 and self.tiles[addr-16]>=0xc0:self.tiles[addr-16]=0
    def large_ruin(self,addr,tile):
        if not tile&1:addr=(addr&~15)|((addr+1)&15)
        if not tile&2:addr+=16
        for i,value in ((addr,0xc3),(self.up(addr),0xc2),(addr-16,0xc1),(self.up(addr-16),0xc0),(addr-32,0),(self.up(addr-32),0)):
            if 0<=i<512:self.tiles[i]=value
    def check_zmuda_column(self,addr):
        if self.last_arrow is not None and addr==self.up(self.last_arrow):
            self.consecutive+=1
            if self.consecutive==15:
                self.great_bonuses+=1; self.bonus_flags=0x21;self.bonus_frame=0
                self.score(80000);self.consecutive=0
        else:self.consecutive=0
        self.last_arrow=addr
    def start_reveal(self,addr,tile,y):
        self.reveals.append(Reveal(addr,y&255,15 if tile&8 else 7))
    def destroy_tile(self,addr,tile,y):
        """Result: (nonzero original return, suppress explosion)."""
        if 0<tile<0x10:
            self.single_ruin(addr);self.score(100)
        elif 0x10<=tile<0xa0:
            if y<32:return False,False
            self.large_ruin(addr,tile);self.score(300)
        elif tile in (0xa0,0xa8,0xb2):
            self.arrow_hits=(self.arrow_hits+1)&255
            if self.arrow_hits<4:
                self.sound(0x0a);return True,True
            self.arrow_hits=0
            if tile!=0xb2:
                self.start_reveal(addr,tile,y);self.sound(0x0a);return True,True
            self.check_zmuda_column(addr);self.single_ruin(addr);self.score(1000)
        elif tile in (0xb0,0xb1):
            i=tile-0xb0;self.b_hits[i]=(self.b_hits[i]+1)&255
            self.single_ruin(addr);self.score(500)
        elif tile==0xbf:
            self.single_ruin(addr);self.score(2000)
        elif 0xb8<=tile<0xbf:
            self.sound(0x0a);return True,True
        elif tile==0xb4:
            self.tiles[addr]=0xb8;self.start_reveal(addr,0xb8,y)
            self.sound(0x0a);return True,True
        elif tile in (0xb3,0xb5,0xb6,0xb7):
            self.cleo_hits=(self.cleo_hits+1)&255
            if tile==0xb5:
                if self.cleo_hits>=16:self.cleo_hits=0;self.tiles[addr]=0xb3
                return True,True
            if self.cleo_hits<16:self.sound(0x0a);return True,True
            self.cleo_hits=0;self.cleo_requested=True;self.single_ruin(addr)
            # tile_score_band awards no points here; the later bonus service adds 1M.
        else:return False,False
        self.sound(0x06);self.destroyed+=1
        return True,False
    def allocate_explosion(self,x,y,large,suppress):
        e=self.explosions
        if large:
            e[2]=Explosion(x&255,y&255,0xf9,True);e[3]=None;slot=2
        else:
            if e[0] is not None:
                if e[2] is not None and e[2].large:
                    e[1]=replace(e[0])
                else:
                    # Faithful original slot-copy bug: for 3rd small explosion
                    # slot 2 is overwritten; with 4, slot 1 is duplicated.
                    n=1
                    while n<3 and e[n] is not None:n+=1
                    dest=n
                    for src in range(n-1,-1,-1):
                        e[dest]=replace(e[src]) if e[src] is not None else None
                        dest=src+1
            e[0]=Explosion(x&255,y&255,0x95);slot=0
        if suppress:e[slot]=None
    def tally_air_hit(self):
        if self.boss_requested or self.cleo_requested:return
        self.hits=(self.hits+1)&255
        if self.hits>=250:self.hits=0;self.boss_requested=True
    def tally_hit(self):
        if self.boss_requested or self.cleo_requested:return
        self.hits=(self.hits+2)&255
        if self.hits>=250:self.hits=0;self.boss_requested=True
    def bullet_to_building(self,b):
        p=self.g.planes['bldg']; x=(p.side+(-(b.x+8)&255))
        y=(b.y+p.scroll)&255;addr=(x&~15)|(y>>4);within=x&15
        if not 0<=addr<512:return False
        tile=int(self.tiles[addr])
        if 0<tile<=0xa0 or tile==0xa8 or 0xb0<=tile<0xc0:
            dx=within-7
        else:
            if within==7:return False
            if within<7:addr-=16;dx=within+9
            else:addr+=16;dx=within-23
            if not 0<=addr<512:return False
            tile=int(self.tiles[addr])
            if tile==0 or tile>=0xc0:return False
        dy=-(y&15)
        self.last_tile=tile;self.last_addr=addr
        made,suppress=self.destroy_tile(addr,tile,(b.y+dy)&255 if tile>=0xa0 else b.y)
        if made:
            large=0x10<=tile<0xa0
            if large:
                if not tile&1:dy+=16
                if not tile&2:dx-=16
                dy-=16
            self.allocate_explosion(b.x+dx,b.y+dy,large,suppress)
        # Original destructible_tile deletes the bullet even if destroy_tile returns zero.
        self.absorbed+=1;self.tally_hit();return True
    def update_building_explosions(self,side):
        for i,e in enumerate(self.explosions):
            if e is None:continue
            e.frames+=1
            if e.frames==3:
                e.frames=0;e.code=(e.code+1)&255
                if (e.large and e.code==0) or (not e.large and e.code==0x9b):
                    self.explosions[i]=None
                    if e.large and i+1<4:self.explosions[i+1]=None
                    continue
            if side:
                e.side_acc+=30
                if e.side_acc>=60:
                    e.side_acc-=60;e.x=(e.x-side)&255
                    if e.x==0xf0:self.explosions[i]=None;continue
            e.y=(e.y+1)&255
            # Original bottom flag does not actually delete the explosion.
    def update_bonus_scroll(self):
        # Original starts text scrolling after one initialization pass, shifts
        # two pixels per update until the 8-bit offset wraps, holds 180 frames.
        if not self.bonus_flags:return
        if self.bonus_flags in (1,0x21):
            self.bonus_flags|=2;self.bonus_frame=0;self.sound(0x1f);return
        self.bonus_frame+=1
        if self.bonus_frame==40:self.bonus_flags|=4
        if self.bonus_frame==88:self.bonus_flags|=8
        if self.bonus_frame==128:self.bonus_flags|=16
        if self.bonus_frame==308:
            self.bonus_flags=0;self.bonus_frame=0;self.sound(0x14 if self.boss_requested else 0x13)
    def service_cleo_bonus(self):
        if not self.cleo_requested or self.boss_requested:return
        if not self.cleo_frame:
            self.cleo_frame=1;self.sound(0x01);return
        self.cleo_frame+=1
        if self.cleo_frame==257:
            # The original goes straight to disp_player_score, not check_extend.
            self.g.score=(self.g.score+1_000_000)%100_000_000
            self.g.hiscore=max(self.g.hiscore,self.g.score)
            self.cleo_awards+=1;self.sound(0x17);self.sound(0x01)
        if self.cleo_frame==617:
            self.cleo_requested=False;self.cleo_frame=0;self.sound(0x13)
    def service_reveals(self):
        self.service_cleo_bonus()
        keep=[]
        for j in self.reveals:
            j.y=(j.y+1)&255
            if j.y>=0xf8:continue
            j.frames-=1
            if j.frames:
                keep.append(j);continue
            v=(int(self.tiles[j.addr])+1)&255;self.tiles[j.addr]=v
            j.frames=6 if v&16 else 3
            if v&15>=j.end:
                if v==0xaf:self.g.lives+=1;self.sound(0x10)
            else:keep.append(j)
        self.reveals=keep
    def trace(self):
        return dict(arrow_hits=self.arrow_hits,cleo_hits=self.cleo_hits,consec_arrows=self.consecutive,
                    b_upper_hit=self.b_hits[0],b_lower_hit=self.b_hits[1],area_hits=self.hits,
                    boss_requested=int(self.boss_requested),cleo_requested=int(self.cleo_requested),
                    great_bonuses=self.great_bonuses,bonus_flags=self.bonus_flags,cleo_frame=self.cleo_frame,cleo_awards=self.cleo_awards,reveal_jobs=len(self.reveals),
                    ground_explosions=sum(e is not None for e in self.explosions),
                    ground_hits=self.absorbed,ground_destroyed=self.destroyed,last_tile=self.last_tile,last_addr=self.last_addr)
