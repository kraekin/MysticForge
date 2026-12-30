"""
   MysticForge 0.3-12-2026 • FFMQ Editor • Early Alpha -- Use at your own risk, not everything is complete, and some stuff is still read only.
   I have tested everything I could so far, but have not gone through the game completely to verify that everything works as intended. 
   As such, there may be bugs, issues, or game breaking shit that happens. 

   I know some people are going to hate it, but AI was used to assist in the development of this software. Without it this wouldn't exist.
   Ive always been surprised by the lack of tools for this game, and now that AI seems to be quite good at SNES assembly, reverse engineering,
   and can compare the code against the rom. I figured why not try it out to see what happens. Sure I could have dont a lot of this myself,
   but that would have taken months or longer due to work and life. 


   Thanks to https://github.com/wildham0/FFMQRando/ for some information used in development

   Also thanks to https://github.com/TheAnsarya/ffmq-info This helped a ton, especially the assembly code, although some stuff was wrong
   or mislabeled or such, AI was able to figure out what was wrong, and compared what was correct against the 1.0 rom.

   Finally, this targets the USA 1.0 and USA 1.1 (Rev 1) versions of the rom. The editor does have an option to fix the life spell bug, which is in both.

   No license is provided, but you can do whatever you want with this software. Modify it, sell it, claim it as your own. I really don't care lol. 
   Just don't blame me if it breaks your rom or your save file or whatever. I will try to fix bugs and update the editor until it is fully complete
   but I do not make any guarantees.


   The event and script stuff is not complete, and is currently read only for reference. Editing will come in the future.

   Some stuff might be worded weird or named strangely or whatever due to AI, I do plan on going through soon and cleaning
   up the wording, and menu items and other stuff soon. 

"""
from .event_flags import flag_label
from pathlib import Path
import sys
import time
from collections import deque

from PySide6.QtCore import QEvent, Qt, Signal, QTimer, QRectF
from PySide6.QtGui import QAction, QColor, QFontDatabase, QIcon, QKeySequence, QPainter, QPen, QPixmap, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QFileDialog, QMessageBox, QWidget, QFrame, QToolButton,
    QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QListWidgetItem,
    QComboBox, QGraphicsView, QGraphicsScene, QSplitter,
    QTableWidgetItem, QColorDialog, QPushButton, QStackedWidget, QTreeWidget, QTreeWidgetItem, QSpinBox,
)
from .rom import Rom, FormatError
from .project import Project
from .render import Renderer, qimage, color_rgb
from .object_editor import ObjectEditor,field_changes
from .selection import Selection,Stamp
from .connections import Connections
from .connection_editor import ConnectionPanel
from .property_editor import PropertyEditor
from .resources import terrain_passage
from .world_editor import WorldEditor
from .map_setups import info
from .setup_selector import name_targets
from .panels import tiles_panel
from .ui_kit import S,M,WindowState,mark,set_margins
from .workspace_ui import MODE_OF,WORLD_ONLY,main_bar,zoom_menu,organize_panels,show_mode,splitters,ordered_map_areas
from .world import points as route_points,available as route_available,position as node_position

from .paths import user_directory, recovery_directory, free_name
ROOT = Path(__file__).resolve().parents[2]

# Pictures of a fixed size. Nothing else in a project depends on them.
DRAWINGS = {"terrain_graphic", "battle_graphic"}

def only_drawings(changes):
    return all(kind in DRAWINGS for kind, _, _ in changes)

class EditCommand(QUndoCommand):
    def __init__(self, window, changes, label, applied=False):
        super().__init__(label)
        self.window, self.changes, self.applied = window, changes, applied

    def undo(self):
        for key, (old, _) in self.changes.items():
            self.window.project.set(key, old)
        self.window.edited(self.changes)

    def redo(self):
        if not self.applied:
            for key, (_, new) in self.changes.items():
                self.window.project.set(key, new)
        self.applied = False
        self.window.edited(self.changes)

class EditStack(QUndoStack):
    """Undo during an unfinished stroke cancels that stroke first.

    A stroke records the values it replaces. Undoing an older command under it
    would make those values wrong and leave an edit that nothing can undo.
    """
    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def undo(self):
        if not self.window.cancel_stroke():super().undo()

    def redo(self):
        if not self.window.cancel_stroke():super().redo()

class MapList(QTreeWidget):
    """Typing finds a map here instead of switching to the tool with that key."""
    def event(self, event):
        if event.type()==QEvent.Type.ShortcutOverride and event.text().isprintable() and event.text() and not event.modifiers() & ~Qt.KeyboardModifier.ShiftModifier:
            event.accept();return True
        return super().event(event)

