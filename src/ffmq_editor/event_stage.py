"""The map during an event: where everyone stands, how they walk, and what is said."""
import numpy as np
from PySide6.QtCore import Qt,QRectF,QPointF,Signal,QElapsedTimer,QTimer
from PySide6.QtGui import QPainter,QPen,QColor,QPixmap,QPolygonF
from PySide6.QtWidgets import QWidget
from .render import qimage
from .ui_kit import ACCENT,COLORS
from .dialogue_preview import message_image,message_pages,BOX_WIDTH

HERO=0x049A20   # The hero's sprites come before those of the companions.

class Stage(QWidget):
    clicked=Signal(int,int)
    hovered=Signal(str)
    def __init__(self,window):
        super().__init__();self.window=window;self.setMinimumSize(320,220);self.setMouseTracking(True)
        self.state=None;self.path=None;self.picking='';self.page=0;self.zoom=2.0;self.center=QPointF(0,0);self.back=QPixmap();self.back_key=None
        self.sprites={};self.pages=[];self.press=None;self.moving=None;self.clock=QElapsedTimer();self.timer=QTimer(self);self.timer.setInterval(16);self.timer.timeout.connect(self.tick)
    # ---- pictures ----
    def forget(self):self.back_key=None;self.sprites.clear()
    def background(self,area):
        p=self.window.project;key=(id(p),area,frozenset(self.state.flags))
        if key!=self.back_key:
            image=self.window.renderer.area(p,area,set(self.state.flags),sprites=p.rom.areas[area].layout_id==0)[0]
            self.back=QPixmap.fromImage(qimage(image));self.back_key=key
        return self.back
    def sprite(self,area,obj,direction):
        key=(area,bytes(obj[4:7]),obj[2]&192,direction)
        if key not in self.sprites:
            raw=bytearray(obj);raw[2]=(raw[2]&192)|1;raw[3]=direction<<6|1;pixels=np.zeros((48,48,4),dtype=np.uint8)
            self.window.renderer.sprites.draw(pixels,area,self.state.flags,True,objects=[bytes(raw)]);self.sprites[key]=QPixmap.fromImage(qimage(pixels))
        return self.sprites[key]
    def hero(self,direction):
        if ('hero',direction) not in self.sprites:
            sprites=self.window.renderer.sprites;colors=sprites.colors([0])[0];pixels=np.zeros((16,16,4),dtype=np.uint8);pose={0:3,1:1,2:0,3:1}[direction]
            for q in range(4):
                tile=sprites.tile(HERO+(pose*4+q)*24);y,x=q//2*8,q%2*8;pixels[y:y+8,x:x+8,:3]=colors[tile];pixels[y:y+8,x:x+8,3]=np.where(tile>0,255,0)
            if direction==1:pixels=pixels[:,::-1]
            self.sprites['hero',direction]=QPixmap.fromImage(qimage(pixels.copy()))
        return self.sprites['hero',direction]
    # ---- what is shown ----
    def show_state(self,state,before=None,mover=None,page=0):
        """state: how it is after the step. before and mover: who walked, from where."""
        old=self.state.area if self.state else None;self.state=state;self.path=None;self.moving=None
        if before is not None and mover is not None:
            a=before.hero if mover=='hero' else before.people.get(mover);b=state.hero if mover=='hero' else state.people.get(mover)
            if a and b:self.path=(a,b)
        if state.area is None:self.pages=[]
        else:
            self.background(state.area);self.set_text(state.text,page)
            if old!=state.area:self.zoom=2.0
            self.look(state,mover,old!=state.area)
        self.update()
    def set_text(self,text,page=0):
        self.pages=message_pages(self.window.project.base_rom,text) if text else [];self.page=max(0,min(page,len(self.pages)-1));self.update()
    def look(self,state,mover,jump):
        who=state.hero if mover=='hero' else state.people.get(mover) if mover is not None else None
        if who is None:who=state.people.get(state.speaker) if type(state.speaker) is int else state.hero
        if who is None:who=state.hero or next((a for a in state.people.values() if a[3]),None)
        if who is None:
            if jump:self.center=QPointF(self.back.width()/2,self.back.height()/2)
            return
        point=QPointF(who[0]*16+8,who[1]*16+8);inside=self.view().adjusted(40,40,-40,-40)
        if jump or not inside.contains(point) or self.path and not inside.contains(QPointF(self.path[0][0]*16+8,self.path[0][1]*16+8)):self.center=point
    def view(self):
        """The part of the map that fits, in map pixels."""
        w,h=self.width()/self.zoom,self.height()/self.zoom;bw,bh=self.back.width(),self.back.height()
        x=(bw-w)/2 if w>=bw else min(max(self.center.x()-w/2,0),bw-w);y=(bh-h)/2 if h>=bh else min(max(self.center.y()-h/2,0),bh-h)
        return QRectF(x,y,w,h)
    # ---- playing ----
    def animate(self,before,after,mover,done):
        self.show_state(after,before,mover);a,b=self.path or (None,None)
        tiles=abs(a[0]-b[0])+abs(a[1]-b[1]) if a else 0
        self.moving=(mover,a,b,max(1,tiles*130));self.done=done;self.clock.start();self.timer.start()
    def stop(self):self.timer.stop();self.moving=None;self.update()
    def tick(self):
        if self.moving is None:self.timer.stop();return
        if self.clock.elapsed()>=self.moving[3]:self.timer.stop();self.moving=None;self.update();self.done();return
        self.update()
    # ---- drawing ----
    def paintEvent(self,event):
        p=QPainter(self);p.fillRect(self.rect(),QColor(COLORS['field']));s=self.state
        if s is None or s.area is None:
            p.setPen(QColor(COLORS['text_dim']));p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,'Where this happens is not known.\nChoose a map above.');p.end();return
        v=self.view();p.scale(self.zoom,self.zoom);p.translate(-v.x(),-v.y());p.drawPixmap(0,0,self.background(s.area))
        objects=self.window.project.objects(s.area);people=[(at,i) for i,at in s.people.items() if at[3] and i<len(objects)]
        if s.hero:people.append(((*s.hero,True),'hero'))
        if self.path:
            a,b=(QPointF(q[0]*16+8,q[1]*16+8) for q in self.path);p.setPen(QPen(QColor(ACCENT),2));p.drawLine(a,b);p.setBrush(QColor(ACCENT));p.drawEllipse(a,3,3)
            if a!=b:
                d=(b-a)/max(1,(b-a).manhattanLength());n=QPointF(-d.y(),d.x());p.setPen(Qt.PenStyle.NoPen);p.drawPolygon(QPolygonF([b,b-d*7+n*5,b-d*7-n*5]))
            p.setBrush(Qt.BrushStyle.NoBrush)
        for at,who in sorted(people,key=lambda q:q[0][1]):
            x,y,direction=at[:3]
            if self.moving and self.moving[0]==who and self.moving[1]:
                t=min(1,self.clock.elapsed()/self.moving[3]);a,b=self.moving[1:3];x=a[0]+(b[0]-a[0])*t;y=a[1]+(b[1]-a[1])*t
            if who=='hero':p.drawPixmap(QPointF(x*16,y*16-8 if s.area else y*16),self.hero(direction))
            elif self.window.project.rom.areas[s.area].layout_id:p.drawPixmap(QPointF(x*16-16,y*16-16),self.sprite(s.area,objects[who],direction))
        if self.path and not self.moving:p.setPen(QPen(QColor(ACCENT),1));p.drawRect(QRectF(self.path[1][0]*16+.5,self.path[1][1]*16+.5,15,15))
        p.resetTransform()
        if self.pages:
            image=message_image(self.window.project.base_rom,self.pages[self.page]);scale=max(1,min(self.width()//(BOX_WIDTH+24),2));w,h=image.width()*scale,image.height()*scale;x=(self.width()-w)//2
            speaker=s.hero if s.speaker=='hero' else s.people.get(s.speaker) if s.speaker is not None else None
            low=speaker is not None and (speaker[1]*16+8-v.y())*self.zoom>self.height()/2
            y=8 if low else self.height()-h-8;p.drawPixmap(x,y,QPixmap.fromImage(image.scaled(w,h)));self.box=QRectF(x,y,w,h)
            if len(self.pages)>1:
                count=f'Page {self.page+1} of {len(self.pages)}';f=p.fontMetrics();r=QRectF(x+w-f.horizontalAdvance(count)-12,y+h if low else y-f.height()-4,f.horizontalAdvance(count)+12,f.height()+4)
                p.fillRect(r,QColor(0,0,0,170));p.setPen(QColor('#ffffff'));p.drawText(r,Qt.AlignmentFlag.AlignCenter,count)
        else:self.box=QRectF()
        if self.picking:
            p.setPen(QColor(COLORS['text']));r=QRectF(8,8,self.width()-16,22);f=p.fontMetrics().horizontalAdvance(self.picking)+16;r.setWidth(f)
            if self.box.intersects(r):r.moveBottom(self.height()-8)
            p.fillRect(r,QColor(0,0,0,170));p.drawText(r,Qt.AlignmentFlag.AlignCenter,self.picking)
        p.end()
    # ---- mouse: click a tile, click the message for its next page, drag to look around, wheel to zoom ----
    def tile(self,position):
        v=self.view();x=int((position.x()/self.zoom+v.x())//16);y=int((position.y()/self.zoom+v.y())//16)
        return (x,y) if 0<=x<self.back.width()//16 and 0<=y<self.back.height()//16 else None
    def mousePressEvent(self,event):
        if self.state is not None and self.state.area is not None and event.button() in (Qt.MouseButton.LeftButton,Qt.MouseButton.MiddleButton):self.press=(event.position(),self.view().center(),False)
    def mouseMoveEvent(self,event):
        if self.press:
            start,center,dragged=self.press;d=event.position()-start
            if dragged or d.manhattanLength()>6:self.press=(start,center,True);self.center=center-d/self.zoom;self.update()
        elif self.state is not None and self.state.area is not None:
            tile=self.tile(event.position());self.setToolTip('')
            if tile:self.hovered.emit(f'{tile[0]}, {tile[1]}')
    def mouseReleaseEvent(self,event):
        if not self.press:return
        dragged=self.press[2];self.press=None
        if dragged or event.button()!=Qt.MouseButton.LeftButton:return
        if self.pages and self.box.contains(event.position()):self.page=(self.page+1)%len(self.pages);self.update();return
        tile=self.tile(event.position())
        if tile:self.clicked.emit(*tile)
    def wheelEvent(self,event):
        if self.back.isNull():return
        before=event.position()/self.zoom+self.view().topLeft();self.zoom=max(1.0,min(4.0,self.zoom*(1.25 if event.angleDelta().y()>0 else .8)))
        self.center=before-event.position()/self.zoom+QPointF(self.width()/self.zoom/2,self.height()/self.zoom/2);self.update();event.accept()
