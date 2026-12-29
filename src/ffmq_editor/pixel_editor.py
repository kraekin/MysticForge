"""The 8×8 drawing field of the battle enemy window."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter,QColor,QPen
from PySide6.QtWidgets import QWidget

class PixelCanvas(QWidget):
    CELL=36
    def __init__(self,editor):
        super().__init__();self.editor=editor;self.draft=None;self.last=None;self.on_paint=None;self.setFixedSize(289,289);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    def _notify(self):
        if self.on_paint is not None and self.draft is not None:self.on_paint(self.draft)
    def paintEvent(self,event):
        p=QPainter(self);data=self.draft if self.draft is not None else self.editor.pixels
        for y in range(8):
            for x in range(8):
                v=int(data[y,x]);c=self.editor.colors[v] if v else ((78,86,97) if (x+y)%2 else (45,52,64))
                p.fillRect(x*36,y*36,36,36,QColor(*c))
        p.setPen(QPen(QColor('#18212c'),1))
        for i in range(9):p.drawLine(i*36,0,i*36,288);p.drawLine(0,i*36,288,i*36)
    def cell(self,event):
        x,y=int(event.position().x())//36,int(event.position().y())//36
        return (x,y) if 0<=x<8 and 0<=y<8 else None
    def mousePressEvent(self,event):
        point=self.cell(event)
        if point is None or self.editor.resource is None:return
        x,y=point;mode=self.editor.tool.currentText()
        if event.button()==Qt.MouseButton.RightButton or mode=='Pick colour':self.editor.choose_color(int(self.editor.pixels[y,x]));return
        if event.button()!=Qt.MouseButton.LeftButton:return
        self.setFocus();self.draft=self.editor.pixels.copy();self.last=point
        color=0 if mode=='Eraser' else self.editor.color
        if mode=='Fill':
            old=int(self.draft[y,x]);pending=[point];visited=set()
            while pending:
                x,y=pending.pop()
                if (x,y) in visited or not 0<=x<8 or not 0<=y<8 or self.draft[y,x]!=old:continue
                visited.add((x,y));self.draft[y,x]=color;pending.extend(((x-1,y),(x+1,y),(x,y-1),(x,y+1)))
            self._notify();self.finish('Fill graphic pixels');return
        self.draft[y,x]=color;self.update();self._notify()
    def draw_to(self,point):
        if self.draft is None or point is None:return
        x,y=self.last;tx,ty=point;n=max(abs(tx-x),abs(ty-y),1);color=0 if self.editor.tool.currentText()=='Eraser' else self.editor.color
        for i in range(n+1):self.draft[round(y+(ty-y)*i/n),round(x+(tx-x)*i/n)]=color
        self.last=point;self.update();self._notify()
    def mouseMoveEvent(self,event):self.draw_to(self.cell(event))
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.draft is not None:self.draw_to(self.cell(event));self.finish('Paint graphic pixels')
    def finish(self,label):
        data=self.draft;self.draft=None;self.last=None
        if data is not None:self.editor.commit(data,label)
        self.update()
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:self.cancel()
        else:super().keyPressEvent(event)
    def cancel(self):
        self.draft=None;self.last=None
        if self.on_paint is not None:self.on_paint(self.editor.pixels)
        self.update()
