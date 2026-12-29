"""Parts of the two stacked panels on the right, and the pages about the map and its tiles."""
from PySide6.QtCore import Qt,QSize
from PySide6.QtWidgets import (QWidget,QScrollArea,QVBoxLayout,QHBoxLayout,QGridLayout,QFormLayout,QLabel,QToolButton,QPushButton,
    QCheckBox,QComboBox,QSpinBox,QSplitter,QListWidget,QTableWidget,QAbstractItemView,QTabWidget,QHeaderView)
from .ui_kit import S,M,L,mark,set_margins

def hint(text=''):
    label=QLabel(text);label.setWordWrap(True);return mark(label,role='hint')

class Note(QLabel):
    """The answer to what was just done. It takes no room while there is nothing to say."""
    def __init__(self):super().__init__();self.setWordWrap(True);mark(self,role='hint');self.hide()
    def setText(self,text):super().setText(text);self.setVisible(bool(text))
    def clear(self):self.setText('')

def heading(text=''):
    label=QLabel(text);label.setWordWrap(True);label.setTextFormat(Qt.TextFormat.PlainText);return mark(label,role='heading')

def form(parent=None):
    """Labels in one column, fields that share the rest of the width."""
    layout=QFormLayout(parent) if parent is not None else QFormLayout()
    set_margins(layout,0,M);layout.setHorizontalSpacing(L)
    layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
    layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return layout

def row(*widgets,stretch=False):
    """Widgets side by side, as one field of a form."""
    holder=QWidget();line=set_margins(QHBoxLayout(holder),0,M)
    for widget in widgets:line.addWidget(widget,0 if stretch else 1)
    if stretch:line.addStretch(1)
    return holder

class HexBox(QSpinBox):
    """A number written the way ROM notes write it: $0A."""
    def __init__(self):super().__init__();self.setDisplayIntegerBase(16);self.setPrefix('$')
    def textFromValue(self,value):return f'{value:02X}'

def flag_text(flag):
    """What a story flag means, for next to a field that already shows its number."""
    from .event_flags import flag_label
    return flag_label(flag).split(' — ',1)[-1].removesuffix(' (verified use)')

class Page(QScrollArea):
    """A column of fields that stays at the top and scrolls when it is long."""
    def __init__(self):
        super().__init__();self.setWidgetResizable(True);self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body=QWidget();outer=set_margins(QVBoxLayout(body),L,0);self.box=set_margins(QVBoxLayout(),0,M)
        outer.addLayout(self.box);outer.addStretch(1);self.setWidget(body)

class Technical(QWidget):
    """Numbers and bytes, folded away until someone wants them."""
    def __init__(self,title='Technical details'):
        super().__init__();box=set_margins(QVBoxLayout(self),0,M)
        self.toggle=QToolButton();self.toggle.setText(title);self.toggle.setCheckable(True);self.toggle.setAutoRaise(True)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);box.addWidget(self.toggle,0,Qt.AlignmentFlag.AlignLeft)
        self.body=QWidget();self.box=set_margins(QVBoxLayout(self.body),0,M);box.addWidget(self.body)
        self.toggle.toggled.connect(self.switch);self.switch(False)
    def switch(self,on):
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow);self.body.setVisible(on)

def stacked(top,bottom,sizes=(400,400)):
    """The upper list and the lower properties, with a border that can be dragged."""
    split=QSplitter(Qt.Orientation.Vertical);split.setChildrenCollapsible(False)
    for widget,least in ((top,120),(bottom,140)):widget.setMinimumHeight(least);split.addWidget(widget)
    split.setSizes(list(sizes));return split

