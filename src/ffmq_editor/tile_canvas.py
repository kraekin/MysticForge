"""Drawing straight on whole tiles, which the game puts together from 8x8 pieces."""
import numpy as np
from PySide6.QtCore import QRect,Qt
from PySide6.QtGui import QColor,QPainter,QPen,QPixmap
from PySide6.QtWidgets import QWidget
from .render import qimage

CHECKER=((44,49,57),(54,60,69));FRAME='#ffc96b'

class Sheet:
    """A rectangle of pieces: which piece is where, mirrored or not, and with which colours."""
    def __init__(self,slots,flips,palettes):self.slots,self.flips,self.palettes=np.asarray(slots),np.asarray(flips),np.asarray(palettes);self.rows,self.columns=self.slots.shape
    def part(self,rows,columns):return Sheet(self.slots[rows,columns],self.flips[rows,columns],self.palettes[rows,columns])
    def numbers(self,pieces):
        """The colour number of every pixel."""
        a=pieces[self.slots];a=np.where(self.flips[:,:,None,None],a[:,:,:,::-1],a);return a.transpose(0,2,1,3).reshape(self.rows*8,self.columns*8)
    def spread(self,values):return np.repeat(np.repeat(values,8,0),8,1)
    def rgba(self,pieces,colors):
        n=self.numbers(pieces);out=np.empty((*n.shape,4),dtype=np.uint8);out[:,:,:3]=colors[self.spread(self.palettes),n];out[:,:,3]=np.where(n==0,0,255);return out
    def cut(self,picture):
        """The pieces of a picture of this size, turned the way they are stored."""
        for r in range(self.rows):
            for c in range(self.columns):
                a=picture[r*8:r*8+8,c*8:c*8+8];yield int(self.slots[r,c]),(a[:,::-1] if self.flips[r,c] else a).copy()

def tile_sheet(tiles,graphics,bits,defaults):
    """The pieces of a rectangle of 16x16 tiles."""
    tiles=np.repeat(np.repeat(np.asarray(tiles),2,0),2,1);r,c=np.indices(tiles.shape);quarter=r%2*2+c%2;slots=graphics[tiles,quarter];b=bits[tiles].astype(int)
    return Sheet(slots,(b>>quarter)&1!=0,np.where(b&128,(b>>4)&7,defaults[slots]))