class Canvas(QGraphicsView):
    cellPressed = Signal(int,int,bool)
    cellOpened = Signal(int,int)
    cellMoved = Signal(int,int)
    strokeFinished = Signal()
    hovered = Signal(int,int)
    zoom_changed = Signal()
    ZOOMS=(0.25,0.5,1,1.5,2,3,4,6,8)

    def __init__(self, editable=True):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.picture = self.scene().addPixmap(QPixmap())
        self.setBackgroundBrush(QColor("#101114"));self.setFrameShape(QFrame.Shape.NoFrame)
        self.zoom=None                            # None keeps the whole map in view.
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMouseTracking(True)
        self.editable, self.drawing = editable, False
        self.grid, self.objects, self.properties = False, (), None
        self.cells, self.map_width, self.patch_rect = b"", 0, None
        self.show_properties = False
        self.selection_rect=None
        self.connections=();self.arrival=None
        self.traversal_overlay=0
        self.world_paths=();self.world_nodes=();self.art_preview=None;self.object_preview=None
        self._pan_position = None
        self.pan_mode = not editable

    def set_image(self, rgba, section=None):
        bounds=section or QRectF(0,0,rgba.shape[1],rgba.shape[0])
        x,y,width,height=map(int,(bounds.x(),bounds.y(),bounds.width(),bounds.height()))
        self.picture.setPixmap(QPixmap.fromImage(qimage(rgba[y:y+height,x:x+width].copy())))
        self.picture.setPos(x,y)
        resized=bounds!=self.sceneRect();self.setSceneRect(bounds)
        if resized and self.zoom is None:self.apply_zoom()
        self.viewport().update()

    def set_zoom(self,zoom):
        self.zoom=zoom;self.apply_zoom();self.zoom_changed.emit()

    def apply_zoom(self):
        if self.zoom is None:self.fitInView(self.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
        else:self.resetTransform();self.scale(self.zoom,self.zoom)
        # Pixels stay sharp when enlarged; a smaller picture would lose whole rows of them.
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,self.transform().m11()<1)

    def step_zoom(self,direction):
        now=self.transform().m11()
        steps=[z for z in self.ZOOMS if (z>now*1.01 if direction>0 else z<now*0.99)]
        if steps:self.set_zoom(steps[0] if direction>0 else steps[-1])

    def show_area(self,rect):
        """The largest zoom that shows all of this part of the map."""
        size=self.viewport().size();fits=min(size.width()/rect.width(),size.height()/rect.height())
        self.set_zoom(max((z for z in self.ZOOMS if z<=fits),default=self.ZOOMS[0]));self.centerOn(rect.center())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.zoom is None:self.apply_zoom()

    def coords(self,event):
        # Off-map positions are real coordinates too, so a stroke that leaves
        # the map keeps its direction. MainWindow.visible_cell tells them apart.
        point = self.mapToScene(event.position().toPoint())
        return int(point.x()//16), int(point.y()//16)

    def mousePressEvent(self,event):
        if event.button() == Qt.MouseButton.MiddleButton or (self.pan_mode and event.button()==Qt.MouseButton.LeftButton):
            self._pan_position = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if self.editable and event.button() in (Qt.MouseButton.LeftButton,Qt.MouseButton.RightButton):
            self.drawing = event.button() == Qt.MouseButton.LeftButton
            self.cellPressed.emit(*self.coords(event), event.button()==Qt.MouseButton.RightButton)
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self,event):
        if self.editable and event.button()==Qt.MouseButton.LeftButton and not self.pan_mode:self.drawing=True;self.cellOpened.emit(*self.coords(event))
        else:super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self,event):
        if self._pan_position is not None:
            delta = event.position()-self._pan_position
            self._pan_position = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-int(delta.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-int(delta.y()))
            return
        x,y = self.coords(event)
        self.hovered.emit(x,y)
        if self.drawing:
            self.cellMoved.emit(x,y)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if self._pan_position is not None:
            self._pan_position = None
            self.unsetCursor()
        if self.drawing:
            self.drawing = False
            self.cellMoved.emit(*self.coords(event))
            self.strokeFinished.emit()
        super().mouseReleaseEvent(event)

    def leaveEvent(self,event):
        self.art_preview=None
        self.object_preview=None
        self.viewport().update()
        super().leaveEvent(event)

    def wheelEvent(self,event):
        if event.modifiers()&Qt.KeyboardModifier.ControlModifier:
            if event.angleDelta().y():self.step_zoom(1 if event.angleDelta().y()>0 else -1)
            event.accept();return
        super().wheelEvent(event)

    def drawForeground(self,painter,rect):
        painter.save();painter.setClipRect(self.sceneRect())
        if self.object_preview:
            x,y,pix=self.object_preview;painter.save();painter.setOpacity(0.7);painter.drawPixmap((x-1)*16,(y-1)*16,pix);painter.restore()
        if self.art_preview:
            x,y,pix=self.art_preview;painter.save();painter.setOpacity(0.7);painter.drawPixmap(x*16,y*16,16,16,pix);painter.restore()
        pen = QPen(QColor(0,0,0)); pen.setCosmetic(True)
        painter.setPen(pen)
        if self.grid:
            for x in range(max(0,int(rect.left())//16)*16,int(min(rect.right(),self.sceneRect().right()))+1,16):
                painter.drawLine(x,0,x,int(self.sceneRect().height()))
            for y in range(max(0,int(rect.top())//16)*16,int(min(rect.bottom(),self.sceneRect().height()))+1,16):
                painter.drawLine(0,y,int(self.sceneRect().right()),y)
        if self.show_properties and self.properties is not None:
            for y in range(max(0,int(rect.top())//16),min(int(rect.bottom())//16+1,int(self.sceneRect().height())//16)):
                for x in range(max(0,int(rect.left())//16),min(int(rect.right())//16+1,self.map_width)):
                    cell = self.cells[y*self.map_width+x]
                    value = int(self.properties[cell&127,0]) & 7
                    if value == 7:
                        painter.fillRect(x*16,y*16,16,16,QColor(255,60,85,95))
        painter.setPen(QPen(QColor("#58ddf0"),1))
        if self.traversal_overlay and self.properties is not None:
            for y in range(max(0,int(rect.top())//16),min(int(rect.bottom())//16+1,int(self.sceneRect().height())//16)):
                for x in range(max(0,int(rect.left())//16),min(int(rect.right())//16+1,self.map_width)):
                    value=int(self.properties[self.cells[y*self.map_width+x]&127,0])
                    if self.traversal_overlay==1:
                        colors=("#62ccad","#75a9ff","#dfba64","#d395e8","#7dd7e4","#ea9e78","#a6b86c","#f45b70")
                        color=QColor(colors[value&7]);color.setAlpha(100)
                    else:color=QColor(50,210,120,95) if terrain_passage(value,self.traversal_overlay-2) else QColor(245,65,80,110)
                    if self.traversal_overlay!=1 and (value&0xf0 or int(self.properties[self.cells[y*self.map_width+x]&127,1])!=0) and terrain_passage(value,self.traversal_overlay-2):color=QColor(240,175,40,110)
                    painter.fillRect(x*16,y*16,16,16,color)
                    if self.traversal_overlay==1:painter.drawText(x*16+4,y*16+12,str(value&7))
        for i,obj in enumerate(self.objects):
            x,y = (obj[3]&63)*16,(obj[2]&63)*16
            painter.drawRect(x+1,y+1,14,14)
            painter.drawText(x+2,y+12,f"{i:X}")
        if self.patch_rect:
            pen = QPen(QColor("#ffda73"),2); pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawRect(self.patch_rect)
        if self.selection_rect:
            pen=QPen(QColor("#71edff"),2);pen.setCosmetic(True);painter.setPen(pen)
            painter.drawRect(self.selection_rect)
        painter.setPen(QPen(QColor("#ff84df"),1))
        for index,entry in enumerate(self.connections):
            x,y=entry.x*16,entry.y*16
            painter.drawRect(x+1,y+1,14,14);painter.drawText(x+1,y+12,f"E{index:X}")
        if self.arrival:
            x,y=self.arrival
            painter.setPen(QPen(QColor("#65f5b3"),2));painter.drawEllipse(x*16,y*16,16,16)
        for points,enabled,selected in self.world_paths:
            pen=QPen(QColor("#5deaff" if selected else "#69ef9c" if enabled else "#25282D"),3 if selected else 2);pen.setCosmetic(True);painter.setPen(pen)
            for (ax,ay),(bx,by) in zip(points,points[1:]):
                if abs(ax-bx)<=1 and abs(ay-by)<=1:painter.drawLine(ax*16+8,ay*16+8,bx*16+8,by*16+8)
        painter.setPen(QColor("#ffde86"))
        for node,x,y in self.world_nodes:
            painter.drawEllipse(x*16+3,y*16+3,10,10);painter.drawText(x*16+9,y*16+4,f"{node:02X}")

        painter.restore()

class MainWindow(QMainWindow):
    def __init__(self,rom):
        super().__init__();self.setProperty("tidy",False)
        self.rom, self.project, self.renderer = rom, Project(rom), Renderer(rom)
        self.stack = EditStack(self)
        self.area_id, self.brush, self.stroke = 0, 0, {}
        self._refreshing = False
        self.selection=Selection(self)
        self.connections=Connections(rom);self.arrival=None
        self.resize(1450,950)
        self.setMinimumSize(1100,640)
        self._build_menus()
        self._build_workspace()
        self.object_editor=ObjectEditor(self)
        self.property_editor=PropertyEditor(self)
        self.world_editor=WorldEditor(self)
        self.content_editor=self.object_editor.content
        self.connection_panel=ConnectionPanel(self)
        main_bar(self);zoom_menu(self);organize_panels(self)
        self._build_status()
        self.tool.currentTextChanged.connect(lambda text:setattr(self.canvas,"pan_mode",text=="Pan"))
        self.tool.currentTextChanged.connect(self.tool_changed)
        self.stack.cleanChanged.connect(self.update_title)
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(30000)
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start()
        self.render_timer = QTimer(self)
        self.render_timer.setSingleShot(True)
        self.render_timer.setInterval(16)
        self.render_timer.timeout.connect(self.refresh_map)
        self.animation_timer=QTimer(self);self.animation_timer.setInterval(100)
        self.animation_timer.timeout.connect(self.advance_frame)
        self._advancing=False
        self.refresh()
        self.update_title()
        self.window_state=WindowState('main');self.window_state.restore(self,splitters(self));show_mode(self,'Tiles')
        self.fit_views();self.canvas.setFocus()

    def action(self,menu,label,callback,shortcut=None):
        action = QAction(label,self)
        if shortcut: action.setShortcut(shortcut)
        action.triggered.connect(callback)
        menu.addAction(action)
        return action

    def _build_menus(self):
        keys=QKeySequence.StandardKey
        file=self.menuBar().addMenu("&File")
        self.action(file,"New project",self.new_project,keys.New)
        self.action(file,"New project with another ROM…",self.change_rom)
        self.action(file,"Open project…",self.open_project,keys.Open)
        self.action(file,"Recover autosave…",self.recover_autosave);file.addSeparator()
        self.action(file,"Save project",self.save_project,keys.Save)
        self.action(file,"Save project as…",lambda:self.save_project(True),"Ctrl+Shift+S");file.addSeparator()
        self.action(file,"Export ROM copy…",self.export_rom,"Ctrl+E")
        from .patch_editor import show_patch_export
        self.action(file,"Export patch…",lambda:show_patch_export(self))
        self.action(file,"Export the map as a picture…",self.export_png);file.addSeparator()
        from .expansion_editor import show_expansion
        self.action(file,"ROM size…",lambda:show_expansion(self));file.addSeparator()
        self.action(file,"Exit",self.close,"Ctrl+Q")

        edit=self.menuBar().addMenu("&Edit");self.edit_menu=edit
        # Not QUndoStack.createUndoAction: that would bypass EditStack.undo.
        undo=self.action(edit,"Undo",self.stack.undo,keys.Undo)
        redo=self.action(edit,"Redo",self.stack.redo,keys.Redo)
        undo.setEnabled(False);redo.setEnabled(False)
        self.stack.canUndoChanged.connect(undo.setEnabled);self.stack.canRedoChanged.connect(redo.setEnabled)
        self.stack.undoTextChanged.connect(lambda text:undo.setText(f"Undo {text}".strip()))
        self.stack.redoTextChanged.connect(lambda text:redo.setText(f"Redo {text}".strip()))
        edit.addSeparator()
        self.cut_action=self.action(edit,"Cut",lambda:self.copy_selection(True),keys.Cut);self.cut_action.setToolTip("Copy the selected part, and fill it with the chosen tile (Ctrl+X)")
        self.copy_action=self.action(edit,"Copy",lambda:self.copy_selection(),keys.Copy);self.copy_action.setToolTip("Copy the selected part of the map (Ctrl+C)")
        self.action(edit,"Paste",lambda:self.tool.setCurrentText("Stamp"),keys.Paste)
        self.deselect_action=self.action(edit,"Deselect",self.deselect,"Escape");self.deselect_action.setToolTip("Select nothing, and stop placing things (Esc)")
        edit.addSeparator()
        self.action(edit,"Save selection as stamp…",self.save_stamp)
        self.action(edit,"Load stamp…",self.load_stamp)

        self.view_menu=self.menuBar().addMenu("&View")
        maps=self.menuBar().addMenu("&Map")
        from .new_map_editor import open_new_map,delete_map
        from .map_geometry_editor import open_resize
        from .setup_selector import show_details
        from .terrain_links import show_terrain_uses
        from .sprite_set_editor import open_sprites
        self.action(maps,"New map…",lambda:open_new_map(self))
        self.delete_map_action=self.action(maps,"Delete map…",lambda:delete_map(self))
        self.action(maps,"Resize map…",lambda:open_resize(self));maps.addSeparator()
        self.action(maps,"Rename and compare setups…",lambda:show_details(self))
        self.action(maps,"See where the terrain is used…",lambda:show_terrain_uses(self))
        self.action(maps,"Sprites on this map…",lambda:open_sprites(self))

        data=self.menuBar().addMenu("&Game data")
        from .database_editor import open_database
        self.action(data,"Items, enemies and other records…",lambda:open_database(self),"Ctrl+D")
        self.action(data,"Chest rewards",lambda:self.show_contents(0))
        self.action(data,"Enemy groups",lambda:self.show_contents(1));data.addSeparator()
        from .rom_fixes import show_fixes
        self.action(data,"Fixes for bugs in the game…",lambda:show_fixes(self))
        graphics=self.menuBar().addMenu("G&raphics")
        from .metatile_editor import open_metatiles
        self.action(graphics,"Tile graphics…",lambda:open_metatiles(self),"Ctrl+T")
        from .battle_enemy_editor import open_battle_enemies
        self.action(graphics,"Battle enemy graphics…",lambda:open_battle_enemies(self))

        events=self.menuBar().addMenu("E&vents")
        from .event_window import show_events
        self.action(events,"Events and dialogue…",lambda:show_events(self),"Ctrl+Shift+E")
        self.action(events,"Scenes…",lambda:show_events(self,scope=2));events.addSeparator()
        from .event_browser import show_browser,show_flag_guide
        self.action(events,"Story flags…",lambda:show_flag_guide(self))
        self.action(events,"All scripts and their uses…",lambda:show_browser(self))
        help_menu=self.menuBar().addMenu("&Help")
        from .diagnostics import show as show_diagnostics
        self.action(help_menu,"Diagnostics…",lambda:show_diagnostics(self))
        from .branding import about
        self.action(help_menu,"About MysticForge…",lambda:about(self))

    def _build_workspace(self):
        # Holds the tool that is in use. The bars and panels follow it.
        self.tool=QComboBox(self);self.tool.hide()
        self.tool.addItems(["Pencil","Fill","Eyedropper","Pan","Objects","Select","Stamp","Move selection","Tile behavior","Overworld routes","Rewards & encounters","Entrances","Artwork"])
        self.target=QComboBox();self.target.currentIndexChanged.connect(lambda:self.refresh_map())
        self.frame=QSpinBox();self.frame.setRange(0,36000);self.frame.valueChanged.connect(self.frame_changed)
        self.split=QSplitter();self.split.setChildrenCollapsible(False)
        self.before_holder=QWidget();box=set_margins(QVBoxLayout(self.before_holder),0,S)
        box.addWidget(mark(QLabel("At the start of the game, with your edits"),role="hint"));self.before=Canvas(False);box.addWidget(self.before,1)
        self.split.addWidget(self.before_holder);self.before_holder.hide()
        self.canvas=Canvas();self.split.addWidget(self.canvas)
        self.canvas.cellPressed.connect(self.begin_stroke);self.canvas.cellMoved.connect(self.drag_stroke);self.canvas.cellOpened.connect(self.open_cell);self.canvas.strokeFinished.connect(self.end_stroke)
        self.canvas.hovered.connect(self.hover)
        self.tiles_split=tiles_panel(self);self.tiles.currentRowChanged.connect(self.tile_chosen)
        self.tiles.itemClicked.connect(lambda *_:self.map_tabs.setCurrentIndex(1) if self.map_tabs.currentIndex()==0 else None)
        self.panel_stack=QStackedWidget()
        self.across=QSplitter();self.across.setChildrenCollapsible(False)
        for widget,least in ((self._map_list(),190),(self.split,420),(self.panel_stack,324)):widget.setMinimumWidth(least);self.across.addWidget(widget)
        self.across.setStretchFactor(1,1);self.across.setSizes([240,860,324])
        root=QWidget();set_margins(QVBoxLayout(root),M,0).addWidget(self.across);self.setCentralWidget(root)

    def _map_list(self):
        root=QWidget();box=set_margins(QVBoxLayout(root),0,M)
        self.search=QLineEdit();self.search.setPlaceholderText("Find a map");self.search.setClearButtonEnabled(True);self.search.setToolTip("Type a name, or the number of an area, such as 1F");box.addWidget(self.search)
        self.areas=MapList();self.areas.setHeaderHidden(True);self.areas.setIndentation(14);self.areas.setUniformRowHeights(True);box.addWidget(self.areas,1)
        self.fill_areas();self.areas.setCurrentItem(self.areas.topLevelItem(0))
        self.areas.currentItemChanged.connect(self.area_selected);self.areas.itemClicked.connect(self.area_clicked)
        self.search.textChanged.connect(self.filter_areas)
        from .new_map_editor import open_new_map,delete_map
        line=set_margins(QHBoxLayout(),0,M);box.addLayout(line)
        add=QPushButton("New map…");add.clicked.connect(lambda:open_new_map(self));line.addWidget(add,1)
        self.delete_map_button=QPushButton("Delete…");self.delete_map_button.clicked.connect(lambda:delete_map(self));line.addWidget(self.delete_map_button,1)
        return root

    def _build_status(self):
        bar=self.statusBar();bar.setSizeGripEnabled(False)
        self.position=QLabel();self.position.setContentsMargins(M,0,M,0);bar.addWidget(self.position,1)
        self.storage_budget=QToolButton();self.storage_budget.setAutoRaise(True);self.storage_budget.setText("Free space for maps: counting…")
        self.storage_budget.clicked.connect(self.show_storage_details);bar.addPermanentWidget(self.storage_budget)
        self.drawing_timer=QTimer(self);self.drawing_timer.setSingleShot(True);self.drawing_timer.setInterval(500);self.drawing_timer.timeout.connect(self.show_drawings)
        self.budget_timer=QTimer(self);self.budget_timer.setSingleShot(True);self.budget_timer.setInterval(250);self.budget_timer.timeout.connect(self.update_storage_budget)
        self.target.currentIndexChanged.connect(lambda:self.budget_timer.start())
        # A message covers the position under the mouse, so it leaves by itself.
        self.message_timer=QTimer(self);self.message_timer.setSingleShot(True);self.message_timer.setInterval(10000);self.message_timer.timeout.connect(bar.clearMessage)
        bar.messageChanged.connect(lambda text:self.message_timer.start() if text else self.message_timer.stop())

    def fill_areas(self):
        """Maps, with their setups below them when there is more than one."""
        self.areas.clear();self.area_items={};self.map_items={};self.last_area={}
        for a in ordered_map_areas(self.rom):
            if a.layout_id in self.map_items:continue
            top=QTreeWidgetItem(self.areas,[a.name]);top.setData(0,Qt.ItemDataRole.UserRole,a.id)
            self.map_items[a.layout_id]=top;self.last_area[a.layout_id]=a.id
            members=self.rom.shared_areas(a.layout_id)
            # Some maps have several numbers for one and the same setup. One line is enough for those.
            same=len({(self.rom.areas[i].offset,self.rom.areas[i].header) for i in members})==1
            for i in members:
                self.area_items[i]=top
                if len(members)>1 and not same:
                    item=QTreeWidgetItem(top);item.setData(0,Qt.ItemDataRole.UserRole,i);self.area_items[i]=item

    def name_areas(self):
        """Setups can be renamed."""
        for area_id,item in self.area_items.items():
            setup=info(self.project,area_id)
            if item.parent():item.setText(0,setup['name'])
            item.setToolTip(0,f"{self.rom.areas[area_id].name}\n{setup['meaning']}\nArea ${area_id:02X}")

    def area_clicked(self,item,_=0):
        """Open a map with its setups in sight. The arrow keys pass over it without this."""
        if not item.childCount() or self.area_items[self.area_id] is item:return
        item.setExpanded(True);self.areas.blockSignals(True);self.areas.setCurrentItem(self.area_items[self.area_id]);self.areas.blockSignals(False)
        self.areas.viewport().update()

    def filter_areas(self,text):
        query=text.strip().lower().removeprefix('$').replace("'",'’')
        for layout,top in self.map_items.items():
            members=self.rom.shared_areas(layout);whole=query in top.text(0).lower().replace("'",'’');found=whole
            for a in members:
                match=whole or query==f'{a:02x}' or query in info(self.project,a)['name'].lower().replace("'",'’');found=found or match
                if self.area_items[a] is not top:self.area_items[a].setHidden(not match)
            top.setHidden(not found)
            if query and len(members)>1:top.setExpanded(not whole)
        if not query:self.areas.scrollToItem(self.areas.currentItem())

    def select_area(self,area_id):
        self.sync_project_catalog()
        self.search.clear();self.end_stroke();self.selection.reset()
        layout=self.rom.areas[area_id].layout_id;self.last_area[layout]=area_id
        self.areas.blockSignals(True);self.areas.setCurrentItem(self.area_items[area_id]);self.areas.scrollToItem(self.area_items[area_id]);self.areas.blockSignals(False)
        self.area_id=area_id;self.project.area_id=area_id
        self.refresh();self.fit_views()

    def show_map_details(self):
        self.show_panel('Tiles');self.map_tabs.setCurrentIndex(0);self.map_technical.toggle.setChecked(True)

    def show_contents(self,page):
        self.tool.setCurrentText('Objects');self.object_editor.tabs.setCurrentIndex(page+1)

    def show_panel(self,name):
        if name=='Contents':name='Objects'
        show_mode(self,name)

    def show_storage_details(self):
        self.update_storage_budget()
        QMessageBox.information(self,'Free space for maps',getattr(self,'storage_detail','Still counting…'))

    def tile_chosen(self,row):
        self.brush=max(0,row);self.show_tile()

    def show_tile(self):
        item=self.tiles.item(self.brush)
        if item is None:return
        self.tile_picture.setPixmap(item.icon().pixmap(32,32).scaled(48,48,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.FastTransformation))
        self.tile_name.setText(f'Tile ${self.brush:02X}');self.tile_text.setText(item.toolTip().split(' · ',1)[-1])

    def error(self,error):
        QMessageBox.warning(self,"MysticForge",str(error))

    def area_selected(self,current,previous=None):
        if not current:return
        self.end_stroke()
        self.selection.reset()
        area=current.data(0,Qt.ItemDataRole.UserRole);layout=self.rom.areas[area].layout_id
        if self.area_items[area] is current:self.last_area[layout]=area      # A map without a chosen setup opens the one used last.
        self.area_id=self.last_area[layout];self.project.area_id=self.area_id
        self.refresh();self.fit_views()

    def tool_changed(self,name):
        if name in ("Artwork","Overworld routes") and self.rom.areas[self.area_id].layout_id!=0:
            self.tool.setCurrentText("Pencil");return
        self.canvas.art_preview=None
        self.canvas.object_preview=None
        if name=='Objects' and self.rom.areas[self.area_id].layout_id and not self.project.objects(self.area_id):self.object_editor.mode.setCurrentIndex(1)
        if name=="Artwork":self.landmark_editor.refresh()
        if name!="Entrances":self.connection_panel.move_button.setChecked(False)
        if name in self.tool_actions:self.tool_actions[name].setChecked(True)
        if name not in MODE_OF:self.last_drawing=name
        self.end_stroke()
        if name not in ("Select","Move selection","Stamp"):self.selection.reset()
        show_mode(self,MODE_OF.get(name,'Tiles'))
        if name=='Rewards & encounters' and self.object_editor.tabs.currentIndex()==0:self.object_editor.tabs.setCurrentIndex(1)
        self.show_connections.setChecked(name=='Entrances')
        if name!='Entrances':
            self.arrival=None;self._drag_entrance=None;self.canvas.arrival=None
        if hasattr(self,"render_timer"):self.refresh_map()

    def connections_toggled(self,enabled):
        self.refresh_map()

    def commit_changes(self,changes,label):
        """Apply edits as one undo step. False means they were refused."""
        self.end_stroke()
        if not changes:return True
        try:
            for key,(_,new) in changes.items():self.project.set(key,new)
        except ValueError as error:
            for key,(old,_) in changes.items():self.project.set(key,old)
            self.error(error);return False
        if not only_drawings(changes) and not self.accept_changes(changes):return False
        self.stack.push(EditCommand(self,changes,label,applied=True));return True

    def edited(self,changes):
        """Show edits. While someone draws, the drawing window follows at once and the map when the mouse rests."""
        windows=[w for w in (getattr(self,n,None) for n in ('metatile_window','battle_window')) if w is not None and w.isVisible()]
        if not windows or not only_drawings(changes):self.refresh();return
        self.update_title()
        for window in windows:window.redraw()
        if any(kind=="terrain_graphic" for kind,_,_ in changes):self.drawing_timer.start()

    def show_drawings(self):
        window=getattr(self,'metatile_window',None)
        if window is not None and window.canvas.draft is not None:self.drawing_timer.start()
        else:self.refresh(drawings=True)

    def accept_changes(self,changes):
        """Take applied edits back if the project could not be saved with them."""
        project=self.project
        try:project.validate_expansion();return True
        except (ValueError,KeyError,IndexError,TypeError) as error:problem=error
        for key,(old,_) in changes.items():project.set(key,old)
        try:project.validate_expansion()
        except (ValueError,KeyError,IndexError,TypeError):
            # It was invalid before this edit. Refusing everything would only
            # stop the user from repairing it.
            for key,(_,new) in changes.items():project.set(key,new)
            return True
        self.refresh()
        self.error(f"This change was not made, because something else in the project depends on it:\n\n{problem}")
        return False

    def deselect(self):
        if self.cancel_stroke():return
        self.canvas.object_preview=None
        if hasattr(self,'object_editor') and self.tool.currentText()=='Objects':self.object_editor.mode.setCurrentIndex(0)
        self.canvas.art_preview=None
        if hasattr(self,"landmark_editor"):
            self.landmark_editor.drag_index=None
            if self.tool.currentText()=="Artwork":self.landmark_editor.mode.setCurrentIndex(1)
        self.selection.reset();self.refresh_map()

    def copy_selection(self,cut=False):
        try:
            self.selection.stamp=self.selection.capture()
            if cut:self.commit_changes(self.selection.clear_changes(),"Cut terrain selection")
            self.statusBar().showMessage("Terrain copied. Choose Stamp or Ctrl+V and click to paste. Cut/move fills the source with the current brush.")
        except ValueError as error:self.error(error)

    def save_stamp(self):
        try:
            stamp=self.selection.capture()
            name,_=QFileDialog.getSaveFileName(self,"Save terrain stamp",str(user_directory()/"My stamp.ffmqstamp.json"),"Terrain stamp (*.ffmqstamp.json)")
            if name:stamp.save(name)
        except (OSError,ValueError) as error:self.error(error)

    def load_stamp(self):
        name,_=QFileDialog.getOpenFileName(self,"Load terrain stamp",str(user_directory()),"Terrain stamp (*.json)")
        if not name:return
        try:
            self.selection.stamp=Stamp.load(name);self.tool.setCurrentText("Stamp")
            self.statusBar().showMessage("Click the map to place the loaded stamp.")
        except (OSError,ValueError,TypeError) as error:self.error(error)

    def preset_changed(self,name):
        if self._refreshing or name=="Custom":return
        self.end_stroke();self.project.set_preset(name);self.select_aquaria_variant();self.refresh()

    def select_aquaria_variant(self):
        # UI convenience between the existing frozen/thawed area records.
        # This does not modify game transitions or claim to emulate event scripts.
        if self.area_id in (24,25):
            target=25 if 2 in self.project.flags else 24
            self.select_area(target)

    def toggle_flag(self,flag,enabled):
        if self._refreshing:return
        self.end_stroke()
        if enabled:self.project.flags.add(flag)
        else:self.project.flags.discard(flag)
        self.preset.setCurrentText("Custom");self.select_aquaria_variant();self.refresh()

    def action_flag_changed(self,item):
        if item.column()!=0 or self._refreshing:return
        self.toggle_flag(item.data(Qt.ItemDataRole.UserRole),item.checkState()==Qt.CheckState.Checked)

    def compare_changed(self,enabled):
        self.before_holder.setVisible(enabled);self.before.zoom=self.canvas.zoom;self.refresh_map();QTimer.singleShot(0,self.fit_views)

    def toggle_grid(self,enabled):
        for canvas in (self.canvas,self.before):canvas.grid=enabled;canvas.viewport().update()

    def fit_views(self):
        if self.compare.isChecked():
            width=max(1,self.split.width()//2)
            self.split.setSizes([width,width])
        for canvas in (self.canvas,self.before):canvas.apply_zoom()

    def sync_project_catalog(self):
        """Update map navigation before selecting an area from a loaded project."""
        if self.rom is not self.project.rom:
            self.rom=self.project.rom;self.renderer=Renderer(self.rom);self.connections=Connections(self.rom)
            self.areas.blockSignals(True);self.fill_areas()
            if self.area_id>=len(self.rom.areas):self.area_id=0;self.project.area_id=0
            self.areas.setCurrentItem(self.area_items[self.area_id]);self.areas.blockSignals(False)

    def refresh(self,drawings=False):
        """Show the project again. With drawings, only pictures changed and their windows already show them."""
        self.sync_project_catalog()
        if self._refreshing:return
        self._refreshing=True;counting=self.budget_timer.isActive()
        try:
            area=self.rom.areas[self.area_id];attrs=self.rom.attributes[area.attributes_id]
            is_world=area.layout_id==0
            for tool in ('Artwork','Overworld routes'):
                action=self.tool_actions[tool];action.setEnabled(is_world);action.setToolTip(action.data() if is_world else WORLD_ONLY)
                self.tool.model().item(self.tool.findText(tool)).setEnabled(is_world)
            if not is_world and self.tool.currentText() in ('Artwork','Overworld routes'):self.tool.setCurrentText('Pencil')
            members=self.rom.shared_areas(area.layout_id);setup=info(self.project,self.area_id)
            self.name_areas();self.heading.setText(f"{area.name}: {setup['name']}" if len(members)>1 else area.name)
            self.version_hint.setText(setup['meaning']);self.map_size.setText(f'{attrs.width} × {attrs.height} tiles')
            for flag,check in self.flag_checks.items():check.setChecked(flag in self.project.flags)
            selected=self.target.currentData()
            layout_id=self.project.layout_id(self.area_id)
            self.target.clear();self.target.addItem("Its own terrain" if layout_id>=44 else "The whole map",("layout",layout_id))
            self.copy_terrain_button.setEnabled(self.area_id not in self.project.newmaps)
            self.copy_terrain_button.setText('Terrain is independent' if self.area_id in self.project.newmaps else 'Use the shared terrain again…' if layout_id>=44 else 'Make terrain independent…')
            added=self.area_id in self.project.newmaps
            for control in (self.delete_map_button,self.delete_map_action):control.setEnabled(added)
            self.delete_map_button.setToolTip('Delete this map' if added else 'Only maps you added can be deleted')
            self.copy_terrain_button.setToolTip('Go back to the terrain this map had before it was made independent.' if layout_id>=44 else 'Give this setup its own copy of the terrain. Story changes, graphics and entrances stay shared.')
            actions=self.rom.area_actions[self.area_id]
            self.actions_table.setRowCount(len(actions))
            for row,action in enumerate(actions):
                enabled=action.flag in self.project.flags
                check=QTableWidgetItem(flag_label(action.flag));check.setData(Qt.ItemDataRole.UserRole,action.flag)
                check.setFlags(check.flags()|Qt.ItemFlag.ItemIsUserCheckable);check.setCheckState(Qt.CheckState.Checked if enabled else Qt.CheckState.Unchecked)
                check.setToolTip(check.text());self.actions_table.setItem(row,0,check)
                names={0x22:"Map change",0x23:"Metatile replacement",0x24:"Palette",0x28:"NPC group"}
                for column,text in enumerate((names.get(action.opcode,f"Action ${action.opcode:02X}"),f"${action.value:02X}"),1):
                    self.actions_table.setItem(row,column,QTableWidgetItem(text))
                if action.opcode==0x22:self.target.addItem('',("change",action.value))
            if selected is not None:
                # findData does not find pairs in every version of Qt.
                index=next((i for i in range(self.target.count()) if self.target.itemData(i)==selected),-1)
                if index>=0:self.target.setCurrentIndex(index)
            name_targets(self)
            self.full_aquaria.setVisible(self.area_id in (24,25))
            atlas,props,state=self.renderer.metatiles(self.project,self.area_id)
            self._state=state
            brush=self.brush
            # Use rendered inputs rather than edit counts: undo, palette changes,
            # private sets and project switches must all invalidate correctly.
            thumbnail_key=(self.rom,area.header,atlas.tobytes(),props.tobytes(),state.flags,
                           self.project.palette(state.palette)[0])
            if getattr(self,'_thumbnail_key',None)!=thumbnail_key:
                self.tiles.blockSignals(True)
                self.tiles.clear()
                from .tile_previews import thumbnails,tile_icon,description
                previews,bg_description=thumbnails(self.renderer,self.project,self.area_id,atlas,state)
                for index in range(128):
                    transparent=bool((atlas[index,:,:,3]==0).any())
                    entrance=int(props[index,1])&0xe0==0x80
                    item=QListWidgetItem(tile_icon(previews[index],transparent,entrance),"")
                    item.setToolTip(description(index,props[index],transparent,bg_description))
                    self.tiles.addItem(item)
                self.tiles.setCurrentRow(brush)
                self.tiles.blockSignals(False)
                self._thumbnail_key=thumbnail_key
            else:
                self.tiles.blockSignals(True);self.tiles.setCurrentRow(brush);self.tiles.blockSignals(False)
            self.brush=brush;self.show_tile()
            self.tile_label.setText(f"Tile set ${self.project.tileset(self.area_id):02X}, palette ${state.palette:02X}")
            for index,value in enumerate(self.project.palette(state.palette)):
                item=QTableWidgetItem();item.setBackground(QColor(*color_rgb(value)));item.setFlags(Qt.ItemFlag.ItemIsEnabled);item.setToolTip(f"Colour ${index:02X}, value ${value:04X}")
                self.palette_table.setItem(index//8,index%8,item)
            self.details.setText("\n".join([f"Area ${self.area_id:02X}, layout ${layout_id:02X}",f"Area record at ${area.offset:06X} in the file",f"{len(self.project.objects(self.area_id))} of {self.project.object_capacity(self.area_id)} object slots used",setup['evidence'],*state.warnings]))
            self.object_editor.refresh()
            self.property_editor.refresh()
            self.world_editor.refresh();self.content_editor.refresh()
        finally:self._refreshing=False
        self.drawing_timer.stop();self.refresh_map();self.update_title()
        if drawings:
            # Refilling the lists starts a count of the free space, which drawings do not change.
            if not counting:self.budget_timer.stop()
            return
        self.budget_timer.start()
        # Closed windows catch up when they are opened again.
        for name,update in (("database_window","project_changed"),("metatile_window","refresh"),("battle_window","refresh")):
            window=getattr(self,name,None)
            if window is not None and window.isVisible():getattr(window,update)()

    def update_storage_budget(self):
        from .layout_storage import plan_layouts
        try:
            plan=plan_layouts(self.project,strict=False)
            resource=self.project.layout_id(self.area_id)
            if self.project.expanded:
                pool=plan.pools[0]
                self.storage_detail=f'1 MiB expanded ROM export. Layout ${resource:02X}: {plan.sizes[resource]:,} compressed bytes.\nNew storage used: {pool.used:,} / {pool.capacity:,} bytes of actual exported data and tables. No whole content banks are reserved.\nIndependent terrain slots: {len(self.project.layout_copies)} / 20.\nOriginal files remain unchanged. BPS supports expanded export; IPS does not.\nPrivate metatile sets: {len(self.project.content["sets"])} / 16. Shared new destination slots: {len(self.project.content["entrances"])+len(self.project.newmaps)} / 39 (doors and map entries). New maps: {len(self.project.newmaps)} / 8. Private sprite sets: {len(self.project.sprite_sets)}.\nNew overworld locations: {len(self.project.world["nodes"])} / 7. Expanded routes: up to 128 segments each.\nExtra objects: up to 16 stored records on smaller field maps. Original larger lists keep their capacity. State patches and source graphics retain their existing limits.'
                self.storage_detail+='\n\nExpanded storage breakdown:\n'+'\n'.join(f'{name}: {size:,} bytes' for name,size in plan.storage['categories'].items() if size)+'\nLargest free bank-local terrain block: '+f'{plan.storage["largest_layout_gap"]:,} bytes.\nUnused gaps are repacked on each export. Individual resource limits still apply; total free space is not a promise that any one resource can grow by that amount.'
                self.show_budget(f'Free space for maps: {pool.free:,} bytes');return
            original=self.rom.layouts[resource]
            pool=next(p for p in plan.pools if resource in p.ids)
            blocked=[p for p in plan.pools if p.free<0]
            target=self.target.currentData()
            prefix='State patch uses fixed storage. ' if target and target[0]=='change' else ''
            text=f'{prefix}Layout ${resource:02X}: {plan.sizes[resource]:,} compressed bytes (original slot {original.end-original.start:,}) · Shared pool: {pool.used:,} / {pool.capacity:,}'
            if blocked:
                text+=' · Export blocked: '+', '.join(f'pool ${p.ids[0]:02X}–${p.ids[-1]:02X} is {-p.free:,} bytes over' for p in blocked)
                role='error'
            else:
                text+=f' · {pool.free:,} bytes available after repacking'
                if pool.repack:text+=' · Export will repack this pool'
                role='warning' if pool.free<128 else ''
            self.storage_detail=text+'\n\nCompression depends on tile patterns, not walkable area. Repacking shares verified storage with other maps; no ROM expansion is used.'
            self.show_budget('The maps no longer fit in the ROM' if blocked else f'Free space for maps: {pool.free:,} bytes',role)
        except ValueError as error:
            self.storage_detail=str(error);self.show_budget('The free space cannot be counted','error')

    def show_budget(self,text,role=''):
        self.storage_budget.setText(text);self.storage_budget.setToolTip('Click to see how the space is used');mark(self.storage_budget,role=role)

    def render_area(self,area_id,flags=None):
        return self.renderer.area(self.project,area_id,flags,backgrounds=self.backgrounds.isChecked(),
                                  sprites=self.sprite_art.isChecked(),show_hidden=self.hidden_sprites.isChecked(),frame=self.frame.value())

    def play_changed(self,enabled):
        self._play_start=time.monotonic();self._play_frame=self.frame.value()
        if enabled:self.animation_timer.start()
        else:self.animation_timer.stop()

    def frame_changed(self):
        if not self._advancing:
            self._play_start=time.monotonic();self._play_frame=self.frame.value()
        self.refresh_map()

    def advance_frame(self):
        self._advancing=True
        try:
            frame=min(self.frame.maximum(),self._play_frame+int((time.monotonic()-self._play_start)*60))
            self.frame.setValue(frame)
            if frame==self.frame.maximum():self.play.setChecked(False)
        finally:self._advancing=False

    def aquaria_section(self,area_id):
        if area_id not in (24,25) or self.full_aquaria.isChecked():return None
        return QRectF(0 if area_id==24 else 512,0,512,512)

    def refresh_map(self):
        if self._refreshing:return
        rgba,atlas,props,state=self.render_area(self.area_id)
        self._state=state;self.canvas.set_image(rgba,self.aquaria_section(self.area_id))
        name_targets(self)
        self._terrain_sources=self.renderer.terrain_sources(self.area_id,atlas,state,self.backgrounds.isChecked())
        area=self.rom.areas[self.area_id];attrs=self.rom.attributes[area.attributes_id]
        self.canvas.objects=self.project.objects(self.area_id) if self.object_overlay.isChecked() or self.tool.currentText()=="Objects" else ()
        self.connections.project=self.project
        entries=self.connections.for_area(self.area_id,state,props)
        self.connection_panel.update_entries(entries)
        self.canvas.connections=entries if self.show_connections.isChecked() and self.tool.currentText()=="Entrances" else ()
        self.canvas.arrival=self.arrival[1:] if self.arrival and self.arrival[0]==self.area_id and self.show_connections.isChecked() and self.tool.currentText()=="Entrances" else None
        self.canvas.selection_rect=None
        selected=self.object_editor.selected
        if self.tool.currentText()=="Objects" and 0<=selected<len(self.project.objects(self.area_id)):
            obj=self.project.objects(self.area_id)[selected]
            self.canvas.selection_rect=QRectF((obj[3]&63)*16,(obj[2]&63)*16,16,16)
        elif self.tool.currentText()=="Entrances" and self.connection_panel.entry() is not None:
            entry=self.connection_panel.entry();self.canvas.selection_rect=QRectF(entry.x*16,entry.y*16,16,16)
        elif self.selection.rect:
            x,y,width,height=self.selection.rect
            self.canvas.selection_rect=QRectF(x*16,y*16,width*16,height*16)
        self.canvas.properties=props;self.canvas.cells=bytes(state.cells[int(i)] for i in self._terrain_sources);self.canvas.map_width=attrs.width
        self.canvas.traversal_overlay=self.property_editor.overlay.currentIndex() if self.tool.currentText()=="Tile behavior" else 0
        if self.tool.currentText()=="Tile behavior" and self.canvas.traversal_overlay:
            self.canvas.objects=tuple(o for o in self.project.objects(self.area_id) if o[0] in self.project.flags)
        from .world_expansion import routes as world_routes,nodes as world_nodes,route_data
        self.canvas.world_paths=();self.canvas.world_nodes=()
        if area.layout_id==0 and self.world_editor.overlay.isChecked() and self.tool.currentText()=="Overworld routes":
            selected=self.world_editor.route()
            self.canvas.world_paths=tuple((route_points(self.project,r),route_available(self.project,r),r==selected) for r in world_routes(self.project) if route_data(self.project,r)[0])
            self.canvas.world_nodes=tuple((node,*node_position(self.project,node)) for node in world_nodes(self.project))
        self.canvas.show_properties=self.collision.isChecked()
        self.canvas.patch_rect=None
        target=self.target.currentData()
        if target and target[0]=="change":
            patch=self.rom.changes[target[1]]
            self.canvas.patch_rect=QRectF(patch.x*16,patch.y*16,patch.width*16,patch.height*16)
            active=any(a.opcode==0x22 and a.value==patch.id for a in state.applied)
            self.shared.setText("You are painting a change that the story makes to this map. "+("The yellow outline shows where it is." if active else "It does not show yet: tick its flag under Technical details below."))
        else:
            users=self.project.shared_areas(self.project.layout_id(self.area_id))
            self.shared.setText("No other setup uses this terrain." if len(users)==1 else f"{len(users)} setups share this terrain. Painting here changes all of them.")
        if self.compare.isChecked():
            before_area=24 if self.area_id==25 else self.area_id
            self.before.set_image(self.render_area(before_area,self.rom.initial_flags)[0],self.aquaria_section(before_area))
        self.canvas.viewport().update()

    def visible_bounds(self):
        """First and last cell on screen. Aquaria usually shows half its layout."""
        attrs=self.rom.attributes[self.rom.areas[self.area_id].attributes_id]
        section=self.aquaria_section(self.area_id)
        left,right=(0,attrs.width) if section is None else (int(section.left())//16,int(section.right())//16)
        return left,0,right-1,attrs.height-1

    def visible_cell(self,x,y):
        left,top,right,bottom=self.visible_bounds()
        return left<=x<=right and top<=y<=bottom

    def edit_key(self,x,y):
        area=self.rom.areas[self.area_id];attrs=self.rom.attributes[area.attributes_id]
        if not self.visible_cell(x,y):return None
        source=self.terrain_source(x,y);x,y=source%attrs.width,source//attrs.width
        kind,resource=self.target.currentData()
        if kind=="layout":return(kind,resource,y*attrs.width+x)
        patch=self.rom.changes[resource]
        if not (patch.x<=x<patch.x+patch.width and patch.y<=y<patch.y+patch.height):return None
        return(kind,resource,(y-patch.y)*patch.width+x-patch.x)

    def terrain_source(self,x,y):
        attrs=self.rom.attributes[self.rom.areas[self.area_id].attributes_id]
        sources=getattr(self,"_stroke_sources",None)
        if sources is None:sources=self._terrain_sources
        return int(sources[y*attrs.width+x])

    def hover(self,x,y):
        if not self.visible_cell(x,y):x=y=-1
        if self.tool.currentText()=='Objects' and self.object_editor.placing():
            self.object_editor.palette.hover(x,y);return
        if self.tool.currentText()=="Artwork" and hasattr(self,"landmark_editor"):
            self.landmark_editor.hover_map(x,y);return
        attrs=self.rom.attributes[self.rom.areas[self.area_id].attributes_id]
        self.position.clear()
        if 0<=x<attrs.width and 0<=y<attrs.height:
            value=self._state.cells[self.terrain_source(x,y)]
            self.position.setText(f"X {x}   Y {y}   Tile ${value&127:02X}"+("   Upper pass" if value&128 else ""))

    def begin_stroke(self,x,y,pick=False):
        self.play.setChecked(False)
        self.end_stroke()
        self._placing_entrance=False;self._drag_object=-1
        # A press beside the map starts nothing, whatever the pointer does next.
        if not self.visible_cell(x,y):self.canvas.drawing=False;return
        self._stroke_sources=self._terrain_sources.copy()
        self._last_cell=(x,y)
        attrs=self.rom.attributes[self.rom.areas[self.area_id].attributes_id]
        if not pick and self.tool.currentText()=="Pencil" and self.paint_triggers.isChecked() and self.rom.areas[self.area_id].layout_id!=0:
            props=bytearray(self.project.fixed("properties",self.project.tileset(self.area_id)))
            for a,b in self._state.remaps:props[a*2:a*2+2]=props[b*2:b*2+2]
            if props[self.brush*2+1]==0x80:
                self._placing_entrance=True
                key=self.edit_key(x,y)
                if key is None or key[0]!="layout":self.error("Choose Base terrain to place a new entrance.");return
                sx,sy=self.terrain_source(x,y)%attrs.width,self.terrain_source(x,y)//attrs.width
                for row,e in enumerate(self.connection_panel.entries):
                    if (e.x,e.y)==(x,y) and self.connection_panel.destination_key(e) is not None:
                        self.connection_panel.table.selectRow(row);self.connection_panel.choose_destination();return
                from .expanded_content_editor import new_entrance
                new_entrance(self,(sx,sy));return
        if self.tool.currentText()=="Artwork":
            if self.rom.areas[self.area_id].layout_id==0:self.landmark_editor.press_map(x,y,pick)
            return
        if self.tool.currentText()=="Entrances":
            if self.connection_panel.move_button.isChecked():
                selected=self.connection_panel.entry()
                if selected is None or (x,y)!=(selected.x,selected.y):
                    self.connection_panel.move_to(x,y);return
                self.connection_panel.move_button.setChecked(False)
            entries=self.connection_panel.entries
            hits=[i for i,e in enumerate(entries) if (e.x,e.y)==(x,y)]
            if hits:
                self.connection_panel.selecting_on_canvas=True
                try:
                    self.connection_panel.table.selectRow(hits[0]);self.connection_panel.locate()
                finally:self.connection_panel.selecting_on_canvas=False
                self.show_panel('Entrances')
                if not pick:
                    self.connection_panel.move_feedback.setText('Drag to a new tile, then release.')
                    self._drag_entrance=entries[hits[0]];self._entrance_drop=(x,y)
            return
        if self.tool.currentText()=="Rewards & encounters":return
        if self.tool.currentText()=="Overworld routes":
            if self.rom.areas[self.area_id].layout_id==0:
                from .world_expansion import nodes
                nearby=[n for n in nodes(self.project) if max(abs(node_position(self.project,n)[0]-x),abs(node_position(self.project,n)[1]-y))<=1]
                if nearby:self.world_editor.node.setValue(min(nearby,key=lambda n:abs(node_position(self.project,n)[0]-x)+abs(node_position(self.project,n)[1]-y)))
            return
        if self.tool.currentText()=="Tile behavior":
            self.property_editor.click(x,y,pick);return
        if not pick and self.tool.currentText() in ("Select","Stamp","Move selection"):
            try:self.selection.begin(x,y)
            except ValueError as error:self.error(error)
            return
        if self.tool.currentText()=="Objects":
            if self.object_editor.placing() and not pick:
                self._drag_object=-1;self.object_editor.palette.place(x,y);return
            if pick:self.object_editor.mode.setCurrentIndex(0)
            objects=self.project.objects(self.area_id)
            hits=[i for i,obj in enumerate(objects) if (obj[3]&63,obj[2]&63)==(x,y)]
            visible=[i for i in hits if objects[i][0] in self.project.flags]
            selected=self.object_editor.selected
            chosen=selected if selected in hits else (visible or hits or [-1])[-1]
            self.object_editor.list.setCurrentRow(chosen)
            self.object_editor.open_content(chosen)
            self._drag_object=chosen if not pick else -1
            return
        if pick or self.tool.currentText()=="Eyedropper":
            value=self._state.cells[self.terrain_source(x,y)];self.brush=value&127;self.tiles.setCurrentRow(self.brush);self.layer_bit.setChecked(bool(value&128));return
        if self.tool.currentText()=="Fill":
            origin=self.edit_key(x,y)
            if origin is None:return
            old=self.project.get(origin);queue=deque([(x,y)]);seen=set()
            while queue:
                point=queue.popleft()
                if point in seen:continue
                seen.add(point);key=self.edit_key(*point)
                if key is None or self.project.get(key)!=old:continue
                self.paint_cell(*point)
                px,py=point;queue.extend(((px-1,py),(px+1,py),(px,py-1),(px,py+1)))
            self.end_stroke()
        elif self.tool.currentText()=="Pencil":self.paint_cell(x,y)

    def drag_stroke(self,x,y):
        if getattr(self,"_placing_entrance",False):return
        inside=self.visible_cell(x,y)
        if self.tool.currentText()=="Tile behavior":
            if self.property_editor.mode.currentIndex() in (2,4):
                x0,y0=getattr(self,'_last_cell',(x,y));steps=max(abs(x-x0),abs(y-y0),1)
                for step in range(1,steps+1):
                    cell=round(x0+(x-x0)*step/steps),round(y0+(y-y0)*step/steps)
                    if self.visible_cell(*cell):self.property_editor.click(*cell,drag=True)
                self._last_cell=(x,y)
            return
        if self.tool.currentText()=="Artwork":
            self.landmark_editor.move_map(*((x,y) if inside else (-1,-1)));return
        if self.tool.currentText()=="Entrances":
            if not inside:x=y=-1
            if getattr(self,"_drag_entrance",None) is not None:
                self._entrance_drop=(x,y)
                self.canvas.arrival=(x,y);self.canvas.viewport().update()
            return
        if self.tool.currentText() in ("Select","Move selection"):
            left,top,right,bottom=self.visible_bounds()
            self.selection.drag(max(left,min(x,right)),max(top,min(y,bottom)));return
        if self.tool.currentText()=="Objects":
            if self.object_editor.placing():return
            index=getattr(self,"_drag_object",-1)
            if index<0 or not inside:return
            changes=field_changes(self.project,self.area_id,index,{"X":x,"Y":y})
            for key,(old,new) in changes.items():
                self.stroke[key]=(self.stroke.get(key,(old,new))[0],new);self.project.set(key,new)
            self.refresh_map();return
        if self.tool.currentText()!="Pencil":return
        # Bresenham interpolation avoids gaps when mouse events are coalesced.
        x0,y0=getattr(self,"_last_cell",(x,y))
        dx,dy=abs(x-x0),-abs(y-y0)
        sx,sy=(1 if x0<x else -1),(1 if y0<y else -1)
        error=dx+dy
        while True:
            self.paint_cell(x0,y0)
            if (x0,y0)==(x,y):break
            doubled=2*error
            if doubled>=dy:error+=dy;x0+=sx
            if doubled<=dx:error+=dx;y0+=sy
        self._last_cell=(x,y)

    def paint_cell(self,x,y):
        if self.tool.currentText() not in ("Pencil","Fill"):return
        key=self.edit_key(x,y)
        if key is None:return
        new=self.brush | (128 if self.layer_bit.isChecked() else 0)
        old=self.project.get(key)
        from .terrain_paint import scenery_value
        try:new=scenery_value(self,old,new)
        except ValueError as error:
            self.statusBar().showMessage(str(error));return
        if old==new:return
        previous=self.stroke.get(key,(old,new))[0]
        self.stroke[key]=(previous,new);self.project.set(key,new)
        self.budget_timer.start()
        if not self.render_timer.isActive():self.render_timer.start()

    def cancel_stroke(self):
        """Drop whatever the mouse is in the middle of. True if there was anything."""
        landmark=getattr(self,"landmark_editor",None)
        active=bool(self.stroke) or getattr(self,"_drag_entrance",None) is not None or self.selection.moving is not None or (landmark is not None and landmark.drag_index is not None)
        # Always end the drag: its cached terrain belongs to the current state.
        self.canvas.drawing=False;self._drag_object=-1;self._drag_entrance=None
        if not active:return False
        if self.selection.moving is not None:self.selection.rect=self.selection.moving[1]
        self.selection.moving=None;self.selection.anchor=None
        if landmark is not None:landmark.drag_index=None;self.canvas.art_preview=None
        for key,(old,_) in self.stroke.items():self.project.set(key,old)
        self.stroke={};self._stroke_sources=None;self.canvas.arrival=None
        self.refresh();self.statusBar().showMessage("Stroke cancelled")
        return True

    def end_stroke(self):
        if hasattr(self,"landmark_editor"):self.landmark_editor.finish_map()
        entry=getattr(self,'_drag_entrance',None)
        self._drag_entrance=None
        if entry is not None:
            drop=self._entrance_drop
            self.canvas.arrival=None
            if drop!=(entry.x,entry.y):
                from .connection_editor import entrance_move_changes
                try:
                    edits=entrance_move_changes(self,entry,*drop)
                    if self.commit_changes(edits,'Drag entrance and trigger tile'):
                        self.connection_panel.move_feedback.setText(f'Entrance moved to ({drop[0]}, {drop[1]}). Undo restores its previous position.')
                    else:self.connection_panel.move_feedback.setText('Entrance not moved.')
                except ValueError as error:
                    self.connection_panel.move_feedback.setText('Entrance not moved: '+str(error))
                    self.statusBar().showMessage(str(error))
            self.refresh_map()
        self.selection.finish()
        self._stroke_sources=None
        if not self.stroke:return
        changes={key:values for key,values in self.stroke.items() if values[0]!=values[1]}
        self.stroke={}
        if changes and self.accept_changes(changes):self.stack.push(EditCommand(self,changes,"Move object" if next(iter(changes))[0] in ("object","extra_object") else f"Paint {len(changes)} cell(s)",applied=True))

    def edit_color(self,row,column,palette=None,parent=None):
        self.end_stroke();key=("palette",self._state.palette if palette is None else palette,row*8+column);old=self.project.get(key)
        chosen=QColorDialog.getColor(QColor(*color_rgb(old)),parent or self,"Change colour on every map with this palette")
        if not chosen.isValid():return
        channels=(chosen.red(),chosen.green(),chosen.blue())
        value=sum(round(channel*31/255)<<shift for channel,shift in zip(channels,(0,5,10)))
        if value!=old:self.stack.push(EditCommand(self,{key:(old,value)},f"Palette ${key[1]:02X}, colour ${key[2]:02X}"))

    def update_title(self):
        name=self.project.path.name if self.project.path else "Untitled project"
        self.setWindowTitle(f"{'* ' if not self.stack.isClean() else ''}{name} — MysticForge · {self.project.base_rom.release.name} · {'1 MiB expanded' if self.project.expanded else '512 KiB'}")

    def save_project(self,save_as=False):
        if not self.confirm_database_edits():return False
        self.end_stroke();path=self.project.path
        if save_as or not path:
            name,_=QFileDialog.getSaveFileName(self,"Save project",str(path or free_name(user_directory(),"My map",".ffmq.json")),"FFMQ project (*.ffmq.json)")
            if not name:return False
            path=Path(name)
        try:
            self.project.save(path);self.stack.setClean();self.update_title()
            from .session import remember_project
            remember_project(self.project)
            if getattr(self,'_recovery_project',None) is self.project:
                try:self._recovery_path.unlink(missing_ok=True)
                except OSError:pass
            return True
        except (OSError,ValueError) as error:self.error(error);return False

    def open_cell(self,x,y):
        """Double-click: the event of a person. With the drawing tools it is just a second click."""
        if self.tool.currentText()!='Objects' or self.object_editor.placing():
            self.begin_stroke(x,y,False);return
        objects=self.project.objects(self.area_id);chosen=self.object_editor.selected
        if 0<=chosen<len(objects) and (objects[chosen][3]&63,objects[chosen][2]&63)==(x,y) and (objects[chosen][5]>>3)&3==0:self.canvas.drawing=False;self.end_stroke();self.object_editor.edit_event()
        else:self.begin_stroke(x,y,False)

    def confirm_database_edits(self):
        if hasattr(self,'event_window') and not self.event_window.settle():return False   # What was typed last.
        return not hasattr(self,"database_window") or self.database_window.confirm_navigation()

    def confirm_discard(self):
        if not self.confirm_database_edits():return False
        self.end_stroke()
        if self.stack.isClean():return True
        answer=QMessageBox.question(self,"Unsaved edits","Save your project edits first?",QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        if answer==QMessageBox.StandardButton.Save:return self.save_project()
        return answer==QMessageBox.StandardButton.Discard

    def recover_autosave(self):
        self.open_project(recovery=True)

    def new_project(self):
        if not self.confirm_discard():return
        self.play.setChecked(False)
        self.close_tools()
        self.tool.setCurrentText('Pencil');self.selection.reset();self.selection.stamp=None
        self.arrival=None;self.brush=0
        self.project=Project(self.project.base_rom);self.area_id=0;self.stack.clear()
        self.last_area={}
        for area in self.project.rom.areas:self.last_area.setdefault(area.layout_id,area.id)
        self.select_area(0);self.landmark_editor.refresh()
        self.preset.setCurrentText('Initial');self.frame.setValue(0);self.compare.setChecked(False)
        self.layer_bit.setChecked(False);self.refresh();self.fit_views()
        self.statusBar().showMessage('New project — original ROM, no edits')

    def close_tools(self):
        """Discard windows that hold selections or snapshots from the old ROM
        catalog, especially IDs belonging to newly created maps."""
        browser=getattr(self,'event_browser',None)
        if browser is not None and browser.inspector is not None:
            browser.inspector.close();browser.inspector.deleteLater()
        for name in ('event_window','event_browser','event_inspector','metatile_window','battle_window','database_window','patch_dialog'):
            widget=getattr(self,name,None)
            if widget is not None:widget.close();widget.deleteLater();delattr(self,name)

    def open_project(self,recovery=False):
        if not self.confirm_discard():return
        name,_=QFileDialog.getOpenFileName(self,"Recover autosave" if recovery else "Open project",str(recovery_directory() if recovery else user_directory()),"FFMQ project (*.json)")
        if not name:return
        from .project import project_release
        release=project_release(name)
        if release is not None and release is not self.project.base_rom.release:self.open_other_version(name,release,recovery);return
        try:
            project=Project.load(self.rom,name)
            if recovery:project.path=None
            events=getattr(self,'event_window',None)
            if events is not None:events.busy=True   # It follows when everything else has.
            self.project=project;self.area_id=project.area_id;self.stack.clear()
            if recovery:self.stack.resetClean()
            self.areas.blockSignals(True);self.select_area(self.area_id);self.areas.blockSignals(False)
            self.preset.setCurrentText("Custom");self.refresh();self.landmark_editor.refresh();self.fit_views()
            if events is not None:events.busy=False;events.project_changed()
            if not recovery:
                from .session import remember_project
                remember_project(project)
        except (OSError,ValueError,TypeError) as error:self.error(error)

    def open_other_version(self,name,release,recovery):
        """The project belongs to the other game version: reopen the editor with that ROM."""
        from .startup import replace_editor,rom_for
        path=rom_for(self,release)
        if path is None:self.statusBar().showMessage(f'This project needs the {release.name} ROM');return
        try:replace_editor(self,path,name,recovery)
        except (OSError,ValueError,TypeError) as error:self.error(error)

    def change_rom(self):
        if not self.confirm_discard():return
        from .startup import ask_rom,replace_editor
        path=ask_rom(self)
        if path is None:return
        try:editor=replace_editor(self,path)
        except (OSError,ValueError,TypeError) as error:self.error(error);return
        editor.statusBar().showMessage(f'New project — original {editor.rom.release.name} ROM, no edits')

    def autosave(self):
        if self.stack.isClean() and not self.stroke:return
        if getattr(self,'_recovery_project',None) is not self.project:
            from uuid import uuid4
            self._recovery_project=self.project
            self._recovery_path=recovery_directory()/f'{self.project.path.stem if self.project.path else "Untitled"}-{uuid4().hex[:12]}.autosave.json'
        path=self._recovery_path
        try:self.project.save(path,autosave=True)
        except (OSError,ValueError,KeyError,IndexError,TypeError) as error:
            # The previous recovery file is untouched. Runs from a timer, so
            # anything that escapes would come back as a dialog every time.
            self.statusBar().showMessage(f"Autosave failed: {error}")

    def export_rom(self):
        if not self.confirm_database_edits():return
        self.end_stroke()
        name,_=QFileDialog.getSaveFileName(self,"Export ROM copy",str(user_directory()/"Mystic Quest edited.sfc"),"SNES ROM (*.sfc)")
        if not name:return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            report=self.project.export(Path(name))
            self.statusBar().showMessage(f"Exported {Path(name).name} · {len(report)} resource write(s)")
        except (OSError,ValueError) as error:self.error(error)
        finally:QApplication.restoreOverrideCursor()

    def export_png(self):
        self.play.setChecked(False)
        name,_=QFileDialog.getSaveFileName(self,"Export current frame",str(user_directory()/f"area-{self.area_id:02X}-frame-{self.frame.value()}.png"),"PNG (*.png)")
        if not name:return
        if Path(name).suffix.lower()!='.png':name+='.png'
        left,top,right,bottom=self.visible_bounds()
        pixels=self.render_area(self.area_id)[0][top*16:(bottom+1)*16,left*16:(right+1)*16].copy()
        if not qimage(pixels).save(name):self.error("Could not save PNG")

    def closeEvent(self,event):
        self.play.setChecked(False)
        if self.confirm_discard():self.window_state.save(self,splitters(self));event.accept()
        else:event.ignore()

def configure_app(app):
    from .branding import ICON
    from . import __version__
    app.setApplicationName("MysticForge");app.setOrganizationName("MysticForge");app.setApplicationVersion(__version__);app.setWindowIcon(QIcon(str(ICON)))
    # The offscreen Windows plugin may not enumerate system fonts. Load a real
    # local font so screenshots and the live application use the same face.
    font_path=Path("C:/Windows/Fonts/segoeui.ttf")
    if font_path.exists():
        QFontDatabase.addApplicationFont(str(font_path))
    from .ui_kit import setup_app
    setup_app(app,org="MysticForge",name="MysticForge")

def unhide(window):
    """A program that is started with a hidden console gets its first window hidden as well."""
    if sys.platform!="win32" or QApplication.platformName()!="windows":return
    from ctypes import windll,c_void_p
    handle=c_void_p(int(window.winId()))
    if not windll.user32.IsWindowVisible(handle):windll.user32.ShowWindow(handle,5)     # SW_SHOW

def main():
    app=QApplication(sys.argv);app.setApplicationName("MysticForge");app.setOrganizationName("MysticForge");configure_app(app)
    from .diagnostics import install
    install()
    from .startup import WelcomeWindow
    window=WelcomeWindow(sys.argv[1] if len(sys.argv)>1 else None)
    window.show();unhide(window)
    # Let Qt display the application before presenting its parented file dialog.
    QTimer.singleShot(100,window.start)
    app.exec()

if __name__=="__main__":main()


