"""Draw the large enemies of the battles, one 8x8 tile at a time or as a PNG."""
import re
import numpy as np
from PySide6.QtCore import Qt,QSize,Signal
from PySide6.QtGui import QAction,QColor,QIcon,QImage,QKeySequence,QPainter,QPen,QPixmap
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QLineEdit,QComboBox,QPushButton,QCheckBox,QListWidget,QListWidgetItem,QSplitter,QScrollArea,QFileDialog,QMessageBox)
from .battle_art import ENEMIES,TILE,read,colors,indices,picture
from .database import name
from .pixel_editor import PixelCanvas
from .pixels import encode_3bpp
from .render import decode_3bpp,qimage
from .ui_kit import COLORS,L,M,XL,set_margins

THUMB=48;TILE_COLUMNS=16;BACKGROUND='#4e5661'

class EnemyPicture(QWidget):
    """The enemy at the largest whole zoom that fits. A click picks a tile."""
    clicked=Signal(int)
    def __init__(self):
        super().__init__();self.image=None;self.columns=self.rows=1;self.cells=();self.selected=None;self.lines=True;self.setMinimumSize(300,300);self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    def show_picture(self,rgba,columns,cells,selected):
        self.image=qimage(rgba);self.columns=columns;self.rows=rgba.shape[0]//8;self.cells=cells;self.selected=selected
        self.setMinimumSize(max(300,self.image.width()),max(300,self.image.height()));self.update()
    def place(self):
        """Left, top and size of one 8x8 cell on screen."""
        zoom=max(1,min(self.width()//(self.columns*8),self.height()//(self.rows*8),12));return (self.width()-self.columns*8*zoom)//2,(self.height()-self.rows*8*zoom)//2,zoom*8
    def paintEvent(self,event):
        p=QPainter(self);p.fillRect(self.rect(),QColor(BACKGROUND))
        if self.image is None:return
        left,top,size=self.place();width,height=self.columns*size,self.rows*size
        p.drawImage(self.rect().adjusted(left,top,left+width-self.width(),top+height-self.height()),self.image)
        if self.lines:
            p.setPen(QPen(QColor(255,255,255,40),1))
            for x in range(self.columns+1):p.drawLine(left+x*size,top,left+x*size,top+height)
            for y in range(self.rows+1):p.drawLine(left,top+y*size,left+width,top+y*size)
        if self.selected is not None:
            p.setPen(QPen(QColor('#ffc96b'),2));p.drawRect(left+self.selected%self.columns*size,top+self.selected//self.columns*size,size,size)
    def mousePressEvent(self,event):
        left,top,size=self.place();x,y=int(event.position().x()-left)//size,int(event.position().y()-top)//size;cell=y*self.columns+x
        if 0<=x<self.columns and 0<=y<self.rows and cell in self.cells:self.clicked.emit(cell)

class BattleEnemyWindow(QMainWindow):
    def __init__(self,w):
        super().__init__(w);self.w=w;self.loading=False;self.resource=None;self.color=1;self.clipboard=None;self.pixels=np.zeros((8,8),dtype=np.uint8);self.colors=[(0,0,0)]*8
        base=w.project.base_rom.data;self.enemies=[read(base,i) for i in range(ENEMIES)];self.drawn={};self.cells={};self.columns=self.rows=1
        self.setWindowTitle('Battle enemy graphics');self.setMinimumSize(980,690);self.resize(1360,800)
        root=QWidget();self.setCentralWidget(root);box=set_margins(QVBoxLayout(root),XL,L)
        self.split=QSplitter();self.split.setHandleWidth(L);self.split.setChildrenCollapsible(False);box.addWidget(self.split,1)
        self.split.addWidget(self._build_list());self.split.addWidget(self._build_picture());self.split.addWidget(self._build_tile())
        for i in range(3):self.split.setStretchFactor(i,int(i==1))
        self.split.setSizes([230,744,330])
        self.feedback=QLabel('Changes apply at once and can be undone.');self.feedback.setWordWrap(True);box.addWidget(self.feedback)
        for text,key,fn in [('Undo',QKeySequence.StandardKey.Undo,self.undo),('Redo',QKeySequence.StandardKey.Redo,w.stack.redo)]:
            action=QAction(text,self);action.setShortcut(QKeySequence(key));action.triggered.connect(fn);self.addAction(action)
    def _build_list(self):
        page=QWidget();box=set_margins(QVBoxLayout(page),0,M);self.search=QLineEdit();self.search.setPlaceholderText('Find an enemy');self.search.setClearButtonEnabled(True);self.search.textChanged.connect(self.filter);box.addWidget(self.search)
        self.list=QListWidget();self.list.setIconSize(QSize(THUMB,THUMB));self.list.setMinimumWidth(200);box.addWidget(self.list,1)
        for enemy in self.enemies:item=QListWidgetItem();item.setData(Qt.ItemDataRole.UserRole,enemy.id);self.list.addItem(item)
        self.list.setCurrentRow(0);self.list.currentRowChanged.connect(self.pick_enemy);return page
    def _build_picture(self):
        page=QWidget();box=set_margins(QVBoxLayout(page),0,M);top=QHBoxLayout();box.addLayout(top);self.pose=QComboBox();self.pose.setMinimumWidth(130)
        self.pose.setToolTip('The enemy changes to the next pose as it loses health.');top.addWidget(self.pose);top.addStretch(1)
        self.lines=QCheckBox('Tile lines');self.lines.setChecked(True);top.addWidget(self.lines)
        self.view=EnemyPicture();self.view.clicked.connect(self.pick_cell);self.lines.toggled.connect(self.show_lines);area=QScrollArea();area.setWidgetResizable(True);area.setWidget(self.view);box.addWidget(area,1)
        row=QHBoxLayout();box.addLayout(row);row.addStretch(1)
        for label,fn in [('Import PNG…',self.import_png),('Export PNG…',self.export_png)]:
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
        self.pose.currentIndexChanged.connect(self.pick_pose);self.fill_poses();return page
    def _build_tile(self):
        page=QWidget();box=set_margins(QVBoxLayout(page),0,M);page.setMinimumWidth(300);tools=QHBoxLayout();box.addLayout(tools)
        self.tool=QComboBox();self.tool.addItems(['Pencil','Eraser','Fill','Pick colour']);tools.addWidget(self.tool,1)
        for label,fn in [('Undo',self.undo),('Redo',self.w.stack.redo)]:
            b=QPushButton(label);b.clicked.connect(fn);tools.addWidget(b)
        self.canvas=PixelCanvas(self);self.canvas.on_paint=self.preview;box.addWidget(self.canvas,0,Qt.AlignmentFlag.AlignHCenter)
        row=set_margins(QHBoxLayout(),0,4);box.addLayout(row);self.swatches=[]
        for i in range(8):
            b=QPushButton(str(i));b.setCheckable(True);b.setMinimumWidth(28);b.setToolTip('See-through' if i==0 else f'Colour {i}');b.clicked.connect(lambda _,i=i:self.choose_color(i));row.addWidget(b,1);self.swatches.append(b)
        note=QLabel('Right-click takes a colour from the drawing. Colour 0 is see-through.');note.setWordWrap(True);note.setStyleSheet(f"color: {COLORS['text_dim']};");box.addWidget(note)
        grid=set_margins(QGridLayout(),0,M);box.addLayout(grid);self.edit_buttons=[]
        for label,fn in [('Copy tile',self.copy),('Paste tile',self.paste),('Flip horizontally',lambda:self.commit(self.pixels[:,::-1].copy(),'Flip enemy tile horizontally')),('Flip vertically',lambda:self.commit(self.pixels[::-1,:].copy(),'Flip enemy tile vertically')),('Restore original tile',self.restore)]:
            b=QPushButton(label);b.clicked.connect(fn);n=len(self.edit_buttons);grid.addWidget(b,n//2,n%2,1,2 if n==4 else 1);self.edit_buttons.append(b)
        self.info=QLabel();self.info.setWordWrap(True);box.addWidget(self.info);box.addStretch(1);return page

    # What is shown
    @property
    def enemy(self):return self.enemies[max(self.list.currentRow(),0)]
    def data(self):
        """The ROM with the enemy drawings of this project."""
        project=self.w.project;data=bytearray(project.rom.data)
        for (kind,resource,index),value in project.edits.items():
            if kind=='battle_graphic':data[resource+index]=value
        return bytes(data)
    def filter(self,text):
        text=text.strip().casefold()
        for i in range(self.list.count()):self.list.item(i).setHidden(text not in self.list.item(i).text().casefold())
    def fill_poses(self):
        self.pose.blockSignals(True);self.pose.clear();n=len(self.enemy.poses)
        for i in range(n):self.pose.addItem(f'Pose {i+1} of {n}',i)
        self.pose.addItem('All tiles',-1);self.pose.blockSignals(False)
    def pick_enemy(self,row):
        if row>=0:self.fill_poses();self.pick_pose()
    def pick_pose(self,*_):self.canvas.cancel();self.resource=None;self.refresh()
    def pick_cell(self,cell):self.canvas.cancel();self.resource=self.cells[cell][0];self.show_tile();self.preview(self.pixels)
    def show_lines(self,on):self.view.lines=on;self.view.update()
    def refresh(self,*_):
        if self.loading:return
        self.loading=True
        try:
            self.canvas.cancel();data=self.data();enemy=self.enemy;number=self.pose.currentData()
            if number<0:self.columns=TILE_COLUMNS;self.cells=dict(enumerate(enemy.tiles.items()));self.rows=-(-len(self.cells)//TILE_COLUMNS)
            else:self.columns,self.rows,self.cells=enemy.columns,enemy.rows,enemy.poses[number].cells
            if self.resource not in {t for t,_ in self.cells.values()}:self.resource=self.cells[min(self.cells)][0]
            for item,e in ((self.list.item(e.id),e) for e in self.enemies):
                item.setText(name(self.w.project.fixed('monster_name',e.id)).strip() or f'Enemy {e.id+1}');art=data[min(e.tiles):max(e.tiles)+TILE]
                if self.drawn.get(e.id)!=art:self.drawn[e.id]=art;item.setIcon(self.icon(data,e))
            self.filter(self.search.text());self.show_tile()
        finally:self.loading=False
        self.preview(self.pixels)
    def icon(self,data,enemy):
        rgba=picture(data,enemy.poses[0].cells,enemy.columns,enemy.rows);used=np.argwhere(rgba[:,:,3]);(top,left),(bottom,right)=used.min(0),used.max(0)+1
        shot=QPixmap.fromImage(qimage(rgba[top:bottom,left:right].copy())).scaled(THUMB,THUMB,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
        pixmap=QPixmap(THUMB,THUMB);pixmap.fill(QColor(BACKGROUND));p=QPainter(pixmap);p.drawPixmap((THUMB-shot.width())//2,THUMB-shot.height(),shot);p.end();icon=QIcon(pixmap);icon.addPixmap(pixmap,QIcon.Mode.Selected);return icon
    def show_tile(self):
        enemy=self.enemy;self.pixels=decode_3bpp(self.w.project.fixed('battle_graphic',self.resource));number=next(p for t,p in self.cells.values() if t==self.resource)
        self.colors=colors(self.w.project.rom.data,number)
        for i,b in enumerate(self.swatches):
            c=self.colors[i];text='#111' if i and sum(c)>380 else '#fff';back='#%02x%02x%02x'%c if i else BACKGROUND
            b.setStyleSheet(f'QPushButton {{ background: {back}; color: {text}; padding: 0; }} QPushButton:checked {{ border: 3px solid #ffc96b; }}')
        self.choose_color(self.color);poses=[str(i+1) for i,p in enumerate(enemy.poses) if any(t==self.resource for t,_ in p.cells.values())]
        lines=[f'Tile {list(enemy.tiles).index(self.resource)+1} of {len(enemy.tiles)}, shown in pose{"s" if len(poses)>1 else ""} '+(', '.join(poses[:-1])+' and '+poses[-1] if len(poses)>1 else poses[0])+'.']
        others=[self.list.item(e.id).text() for e in self.enemies if e is not enemy and self.resource in e.tiles]
        if others:lines.append('The same drawing in other colours: '+', '.join(others)+'. A change here changes them too.')
        self.info.setText('\n'.join(lines))
    def preview(self,pixels):
        """Show the picture with the tile as it is being painted."""
        if self.loading or self.resource is None:return
        data=bytearray(self.data());data[self.resource:self.resource+TILE]=encode_3bpp(pixels)
        self.view.show_picture(picture(bytes(data),self.cells,self.columns,self.rows).copy(),self.columns,self.cells,next(c for c,(t,_) in self.cells.items() if t==self.resource));self.canvas.update()
    def choose_color(self,color):
        self.color=color
        for i,b in enumerate(self.swatches):b.setChecked(i==color)

    # Changes
    def undo(self):
        if self.canvas.draft is not None:self.canvas.cancel()
        else:self.w.stack.undo()
    def changes(self,resource,pixels):return {('battle_graphic',resource,i):(a,b) for i,(a,b) in enumerate(zip(self.w.project.fixed('battle_graphic',resource),encode_3bpp(pixels))) if a!=b}
    def commit(self,pixels,label):
        if self.resource is None:return
        changes=self.changes(self.resource,pixels)
        if not changes:self.feedback.setText('The tile already looks like that.')
        elif self.w.commit_changes(changes,label):self.feedback.setText('Tile changed.')
    def copy(self):self.clipboard=self.pixels.copy();self.feedback.setText('Tile copied. Pick another tile and paste it there.')
    def paste(self):
        if self.clipboard is not None:self.commit(self.clipboard.copy(),'Paste enemy tile')
        else:self.feedback.setText('Copy a tile first.')
    def restore(self):
        if self.resource is not None:self.commit(decode_3bpp(bytes(self.w.project.original(('battle_graphic',self.resource,i)) for i in range(TILE))),'Restore enemy tile')

    # PNG
    def export_png(self):
        number=self.pose.currentData();title=re.sub(r'[^\w -]','',self.list.currentItem().text())+(' tiles' if number<0 else f' pose {number+1}')
        path,_=QFileDialog.getSaveFileName(self,'Export PNG',title+'.png','PNG picture (*.png)')
        if not path:return
        if not path.lower().endswith('.png'):path+='.png'
        shown=indices(self.data(),self.cells,self.columns,self.rows);numbers=sorted({p for _,p in self.cells.values()});image=QImage(shown.shape[1],shown.shape[0],QImage.Format.Format_Indexed8)
        image.setColorTable([QColor(*c,255 if i else 0).rgba() for n in numbers for i,c in enumerate(colors(self.w.project.rom.data,n))])
        for y,row in enumerate(shown):
            for x,v in enumerate(row):image.setPixel(x,y,numbers.index(v>>3)*8+int(v&7) if v else 0)
        if image.save(path,'PNG'):self.feedback.setText(f'Saved {path}')
        else:QMessageBox.warning(self,'Export PNG',f'The picture could not be saved to:\n{path}')
    def import_png(self):
        path,_=QFileDialog.getOpenFileName(self,'Import PNG','','PNG picture (*.png)')
        if not path:return
        image=QImage(path);width,height=self.columns*8,self.rows*8
        if image.isNull():QMessageBox.warning(self,'Import PNG',f'This picture could not be read:\n{path}');return
        if (image.width(),image.height())!=(width,height):QMessageBox.warning(self,'Import PNG',f'This picture is {image.width()} × {image.height()} pixels. It has to be {width} × {height}, the same size as the exported one.');return
        image=image.convertToFormat(QImage.Format.Format_RGBA8888);rgba=np.frombuffer(bytes(image.constBits()),np.uint8).reshape(height,-1,4)[:,:width].astype(int)
        changes={};left=rgba[:,:,3]>=128;outside=left.copy();other=0
        for cell,(tile,number) in self.cells.items():
            y,x=cell//self.columns*8,cell%self.columns*8;part=rgba[y:y+8,x:x+8];outside[y:y+8,x:x+8]=False;now=decode_3bpp(self.w.project.fixed('battle_graphic',tile))
            distance=((part[:,:,None,:3]-np.array(colors(self.w.project.rom.data,number))[None,None])**2).sum(3);distance[:,:,0]=1<<30;solid=left[y:y+8,x:x+8];nearest=distance.min(2)
            # Two colours of a palette can look alike, so a pixel that still fits keeps its number.
            new=np.where(np.take_along_axis(distance,now[:,:,None].astype(int),2)[:,:,0]==nearest,now,distance.argmin(2));other+=int((solid&(nearest>192)).sum())
            changes.update(self.changes(tile,np.where(solid,new,0).astype(np.uint8)))
        if changes and not self.w.commit_changes(changes,'Import enemy picture'):return
        notes=['Picture imported.' if changes else 'The picture is the same as the enemy, so nothing changed.']
        if other:notes.append(f'Pixels in a colour the enemy does not have, now the closest one: {other}.')
        if outside.any():notes.append(f'Pixels left out because the enemy has no tile there: {int(outside.sum())}.')
        self.feedback.setText(' '.join(notes))
    def closeEvent(self,event):self.canvas.cancel();event.accept()

def open_battle_enemies(w):
    w.end_stroke();w.play.setChecked(False)
    if not hasattr(w,'battle_window'):w.battle_window=BattleEnemyWindow(w)
    e=w.battle_window;e.refresh();e.show();e.list.setFocus();e.raise_();e.activateWindow()
