"""Draw the 16x16 tiles of a map and put them together from 8x8 pieces. Every change can be undone."""
import re
import numpy as np
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QAction,QColor,QIcon,QKeySequence,QPainter,QPen,QPixmap,QShortcut
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QComboBox,QCheckBox,QListWidget,QListWidgetItem,QSplitter,QTabWidget,QButtonGroup,QFileDialog,QMenu,QMessageBox)
from .panels import heading,hint
from .pixels import pixel_changes
from .png_art import fit,read_png,write_png
from .render import color_rgb,decode_3bpp,qimage
from .tile_canvas import FRAME,Sheet,TileCanvas,tile_sheet
from .ui_kit import COLORS,L,M,S,XL,scrolled,set_margins

QUARTERS=('top left','top right','bottom left','bottom right')
ALONE,BESIDE,MAP=range(3);AROUND=5          # Tiles shown each way on the map
BACK='#4e5661'

def composition(project,tileset,tile):
    return bytes(project.get(('metatile_graphics',tileset,tile*4+q)) for q in range(4)),project.get(('metatile_attributes',tileset,tile))

def composition_changes(project,tileset,tile,graphics,bits):
    if len(graphics)!=4 or any(type(v) is not int or not 0<=v<=255 for v in graphics) or type(bits) is not int or not 0<=bits<=255:
        raise ValueError('Invalid metatile composition')
    values={('metatile_graphics',tileset,tile*4+q):v for q,v in enumerate(graphics)}
    values[('metatile_attributes',tileset,tile)]=bits
    return {k:(project.get(k),v) for k,v in values.items() if project.get(k)!=v}

def loaded(project,area_id):
    """The stored piece behind each of a map's 256 piece numbers. -1 where the map loads none."""
    banks=np.repeat(np.frombuffer(bytes(project.rom.attributes[project.rom.areas[area_id].attributes_id].raw[2:10]),dtype=np.uint8).astype(int),32)
    return np.where(banks&128,-1,banks*32+np.arange(256)%32)

def plural(n,word):return f'{n} {word}' if n==1 else f'{n} {word}s'

def picture_list(icon,cell):
    view=QListWidget();view.setViewMode(QListWidget.ViewMode.IconMode);view.setIconSize(QSize(icon,icon));view.setGridSize(QSize(cell,cell));view.setResizeMode(QListWidget.ResizeMode.Adjust)
    view.setMovement(QListWidget.Movement.Static);view.setUniformItemSizes(True);view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);return view

def picture_icon(rgba,size):
    pixmap=QPixmap(size,size);pixmap.fill(QColor(COLORS['field']));p=QPainter(pixmap);p.drawImage(pixmap.rect(),qimage(rgba));p.end()
    icon=QIcon(pixmap);chosen=QPixmap(pixmap);p=QPainter(chosen);p.setPen(QPen(QColor(FRAME),4));p.drawRect(chosen.rect());p.end();icon.addPixmap(chosen,QIcon.Mode.Selected);return icon

