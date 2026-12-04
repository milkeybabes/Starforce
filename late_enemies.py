"""Later enemy maintenance routines, translated from the supplied starforce.z80.
Coordinates are 8.8 fixed point. Complex split/large sprite details are provisional.
"""
from dataclasses import replace

SPECS={2:(0x14,0x31),3:(0x67,0x31),6:(0x58,0x32),7:(0x44,0x34),8:(0x3c,0x32),9:(0x60,0x32),10:(0x1a,0x32),11:(0x49,0x32),12:(0x7d,0x32),15:(0x78,0x31),16:(0x54,0x32),18:(0x20,0x32),19:(0xc5,0x32),20:(0x4e,0x34)}
# Score is selected by current sprite band, not simply by enemy type.
BANDS=(4,8,15,20,25,26,32,52,60,63,68,69,71,73,78,84,88,93,96,100,102,103,112,120,125,128,192,199,202,224,240,255)
# Actual score lookup below uses explicit ranges from enemy_sprite_band.
SCORE_VALUES=(0x00,0x02,0x01,0x01,0x01,0x01,0x05,0x05,0x01,0x01,0x01,0x01,0x05,0x01,0x03,0x05,0x10,0x01,0x03,0x02,0x05,0x00,0x02,0x10,0x10,0x05,0x00,0x10,0x10,0x20,0x50,0xa5)
# The actual first boundary is SPR_TITTA0, subsequent entries are sprite starts.
from bisect import bisect_right
def score(code):
    v=SCORE_VALUES[min(bisect_right(BANDS,code),len(SCORE_VALUES)-1)]
    return (v&15)*10000 if v>=0xa0 else ((v>>4)*10+(v&15))*100
SCORES={k:score(c) for k,(c,_) in SPECS.items()}

def track(q,e,step,offset=0):
    dx=q.g.x-e.x;dy=((q.g.y+offset)&255)-e.y
    x,y=abs(dx)*256,abs(dy)*256
    while max(x,y)>=max(1,step)*256:x>>=1;y>>=1
    e.vx=-x if dx<0 else x;e.vy=-y if dy<0 else y

def sway(e,focus=120,damp=None,vertical=False):
    from enemies import signed
    if vertical:
        e.vy=signed(e.vy+(signed(focus*256-e.yf)>>(damp if damp is not None else e.damp)));e.move_y()
    else:
        e.vx=signed(e.vx+(signed(focus*256-e.xf)>>(damp if damp is not None else e.damp)));e.move_x()

def cycle(e,first,last,delay=4,pingpong=False):
    e.anim-=1
    if e.anim:return
    e.anim=delay
    if pingpong:
        e.code+=-1 if e.reverse else 1
        if e.code>=last:e.reverse=True
        if e.code<=first:e.reverse=False
    else:e.code=first+(e.code-first+1)%(last-first+1)

def init(q,e,w,i):
    k=e.kind
    if k in (2,3):
        right=q.g.x<128;e.xf=(216 if right else 40)*256;e.vx=-256 if right else 256;e.focus=136 if right else 112;e.leeway=16;e.origin_right=right
        if k==2:e.focus=(e.focus+(64 if right else -64))&255
        else:e.focus_y=(w.vy>>8)*16;e.vy=256
    if k in (6,7,8,9,10,11,20):
        e.vx=(128,256,512,768)[w.damp-8];e.speed=w.damp-7
    if k in (6,11) and e.x>=128:e.vx=-e.vx
    if k==6 and e.vx<0:e.code=0x5c
    if k==7:e.timer=0
    if k==8:
        e.bounce=(w.vy>>8)&3;track(q,e,e.speed,16 if e.bounce&2 and e.bounce&1 else 0 if e.bounce&1 else -8)
    if k==9:track(q,e,e.speed,-8)
    if k==10:
        if e.x>=128:e.vx=-e.vx
        elif q.g.y<176:e.vy=-e.vy;e.origin_right=True
    if k==11:e.anim=1
    if k==16:e.damp=11
    if k==20:e.speed=1;e.timer=256;e.internal=0
    if k==18:
        e.xf=120*256;e.yf=0;e.vy=64;e.speed=1;e.timer=256;e.internal=0;e.leeway=255;e.partner=i+5
        q.slots[i+5]=replace(e,code=0x26,bottom=True,partner=i);q.updated.add(i+5)
    if k==19:
        e.vy=-e.vy;e.timer=16;e.partner=i+1
        q.slots[i+1]=replace(e,kind=22,code=0,partner=i);q.updated.add(i+1)

