"""The bars, modes and panels around the map; ROM and project behavior stays in its models."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction,QActionGroup,QKeySequence
from PySide6.QtWidgets import QToolBar,QLabel,QWidget,QSizePolicy,QComboBox,QDialog,QVBoxLayout,QPushButton
from .ui_kit import M,tidy

WORLD_ONLY='Only the overworld has these'
MODES=(('Tiles','Tiles','Paint the map, and see how it is set up','P'),('Objects','Objects','Characters, chests and enemies','O'),
       ('Entrances','Entrances','Doors and exits, and where they lead','E'),('Collision','Tile behavior','Where you can walk','C'),
       ('Routes','Overworld routes','Locations and paths on the overworld','R'),('Artwork','Artwork','Pictures on the overworld','A'))
DRAWING=(('Select','Select','Drag to select part of the map','S'),('Pencil','Pencil','Paint with the chosen tile','P'),
         ('Fill','Fill','Fill connected tiles that are the same','F'),('Eyedropper','Pick','Take a tile from the map. Right-click does this with any tool','I'),
         ('Stamp','Stamp','Place what you copied','T'),('Move selection','Move','Drag the selected part somewhere else','M'),
         ('Pan','Pan','Drag the view. The middle mouse button does this with any tool','H'))
MODE_OF={tool:name for name,tool,_,_ in MODES if name!='Tiles'}|{'Rewards & encounters':'Objects'}

def sync_area_choices(combo,w,label):
    """Match a map list to the project, which can gain and lose maps. Keeps the
    chosen map if it still exists, else follows the main window."""
    wanted=[a.id for a in w.rom.areas];chosen=combo.currentData();combo.blockSignals(True)
    try:
        if [combo.itemData(i) for i in range(combo.count())]!=wanted:
            combo.clear()
            for a in w.rom.areas:combo.addItem(label(a),a.id)
            combo.setCurrentIndex(combo.findData(chosen if chosen in wanted else w.area_id))
        else:
            for i,a in enumerate(w.rom.areas):combo.setItemText(i,label(a))
    finally:combo.blockSignals(False)

def bar(w,name):
    toolbar=QToolBar(name);toolbar.setObjectName(name);toolbar.setMovable(False)
    toolbar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu);w.addToolBar(toolbar);return toolbar

def label(toolbar,text):
    words=QLabel(text);words.setContentsMargins(M,0,M,0);toolbar.addWidget(words)

def button(w,toolbar,text,tip,callback):
    action=toolbar.addAction(text);action.setToolTip(tip);action.triggered.connect(lambda *_:callback());return action

def choices(w,toolbar,combo,options):
    """One button for each entry of a list that is not shown itself."""
    combo.setParent(w);combo.hide();group=QActionGroup(w);made=[]
    for i,(text,tip) in enumerate(options):
        action=toolbar.addAction(text);action.setToolTip(tip);action.setCheckable(True);action.setChecked(i==combo.currentIndex())
        action.triggered.connect(lambda checked=False,n=i:combo.setCurrentIndex(n));group.addAction(action);made.append(action)
    combo.currentIndexChanged.connect(lambda index:made[index].setChecked(True) if 0<=index<len(made) else None)
    return made

def toggle(w,text,tip,slot,on=False,key=None):
    action=QAction(text,w);action.setCheckable(True);action.setChecked(on);action.setToolTip(tip+(f' ({key})' if key else ''))
    if key:action.setShortcut(key)
    action.toggled.connect(slot);w.addAction(action);return action

def main_bar(w):
    """The mode, what is shown, and the zoom."""
    top=bar(w,'Main');w.tool_actions={};w.mode_actions={};group=QActionGroup(w);w.last_drawing='Pencil'
    for i,(name,tool,tip,key) in enumerate(MODES):
        action=top.addAction(name);action.setCheckable(True);group.addAction(action);w.mode_actions[name]=action
        # P belongs to the pencil itself. The other modes have one tool, and its letter.
        action.setShortcuts([QKeySequence(f'F{i+1}')]+([QKeySequence(key)] if name!='Tiles' else []))
        action.setToolTip(f'{tip} (F{i+1})');action.setData(action.toolTip())
        action.triggered.connect(lambda checked=False,n=name,t=tool:w.tool.setCurrentText(w.last_drawing if n=='Tiles' else t))
        w.addAction(action);w.view_menu.addAction(action)
        if name!='Tiles':w.tool_actions[tool]=action
    top.addSeparator();w.view_menu.addSeparator();label(top,'Show')
    redraw=lambda *_:w.refresh_map()
    w.backgrounds=toggle(w,'Background','Show the layer behind the map (1)',redraw,True);w.backgrounds.setShortcut('1')
    w.sprite_art=toggle(w,'Characters','Show characters, chests and enemies (2)',redraw,True);w.sprite_art.setShortcut('2')
    w.object_overlay=toggle(w,'Markers','Number every object, also those that are hidden now',redraw,key='3')
    w.collision=toggle(w,'Walls','Mark tiles that block ordinary walking. Collision mode shows more',redraw,key='W')
    w.grid=toggle(w,'Grid','Show the tile grid',w.toggle_grid,key='G')
    w.play=toggle(w,'Animate','Play water, lights and characters',w.play_changed,key='N')
    w.hidden_sprites=toggle(w,'Characters that are hidden now','Show objects whose story flag is off',redraw)
    w.show_connections=toggle(w,'Entrance markers','Mark doors and exits in Entrances mode',w.connections_toggled)
    for action in (w.backgrounds,w.sprite_art,None,w.object_overlay,w.collision,w.grid,w.play):
        if action is None:top.addSeparator();continue
        top.addAction(action);w.view_menu.addAction(action)
    w.view_menu.addActions([w.hidden_sprites,w.show_connections])
    gap=QWidget();gap.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred);top.addWidget(gap)
    w.zoom=QComboBox();w.zoom.setToolTip('Zoom (Ctrl+wheel on the map)');w.zoom.addItem('Fit',None)
    for zoom in w.canvas.ZOOMS:w.zoom.addItem(f'{zoom*100:.0f}%',zoom)
    w.zoom.activated.connect(lambda index:w.canvas.set_zoom(w.zoom.itemData(index)));top.addWidget(w.zoom)
    w.canvas.zoom_changed.connect(lambda:(w.zoom.setCurrentIndex(w.zoom.findData(w.canvas.zoom)),w.before.set_zoom(w.canvas.zoom)))
    w.addToolBarBreak()

def zoom_menu(w):
    w.view_menu.addSeparator();keys=QKeySequence.StandardKey
    w.action(w.view_menu,'Zoom in',lambda:w.canvas.step_zoom(1),keys.ZoomIn);w.action(w.view_menu,'Zoom out',lambda:w.canvas.step_zoom(-1),keys.ZoomOut)
    w.action(w.view_menu,'Fit the map in the window',lambda:w.canvas.set_zoom(None),'Ctrl+0')
    from .setup_selector import focus_objects
    w.action(w.view_menu,'Zoom to the objects',lambda:focus_objects(w));w.view_menu.addSeparator()
    w.compare=toggle(w,'Compare with the start of the game','Show the map a second time, as it is when the game starts',w.compare_changed);w.view_menu.addAction(w.compare)
    w.view_options=QDialog(w);w.view_options.setWindowTitle('Animation frame');box=QVBoxLayout(w.view_options)
    note=QLabel('Show one moment of the animations. The game runs at 60 frames a second.');note.setWordWrap(True);box.addWidget(note)
    box.addWidget(w.frame);reset=QPushButton('Back to the first frame');reset.clicked.connect(lambda:w.frame.setValue(0));box.addWidget(reset)
    tidy(w.view_options);w.view_options.setMinimumWidth(320);w.action(w.view_menu,'Animation frame…',w.view_options.show)

def tiles_bar(w):
    tools=bar(w,'Drawing');group=QActionGroup(w)
    for name,text,tip,key in DRAWING:
        action=tools.addAction(text);action.setCheckable(True);action.setShortcut(key);action.setToolTip(f'{tip} ({key})')
        action.triggered.connect(lambda checked=False,n=name:w.tool.setCurrentText(n));group.addAction(action);w.addAction(action);w.tool_actions[name]=action
    w.tool_actions['Pencil'].setChecked(True);tools.addSeparator();label(tools,'Paint on')
    w.target.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents);tools.addWidget(w.target)
    w.layer_bit=toggle(w,'Upper pass','Paint with bit 7 of the map cell set. The game draws these cells in its upper pass',lambda *_:None)
    tools.addAction(w.layer_bit);tools.addSeparator()
    for action in (w.copy_action,w.cut_action,w.deselect_action):tools.addAction(action)
    return tools

def objects_bar(w):
    editor=w.object_editor;tools=bar(w,'Objects')
    choices(w,tools,editor.mode,(('Select','Click something to see it, or drag it to another tile'),('Place','Choose something on the right, then click the map to place it')))
    tools.addSeparator()
    editor.add=button(w,tools,'Duplicate','Add a copy of the selected object',editor.append_copy)
    editor.remove=button(w,tools,'Remove last','Remove the last object of the list. Only the last one can go, because the game counts them',editor.remove_last)
    tools.addSeparator()
    from .sprite_set_editor import open_sprites
    button(w,tools,'Sprites on this map…','Choose which sprites this map can show',lambda:open_sprites(w));return tools

def entrances_bar(w):
    from .expanded_content_editor import new_entrance
    panel=w.connection_panel;tools=bar(w,'Entrances')
    button(w,tools,'Add…','Add an entrance, and choose where it leads',lambda:new_entrance(w))
    panel.move_button=tools.addAction('Move');panel.move_button.setCheckable(True);panel.move_button.toggled.connect(panel.arm_move)
    panel.delete_button=button(w,tools,'Delete','',panel.delete_entrance);tools.addSeparator()
    panel.destination_button=button(w,tools,'Change destination…','',panel.choose_destination)
    panel.follow_button=button(w,tools,'Go there','Open the map that this entrance leads to',panel.follow);return tools

def collision_bar(w):
    editor=w.property_editor;tools=bar(w,'Collision')
    choices(w,tools,editor.mode,(('Inspect','Click a tile to see its rule'),('Start here','Click where you want to start walking. The map then shows where you can go'),
        ('Block','Paint tiles that cannot be walked on, without changing how they look'),('Copy rule','Click a tile whose rule you want elsewhere'),
        ('Paint rule','Paint the rule that you copied')))
    tools.addSeparator();label(tools,'Show');tools.addWidget(editor.overlay);return tools

def routes_bar(w):
    editor=w.world_editor;tools=bar(w,'Routes')
    button(w,tools,'Add location…','Add a location to the overworld',editor.new_location)
    editor.delete_button=button(w,tools,'Delete location','',editor.delete_location)
    editor.name_button=button(w,tools,'Rename…','Change the name that the game shows here',editor.rename_location);tools.addSeparator()
    editor.overlay=toggle(w,'Show paths','Draw the paths on the map',lambda *_:w.refresh_map(),True);tools.addAction(editor.overlay);return tools

def artwork_bar(w):
    editor=w.landmark_editor;tools=bar(w,'Artwork')
    choices(w,tools,editor.mode,(('Place','Choose a picture on the right, then click the map'),('Select','Click a picture on the map, or drag it somewhere else')))
    tools.addSeparator();button(w,tools,'Delete','Delete the selected picture',editor.remove_piece);return tools

def version_name(w,area_id):
    from .map_setups import info
    return info(w.project,area_id)['name']

class PanelHandle:
    """Lets other windows bring one of the right-hand panels to the front."""
    def __init__(self,w,name):self.w,self.name=w,name
    def show(self):self.w.show_panel(self.name)
    def raise_(self):self.show()

def organize_panels(w):
    """Each mode has its own bar and its own pair of panels."""
    from .landmark_editor import LandmarkEditor
    w.landmark_editor=LandmarkEditor(w)
    w.bars={'Tiles':tiles_bar(w),'Objects':objects_bar(w),'Entrances':entrances_bar(w),'Collision':collision_bar(w),'Routes':routes_bar(w),'Artwork':artwork_bar(w)}
    w.panels={'Tiles':w.tiles_split,'Objects':w.object_editor,'Entrances':w.connection_panel,'Collision':w.property_editor,'Routes':w.world_editor,'Artwork':w.landmark_editor}
    for panel in w.panels.values():w.panel_stack.addWidget(panel)
    for attribute,name in (('object_dock','Objects'),('connection_dock','Entrances'),('world_dock','Routes'),('property_dock','Collision'),('content_dock','Contents')):
        setattr(w,attribute,PanelHandle(w,name))
    show_mode(w,'Tiles')

def show_mode(w,name):
    w.panel_stack.setCurrentWidget(w.panels[name]);w.mode_actions[name].setChecked(True)
    for mode,tools in w.bars.items():tools.setVisible(mode==name)

def splitters(w):
    return [w.across,w.tiles_split]+[w.panels[name].split for name in ('Objects','Entrances','Collision','Routes','Artwork')]


def ordered_map_areas(rom):
    """Keep ROM progression order, but show sibling A/B layouts alphabetically."""
    def family(area):
        name=area.name
        return name[:-2] if name.endswith((' A',' B')) else name
    first={}
    for area in rom.areas:first.setdefault(family(area),area.id)
    return sorted(rom.areas,key=lambda a:(first[family(a)],a.name,a.id))
