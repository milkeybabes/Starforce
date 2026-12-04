"""Larios assembly stages and hit debt, translated from maint_larios.
Pieces are stored separately from the regular pool; reserved slots are respected.
"""
from enemies import Enemy,signed
CROSS=bytes.fromhex('05 91 71 32 78 00 00 00 00 00 e0 00 00 00 00 38 05 91 71 72 78 c0 00 00 00 00 1f fe 00 00 80 48 05 91 76 32 00 40 00 c0 01 00 00 00 00 00 01 70 05 91 76 b2 f0 40 00 3f fe 00 00 00 00 00 81 80')
DIAG=bytes.fromhex('05 51 72 32 f0 00 00 3f fe 00 e0 00 00 00 00 38 05 51 73 32 f0 f0 00 3f fe 00 5f fd 00 00 80 48 05 51 74 32 00 00 00 c0 01 00 e0 00 00 00 00 38 05 51 75 32 00 f0 00 c0 01 00 5f fd 00 00 80 48')
PALETTE=(0,0xc3,0xd5,0x2a,0x6a,0xaa,0xea,0x3f,0x7f,0xbf,0xff)
class Larios:
    def __init__(self,g):self.g=g;self.phase='idle';self.center=None;self.parts=[];self.hits=0;self.flash=0;self.age=0;self.bonuses=0;self.destroyed=0
    @property
    def assembling(self):return self.phase in ('approach','cross','diag')
    def start(self):
        if self.phase!='idle':return
        self.phase='approach';self.center=Enemy(17,0x77,0x32,0x7800,0,0,128);self.parts=[(Enemy(25,0x71,0x73,0x7800,0,0,0),0,0,False)];self.hits=0;self.age=0;self.flash=10;self.g.stack_sound(0x22)
    def templates(self,raw):
        for i in range(0,len(raw),16):
            a=raw[i:i+16];e=Enemy(17,a[2],a[3],a[4]*256+a[6],a[5]*256+a[9],signed(a[7]+256*a[8]),signed(a[10]+256*a[11]))
            self.parts.append((e,a[14],a[15],False))
    def sprites(self):return ([self.center] if self.center else [])+[p[0] for p in self.parts]
    def finish(self):self.phase='idle';self.center=None;self.parts=[];self.g.stack_sound(0x14 if self.g.ground.boss_requested else 0x13)
    def tick(self):
        if self.phase=='idle':return
        self.age+=1;e=self.center
        if self.phase=='approach':
            e.move_y();self.parts[0][0].yf=(-e.y&255)*256
            if e.y==64:
                self.phase='cross';self.hits=(-self.hits)&255;self.parts=[];self.templates(CROSS);self.age=0;self.g.palette[343]=PALETTE[10];self.flash=9
        elif self.phase in ('cross','diag'):
            if self.phase=='cross' and self.flash>0 and self.age%2==0:self.g.palette[343]=PALETTE[self.flash];self.flash-=1
            for i,(p,flags,limit,done) in enumerate(self.parts):
                if done:continue
                p.move_x();p.move_y();pos=p.x if flags&1 else p.y
                done=pos<limit if flags&128 else pos>=limit
                self.parts[i]=(p,flags,limit,done)
            if all(x[3] for x in self.parts):
                self.g.stack_sound(9)
                if self.phase=='cross':self.phase='diag';self.templates(DIAG)
                else:
                    self.phase='complete';self.parts=[];self.center=Enemy(17,0xc1,0x32,0x7000,0x3800,128,128);self.hits=0
        elif self.phase=='complete':
            e.move_y();e.move_x();e.vx=128 if self.g.x-8>=e.x else -128
            if e.y>=240:e.code=0xc2
            if e.y>=246:self.finish()
        elif self.phase=='exploding':
            for p in self.sprites():
                p.yf=(p.yf+256)&65535;p.anim-=1
                if not p.anim:p.anim=6;p.code+=1
            self.parts=[p for p in self.parts if p[0].code<0x9b]
            if e and e.code>=(256 if e.attr==0x33 and e.code>=0xc0 else 0x9b):self.center=None
            if not self.center and not self.parts:self.finish()
    def hit(self,b):
        from enemies import EnemyEngine
        if self.phase in ('idle','exploding'):return False
        e=self.center
        hit=EnemyEngine.overlap(e,b.x,b.y,16)
        if self.phase=='complete':
            # Original second, invisible hitbox extends the large sprite to the right.
            hit=hit or (e.x+16<=b.x+16 and b.x<=e.x+32 and e.y<=b.y+16 and b.y<=e.y+16)
        if not hit:
            return self.phase!='approach' and any(EnemyEngine.overlap(p,b.x,b.y,16) for p,_,_,_ in self.parts)
        self.g.stack_sound(0x0a);self.hits=(self.hits+1)&255
        if self.phase=='approach' or not 8<=self.hits<128:return True
        self.destroyed+=1
        if self.phase=='complete':
            self.g.add_score(1000);e.code=0xf9;e.attr=0x33;e.anim=1
        else:
            self.g.add_score(50000);self.bonuses+=1;self.g.ground.bonus_flags=1;self.g.ground.bonus_frame=0;self.g.palette[343]=0xc3
            for p in self.sprites():p.code=0x95;p.attr=0x33;p.anim=1
        self.phase='exploding';self.g.stack_sound(7);return True
    def collide(self):
        from enemies import EnemyEngine
        return self.phase not in ('idle','exploding') and any(e.kind!=25 and EnemyEngine.overlap(e,self.g.x,self.g.y,8) for e in self.sprites())
