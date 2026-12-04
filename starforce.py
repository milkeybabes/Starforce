"""Star Force: native Python translation.
Loads decoded graphics and game data from assets; no CPU emulation.
"""
from __future__ import annotations
import argparse, csv, json, random, struct, time
from pathlib import Path
from dataclasses import dataclass
import numpy as np
from ground import Ground
from enemies import EnemyEngine
from boss import Boss, AREA_NAMES
from larios import Larios

ROOT = Path(__file__).resolve().parent
FPS = 6_000_000 / (384 * 264)
W, H = 224, 256
THRESHOLD = 60
ASSET_DIR = ROOT / 'assets'

def decode_planes(planes, size):
    """Decode planar, MSB-first graphics in the native (unrotated) orientation."""
    step = size*size//8
    bits = [np.unpackbits(np.frombuffer(p, dtype=np.uint8)).reshape(-1, step*8) for p in planes]
    result = np.zeros((len(bits[0]),size,size), dtype=np.uint8)
    for y in range(size):
        for x in range(size):
            # 8x8 blocks; 32x32 is four 16x16 quadrants.
            offset = (y%8)*8 + x%8 + (x//8%2)*64 + (y//8%2)*128
            if size == 32: offset += (x//16)*256 + (y//16)*512
            result[:,y,x] = bits[0][:,offset]*4 + bits[1][:,offset]*2 + bits[2][:,offset]
    return result

def rgb_palette(raw):
    a=np.asarray(raw,dtype=np.uint8).astype(np.uint16)
    i=(a>>6)&3
    channels=[(a<<2)&12,a&12,(a>>2)&12]
    return np.stack([np.where(c, (c|i)*17, 0) for c in channels],axis=-1).astype(np.uint8)

class Assets:
    def __init__(self,path=None):
        path=Path(path) if path is not None else ASSET_DIR
        self.tables={k:bytes(v) for k,v in json.loads((path/'game_tables.json').read_text()).items()}
        self.wave_restart=103
        with np.load(path/'graphics.npz',allow_pickle=False) as data:
            self.gfx={k:data[k] for k in data.files}


class MapPlane:
    def __init__(self, game, name, start=0):
        self.game=game; self.name=name
        t=game.assets.tables
        self.seq=t[name+'_seq']; self.chunks=t[name+'_chunks']; self.strips=t[name+'_strips']
        self.wrap={'bldg':2,'land':3,'star':0}[name]
        self.next_chunk=start; self.restart=start; self.chunk=None; self.row=0
        self.vram=np.zeros(512,dtype=np.uint8); self.write_col=15; self.strips_drawn=0
        self.held=False; self.scroll=0; self.acc=0; self.side=128; self.side_acc=0; self.magikka_ordinal=0; self.magikka_remaining=0; self.magikka_laid=False
    def pick_chunk(self):
        for _ in range(len(self.seq)+1):
            c=self.seq[self.next_chunk]; self.next_chunk+=1
            if c==255: self.next_chunk=self.restart=self.wrap
            elif c==240: self.restart=self.next_chunk
            elif 241<=c<=248: self.game.set_landscape_palette(c-241)
            elif c<240:
                self.chunk=c; self.row=0; return
            else: raise ValueError(f'Unknown map command {c:02x}')
        raise ValueError('Map sequence has no normal chunk')
    def draw_half_strip(self, index):
        tiles=list(self.strips[index*10:index*10+10]); assert len(tiles)==10
        if self.name=='bldg':
            if index==0xa6 and not self.magikka_remaining:
                self.magikka_ordinal=self.game.rng.randrange(1,9)
                self.magikka_remaining=8;self.magikka_laid=False
            for j,v in enumerate(tiles):
                if v in (0xb0,0xb1): self.game.bonus_seen[v-0xb0]+=1
                if 0<v<0x10: v+=2*((self.game.area-1)%7)
                elif 0x10<=v<0x18: v+=8*((self.game.area-1)%18)
                if self.magikka_remaining:
                    if not self.magikka_laid and v==0xa0:
                        self.magikka_ordinal-=1
                        if not self.magikka_ordinal:v=0xa8;self.magikka_laid=True
                    if self.magikka_laid:self.magikka_remaining-=1
                tiles[j]=v
        return tiles
    def draw_tile_strip(self):
        special=self.game.boss.override_row(self) if hasattr(self.game,'boss') else None
        if special is None:
            if self.chunk is None or self.row==16: self.pick_chunk()
            pos=self.chunk*32+self.row*2
            left,right=self.chunks[pos:pos+2];self.row+=1
        else:left,right=special
        tiles=self.draw_half_strip(left)+self.draw_half_strip(right)
        # $xx19f then -$10 per tile, wrapping the strip pointer at $xx190.
        for i,tile in enumerate(tiles): self.vram[0x190+self.write_col-16*i]=tile
        self.write_col=(self.write_col-1)&15; self.strips_drawn+=1
    def update_vert_scroll(self):
        if self.held:return False
        self.acc+=30 if self.name=='star' else 60
        if self.acc<THRESHOLD: return False
        self.acc-=THRESHOLD; self.scroll=(self.scroll-1)&255
        return self.scroll%16==0
    def update_side_scroll(self,direction):
        self.side_acc+=15 if self.name=='star' else 30
        if self.side_acc>=THRESHOLD:
            self.side_acc-=THRESHOLD; self.side-=direction
        lo,hi=(0x70,0x90) if self.name=='star' else (0x60,0xa0)
        self.side=max(lo,min(hi,self.side))

@dataclass
class Bullet:
    x:int; y:int; side_acc:int=0; speed:int=6

class Game:
    def __init__(self,assets,seed=0,area=1,cycle=None,target_lab=False,enemies=True,difficulty=0):
        self.assets=assets; self.seed=seed; self.area=area; self.demo=False; self.player_number=1; self.peer_score=None; self.initial_lives=3; self.extend_setting=0; self.cycle=cycle;self.target_lab=target_lab; self.enemies_enabled=enemies and not target_lab;self.difficulty=difficulty; self.reset()
    def reset(self):
        self.boss=Boss(self);self.larios=Larios(self);self.purser=False;self.rng=random.Random(self.seed); self.frame=0; self.logic_frame=0; self.score=0; self.bonus_seen=[0,0]
        self.palette=np.zeros(512,dtype=np.uint8); t=self.assets.tables
        self.palette[:256]=np.frombuffer(t['pal_init'][:256],dtype=np.uint8)
        self.palette[320:384]=np.frombuffer(t['pal_init'][256:],dtype=np.uint8)
        self.set_building_palette()
        starts=[(0x59de,0x5ac2),(0x59eb,0x5ad1),(0x5a11,0x5afa),(0x5a2f,0x5b1c),(0x5a96,0x5b90)]
        b,l=(0,0) if self.cycle is None else (starts[self.cycle][0]-0x59db,starts[self.cycle][1]-0x5abe)
        self.planes={n:MapPlane(self,n,s) for n,s in [('bldg',b),('land',l),('star',0)]}
        for p in self.planes.values():
            for _ in range(16): p.draw_tile_strip()
        self.x,self.y=t['player'][4:6]; self.x_acc=self.y_acc=0; self.fire_anim=0
        self.fire_held=False; self.fire_count=0; self.bullets=[None]*3
        self.ground=Ground(self);self.lives=self.initial_lives;self.hiscore=50800
        self.enemies=EnemyEngine(self,self.enemies_enabled,self.difficulty);self.death_frame=-1;self.deaths=0;self.game_over=False
        self.extend_points=[(int(f"{v:02x}")+1)*10000 for v in t["extend"][self.extend_setting*4:self.extend_setting*4+4] if v!=255];self.sound_stack=[];self.last_sound=-1
        if self.target_lab:self.setup_target_lab()
        self.start_timer=211; self.active=False; self.credits=0; self.start_requested=False
        self.glow=0; self.twinkle_count=[1,3]; self.twinkle_timer=64; self.twinkle=[None,None]
    def start(self):
        self.reset(); self.start_requested=True
    def restart_life(self):
        # reset_and_draw_maps: rewind map pointers, not the whole level or wave table.
        was_boss=self.boss.active or self.ground.boss_requested
        self.boss.abort();self.boss=Boss(self);self.larios=Larios(self)
        if was_boss:self.ground.hits=128;self.ground.boss_requested=False
        self.ground.reveals.clear();self.ground.explosions=[None]*4
        self.ground.last_arrow=None;self.ground.consecutive=0
        for n,p in list(self.planes.items()):
            self.planes[n]=q=MapPlane(self,n,p.restart)
            q.wrap=p.wrap
            for _ in range(16):q.draw_tile_strip()
        self.set_building_palette()
        self.x,self.y=self.assets.tables['player'][4:6];self.x_acc=self.y_acc=0
        self.purser=False;self.bullets=[None]*3;self.fire_anim=0;self.fire_held=False;self.fire_count=0
        e=self.enemies;e.slots=[None]*15;e.prev_count=0;e.updated.clear()
        if e.wave is not None:
            if e.wave.ready:e.wave.inter=180;e.wave.inter_ready=False
            else:e.wave.delay=180
        else:e.restart_delay=180
        self.start_timer=211;self.active=False
    def set_landscape_palette(self,index):
        t=self.assets.tables['land_pal'][index*16:index*16+16]
        self.palette[152:192]=np.frombuffer(t[:8]+t[8:]*4,dtype=np.uint8)
    def set_building_palette(self):
        index=(self.area-1)%8; t=self.assets.tables['bldg_pal'][index*16:index*16+16]
        self.palette[64:72]=np.frombuffer(t[:8],dtype=np.uint8)
        for i in (1,2,4,6): self.palette[64+i*8:72+i*8]=np.frombuffer(t[8:],dtype=np.uint8)
    def update_glow(self):
        red=(0xc3,0x83,0x43,0xc2,0x42,0xc1,0x81,0x41)
        green=(0x08,0x48,0x88,0xc8,0x0c,0x4c,0x8c,0xcc)
        k=(self.glow//4)%14; k=min(k,14-k)
        for i in range(7): self.palette[64+i*8+7]=green[k] if i==3 else red[k]
        k=(self.glow//2)%14; self.palette[63]=red[min(k,14-k)]; self.glow+=1
        # Original eight-entry walks: the eighth byte is immediately after each
        # seven-byte table in ROM, as documented by the disassembly.
        twinkle_tables=((0x65,0xaa,0xea,0x3f,0x7f,0xbf,0xff,0x02),
                        (0x02,0x82,0xc2,0x03,0x43,0x83,0xc3,0xe4))
        for i,t in enumerate(self.twinkle):
            if t is None: continue
            t[0]-=1
            if t[0]: continue
            t[0]=4; self.palette[192+i*56+7]=twinkle_tables[i][t[1]]
            if t[1]==7: t[2]=-1
            t[1]+=t[2]
            if t[1]==0: self.twinkle[i]=None
        self.twinkle_timer-=1
        if self.twinkle_timer==0:
            self.twinkle_timer=64
            for i in range(2):
                self.twinkle_count[i]-=1
                if self.twinkle_count[i]==0:
                    self.twinkle_count[i]=3; self.twinkle[i]=[1,0,1]; break
    def update_player(self, left,right,up,down):
        side=0
        # Original order: right, left, up, down, shared fractional accumulators.
        for d,pressed in ((1,right),(-1,left)):
            if not pressed: continue
            if (d==1 and self.x>=216) or (d==-1 and self.x<=23): continue
            side=d; self.x_acc+=90
            pixels,self.x_acc=divmod(self.x_acc,60)
            self.x+=d*pixels
            if self.x>=216 or self.x<24:
                self.x=max(23,min(216,self.x)); self.x_acc=0
        for d,pressed in ((-1,up),(1,down)):
            if not pressed or (d==-1 and self.y<=71) or (d==1 and self.y>=232): continue
            self.y_acc+=120 if self.purser else 90; pixels,self.y_acc=divmod(self.y_acc,60)
            self.y=max(71,min(233,self.y+d*pixels))
            if self.y<=71: self.y_acc=0
        if self.fire_anim: self.fire_anim-=1
        return side
    def fire_event(self,pressed):
        if not pressed: self.fire_held=False; return False
        if not self.fire_held: self.fire_held=True; self.fire_count=0; return True
        self.fire_count+=1
        if self.fire_count>=(8 if self.purser else 14): self.fire_held=False; self.fire_count=0
        return False
    def stack_sound(self,code):
        self.sound_stack.append(code)
    def add_score(self,points):
        if self.demo:return
        self.score=(self.score+points)%100_000_000
        self.hiscore=max(self.hiscore,self.score)
        if self.extend_points and (self.score//10000)%100 >= self.extend_points[0]//10000:
            self.extend_points.pop(0);self.lives+=1
            self.stack_sound(0x27 if self.purser else 0x29 if self.boss.active else 0x10)
    def setup_target_lab(self):
        # Optional synthetic test layout only; normal gameplay uses the ROM map.
        p=self.planes['bldg'];p.vram.fill(0)
        for x,tile in zip((40,72,104,136,168,200),(0xb2,0xa0,0xa8,0xb4,0xb5,0xb0)):
            row=(p.side+(-(x+8)&255))>>4
            for col in (4,6,8):p.vram[row*16+col]=tile
    def hit_ground_target(self,b):
        return self.ground.bullet_to_building(b)
    def update_bullets(self,fire,side):
        if self.fire_event(fire):
            for i,b in enumerate(self.bullets):
                if b is None: self.bullets[i]=Bullet(self.x,self.y,speed=8 if self.purser else 6); self.fire_anim=4; self.stack_sound(0x05 if self.purser else 0x03); break
        for i,b in enumerate(self.bullets):
            if b is None: continue
            b.y=(b.y-b.speed)&255
            if not 16<=b.y<240: self.bullets[i]=None; continue
            if side:
                b.side_acc+=30
                if b.side_acc>=60: b.side_acc-=60; b.x=(b.x-side)&255
            if self.boss.hit(b) or self.larios.hit(b) or self.enemies.hit(b) or self.hit_ground_target(b): self.bullets[i]=None
    def tick(self,left=False,right=False,up=False,down=False,fire=False):
        self.frame+=1;self.last_sound=-1
        if not self.start_requested or self.game_over: return
        if not self.demo:self.update_glow()
        if self.start_timer:
            if self.start_timer==211 and not self.demo:self.last_sound=0x0d
            self.start_timer-=1
            if self.start_timer==0: self.active=True
            return
        self.logic_frame+=1
        if self.boss.phase=='bonus':
            for n in ('star','land','bldg'):
                p=self.planes[n]
                if p.update_vert_scroll():p.draw_tile_strip()
            self.boss.bonus_step()
            if self.sound_stack:self.last_sound=self.sound_stack.pop()
            return
        if self.death_frame>=0:
            self.death_frame+=1;side=0;self.update_bullets(False,side)
            if self.death_frame>=33:
                self.lives-=1;self.death_frame=-1;self.bullets=[None]*3
                if self.lives<=0:self.game_over=True;self.active=False;self.enemies.slots=[None]*15;return
                if self.demo:self.game_over=True;self.active=False;return
                self.restart_life();return
        else:
            side=self.update_player(left,right,up,down)
            if self.boss.collide() or self.larios.collide() or self.enemies.collide():self.purser=False;self.death_frame=0;self.deaths+=1;self.stack_sound(2)
            self.update_bullets(fire and self.death_frame<0,side)
        self.ground.update_building_explosions(side);self.ground.update_bonus_scroll();self.enemies.tick(side)
        for n in ('star','land','bldg'):
            p=self.planes[n]
            if p.update_vert_scroll(): p.draw_tile_strip()
            if side and (n=='star' or not self.boss.frozen): p.update_side_scroll(side)
        if not self.demo:self.boss.tick()
        self.ground.service_reveals()
        if self.sound_stack:self.last_sound=self.sound_stack.pop()
    def state(self):
        d={'player':self.player_number,'demo':int(self.demo),'frame':self.frame,'logic_frame':self.logic_frame,'x':self.x,'y':self.y,'score':self.score,'lives':self.lives,'sound_command':self.last_sound}
        d.update(purser=int(self.purser));d.update(self.boss.trace());d.update(larios_phase=self.larios.phase,larios_hits=self.larios.hits,larios_bonuses=self.larios.bonuses);d.update(self.ground.trace());d.update(self.enemies.trace());d.update(deaths=self.deaths,death_frame=self.death_frame,game_over=int(self.game_over))
        for n,p in self.planes.items(): d.update({n+'_v':p.scroll,n+'_h':p.side,n+'_rows':p.strips_drawn,n+'_chunk':p.chunk,n+'_row':p.row,n+'_crc':f'{__import__("zlib").crc32(p.vram.tobytes()):08x}'})
        return d

class Renderer:
    def __init__(self,assets):
        self.assets=assets; self.bg_cache={}
        self.x=np.arange(256)[None,:]; self.y=np.arange(16,240)[:,None]
    def background(self,p):
        n=p.name; codes=p.vram.reshape(32,16); gfx=self.assets.gfx[n]
        if n=='bldg': colors=((codes>>4)&6) | (codes>>7)
        else: colors=codes>>5
        base={'bldg':64,'land':128,'star':192}[n]
        key=(n,p.vram.tobytes()); cached=self.bg_cache.get(n)
        if cached is None or cached[0]!=key:
            pix=gfx[codes.astype(np.uint16)%len(gfx)].transpose(0,2,1,3).reshape(512,256)
            pal=np.repeat(np.repeat(colors.astype(np.uint16),16,axis=0),16,axis=1)*8+base
            buf=np.where(pix,pix.astype(np.uint16)+pal,0).astype(np.uint16)
            self.bg_cache[n]=(key,buf)
        else: buf=cached[1]
        # Raw raster crop y=16..239; native tile coordinates wrap on both axes.
        return buf[(self.y+p.side)%512,(self.x+p.scroll)%256]
    def sprite(self,canvas,code,attr,x,y):
        big=code>=0xc0; g=self.assets.gfx['big' if big else 'sprites']; size=g.shape[1]
        pixels=g[code%len(g)]
        if attr&0x40:pixels=pixels[:,::-1]
        if attr&0x80:pixels=pixels[::-1]
        sx=y; sy=(224 if big else 240)-x-16
        xa,xb=max(0,sx),min(256,sx+size); ya,yb=max(0,sy),min(224,sy+size)
        if xa>=xb or ya>=yb:return
        sub=pixels[ya-sy:yb-sy,xa-sx:xb-sx]; out=canvas[ya:yb,xa:xb]
        np.copyto(out,320+8*(attr&7)+sub.astype(np.uint16),where=sub!=0)
    def text(self,canvas,addr,text,attr=0):
        # foreground character RAM is raw row-major, each rightward character is -$20.
        for i,c in enumerate(text):
            offset=addr-0x9000-32*i; raw_y=(offset//32)*8-16; raw_x=(offset%32)*8
            if not(0<=raw_y<=216 and 0<=raw_x<=248):continue
            pixels=self.assets.gfx['fg'][(c+((attr&0x10)<<4))%len(self.assets.gfx['fg'])]
            if attr&128:pixels=pixels[::-1]
            out=canvas[raw_y:raw_y+8,raw_x:raw_x+8]
            np.copyto(out,8*(attr&7)+pixels.astype(np.uint16),where=pixels!=0)
    def score_hud(self,canvas,p1,hiscore,p2=None):
        # top_two_lines: opaque black score rows, separate from central text RAM.
        canvas[:,:16]=0
        self.text(canvas,0x93a0,bytes([0x23,12,13,14,15,16,17,25,0x23,0x23,0x12,0x13,0x14,0x15,0x16,0x17,0x11,0x10]),4)
        digits=lambda s:bytes(0x23 if c==' ' else 0x18+int(c)+(int(c)>=8) for c in s)
        self.text(canvas,0x93a1,digits(f'{p1:>8}' if p1 else '      00'))
        if p2 is not None:
            self.text(canvas,0x9120,bytes([12,13,14,15,16,17,26]),4)
            self.text(canvas,0x9141,digits(f'{p2:>8}' if p2 else '      00'))
        self.text(canvas,0x9261,digits(f'{hiscore:>8}'))
    def render(self,g,show=(True,True,True),hud_scores=None):
        canvas=np.zeros((224,256),dtype=np.uint16)
        for enabled,n in zip(show,('star','land','bldg')):
            if enabled:
                a=self.background(g.planes[n]); np.copyto(canvas,a,where=a!=0)
        if g.active:
            for e in g.ground.explosions:
                if e:self.sprite(canvas,e.code,0x37 if e.large else 0x33,e.x,e.y)
            if g.death_frame<0:
                if g.purser:self.sprite(canvas,0x92,0x30,g.x,g.y+8)
                self.sprite(canvas,0x90+(g.fire_anim>0),0x30,g.x,g.y)
            else:
                code=min(0xfe,0xf6+(g.death_frame+3)//4)
                self.sprite(canvas,code,0x36 if code<0xf9 else 0x37,g.x-8,g.y-8)
            for e in reversed(g.enemies.slots):
                if e and e.kind!=22:self.sprite(canvas,e.code,e.attr,e.x,e.y)
            for e in g.larios.sprites()+g.boss.sprites():self.sprite(canvas,e.code,e.attr,e.x,e.y)
            for b in g.bullets:
                if b:self.sprite(canvas,0x94,0x30,b.x,b.y)
        # Keep the fixed score rows above the moving scenery.
        p1=g.score if g.player_number==1 or g.peer_score is None else g.peer_score
        p2=None if g.peer_score is None else (g.score if g.player_number==2 else g.peer_score)
        self.score_hud(canvas,*(hud_scores if hud_scores is not None else (p1,g.hiscore,p2)))
        canvas[:,248:]=0
        if not g.demo:
            digits=lambda s:bytes(0x23 if c==' ' else 0x18+int(c)+(int(c)>=8) for c in s)
            self.text(canvas,0x939f,bytes([0x2c]*min(20,max(0,g.lives-1))))
            name=AREA_NAMES[min(g.area-1,24)].encode('ascii')
            self.text(canvas,0x917f+32*(len(name)-1),bytes(c+128 for c in name))
            self.text(canvas,0x915f,bytes([0x14,0xc1,0xd2,0xc5,0xc1]))
            self.text(canvas,0x907f+(32 if g.area>=10 else 0),digits(str(g.area)))
        if g.ground.bonus_flags and g.ground.bonus_frame>=40:
            count=min(14,2+2*((g.ground.bonus_frame-40)//8))
            self.text(canvas,0x92c6,(b'  GREAT BONUS ' if g.ground.bonus_flags&32 else b' SPECIAL BONUS')[:count]);self.text(canvas,0x92c8,(b'     80000    ' if g.ground.bonus_flags&32 else b'     50000    ')[:count])
        if g.ground.cleo_frame>=257:
            for addr,line in ((0x9364,b'    CONGRATULATION /     '),(0x9367,b' CLEOPATRA GIVES YOU A   '),(0x9368,b'GOOD FORTUNE AFTER COMING'),(0x9369,b'TO HERSELF NOW FROM LONG '),(0x936a,b'4000?YEARS SLUMBER//     '),(0x936c,b'    FORTUNE BONUS//      '),(0x936e,b'         1000000         ')):
                self.text(canvas,addr,line)
        if g.boss.phase=='bonus':
            a=self.background(g.planes['star']);canvas[:,16:248]=a[:,16:248]
            for addr,line,attr in ((0x9325,b'>YOU CLEAR     AREA<',2),(0x92a8,b'BONUS ADDED',0),(0x92ab,b'MISS?SHOOTING',0),(0x920d,b'BONUS   000',4),(0x92b0,b'MISS?SHOOTING',0),(0x9212,b'BONUS   000',4),(0x92d5,b'TOTAL BONUS   000',4),(0x9359,b'>NEXT= YOU GO INTO',2),(0x917c,b'AREA<',2)):
                self.text(canvas,addr,line,attr)
            for miss,bonus,addr in zip(g.boss.missed,g.boss.bonus_values,(0x930b,0x9310)):
                self.text(canvas,addr,b'NO' if not miss else f'{miss:2}'.encode(),5)
                if not miss:self.text(canvas,addr+2,b'PERFECT',5)
                if miss>=5:self.text(canvas,0x920d if addr==0x930b else 0x9212,b'NO BONUS     ',5)
            for addr,val in ((0x914d,g.boss.bonus_values[0]),(0x9152,g.boss.bonus_values[1]),(0x9155,g.boss.bonus_remaining)):
                if addr==0x9155 or val:self.text(canvas,addr,f'{val:2}'.encode(),4)
            prev=g.boss.cleared_area
            self.sprite(canvas,min(0xf4,0xc6+2*(prev-1)),0x35,132,28);self.sprite(canvas,min(0xf4,0xc6+2*(g.area-1)),0x35,124,212)
            self.sprite(canvas,0xa0+min(prev-1,24),0x32,140,36);self.sprite(canvas,0xa0+min(g.area-1,24),0x32,132,220)
            self.sprite(canvas,6,0x32,32,84);self.sprite(canvas,7,0x32,32,124)
        if g.demo:self.text(canvas,0x926c,b'GAME OVER',5)  # COLOUR_RED in demo_game_screen
        elif g.game_over:
            self.text(canvas,0x928f,b'GAME OVER',4);self.text(canvas,0x926c,f'PLAYER{g.player_number}'.encode())
        elif g.start_requested and not g.active:
            self.text(canvas,0x926c,f'PLAYER{g.player_number}'.encode())
            if ((211-g.start_timer)//30)%2==0:self.text(canvas,0x9250,b'START ',4)
        # MAME ROT90 and active raster crop produce a 224x256 portrait image.
        return np.ascontiguousarray(np.rot90(rgb_palette(g.palette)[canvas],-1))

class Avi:
    """Uncompressed 24-bit DIB AVI, optional mono PCM stream."""
    def __init__(self,path,w=W,h=H,audio_rate=None):
        self.f=open(path,'wb'); self.w=w; self.h=h; self.entries=[]; self.size=w*h*3; self.frames=0; self.samples=0; self.audio_rate=audio_rate
        def chunk(tag,data):return tag+struct.pack('<I',len(data))+data+(b'\0' if len(data)&1 else b'')
        avih=struct.pack('<14I',round(1e6/FPS),round(self.size*FPS)+(audio_rate or 0)*2,0,0x10,0,0,2 if audio_rate else 1,self.size,w,h,0,0,0,0)
        sh=struct.pack('<4s4sIHH8I4h',b'vids',b'DIB ',0,0,0,0,384*264,6_000_000,0,0,self.size,0xffffffff,0,0,0,w,h)
        fmt=struct.pack('<IiiHHIIiiII',40,w,h,1,24,0,self.size,0,0,0,0)
        stream=chunk(b'LIST',b'strl'+chunk(b'strh',sh)+chunk(b'strf',fmt))
        if audio_rate:
            ash=struct.pack('<4s4sIHH8I4h',b'auds',b'\0'*4,0,0,0,0,2,audio_rate*2,0,0,4096,0xffffffff,2,0,0,0,0)
            afmt=struct.pack('<HHIIHH',1,1,audio_rate,audio_rate*2,2,16)
            stream+=chunk(b'LIST',b'strl'+chunk(b'strh',ash)+chunk(b'strf',afmt))
        hd=chunk(b'LIST',b'hdrl'+chunk(b'avih',avih)+stream)
        self.f.write(b'RIFF\0\0\0\0AVI '+hd); self.hd=hd
        self.movi=self.f.tell(); self.f.write(b'LIST\0\0\0\0movi')
    def write_chunk(self,tag,data):
        pos=self.f.tell();self.f.write(tag+struct.pack('<I',len(data))+data);self.entries.append((tag,pos-(self.movi+8),len(data)))
    def add(self,rgb,pcm=None):
        data=np.ascontiguousarray(rgb[::-1,:,::-1]).tobytes(); assert len(data)==self.size
        self.write_chunk(b'00db',data);self.frames+=1
        if self.audio_rate:
            if pcm is None:raise ValueError('Audio-enabled AVI requires one PCM block per frame')
            data=pcm.astype('<i2',copy=False).tobytes();self.write_chunk(b'01wb',data);self.samples+=len(data)//2
    def close(self):
        if self.f.closed:return
        f=self.f; end=f.tell(); f.write(b'idx1'+struct.pack('<I',len(self.entries)*16))
        for tag,off,size in self.entries:f.write(struct.pack('<4sIII',tag,0x10,off,size))
        total=f.tell(); sh=self.hd.index(b'strh'); edits=[(4,total-8),(self.movi+4,end-self.movi-8),(12+self.hd.index(b'avih')+8+16,self.frames),(12+sh+8+32,self.frames)]
        if self.audio_rate:edits.append((12+self.hd.index(b'strh',sh+4)+8+32,self.samples))
        for pos,val in edits:f.seek(pos);f.write(struct.pack('<I',val))
        f.close()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--assets',type=Path,default=ASSET_DIR,help='Decoded asset directory');ap.add_argument('--seed',type=int,default=0)
    ap.add_argument('--area',type=int,choices=range(1,100),default=1);ap.add_argument('--cycle',type=int,choices=range(5))
    ap.add_argument('--scale',type=int,default=3);ap.add_argument('--headless',type=int,metavar='FRAMES')
    ap.add_argument('--trace',type=Path);ap.add_argument('--avi',type=Path);ap.add_argument('--screenshot',type=Path)
    ap.add_argument('--target-lab',action='store_true',help='Optional synthetic special-target test layout')
    ap.add_argument('--no-enemies',action='store_true',help='Retain V02 map-only tests')
    ap.add_argument('--difficulty',type=int,choices=range(8),default=0)
    ap.add_argument('--wave',type=int,choices=range(292),help='Diagnostic start at zero-based ROM wave record')
    ap.add_argument('--boss-lab',action='store_true',help='Trigger boss approach immediately')
    ap.add_argument('--larios-lab',action='store_true',help='Start Larios encounter immediately')
    ap.add_argument('--immediate',action='store_true',help='Skip START flash for map parity tests')
    ap.add_argument("--lives",type=int,choices=(2,3,4,5),default=3)
    ap.add_argument("--extend",type=int,choices=range(8),default=0)
    ap.add_argument("--attract",action="store_true",help="Run arcade cabinet screens in headless mode too")
    ap.add_argument('--mute',action='store_true',help='Start with speaker muted; recording remains audible')
    ap.add_argument('--no-audio',action='store_true',help='Disable sound synthesis and keep video-only AVI')
    ap.add_argument('--wav',type=Path,help='Record generated mono PCM separately')
    ap.add_argument('--audio-trace',type=Path,help='Log dispatched sound commands and acceptance')
    args=ap.parse_args()
    if args.no_audio and (args.wav or args.audio_trace):ap.error('--no-audio conflicts with audio recording')
    if not all((args.assets/n).is_file() for n in ('graphics.npz','game_tables.json','sound_data.json')):ap.error(f'Missing decoded assets in {args.assets}. See README.md.')
    assets=Assets(args.assets)
    def factory(number,cycle):
        g=Game(assets,args.seed,args.area,cycle,args.target_lab,not args.no_enemies,args.difficulty)
        g.player_number=number;g.initial_lives=args.lives;g.extend_setting=args.extend;g.reset();return g
    diagnostic=bool(args.immediate or args.boss_lab or args.larios_lab or args.wave is not None or args.target_lab or args.cycle is not None or args.area!=1 or args.no_enemies)
    from cabinet import Cabinet
    cabinet=Cabinet(factory) if (not diagnostic and (args.headless is None or args.attract)) else None
    g=cabinet.g if cabinet else factory(1,args.cycle)
    r=Renderer(assets)
    if not cabinet:g.start()
    if args.immediate or args.boss_lab or args.larios_lab or args.wave is not None:g.active=True;g.start_timer=0
    if args.wave is not None:g.enemies.index=args.wave
    if args.boss_lab:g.ground.boss_requested=True
    if args.larios_lab:g.larios.start()
    from audio_runtime import AudioRuntime, Playback, RATE, MUSIC
    audio=AudioRuntime(args.assets,args.audio_trace,args.wav) if not args.no_audio and (args.headless is None or args.avi or args.wav or args.audio_trace) else None
    playback=None;pending_audio=[]
    avi=Avi(args.avi,audio_rate=RATE if audio else None) if args.avi else None
    def advance(controls=()):
        nonlocal g
        old_mode=cabinet.mode if cabinet else 'play';old_game=g
        if cabinet:cabinet.tick(*controls);g=cabinet.g
        else:g.tick(*controls)
        if not audio:return None
        commands=pending_audio[:];pending_audio.clear()
        # Use the V06d interrupt-equivalent last_sound, not a second game tick.
        ran_game=old_mode in ('play','demo') or (old_mode=='demo_intro' and cabinet.mode=='demo')
        if ran_game and old_game.last_sound>=0:
            cmd=old_game.last_sound
            if old_mode not in ('demo','demo_intro') or cmd not in MUSIC:commands.append(cmd)
        if cabinet:
            commands.extend(cabinet.audio_events);cabinet.audio_events.clear()
        pcm=audio.advance(commands)
        if playback:playback.push(pcm)
        return pcm
    tf=args.trace.open('w',newline='') if args.trace else None; writer=csv.DictWriter(tf,fieldnames=list(g.state())) if tf else None
    if writer:writer.writeheader()
    def capture(pcm=None):
        state=g.state()
        if cabinet:state["frame"]=cabinet.frame
        if writer:writer.writerow(state)
        image=cabinet.render(r,tuple(visible)) if cabinet else r.render(g,tuple(visible))
        if avi:avi.add(image,pcm)
        return image
    visible=[True]*3
    try:
        if args.headless is not None:
            for _ in range(args.headless):
                pcm=advance();img=capture(pcm)
            img=cabinet.render(r,tuple(visible)) if cabinet else r.render(g)
            if args.screenshot:
                from PIL import Image
                Image.fromarray(img).save(args.screenshot)
            print(json.dumps(g.state(),indent=2));return
        import pygame
        if audio:pygame.mixer.pre_init(RATE,-16,1,512,allowedchanges=0)
        pygame.init()
        if audio:
            if pygame.mixer.get_init()==(RATE,-16,1):playback=Playback(pygame,args.mute)
            else:print('Audio device unavailable or incompatible; continuing with silent display (recording still works).')
        screen=pygame.display.set_mode((W*args.scale,H*args.scale),pygame.RESIZABLE)
        deadline=time.perf_counter(); running=True;paused=False;fullscreen=False;last=None;credits=0
        pygame.display.set_caption('Star Force | V07 native sound')
        while running:
            step=False
            for e in pygame.event.get():
                if e.type==pygame.QUIT:running=False
                if e.type==pygame.KEYDOWN:
                    if e.key==pygame.K_ESCAPE:running=False
                    elif e.key==pygame.K_F3:
                        if cabinet:cabinet=Cabinet(factory);g=cabinet.g
                        else:g.start()
                        credits=0;pending_audio.clear()
                        if audio:audio.reset()
                        if playback:playback.reset()
                    elif e.key==pygame.K_F4:
                        if playback:playback.toggle()
                    elif e.key==pygame.K_F5:
                        paused=not paused
                        if playback:playback.pause(paused)
                    elif e.key==pygame.K_F6:step=True
                    elif e.key==pygame.K_F12 and last is not None:pygame.image.save(last,'starforce.png')
                    elif e.key==pygame.K_F11:fullscreen=not fullscreen;screen=pygame.display.set_mode((0,0) if fullscreen else (W*args.scale,H*args.scale),pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE)
                    elif e.key in (pygame.K_F7,pygame.K_F8,pygame.K_F9):i=e.key-pygame.K_F7;visible[i]=not visible[i]
                    elif e.key==pygame.K_5:
                        if cabinet:cabinet.coin()
                        else:credits+=1;pending_audio.append(0x11)
                    elif e.key in (pygame.K_1,pygame.K_2):
                        if cabinet:cabinet.start(1 if e.key==pygame.K_1 else 2);g=cabinet.g
                        elif e.key==pygame.K_1 and credits:credits-=1;g.start()
            k=pygame.key.get_pressed()
            if not paused or step:
                controls=(k[pygame.K_LEFT],k[pygame.K_RIGHT],k[pygame.K_UP],k[pygame.K_DOWN],k[pygame.K_SPACE] or k[pygame.K_LCTRL])
                pcm=advance(controls);img=capture(pcm)
            else:img=cabinet.render(r,tuple(visible)) if cabinet else r.render(g,tuple(visible))
            last=pygame.image.frombuffer(img.tobytes(),(W,H),'RGB'); sw,sh=screen.get_size();factor=min(sw/W,sh/H);size=(int(W*factor),int(H*factor));screen.fill((0,0,0));screen.blit(pygame.transform.scale(last,size),((sw-size[0])//2,(sh-size[1])//2));pygame.display.flip()
            deadline+=1/FPS
            now=time.perf_counter()
            if deadline>now:time.sleep(deadline-now)
            elif now-deadline>0.1:deadline=now
        pygame.quit()
    finally:
        if avi:avi.close()
        if tf:tf.close()
        if audio:audio.close()

if __name__=='__main__':main()
