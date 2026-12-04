"""Cabinet-level lifecycle. Original controls, attract waves, scores and timers.
The high-score presentation and interrupt timing are still development approximations.
"""
from dataclasses import dataclass
import numpy as np

@dataclass
class Record:
    score:int
    name:str
    area:int

class Cabinet:
    def __init__(self, factory):
        self.factory=factory;self.g=factory(1,None);self.frame=0;self.cycle=0;self.credits=0
        raw=self.g.assets.tables['initial_hiscore']
        self.records=[Record(int(raw[i:i+2].hex())*100,chr(raw[i+2])+'.'+chr(raw[i+3]),raw[i+3]&7) for i in range(0,40,4)]
        self.hiscore=self.records[0].score;self.players=[];self.current=0;self.pending=[]
        self.demo_score_backdrop=False;self.audio_events=[]
        self.mode='title';self.timer=149;self.phase_frame=0;self.demo_index=0;self.demo_duration=1;self.demo_input=0
        self.entry=None;self.entry_pos=0;self.entry_char=65;self.move_delay=0;self.fire_delay=0
    def phase(self,mode,timer=0):
        self.mode=mode;self.timer=timer;self.phase_frame=0
        if mode!='scores':self.demo_score_backdrop=False
        if mode=='title':self.audio_events.append(0)
        if mode=='entry_done':self.audio_events.append(0)
    def coin(self):
        self.credits=min(99,self.credits+1);self.audio_events.append(0x11)
        if self.mode in ('title','insert','demo_intro','demo','scores'):self.phase('ready')
    def start(self,count):
        if self.credits<count or self.mode in ('play','over'):return False
        self.credits-=count;self.players=[self.factory(i+1,None) for i in range(count)];self.current=0;self.g=self.players[0];self.g.start_requested=True;self.g.hiscore=self.hiscore;self.phase('play');return True
    def start_demo(self,staged=False):
        self.g=self.factory(1,self.cycle);self.g.demo=True;self.g.start_requested=True;self.g.start_timer=0;self.g.active=True;self.g.lives=1;self.g.hiscore=self.hiscore
        self.demo_index=0;self.demo_duration=1;self.demo_input=0;self.phase('demo_intro' if staged else 'demo')
    def next_player(self):
        if len(self.players)==2 and not self.players[1-self.current].game_over:
            self.current=1-self.current;self.g=self.players[self.current];self.g.start_requested=True;self.g.hiscore=self.hiscore
            # Original switch clears wave state except initialization; returning player redraw then imposes 180-update delay.
            e=self.g.enemies
            if e.index or e.wave is not None:e.wave=None;e.restart_delay=180
            self.phase('play');return
        if not self.g.game_over:return
        self.pending=list(self.players);self.next_entry()
    def next_entry(self):
        while self.pending:
            p=self.pending.pop(0)
            i=next((i for i,r in enumerate(self.records) if p.score>=r.score),None)
            if i is None:continue
            self.g=p;self.entry=Record(p.score,'A  ',p.area);self.records.insert(i,self.entry);self.records.pop();self.entry_pos=0;self.entry_char=65;self.move_delay=self.fire_delay=0;self.phase('entry',46*60);self.audio_events.append(0x0e if i==0 else 0x0f);return
        self.entry=None;self.phase('ready' if self.credits else 'scores',240)
    def tick(self,left=False,right=False,up=False,down=False,fire=False):
        self.frame+=1;self.phase_frame+=1
        # The original title clear, sprite transfer and map initialization span
        # several video refreshes. Start the game loop only on the seventh.
        if self.mode=='demo_intro':
            if self.phase_frame<7:return
            self.phase('demo');self.phase_frame=1
        if self.mode=='play':
            deaths=self.g.deaths;lives=self.g.lives
            self.g.tick(left,right,up,down,fire);self.hiscore=max(self.hiscore,self.g.score);self.g.hiscore=self.hiscore
            if self.g.game_over:self.phase('over',180)
            elif self.g.lives<lives and len(self.players)==2:self.next_player()
        elif self.mode=='over':
            self.timer-=1
            if not self.timer:self.next_player()
        elif self.mode=='demo':
            b=self.demo_input;self.g.tick(bool(b&2),bool(b&1),bool(b&4),bool(b&8),bool(b&16))
            self.demo_duration-=1
            if not self.demo_duration:
                t=self.g.assets.tables['attract_controls'];i=self.demo_index
                if t[i:i+2]==b'\0\0':i=0
                self.demo_input,self.demo_duration=t[i:i+2];self.demo_index=i+2
            if self.g.game_over:
                self.cycle=(self.cycle+1)%5;self.phase('scores',240)
                self.demo_score_backdrop=True
        elif self.mode=='entry':
            p=self.g.planes['star']
            if p.update_vert_scroll():p.draw_tile_strip()
            self.timer-=1;self.move_delay=max(0,self.move_delay-1);self.fire_delay=max(0,self.fire_delay-1)
            if not self.timer:self.next_entry();return
            if (left or right) and not self.move_delay:
                self.entry_char=64+(self.entry_char-64+(1 if right else -1))%28;self.move_delay=12
            c=' ' if self.entry_char==64 else '.' if self.entry_char==91 else chr(self.entry_char)
            self.entry.name=self.entry.name[:self.entry_pos]+c+self.entry.name[self.entry_pos+1:]
            if fire and not self.fire_delay:
                self.entry_pos+=1;self.fire_delay=30;self.entry_char=65
                if self.entry_pos==3:self.phase('entry_done',600)
                else:self.entry.name=self.entry.name[:self.entry_pos]+'A'+self.entry.name[self.entry_pos+1:]
        elif self.mode in ('title','insert','scores','entry_done'):
            if self.mode=='scores':
                # hiscore_screen calls update_vert_scroll, without updating sprites or horizontal scroll.
                for n in ('star','land','bldg') if self.demo_score_backdrop else ('star',):
                    p=self.g.planes[n]
                    if p.update_vert_scroll():p.draw_tile_strip()
            self.timer-=1
            if self.timer<=0:
                if self.mode=='title':self.phase('insert',270)
                elif self.mode=='insert':self.start_demo(staged=True)
                elif self.mode=='entry_done':self.next_entry()
                else:self.phase('title',149)
    def hud_scores(self):
        # The arcade only clears central characters during attract. Retain the
        # last game's score rows, or both zero scores at power-on.
        p1=self.players[0].score if self.players else 0
        p2=self.players[1].score if len(self.players)==2 else (0 if not self.players else None)
        return p1,self.hiscore,p2
    def render(self,r,show):
        from starforce import rgb_palette
        g=self.g
        if self.mode in ('play','over') and len(self.players)==2:g.peer_score=self.players[1-self.current].score
        if self.mode=='play':return r.render(g,show)
        if self.mode=='over':return r.render(g,show)
        if self.mode=='demo':
            # Original game rendering with blinking coin overlay (display timing provisional).
            img=r.render(g,show,hud_scores=self.hud_scores())
            if (self.phase_frame+1)//30%2==1:
                c=np.zeros((224,256),np.uint16);r.text(c,0x9290,b'INSERT COIN',4)
                m=np.rot90(c!=0,-1);img[m]=np.rot90(rgb_palette(g.palette)[c],-1)[m]
            return img
        c=np.zeros((224,256),np.uint16)
        if self.mode=='demo_intro' and self.phase_frame>=1:
            # Visible stages measured from the MAME raster: HUD only, ship,
            # then twelve complete star strips plus the start of strip thirteen.
            k=self.phase_frame
            if k>=6:return r.render(g,show,hud_scores=self.hud_scores())
            if k==5 and show[0]:
                a=r.background(g.planes['star']);c[:,64:248]=a[:,64:248]
                c[192:,48:64]=a[192:,48:64]
            if k>=2:r.sprite(c,0x90,0x30,g.x,g.y)
        elif self.mode in ('title','insert','ready','demo_intro'):
            # draw_star_force: each 8x8 block contains four 4x4 groups of 2x2 squares.
            for base,code in (() if self.mode=='demo_intro' else ((0x9084,0),(0x9184,128),(0x9284,64))):
                for gx in range(2):
                    for gy in range(2):
                        for sx in range(2):
                            for sy in range(2):
                                a=base+gx*128+gy*4+sx*64+sy*2
                                for offset in (0,1,32,33):r.text(c,a+offset,bytes([code&255]),0x11);code+=1
            r.text(c,0x927d,bytes.fromhex('f2f0f6f4faf8fefc'),5);r.text(c,0x927e,bytes.fromhex('f3f1f7f5fbf9fffd'),5)
            r.text(c,0x9319,b': 1984 TEHKAN LTD.');r.text(c,0x9239,b'TEHKAN',2);r.text(c,0x931b,b'ALL RIGHTS RESERVED')
            if self.mode=='insert':
                r.text(c,0x92d5,b'1 COIN  1 PLAY')
                if self.phase_frame//30%2==0:r.text(c,0x9290,b'INSERT COIN',4)
            if self.mode=='ready':
                r.text(c,0x92d0,b'PUSH START BUTTON',4);r.text(c,0x92b5,f'CREDIT {self.credits:02}'.encode())
        else:
            if self.mode in ('scores','entry'):
                # Keep the demo's actual tilemaps and horizontal positions behind the table.
                names=('star','land','bldg') if self.mode=='scores' and self.demo_score_backdrop else ('star',)
                for n in names:
                    if self.demo_score_backdrop and not show[('star','land','bldg').index(n)]:continue
                    a=r.background(g.planes[n]);np.copyto(c,a,where=a!=0)
            r.text(c,0x92e4 if self.mode=='entry' else 0x92a5,b'FANTASTIC SCORE/' if self.mode=='entry' else b'BEST PLAYERS',4)
            if self.mode=='entry':r.text(c,0x92e6,b'RECORD YOUR NAME',5)
            for i,rec in enumerate(self.records):
                addr=0x9348+2*i
                rank=f'{i+1}' + ('ST' if i==0 else 'ND' if i==1 else 'RD' if i==2 else 'TH')
                attr=4 if rec is self.entry and self.mode=='entry' else 0
                # display_hiscore_table: individual character RAM fields, not
                # a single formatted string. 10TH begins one column earlier.
                r.text(c,addr+(32 if i==9 else 0),rank.encode(),attr)
                score_addr=0x92e8+2*i
                r.text(c,score_addr,f'{rec.score:8}'.encode(),attr)
                r.text(c,score_addr-0x140,rec.name.encode(),attr)
                # Large Greek area letter: four original foreground glyphs.
                # ROM writes bottom left, top left, bottom right, top right.
                area=max(1,rec.area)
                code=0x5f+4*(min(area,25)-1)
                bl=score_addr-0x1e0
                for a,tile in ((bl,code),(bl-1,code-1),(bl-0x20,code-2),(bl-0x21,code-3)):
                    r.text(c,a,bytes([tile]),attr)
                # Tens are suppressed for single digits; infinity uses two ! glyphs.
                r.text(c,bl-0x40,b'//' if area>=25 else f'{area:2}'.encode(),attr)
            if self.mode=='entry':r.text(c,0x92fd,f'TIME {self.timer//60:02}'.encode(),4)
            # display_hiscore_table ends by drawing this copyright line.
            r.text(c,0x931d,b':\x001984\x00TEHKAN LTD.',0)
            r.text(c,0x923d,b'TEHKAN',2)
        r.score_hud(c,*self.hud_scores())
        c[:,248:]=0
        return np.ascontiguousarray(np.rot90(rgb_palette(g.palette)[c],-1))