class MetatileWindow(QMainWindow):
    def __init__(self,w):
        super().__init__(w);self.w=w;self.loading=False;self.tile=0;self.piece=0;self.quarter=0;self.whole=True;self.color=1;self.clipboard=None
        self.spots=[];self.spot=0;self.center=(0,0);self.cell=(0,0);self.drawn={};self.told=None
        self.setWindowTitle('Tile graphics');self.setMinimumSize(1020,600);self.resize(1360,820)
        root=QWidget();self.setCentralWidget(root);box=set_margins(QVBoxLayout(root),XL,L);top=set_margins(QHBoxLayout(),0,M);box.addLayout(top)
        top.addWidget(QLabel('Map'));self.context=QComboBox();self.context.setMaximumWidth(560);top.addWidget(self.context,1);top.addStretch(0);self.sync_areas()
        for text,fn in (('Undo',self.undo),('Redo',w.stack.redo)):top.addWidget(self.button(text,fn))
        split=QSplitter();split.setHandleWidth(L);split.setChildrenCollapsible(False);box.addWidget(split,1)
        for i,page in enumerate((self._build_lists(),self._build_picture(),self._build_tools())):split.addWidget(page);split.setStretchFactor(i,int(i==1))
        split.setSizes([286,650,370])
        self.feedback=QLabel('Changes apply at once and can be undone.');self.feedback.setWordWrap(True);box.addWidget(self.feedback)
        for text,key,fn in (('Undo',QKeySequence.StandardKey.Undo,self.undo),('Redo',QKeySequence.StandardKey.Redo,w.stack.redo)):
            action=QAction(text,self);action.setShortcut(QKeySequence(key));action.triggered.connect(fn);self.addAction(action)
        for i in range(8):QShortcut(QKeySequence(str(i)),self,lambda i=i:self.choose_color(i))
        self.context.currentIndexChanged.connect(self.change_map);self.lists.currentChanged.connect(self.change_list);self.metatiles.currentRowChanged.connect(self.select_tile);self.pieces_list.currentRowChanged.connect(self.select_piece)
        self.show_area(w.area_id,w.brush)
    def button(self,text,fn,tip=''):b=QPushButton(text);b.clicked.connect(lambda *_:fn());b.setToolTip(tip);return b

    # The parts of the window
    def _build_lists(self):
        self.lists=QTabWidget();self.lists.setMinimumWidth(236)
        page=QWidget();box=set_margins(QVBoxLayout(page),M,M);self.metatiles=picture_list(40,46);box.addWidget(self.metatiles,1)
        for i in range(128):self.metatiles.addItem(QListWidgetItem());self.metatiles.item(i).setToolTip(f'Tile ${i:02X}')
        self.only_used=QCheckBox('Only tiles on this map');self.only_used.toggled.connect(self.filter);box.addWidget(self.only_used);self.lists.addTab(page,'Tiles')
        page=QWidget();box=set_margins(QVBoxLayout(page),M,M);self.pieces_list=picture_list(32,38);box.addWidget(self.pieces_list,1)
        for i in range(256):self.pieces_list.addItem(QListWidgetItem());self.pieces_list.item(i).setToolTip(f'Piece ${i:02X}')
        self.lists.addTab(page,'Pieces');self.lists.setTabToolTip(1,'The 8 × 8 drawings that the tiles are put together from.\nDraw animation frames and pieces that no tile uses here.');return self.lists
    def _build_picture(self):
        page=QWidget();box=set_margins(QVBoxLayout(page),0,M);row=set_margins(QHBoxLayout(),0,M);box.addLayout(row);self.heading=heading();self.heading.setWordWrap(False);row.addWidget(self.heading);row.addStretch(1)
        self.next=self.button('Next place',self.next_place);row.addWidget(self.next)
        self.view=QComboBox();self.view.addItems(['On its own','Next to itself','On the map']);self.view.setToolTip('You can draw in every view.');self.view.currentIndexChanged.connect(self.change_view);row.addWidget(self.view)
        self.lines=QCheckBox('Grid');self.lines.setChecked(True);row.addWidget(self.lines)
        self.canvas=TileCanvas(self);self.lines.toggled.connect(self.show_lines);box.addWidget(self.canvas,1)
        row=set_margins(QHBoxLayout(),0,M);box.addLayout(row);self.remap=QLabel();self.remap.setWordWrap(True);self.remap.linkActivated.connect(self.follow);row.addWidget(self.remap,1)
        row.addWidget(self.button('Import PNG…',self.import_png,'A picture of one tile or of all tiles, the same size as the exported one.'));b=QPushButton('Export PNG');menu=QMenu(b);self.export_one=menu.addAction('This tile…');self.export_all=menu.addAction('All tiles…')
        self.export_one.triggered.connect(lambda:self.export_png(False));self.export_all.triggered.connect(lambda:self.export_png(True));b.setMenu(menu);row.addWidget(b);return page
    def _build_tools(self):
        self.tabs=QTabWidget();self.tabs.setMinimumWidth(340);self.tabs.addTab(scrolled(self._build_draw()),'Draw');self.tabs.addTab(self._build_pieces(),'Put together');self.tabs.addTab(self._build_uses(),'Used on');self.tabs.currentChanged.connect(self.change_tab);return self.tabs
    def choice(self,row,names,fn):
        """Buttons of which one is on."""
        group=QButtonGroup(self);group.setExclusive(True)
        for text,tip in names:b=self.button(text,lambda:None,tip);b.setCheckable(True);group.addButton(b);row.addWidget(b,1)
        group.buttons()[0].setChecked(True);group.buttonClicked.connect(fn);return group
    def _build_draw(self):
        page=QWidget();box=set_margins(QVBoxLayout(page),L,M);row=set_margins(QHBoxLayout(),0,S);box.addLayout(row)
        self.tools=self.choice(row,(('Pencil','Pencil (B)'),('Eraser','Makes pixels see-through (E)'),('Fill','Fills a colour inside one tile (G)'),('Pick','Takes a colour from the drawing (I). A right-click does the same.')),lambda *_:None)
        for b,key in zip(self.tools.buttons(),'BEGI'):QShortcut(QKeySequence(key),self,b.click)
        row=set_margins(QHBoxLayout(),0,S);box.addLayout(row);self.swatches=[]
        for i in range(8):
            b=self.button(str(i),lambda i=i:self.choose_color(i),'See-through (0)' if i==0 else f'Colour {i} ({i}). Double-click to change it.');b.setCheckable(True);b.setMinimumWidth(28);b.installEventFilter(self);row.addWidget(b,1);self.swatches.append(b)
        row=set_margins(QHBoxLayout(),0,M);box.addLayout(row);self.recolor=self.button('Change this colour…',self.change_color,'Every map with the same palette changes too.');row.addWidget(self.recolor)
        self.shown=QComboBox();self.shown.setToolTip('The colours the piece is shown with. Tiles choose theirs under Put together.');self.shown.currentIndexChanged.connect(self.refresh);row.addWidget(self.shown,1)
        box.addSpacing(M);row=set_margins(QHBoxLayout(),0,S);box.addLayout(row);self.scope=self.choice(row,(('Whole tile','The buttons below work on all four quarters.'),('One quarter','The buttons below work on the quarter in the yellow frame.')),lambda *_:self.set_whole(self.scope.buttons()[0].isChecked()))
        grid=set_margins(QGridLayout(),0,S);box.addLayout(grid);self.actions={}
        for i,(text,fn,tip) in enumerate((('Copy',self.copy,'Ctrl+C'),('Paste',self.paste,'Ctrl+V'),('Mirror',self.mirror,'Swaps left and right'),('Upside down',self.flip,'Swaps top and bottom'),('Restore original',self.restore,'Goes back to how the game has it'))):
            b=self.button(text,fn,tip);self.actions[text]=b;grid.addWidget(b,i//2,i%2,1,2 if i==4 else 1)
        for key,fn in ((QKeySequence.StandardKey.Copy,self.copy),(QKeySequence.StandardKey.Paste,self.paste)):QShortcut(QKeySequence(key),self,fn)
        box.addSpacing(M);self.shared=QLabel();self.shared.setWordWrap(True);box.addWidget(self.shared);self.animated=hint();self.animated.linkActivated.connect(self.follow);box.addWidget(self.animated)
        self.also=picture_list(32,38);self.also.setMinimumHeight(48);self.also.setToolTip('These tiles share a piece with this one and change with it. Click one to go there.');self.also.itemClicked.connect(lambda item:self.go_to_tile(item.data(Qt.ItemDataRole.UserRole)));box.addWidget(self.also,1000);box.addStretch(1);return page
    def _build_pieces(self):
        page=self.assembly=QWidget();box=set_margins(QVBoxLayout(page),L,M);box.addWidget(hint('Click a quarter of the tile, then the piece that goes there.'))
        self.quarter_label=heading();box.addWidget(self.quarter_label);self.mirrored=QCheckBox('Mirrored');self.mirrored.toggled.connect(self.edit_flip);box.addWidget(self.mirrored)
        row=set_margins(QHBoxLayout(),0,M);box.addLayout(row);row.addWidget(QLabel('Colours of the tile'));self.palette_box=QComboBox();self.palette_box.setIconSize(QSize(96,14));self.palette_box.addItem('Set by each piece',-1)
        for i in range(8):self.palette_box.addItem(f'Palette {i}',i)
        self.palette_box.currentIndexChanged.connect(self.edit_palette);row.addWidget(self.palette_box,1)
        self.graphics=picture_list(32,38);self.graphics.itemClicked.connect(self.assign);self.graphics.itemActivated.connect(self.assign);box.addWidget(self.graphics,1)
        for i in range(256):self.graphics.addItem(QListWidgetItem());self.graphics.item(i).setToolTip(f'Piece ${i:02X}')
        box.addWidget(self.button('Restore original pieces',self.restore_pieces,'The drawings themselves stay as they are.'));return page
    def _build_uses(self):
        page=QWidget();box=set_margins(QVBoxLayout(page),L,M);self.uses_label=QLabel();self.uses_label.setWordWrap(True);box.addWidget(self.uses_label)
        self.references=QListWidget();self.references.setToolTip('Double-click to open the map in the main window.');self.references.itemDoubleClicked.connect(self.visit);box.addWidget(self.references,1)
        from .expanded_content_editor import private_metatiles
        self.set_label=hint();box.addWidget(self.set_label);self.private_button=self.button('Give this map its own tile set…',lambda:private_metatiles(self.w,self.area_id));box.addWidget(self.private_button);return page

    # What is shown
    @property
    def area_id(self):return self.context.currentData()
    @property
    def single(self):
        """True while one piece is drawn on its own, not a tile."""
        return self.lists.currentIndex()==1
    def sync_areas(self):
        from .workspace_ui import sync_area_choices,version_name
        sync_area_choices(self.context,self.w,lambda a:f'{a.name} / {version_name(self.w,a.id)}')
    def show_area(self,area_id,tile):
        self.canvas.cancel();self.sync_areas();self.context.blockSignals(True);self.context.setCurrentIndex(self.context.findData(area_id));self.context.blockSignals(False)
        self.lists.blockSignals(True);self.lists.setCurrentIndex(0);self.lists.blockSignals(False);self.tile=tile;self.read_map();self.find_spots();self.refresh();self.metatiles.scrollToItem(self.metatiles.item(tile))
    def change_map(self,*_):self.canvas.cancel();self.read_map();self.find_spots();self.refresh()
    def change_list(self,*_):self.canvas.cancel();self.refresh()
    def change_view(self,*_):self.canvas.cancel();self.find_spots();self.refresh()
    def change_tab(self,*_):self.canvas.cancel();self.show_choice()
    def show_lines(self,on):self.canvas.lines=on;self.canvas.update()
    def set_whole(self,on):
        self.whole=on;self.scope.buttons()[0 if on else 1].setChecked(True);self.show_choice()
    def read_map(self):
        """The tiles on the map as the game shows them, after what the story swaps."""
        w=self.w;area=w.rom.areas[self.area_id];attr=w.rom.attributes[area.attributes_id];self.state=w.project.state(self.area_id);shows=np.arange(128)
        for destination,source in self.state.remaps:shows[destination]=shows[source]
        self.shows=shows;self.map=shows[np.frombuffer(self.state.cells[:attr.width*attr.height],dtype=np.uint8).reshape(attr.height,attr.width)&127]
    def places(self):return [(int(y),int(x)) for y,x in np.argwhere(self.map==self.tile)]
    def find_spots(self):
        self.spots=self.places();self.spot=0;self.go_to_spot()
    def go_to_spot(self):
        """Look at the map around one place, moved in from its edges."""
        self.cell=(0,0)
        if self.spots:
            y,x=self.spots[self.spot];h,w=self.map.shape;top=min(max(y-AROUND//2,0),max(h-AROUND,0));left=min(max(x-AROUND//2,0),max(w-AROUND,0));self.center=(top,left);self.cell=(y-top,x-left)
    def next_place(self):
        if self.spots:self.canvas.cancel();self.spot=(self.spot+1)%len(self.spots);self.go_to_spot();self.show_choice()
    def refresh(self,*_):
        if self.loading:return
        self.loading=True
        try:
            self.canvas.cancel();self.told=None;self.sync_areas();w=self.w;project=w.project;area=w.rom.areas[self.area_id];self.read_map();self.tileset=project.tileset(self.area_id)
            self.pieces,self.defaults=w.renderer.project_graphics(project,area.attributes_id);self.resources=loaded(project,self.area_id)
            self.colors=np.array([color_rgb(v) for v in project.palette(self.state.palette)],dtype=np.uint8).reshape(8,8,3)
            self.parts=np.frombuffer(project.fixed('metatile_graphics',self.tileset),dtype=np.uint8).reshape(128,4).astype(int);self.bits=np.frombuffer(project.fixed('metatile_attributes',self.tileset),dtype=np.uint8)
            if self.view.currentIndex()==MAP and not self.single:
                # An undone change to the map can leave the view beyond it.
                h,wide=self.map.shape;y,x=self.center[0]+self.cell[0],self.center[1]+self.cell[1]
                if y<h and x<wide and self.map[y,x]==self.tile:self.spots=self.places();self.spot=self.spots.index((y,x))
                else:self.find_spots()
            self.draw_icons();self.show_choice()
        finally:self.loading=False
        self.filter()
    def redraw(self):
        """Only drawings changed: the map, the maps that share them and the choices are the same."""
        self.canvas.cancel();self.pieces,_=self.w.renderer.project_graphics(self.w.project,self.w.rom.areas[self.area_id].attributes_id);self.draw_icons();self.show_choice()
        for i in range(self.also.count()):item=self.also.item(i);item.setIcon(self.metatiles.item(item.data(Qt.ItemDataRole.UserRole)).icon())
    def draw_icons(self):
        def cut(sheet,columns,size):
            whole=sheet.rgba(self.pieces,self.colors);return lambda i:whole[i//columns*size:i//columns*size+size,i%columns*size:i%columns*size+size]
        tile=cut(self.tiles_sheet(np.arange(128).reshape(8,16)),16,16);slots=np.arange(256).reshape(16,16);piece=cut(Sheet(slots,np.zeros(slots.shape,dtype=bool),self.defaults[slots]),16,8)
        for i in range(128):self.set_icon(self.metatiles,i,tile(i),40)
        for i in range(9):
            if i:self.set_icon(self.palette_box,i,np.concatenate([np.full((14,12,4),(*(int(v) for v in c),255),dtype=np.uint8) for c in self.colors[i-1]],1),None)
        for i in range(256):
            rgba=piece(i);self.set_icon(self.pieces_list,i,rgba,32);self.set_icon(self.graphics,i,rgba,32)
    def set_icon(self,view,index,rgba,size):
        """Only pictures that changed are drawn again."""
        key=(id(view),index);data=rgba.tobytes()
        if self.drawn.get(key)==data:return
        self.drawn[key]=data
        if size is None:view.setItemIcon(index,QIcon(QPixmap.fromImage(qimage(rgba))))
        else:view.item(index).setIcon(picture_icon(rgba,size))
    def filter(self,*_):
        used=set(np.unique(self.map).tolist())
        for i in range(128):self.metatiles.item(i).setHidden(self.only_used.isChecked() and i not in used and i!=self.tile)
    def tiles_sheet(self,tiles):return tile_sheet(tiles,self.parts,self.bits,self.defaults)
    def tile_grid(self):
        """The tiles on the canvas."""
        view=self.view.currentIndex()
        if view==MAP and self.spots:top,left=self.center;return self.map[top:top+AROUND,left:left+AROUND]
        return np.full((3,3) if view==BESIDE else (1,1),self.tile)
    def chosen(self):
        """The pieces that the buttons work on."""
        if self.single:return Sheet([[self.piece]],[[False]],[[self.piece_palette()]])
        sheet=self.tiles_sheet([[self.tile]]);q=self.quarter;return sheet if self.whole else sheet.part(slice(q//2,q//2+1),slice(q%2,q%2+1))
    def piece_palette(self):
        chosen=self.shown.currentData();return int(self.defaults[self.piece]) if chosen is None or chosen<0 else chosen
    def color_row(self):return self.piece_palette() if self.single else int(self.tiles_sheet([[self.tile]]).palettes[self.quarter//2,self.quarter%2])
    def show_choice(self):
        """Everything that depends on the chosen tile, quarter or piece."""
        was=self.loading;self.loading=True
        try:
            single=self.single;assembling=self.tabs.currentIndex()==1 and not single;self.assembly.setEnabled(not single);self.view.setVisible(not single);self.scope.buttons()[0].setVisible(not single);self.scope.buttons()[1].setVisible(not single)
            if not self.shown.count():
                self.shown.addItem('Its own colours',-1)
                for i in range(8):self.shown.addItem(f'Shown in palette {i}',i)
            self.shown.setVisible(single);self.metatiles.setCurrentRow(self.tile);self.pieces_list.setCurrentRow(self.piece)
            if single:sheet=self.chosen();frame=None
            else:
                grid=self.tile_grid();sheet=self.tiles_sheet(grid);view=self.view.currentIndex();r,c=self.cell if view==MAP and self.spots else (1,1) if view==BESIDE else (0,0);r*=2;c*=2;frame=(r,c,2,2)
                if assembling or not self.whole:frame=(r+self.quarter//2,c+self.quarter%2,1,1)
                elif view==ALONE or view==MAP and not self.spots:frame=None
            self.canvas.show_sheet(sheet,self.pieces,self.colors,self.resources,frame,not single)
            on_map=not single and self.view.currentIndex()==MAP;self.next.setVisible(on_map and len(self.spots)>1);self.next.setToolTip(f'Place {self.spot+1} of {len(self.spots)} on this map')
            self.heading.setText(f'Piece ${self.piece:02X}' if single else f'Tile ${self.tile:02X}')
            note=''
            if not single:
                if on_map and not self.spots:note='This tile is not on this map.'
                other=int(self.shows[self.tile])
                if other!=self.tile:note=f'At this point of the story the map shows {self.link("tile",other)} in its place.'
            self.remap.setText(note);self.show_colors();self.show_pieces();self.show_uses()
            self.export_one.setText('This piece…' if single else 'This tile…');self.export_all.setText('All pieces…' if single else 'All tiles…')
        finally:self.loading=was
    def link(self,kind,number):return f'<a style="color: #7fb0ff;" href="{kind}:{number}">{kind} ${number:02X}</a>'
    def show_colors(self):
        self.palette_row=self.color_row()
        for i,b in enumerate(self.swatches):
            c=[int(v) for v in self.colors[self.palette_row,i]];text='#111' if i and sum(c)>380 else '#fff';back='#%02x%02x%02x'%tuple(c) if i else BACK
            b.setStyleSheet(f'QPushButton {{ background: {back}; color: {text}; padding: 0; }} QPushButton:checked {{ border: 3px solid #ffc96b; }}')
        self.choose_color(self.color)
    def show_pieces(self):
        q=self.quarter;bits=int(self.bits[self.tile]);slot=int(self.parts[self.tile,q]);self.quarter_label.setText(f'{QUARTERS[q].capitalize()}: piece ${slot:02X}');self.mirrored.setChecked(bool(bits>>q&1));self.palette_box.setCurrentIndex(((bits>>4)&7)+1 if bits&128 else 0);self.graphics.setCurrentRow(slot)
    def show_uses(self):
        """Which tiles and maps change together with the chosen drawing."""
        now=(self.single,self.whole,self.tile,tuple(self.chosen().slots.ravel().tolist()))
        if self.told==now:return
        self.told=now;project=self.w.project;chosen={int(self.resources[s]) for s in self.chosen().slots.ravel()}-{-1};uses={};sets={}
        for a in project.rom.areas:
            key=(a.attributes_id,project.tileset(a.id),a.header[3]>>4)
            if key not in sets:
                graphics=np.frombuffer(project.fixed('metatile_graphics',key[1]),dtype=np.uint8).reshape(128,4);slots=np.isin(loaded(project,a.id),list(chosen))
                # A piece also shows where an animation puts it.
                for destination,_,_,sequence in self.w.renderer.animation.tile_program(key[2]):
                    if any(slots[s] for s in sequence):slots[destination]=True
                sets[key]=np.flatnonzero(slots[graphics].any(1))
            if len(sets[key]):uses[a.id]=sets[key]
        here=[int(t) for t in uses.get(self.area_id,()) if self.single or t!=self.tile];maps=[a for a in uses if a!=self.area_id];what='piece' if self.single else 'tile' if self.whole else 'quarter'
        if not chosen:text='This map does not load the piece, so there is nothing to draw on.'
        else:
            both=[plural(len(here),'tile' if self.single else 'other tile')+' of this map'] if here else []
            if maps:both.append(plural(len(maps),'other map'))
            text=f'Drawing on this {what} '+('changes ' if self.single else 'also changes ')+' and '.join(both)+'.' if both else 'No tile uses this piece.' if self.single else 'Only this tile uses what is drawn here.'
        self.shared.setText(text);self.also.clear()
        for t in here:
            item=QListWidgetItem(self.metatiles.item(t).icon(),'');item.setData(Qt.ItemDataRole.UserRole,t);item.setToolTip(f'Tile ${t:02X}');self.also.addItem(item)
        self.also.setVisible(bool(here))
        from .workspace_ui import version_name
        self.references.clear();self.uses_label.setText('Maps with this drawing' if chosen else '')
        for a in uses:item=QListWidgetItem(f'{project.rom.areas[a].name} / {version_name(self.w,a)}');item.setData(Qt.ItemDataRole.UserRole,a);self.references.addItem(item)
        own=self.tileset>=16;same=sum(project.tileset(a.id)==self.tileset for a in project.rom.areas)-1
        self.set_label.setText(('This map has its own tile set, so how its tiles are put together only matters here. ' if own else f'How the tiles are put together is shared with {plural(same,"other map")}. ' if same else 'No other map uses this tile set. ')+f'Drawings and colours are always shared. Tile set ${self.tileset:02X}, palette ${self.state.palette:02X}.')
        self.private_button.setText('Use the shared tile set again…' if own else 'Give this map its own tile set…');self.show_animation()
    def show_animation(self):
        slots={int(s) for s in self.chosen().slots.ravel()};notes=[];program=self.w.renderer.animation.tile_program(self.w.rom.areas[self.area_id].header[3]>>4)
        for destination,_,operation,sequence in program:
            if destination in slots and operation==0 and sequence:notes.append(f'The game animates {self.link("piece",destination)} with '+', '.join(self.link('piece',s) for s in dict.fromkeys(sequence))+'.')
            elif destination in slots:notes.append(f'The game scrolls {self.link("piece",destination)}.')
            elif slots&set(sequence):notes.append(f'This is a frame of the animated {self.link("piece",destination)}.')
        self.animated.setText(' '.join(notes));self.animated.setVisible(bool(notes))

    # Choosing
    def select_tile(self,tile):
        if not self.loading and tile>=0:self.canvas.cancel();self.tile=tile;self.find_spots();self.show_choice()
    def select_piece(self,piece):
        if not self.loading and piece>=0:self.canvas.cancel();self.piece=piece;self.show_choice()
    def go_to_tile(self,tile):self.tile=tile;self.find_spots();self.lists.setCurrentIndex(0);self.show_choice();self.metatiles.scrollToItem(self.metatiles.item(tile))
    def follow(self,link):
        kind,number=link.split(':')
        if kind=='tile':self.go_to_tile(int(number))
        else:self.piece=int(number);self.lists.setCurrentIndex(1);self.show_choice();self.pieces_list.scrollToItem(self.pieces_list.item(self.piece))
    def pick(self,row,column):
        """Choose the quarter that was clicked. True if it has the colours that were on show."""
        before=self.colors[self.palette_row]
        if not self.single:
            was=(self.tile,self.quarter,self.cell);grid=self.tile_grid();self.quarter=row%2*2+column%2;self.tile=int(grid[row//2,column//2])
            if self.view.currentIndex()==MAP and self.spots:self.cell=(row//2,column//2);place=(self.center[0]+row//2,self.center[1]+column//2);self.spots=self.places();self.spot=self.spots.index(place)
            if (self.tile,self.quarter,self.cell)!=was:self.show_choice()
        return np.array_equal(before,self.colors[self.palette_row])
    def mode(self):
        """The drawing tool, or None while clicks only choose a quarter."""
        return self.tools.checkedButton().text() if self.single or self.tabs.currentIndex()==0 else None
    def choose_color(self,color):
        self.color=color
        for i,b in enumerate(self.swatches):b.setChecked(i==color)
        self.recolor.setEnabled(color>0)
    def eventFilter(self,widget,event):
        if event.type()==event.Type.MouseButtonDblClick and widget in self.swatches and self.swatches.index(widget):self.choose_color(self.swatches.index(widget));self.change_color();return True
        return super().eventFilter(widget,event)
    def change_color(self):
        if self.color:self.w.edit_color(self.palette_row,self.color,self.state.palette,self)
    def say(self,text):self.feedback.setText(text)
    def visit(self,item):self.w.select_area(item.data(Qt.ItemDataRole.UserRole));self.w.raise_()

    # Changes
    def undo(self):
        if self.canvas.draft is not None:self.canvas.cancel()
        else:self.w.stack.undo()
    def commit(self,changes,label,done='Changed.'):
        if not changes:self.say('It already looks like that.');return False
        if not self.w.commit_changes(changes,label):return False
        self.say(done);return True
    def piece_changes(self,drawings):return {k:v for r,pixels in drawings.items() for k,v in pixel_changes(self.w.project,r,pixels).items()}
    def commit_pieces(self,drawings,label):
        if drawings:self.commit(self.piece_changes(drawings),label)
    def settle(self,wanted):
        """One drawing per piece, although several quarters may ask for different ones. Also how many did not get theirs."""
        final={};wanted=[(int(self.resources[s]),s,pixels) for s,pixels in wanted]
        for r,s,pixels in wanted:
            if r>=0 and (r not in final or np.array_equal(final[r],self.pieces[s])):final[r]=pixels
        return final,sum(not np.array_equal(final.get(r,self.pieces[s]),pixels) for r,s,pixels in wanted)
    def commit_picture(self,wanted,label,notes=()):
        final,missed=self.settle(wanted);notes=list(notes)
        if missed:notes.append(f'{plural(missed,"quarter")} could not get the new drawing, because the same piece is used in more than one place.')
        self.commit(self.piece_changes(final),label,' '.join(notes) or 'Changed.')
    def copy(self):
        sheet=self.chosen();self.clipboard=sheet.numbers(self.pieces);self.say(f'{"Tile" if sheet.rows==2 else "Quarter" if not self.single else "Piece"} copied. Choose another one and paste it there.')
    def paste(self):
        if self.clipboard is None:self.say('Copy a tile or a quarter first.');return
        size=len(self.clipboard)
        if self.single and size==16:self.say('A whole tile was copied, and a piece is a quarter of that. Copy one quarter instead.');return
        if not self.single and self.whole!=(size==16):self.set_whole(size==16)
        self.commit_picture(self.chosen().cut(self.clipboard),'Paste tile drawing')
    def parts_changes(self,graphics,bits):return composition_changes(self.w.project,self.tileset,self.tile,[int(v) for v in graphics],int(bits))
    def mirror(self):
        """Tiles are mirrored by how they are put together, so no other tile changes."""
        if self.single:self.commit_pieces({int(self.resources[self.piece]):self.pieces[self.piece][:,::-1]},'Mirror piece');return
        parts,bits=self.parts[self.tile],int(self.bits[self.tile])
        if self.whole:swap=(1,0,3,2);self.commit(self.parts_changes(parts[list(swap)],bits&240|sum((bits>>swap[q]&1^1)<<q for q in range(4))),'Mirror tile')
        else:self.commit(self.parts_changes(parts,bits^1<<self.quarter),'Mirror quarter')
    def flip(self):
        sheet=self.chosen();mixed=not np.array_equal(sheet.palettes,sheet.palettes[::-1])
        self.commit_picture(sheet.cut(sheet.numbers(self.pieces)[::-1]),'Turn tile upside down',['Turned, but the colours stayed: the top and the bottom of this tile have colours of their own.'] if mixed else ())
    def restore(self):
        project=self.w.project;changes={}
        if self.single:slots=[self.piece]
        else:
            graphics,bits=composition(project,self.tileset,self.tile);graphics=list(graphics)
            for q in range(4) if self.whole else (self.quarter,):
                graphics[q]=project.original(('metatile_graphics',self.tileset,self.tile*4+q));bits=bits&~(1<<q)|project.original(('metatile_attributes',self.tileset,self.tile))&1<<q
            if self.whole:bits=project.original(('metatile_attributes',self.tileset,self.tile))
            changes=self.parts_changes(graphics,bits);slots=graphics if self.whole else [graphics[self.quarter]]
        changes.update(self.piece_changes({r:decode_3bpp(bytes(project.original(('terrain_graphic',r,i)) for i in range(24))) for r in {int(self.resources[s]) for s in slots}-{-1}}));self.commit(changes,'Restore tile')
    def restore_pieces(self):
        p=self.w.project;self.commit(self.parts_changes([p.original(('metatile_graphics',self.tileset,self.tile*4+q)) for q in range(4)],p.original(('metatile_attributes',self.tileset,self.tile))),'Restore pieces of tile')
    def assign(self,item):
        graphics=self.parts[self.tile].copy();graphics[self.quarter]=self.graphics.row(item);self.commit(self.parts_changes(graphics,self.bits[self.tile]),'Change piece of tile')
    def edit_flip(self,on):
        if not self.loading:self.commit(self.parts_changes(self.parts[self.tile],int(self.bits[self.tile])&~(1<<self.quarter)|int(on)<<self.quarter),'Mirror quarter')
    def edit_palette(self,*_):
        if self.loading:return
        bits,chosen=int(self.bits[self.tile]),self.palette_box.currentData();self.commit(self.parts_changes(self.parts[self.tile],bits&127 if chosen<0 else bits&15|128|chosen<<4),'Change colours of tile')

    # PNG
    def sheet_for(self,everything):
        """One tile or piece, or all of them, 16 in a row."""
        if self.single:
            slots=np.arange(256).reshape(16,16) if everything else np.array([[self.piece]]);return Sheet(slots,np.zeros(slots.shape,dtype=bool),self.defaults[slots] if everything else np.array([[self.piece_palette()]]))
        return self.tiles_sheet(np.arange(128).reshape(8,16) if everything else [[self.tile]])
    def export_png(self,everything):
        what=('pieces' if self.single else 'tiles') if everything else f'piece {self.piece:02X}' if self.single else f'tile {self.tile:02X}';title=re.sub(r'[^\w -]','',self.w.rom.areas[self.area_id].name)+' '+what
        path,_=QFileDialog.getSaveFileName(self,'Export PNG',title+'.png','PNG picture (*.png)')
        if not path:return
        if not path.lower().endswith('.png'):path+='.png'
        sheet=self.sheet_for(everything);numbers=sheet.numbers(self.pieces)
        if write_png(path,np.where(numbers>0,sheet.spread(sheet.palettes)*8+numbers,0),self.colors.reshape(64,3)):self.say(f'Saved {path}')
        else:QMessageBox.warning(self,'Export PNG',f'The picture could not be saved to:\n{path}')
    def import_png(self):
        path,_=QFileDialog.getOpenFileName(self,'Import PNG','','PNG picture (*.png)')
        if not path:return
        rgba=read_png(path)
        if rgba is None:QMessageBox.warning(self,'Import PNG',f'This picture could not be read:\n{path}');return
        size=rgba.shape[1::-1];sheets={(s.columns*8,s.rows*8):s for s in (self.sheet_for(True),self.sheet_for(False))}
        if size not in sheets:
            (w,h),(a,b)=sheets;name='piece' if self.single else 'tile';QMessageBox.warning(self,'Import PNG',f'This picture is {size[0]} × {size[1]} pixels. It has to be {a} × {b} for one {name} or {w} × {h} for all of them, the same size as the exported ones.');return
        sheet=sheets[size];now=sheet.numbers(self.pieces);new=np.zeros_like(now);other=0
        for r in range(0,size[1],8):
            for c in range(0,size[0],8):new[r:r+8,c:c+8],n=fit(rgba[r:r+8,c:c+8],now[r:r+8,c:c+8],self.colors[sheet.palettes[r//8,c//8]]);other+=n
        notes=['Picture imported.']
        if other:notes.append(f'Pixels in a colour the {"piece" if self.single else "tile"} does not have, now the closest one: {other}.')
        self.commit_picture(sheet.cut(new),'Import tile picture',notes)
    def closeEvent(self,event):self.canvas.cancel();event.accept()


def open_metatiles(w):
    w.end_stroke();w.play.setChecked(False)
    if not hasattr(w,'metatile_window'):w.metatile_window=MetatileWindow(w)
    else:w.metatile_window.show_area(w.area_id,w.brush)
    e=w.metatile_window;e.show();e.raise_();e.activateWindow();e.metatiles.setFocus();e.metatiles.doItemsLayout();e.metatiles.scrollToItem(e.metatiles.item(e.tile))