def maintain(q,e,i):
    k=e.kind
    if k==2:
        sway(e,e.focus,9);e.move_y();q.try_bombing(e);cycle(e,0x14,0x18)
        direction=-1 if e.origin_right else 1
        if e.phase==0 and e.y>=96 and e.vx>>8==direction:e.phase=1;e.focus+=64*direction
        elif e.phase==1 and e.vx>>8==-direction:e.phase=2;e.focus+=64*direction
    elif k==3:
        sway(e,e.focus,10);sway(e,e.focus_y,11,True);q.try_bombing(e);cycle(e,0x67,0x6f,pingpong=True)
    elif k==6:
        if not e.phase:
            e.move_x();e.move_y()
            if (e.vx>0 and e.x>224) or (e.vx<0 and e.x<=32):e.phase=1;e.vx=-e.vx
        else:
            e.anim-=1
            if not e.anim:
                e.anim=4;e.code+=1 if e.vx<0 else -1
                if (e.vx<0 and e.code>=0x5b) or (e.vx>0 and e.code<0x59):e.phase=0
        q.try_bombing(e)
    elif k==7:
        if e.phase==0:
            e.move_y()
            if e.y>=120:e.phase=1;e.anim=2
        elif e.phase==1:
            e.anim-=1
            if e.anim<=0:
                e.anim=4;e.code+=1
                if e.code>=0x47:e.phase=2;track(q,e,e.speed,-8)
        else:e.move_y();e.move_x()
    elif k==8:
        if not e.phase:
            offset=16 if e.bounce&2 and e.bounce&1 else 0 if e.bounce&1 else -16
            if e.y>((q.g.y+offset)&255):e.phase=1;e.vy=-768
            e.move_x()
        e.move_y();cycle(e,0x3c,0x3e)
    elif k==9:
        if not e.phase:
            e.move_x();e.move_y()
            if e.y>96:e.phase=1;e.vy=256;e.code=0x64
        if e.phase:q.try_bombing(e);e.move_y()
        if e.code<0x65:
            e.anim-=1
            if not e.anim:
                e.anim=6;e.code+=1
                if e.code==0x63:e.code=0x60
    elif k==10:
        e.move_y()
        if not e.phase and 112<=e.y<128:
            e.phase=1
            if e.origin_right:e.vy=-e.vy
        if e.phase:q.try_bombing(e);e.move_x()
        cycle(e,0x1a,0x1f)
    elif k==11:e.move_x();e.move_y();cycle(e,0x49,0x4d,2,True)
    elif k==12:
        if not e.phase:
            sway(e);e.move_y()
            if e.y>=128:e.phase=1;e.vx=(256 if e.x<128 else -256)+(e.vx&255);e.vy=-256+(e.vy&255)
        else:
            q.try_bombing(e)
            if not e.bombs:e.move_y();e.move_x()
        cycle(e,0x7d,0x7f)
    elif k==15:sway(e);e.move_y();cycle(e,0x78,0x7b)
    elif k==16:
        sway(e);e.move_y()
        if e.pending:e.damp=max(1,e.damp-2);e.pending=False
    elif k==20:
        if e.pending:
            e.pending=False;e.phase=1;e.code=0x66;e.attr=0x33;e.vx=256;e.vy=512
            # Original allocates the -2, +2, -1 pieces in free-slot order.
            for dx in (-512,512,-256):
                j=q.free()
                if j is None:break
                q.slots[j]=replace(e,xf=e.x*256,yf=e.y*256,vx=dx,leeway=1,follow=0);q.updated.add(j)
            return
        e.move_x();e.move_y()
        if not e.phase:track(q,e,e.speed);accelerate(e,0xf8,4)
    elif k==18:split_step(q,e,i)
    elif k==19:
        sway(e);e.move_y()
        if e.partner>=0 and q.slots[e.partner] is not None:
            p=q.slots[e.partner];p.xf=((e.x+16)&255)*256;p.yf=e.yf
        if not e.phase:
            e.timer-=1
            if e.timer:return
            e.phase=1;e.code=0xc4
        if e.bombs:
            e.bomb_timer=(e.bomb_timer-1)&255
            if not e.bomb_timer:
                e.bomb_timer=e.reload;j=q.free()
                if j is not None:
                    from enemies import Enemy
                    q.slots[j]=Enemy(7,0x44,0x32,((e.x+8)&255)*256,((e.y+8)&255)*256,0,0,phase=1,anim=2,speed=3);q.updated.add(j);e.bombs-=1
        if e.phase==1 and e.y<4:e.phase=2;e.code=0xc3;e.yf=(e.yf+4096)&65535
        elif e.phase==2 and (e.y<2 or e.y>=240):q.remove(i)