def map_page(w):
    """The open map: what it is, what it shares, and the story state it is shown in."""
    page=Page();box=page.box
    w.heading=heading();box.addWidget(w.heading);w.version_hint=hint();box.addWidget(w.version_hint)
    fields=form();box.addLayout(fields)
    w.map_size=QLabel();resize=QPushButton('Resize…')
    from .map_geometry_editor import open_resize
    resize.clicked.connect(lambda:open_resize(w));fields.addRow('Size',row(w.map_size,resize))
    w.preset=QComboBox();w.preset.setToolTip('What the map looks like at this point of the story. This only changes the view, never the ROM.')
    w.preset.addItems(['Initial','Earth restored','Water restored','Fire restored','All restored','Custom'])
    w.preset.currentTextChanged.connect(w.preset_changed);fields.addRow('Story so far',w.preset)
    crystals=QWidget();grid=set_margins(QGridLayout(crystals),0,S);w.flag_checks={}
    for i,(flag,label) in enumerate([(1,'Earth'),(2,'Water'),(3,'Fire'),(5,'Wind')]):
        check=QCheckBox(label);check.setToolTip(f'Show the map with the {label} crystal restored (flag ${flag:02X}).')
        w.flag_checks[flag]=check;grid.addWidget(check,i//2,i%2)
        check.toggled.connect(lambda enabled,f=flag:w.toggle_flag(f,enabled))
    fields.addRow('Restored',crystals)
    w.full_aquaria=QCheckBox('Show both halves of the town');w.full_aquaria.setToolTip('Frozen and thawed Aquaria are stored next to each other in one map.')
    w.full_aquaria.toggled.connect(lambda _:(w.refresh_map(),w.fit_views()));box.addWidget(w.full_aquaria)
    box.addSpacing(S);box.addWidget(mark(QLabel('Terrain'),role='heading'))
    w.shared=hint();box.addWidget(w.shared)
    w.shared_links=QPushButton('See where it is used…');box.addWidget(w.shared_links)
    from .terrain_links import show_terrain_uses
    w.shared_links.clicked.connect(lambda:show_terrain_uses(w))
    from .expansion_editor import copy_terrain
    w.copy_terrain_button=QPushButton('Make terrain independent…');w.copy_terrain_button.clicked.connect(lambda:copy_terrain(w));box.addWidget(w.copy_terrain_button)
    box.addSpacing(S);box.addWidget(mark(QLabel('Setup'),role='heading'))
    box.addWidget(hint('A setup is one version of a map, with its own characters, chests and entrances.'))
    from .setup_selector import show_details
    names=QPushButton('Rename and compare setups…');names.clicked.connect(lambda:show_details(w));box.addWidget(names)
    w.map_technical=Technical();box.addWidget(w.map_technical);inner=w.map_technical.box
    w.details=hint();w.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);inner.addWidget(w.details)
    inner.addWidget(hint('Changes that story flags make to this map. Tick one to see it.'))
    w.actions_table=QTableWidget(0,3);w.actions_table.setHorizontalHeaderLabels(['Flag','Change','Number'])
    w.actions_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);w.actions_table.verticalHeader().hide();w.actions_table.setShowGrid(False)
    w.actions_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);w.actions_table.setMinimumHeight(150)
    w.actions_table.itemChanged.connect(w.action_flag_changed);inner.addWidget(w.actions_table)
    return page

def tile_page(w):
    """The tile that is chosen in the palette."""
    page=Page();box=page.box
    top=QHBoxLayout();top.setSpacing(L);box.addLayout(top)
    w.tile_picture=QLabel();w.tile_picture.setFixedSize(48,48);top.addWidget(w.tile_picture)
    words=set_margins(QVBoxLayout(),0,S);top.addLayout(words,1)
    w.tile_name=heading();words.addWidget(w.tile_name);w.tile_label=hint();words.addWidget(w.tile_label)
    w.tile_text=QLabel();w.tile_text.setWordWrap(True);box.addWidget(w.tile_text)
    from .metatile_editor import open_metatiles
    edit=QPushButton('Edit this tile…');edit.clicked.connect(lambda:open_metatiles(w));box.addWidget(edit)
    w.paint_triggers=QCheckBox('Door tiles make new entrances')
    w.paint_triggers.setToolTip('When this is on, painting a door tile with the Pencil asks where the door leads.\nWhen it is off, a door tile that only looks like a door is painted, if there is one.')
    box.addWidget(w.paint_triggers)
    return page

def colour_page(w):
    page=Page();box=page.box
    w.palette_table=table=QTableWidget(8,8);table.horizontalHeader().hide();table.verticalHeader().hide()
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.horizontalHeader().setMinimumSectionSize(10);table.verticalHeader().setMinimumSectionSize(10)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setDefaultSectionSize(24);table.setFixedHeight(8*24+2)
    table.cellDoubleClicked.connect(w.edit_color);box.addWidget(table)
    box.addWidget(hint('Double-click a colour to change it. Other maps with the same palette change too.'))
    return page

def tile_list():
    tiles=QListWidget();tiles.setObjectName('tiles');tiles.setViewMode(QListWidget.ViewMode.IconMode)
    tiles.setIconSize(QSize(32,32));tiles.setGridSize(QSize(36,36));tiles.setResizeMode(QListWidget.ResizeMode.Adjust);tiles.setUniformItemSizes(True)
    tiles.setMovement(QListWidget.Movement.Static);tiles.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);return tiles

def tiles_panel(w):
    """Tiles mode: the palette above, the map's and tile's properties below."""
    w.tiles=tile_list();w.map_tabs=QTabWidget()
    for page,name in ((map_page(w),'Map'),(tile_page(w),'Tile'),(colour_page(w),'Colours')):w.map_tabs.addTab(page,name)
    return stacked(w.tiles,w.map_tabs,(380,420))