class TileCanvas(QWidget):
    """The editor decides what is shown and what a click selects; this draws and paints."""
    LARGEST=32
    def __init__(self,editor):
        super().__init__();self.editor=editor;self.sheet=None;self.pieces=None;self.colors=None;self.resources=None;self.frame=None;self.tiled=True;self.lines=True
        self.draft=None;self.last=None;self.color=0;self.grid=(None,None);self.allowed=None;self.setMinimumSize(340,340);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    def show_sheet(self,sheet,pieces,colors,resources,frame,tiled):
        self.sheet,self.pieces,self.colors,self.resources,self.frame,self.tiled=sheet,pieces,colors,resources,frame,tiled;self.update()
    def place(self):
        """Left, top and size of one pixel on screen."""
        w,h=self.sheet.columns*8,self.sheet.rows*8;zoom=max(1,min((self.width()-8)//w,(self.height()-8)//h,self.LARGEST));return (self.width()-w*zoom)//2,(self.height()-h*zoom)//2,zoom
    def picture(self):
        a=self.sheet.rgba(self.pieces if self.draft is None else self.draft,self.colors);yy,xx=np.indices(a.shape[:2]);empty=a[:,:,3]==0
        a[empty,:3]=np.array(CHECKER,dtype=np.uint8)[(xx+yy)[empty]%2];a[:,:,3]=255;return a
    def paintEvent(self,event):
        if self.sheet is None:return
        p=QPainter(self);left,top,zoom=self.place();w,h=self.sheet.columns*8,self.sheet.rows*8;p.drawImage(QRect(left,top,w*zoom,h*zoom),qimage(self.picture()))
        if self.lines:p.drawPixmap(left,top,self.grid_picture(w,h,zoom))
        if self.frame:
            r,c,rows,columns=self.frame;p.setPen(QPen(QColor(FRAME),2));p.drawRect(QRect(left+c*8*zoom-1,top+r*8*zoom-1,columns*8*zoom+2,rows*8*zoom+2))
    def grid_picture(self,w,h,zoom):
        """The lines take longer to draw than the art, so they are drawn once and kept."""
        scale=self.devicePixelRatioF();key=(w,h,zoom,self.tiled,scale)
        if self.grid[0]!=key:
            grid=QPixmap(round((w*zoom+1)*scale),round((h*zoom+1)*scale));grid.setDevicePixelRatio(scale);grid.fill(Qt.GlobalColor.transparent);p=QPainter(grid)
            for step,alpha in ((1,60),(8,150),(16,255)):
                if step*zoom<12 or step==16 and not self.tiled:continue
                p.setPen(QPen(QColor(120,128,140,alpha),1))
                for x in range(0,w+1,step):p.drawLine(x*zoom,0,x*zoom,h*zoom)
                for y in range(0,h+1,step):p.drawLine(0,y*zoom,w*zoom,y*zoom)
            p.end();self.grid=(key,grid)
        return self.grid[1]
    def pixel(self,event):
        if self.sheet is None:return None
        left,top,zoom=self.place();x,y=int(event.position().x()-left)//zoom,int(event.position().y()-top)//zoom;return (x,y) if 0<=x<self.sheet.columns*8 and 0<=y<self.sheet.rows*8 else None

    # Painting
    def mousePressEvent(self,event):
        point=self.pixel(event);button=event.button()
        if point is None or button not in (Qt.MouseButton.LeftButton,Qt.MouseButton.RightButton):return
        if self.draft is not None and button==Qt.MouseButton.RightButton:return   # Still drawing with the left button.
        self.setFocus();self.cancel();x,y=point;r,c=y//8,x//8;number=int(self.sheet.numbers(self.pieces)[y,x]);mode=self.editor.mode();same=self.editor.pick(r,c)
        if mode is None:return
        if button==Qt.MouseButton.RightButton or mode=='Pick':self.editor.choose_color(number);return
        if self.resources[self.sheet.slots[r,c]]<0:self.editor.say('This map does not load the piece, so there is nothing to draw on.');return
        if not same and mode!='Eraser':self.editor.say('This quarter has other colours. They are shown now: choose one and draw.');return
        self.color=0 if mode=='Eraser' else self.editor.color;self.draft=self.pieces.copy();mine=self.colors[self.sheet.palettes[r,c]]
        self.allowed=(self.resources[self.sheet.slots]>=0)&(np.all(self.colors[self.sheet.palettes]==mine,axis=(2,3)) if mode!='Eraser' else True)
        if mode=='Fill':
            for point in self.area(x,y,number):self.dot(*point)
            self.finish('Fill on tile');return
        self.last=point;self.dot(x,y);self.update()
    def area(self,x,y,number):
        """The pixels of one colour that touch each other, inside the tile that was clicked."""
        shown=self.sheet.numbers(self.pieces);left,top=x//16*16,y//16*16;pending=[(x,y)];found=set()
        while pending:
            x,y=pending.pop()
            if (x,y) in found or not (left<=x<min(left+16,shown.shape[1]) and top<=y<min(top+16,shown.shape[0])) or shown[y,x]!=number or not self.allowed[y//8,x//8]:continue
            found.add((x,y));pending.extend(((x-1,y),(x+1,y),(x,y-1),(x,y+1)))
        return found
    def dot(self,x,y):
        r,c=y//8,x//8
        # A map can load the same piece under two numbers.
        if self.allowed[r,c]:self.draft[self.resources==self.resources[self.sheet.slots[r,c]],y%8,7-x%8 if self.sheet.flips[r,c] else x%8]=self.color
    def draw_to(self,point):
        if self.draft is None or point is None:return
        (x,y),(tx,ty)=self.last,point;n=max(abs(tx-x),abs(ty-y),1)
        for i in range(n+1):self.dot(round(x+(tx-x)*i/n),round(y+(ty-y)*i/n))
        self.last=point;self.update()
    def mouseMoveEvent(self,event):self.draw_to(self.pixel(event))
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.draft is not None:self.draw_to(self.pixel(event));self.finish('Draw on tile')
    def finish(self,label):
        draft=self.draft;self.draft=None;self.last=None;changed=np.flatnonzero(np.any(draft!=self.pieces,axis=(1,2)));self.editor.commit_pieces({int(self.resources[s]):draft[s] for s in changed},label);self.update()
    def cancel(self):self.draft=None;self.last=None;self.update()
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape and self.draft is not None:self.cancel()
        else:super().keyPressEvent(event)