def accelerate(e,mask,shift):
    e.timer-=1
    if e.timer<=0:
        e.timer=60;e.internal=(e.internal+1)&255
        if e.internal&mask:e.speed=(e.internal&mask)>>shift

def split_step(q,e,i):
    # Source uses fixed partner offsets 5, 2, 1 and separate flip/colour phases.
    if e.pending:
        e.pending=False;e.hits+=1;e.phase=1;e.timer=8
        p=q.slots[e.partner] if e.partner>=0 else None
        if p and p.kind==18:p.hits=e.hits;p.phase=1;p.timer=8
        return
    track(q,e,e.speed)
    if e.phase==3:
        if e.timer%4==0:q.g.palette[343]=(0,3,0xd5,0x6a,0xfa,0x7f,0xff)[min(6,e.timer//4-1)]
        e.timer-=1
        if e.timer<=0:
            e.phase=0;e.bottom=False;e.code=0x20;e.anim=4;e.vy=64;e.internal=0;e.timer=60;e.partner=-1
            if e.hits<3:
                j=i+(2 if e.hits==1 else 1)
                if j<15 and q.slots[j] is None:
                    e.partner=j;q.slots[j]=replace(e,code=0x26,bottom=True,partner=i);q.updated.add(j)
        return
    e.move_x();e.move_y()
    if e.phase==1:
        e.xf=(e.xf+(512 if e.bottom else -512))&65535;e.timer-=1
        if not e.timer:e.phase=2 if e.bottom else 3;e.timer=28;e.code=0x2c if e.bottom else 0x33;e.anim=4
    elif e.phase==2:
        e.timer-=1;cycle(e,0x2c,0x33,4)
        if not e.timer:e.phase=3;e.timer=28;e.code=0x33
    else:
        cycle(e,0x26 if e.bottom else 0x20,0x2b if e.bottom else 0x25,3);accelerate(e,0x38,3)

def hit(q,e,i):
    if e.kind==22:
        p=q.slots[e.partner] if e.partner>=0 else None
        if p:hit(q,p,e.partner)
        return True
    if e.kind==20:
        if not e.phase and not e.pending:e.pending=True;q.g.add_score(score(e.code))
        return True
    if e.kind==16 and e.hits<3:
        e.hits+=1;e.code+=1;e.pending=True;q.g.stack_sound(0x0a);return True
    if e.kind==15:
        e.hits+=1;q.g.stack_sound(0x0a)
        if e.hits>=8:
            q.g.add_score(score(e.code))
            for n in q.slots:
                if n and not n.bomb and not n.exploding and n.kind!=22:n.exploding=True;n.code=0x95;n.attr=0x33;n.anim=1
        return True
    if e.kind==18:
        if e.phase or e.pending:return True
        if e.hits<3:
            q.g.stack_sound(0x0a);e.pending=True;return True
    if e.kind==19:
        q.g.stack_sound(7);q.g.add_score(score(e.code));q.killed+=1;e.exploding=True;e.code=0xf9;e.attr=0x37;e.anim=1
        return True
    return False
