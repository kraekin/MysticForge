"""Place compatible field-object presets through the map canvas."""
import numpy as np
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QIcon,QPixmap,QPainter
from PySide6.QtWidgets import QWidget,QVBoxLayout,QListWidget,QListWidgetItem,QLineEdit,QPushButton
from .render import qimage
from .panels import flag_text,hint
from .ui_kit import M,set_margins


class ObjectPalette(QWidget):
    def __init__(self,editor):
        super().__init__();self.editor=editor;self.window=editor.window;self.signature=None;self.presets=[]
        box=set_margins(QVBoxLayout(self),0,M)
        self.search=QLineEdit();self.search.setPlaceholderText('Find an NPC, chest or map');box.addWidget(self.search)
        self.list=QListWidget();self.list.setViewMode(QListWidget.ViewMode.IconMode);self.list.setResizeMode(QListWidget.ResizeMode.Adjust);self.list.setMovement(QListWidget.Movement.Static);self.list.setWordWrap(True);self.list.setIconSize(QSize(48,48));self.list.setGridSize(QSize(74,78));box.addWidget(self.list,1)
        self.info=hint();box.addWidget(self.info)
        appearance=QPushButton('Give the selected object this look');appearance.setToolTip('Changes its sprite, colours and movement. It stays where it is and does what it did.');box.addWidget(appearance);appearance.clicked.connect(self.apply_appearance)
        self.list.currentRowChanged.connect(self.describe);self.search.textChanged.connect(self.filter)

    def refresh(self):
        w=self.window;area=w.rom.areas[w.area_id]
        signature=(id(w.project),id(w.renderer),w.area_id,frozenset(w.project.flags),tuple(w.project.objects(w.area_id)))
        if self.signature==signature:return
        self.signature=signature;previous=self.raw();self.list.blockSignals(True);self.list.clear();self.presets=[];seen=set()
        if area.layout_id:
            template=w.project.newmaps.get(area.id,{}).get('source',area.id)
            private=w.project.sprite_sets.get(area.id)
            selector=private['base'] if private else area.header[2]
            candidates=sorted(w.project.base_rom.areas[:108],key=lambda a:a.id!=template)
            sources=[(area,w.project.objects(area.id))]
            if private:sources.append((area,private['presets']))
            sources += [(a,a.objects) for a in candidates if a.header[2]==selector and (private or a.id!=area.id)]
            from .sprite_sets import frames,descriptor,unpack
            from .sprites import Sprites
            original_sprites=Sprites(w.project.base_rom);target_tiles,target_colors=w.renderer.sprites.field_set(area.id)
            for source,objects in sources:
                for index,raw in enumerate(objects):
                    if private and source is not area:
                        src_tiles,src_colors=original_sprites.field_set(source.id)
                        if not all(np.array_equal(src_tiles[t],target_tiles[t]) and np.array_equal(src_colors[(raw[4]>>5)|((attr>>1)&7)],target_colors[(raw[4]>>5)|((attr>>1)&7)]) for t,attr in frames(w.rom,raw)):continue
                    normalized=bytearray(raw);normalized[2]&=192;normalized[3]&=192;key=bytes(normalized)
                    if key in seen:continue
                    seen.add(key);kind=('NPC','Enemies','Chest','Special')[((raw[5]>>3)&3)]
                    imported=private and source is area and objects is private['presets']
                    source_label=private['labels'][index] if imported else f'{source.name}, object ${index:02X}'
                    preview=self.preview(raw)
                    item=QListWidgetItem(self.thumbnail(raw,48),kind);item.setToolTip(f'{source_label}\nSprite ${raw[6]&127:02X}, interaction ${raw[1]:02X}, story flag ${raw[0]:02X}');self.list.addItem(item);self.presets.append((key,preview))
        chosen=next((i for i,(raw,_) in enumerate(self.presets) if raw==previous),0)
        self.list.setCurrentRow(chosen if self.presets else -1);self.list.blockSignals(False);self.filter();self.describe()

    def apply_appearance(self):
        w=self.window;index=self.editor.selected;raw=self.raw()
        if raw is None or index<0:self.info.setText('Select an existing object first, then choose its appearance here.');return
        from .sprite_sets import appearance
        from .sprite_set_editor import set_object
        set_object(w,index,appearance(w.project.objects(w.area_id)[index],raw),'Choose object appearance')
        self.editor.mode.setCurrentIndex(0)

    def preview(self,raw):
        return QPixmap.fromImage(qimage(self.pixels(raw)))

    def pixels(self,raw):
        w=self.window;pixels=np.zeros((48,48,4),dtype=np.uint8);obj=bytearray(raw);obj[2]=(obj[2]&192)|1;obj[3]=(obj[3]&192)|1
        w.renderer.sprites.draw(pixels,w.area_id,w.project.flags,True,objects=[bytes(obj)]);return pixels

    def thumbnail(self,raw,size):
        """The sprite without the empty space around it."""
        pixels=self.pixels(raw);ys,xs=np.where(pixels[:,:,3])
        if not len(xs):return QIcon()
        cropped=QPixmap.fromImage(qimage(pixels[ys.min():ys.max()+1,xs.min():xs.max()+1].copy())).scaled(size,size,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.FastTransformation)
        # Always square, so that the names beside a list of them line up.
        square=QPixmap(size,size);square.fill(Qt.GlobalColor.transparent);painter=QPainter(square)
        painter.drawPixmap((size-cropped.width())//2,(size-cropped.height())//2,cropped);painter.end();return QIcon(square)

    def raw(self):
        i=self.list.currentRow()
        return self.presets[i][0] if 0<=i<len(self.presets) else None

    def filter(self,*_):
        text=self.search.text().casefold()
        for i in range(self.list.count()):self.list.item(i).setHidden(text not in (self.list.item(i).text()+' '+self.list.item(i).toolTip()).casefold())
        if self.list.currentItem() is None or self.list.currentItem().isHidden():self.list.setCurrentRow(next((i for i in range(self.list.count()) if not self.list.item(i).isHidden()),-1))

    def describe(self,*_):
        self.window.canvas.object_preview=None;self.window.canvas.viewport().update();raw=self.raw()
        if raw is None:self.info.setText('The overworld has no objects. Its pictures are in Artwork.' if not self.window.rom.areas[self.window.area_id].layout_id else 'Nothing fits the sprites of this map.');return
        visible=raw[0] in self.window.project.flags
        self.info.setText("Click an empty tile to place it. It does the same as the original"+("." if visible else ", and is hidden now: "+flag_text(raw[0])))

    def hover(self,x,y):
        w=self.window;a=w.rom.areas[w.area_id];attrs=w.rom.attributes[a.attributes_id];w.canvas.object_preview=None
        if a.layout_id and self.raw() is not None and 0<=x<attrs.width and 0<=y<attrs.height:
            w.canvas.object_preview=(x,y,self.presets[self.list.currentRow()][1])
        w.canvas.viewport().update()

    def place(self,x,y):
        w=self.window;a=w.rom.areas[w.area_id];objects=w.project.objects(w.area_id);raw=self.raw();attrs=w.rom.attributes[a.attributes_id]
        if raw is None or a.layout_id==0 or not (0<=x<attrs.width and 0<=y<attrs.height):return
        if any((o[3]&63,o[2]&63)==(x,y) for o in objects):self.info.setText('Something is already on this tile.');return
        if a.offset not in w.rom.structural_object_sets or len(objects)>=w.project.object_capacity(w.area_id):
            self.info.setText('This map has no free object slots. With the 1 MiB ROM size (File, ROM size), most maps can have 16.');return
        count=len(objects);obj=bytearray(raw);obj[2]=(obj[2]&192)|y;obj[3]=(obj[3]&192)|x
        changes={w.project.object_key(w.area_id,count,i):(w.project.get(w.project.object_key(w.area_id,count,i)),v) for i,v in enumerate(obj)}
        changes[('object_count',a.offset,0)]=(count,count+1)
        if not w.commit_changes(changes,'Place object'):return
        self.editor.list.setCurrentRow(count)
        self.info.setText(f'Placed at {x}, {y}. {count+1} of {w.project.object_capacity(w.area_id)} slots used. '+('It is hidden now, because of its story flag. ' if raw[0] not in w.project.flags else ''))

