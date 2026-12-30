"""Inspect, move and place seven-byte field objects within verified capacity."""
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QWidget,QVBoxLayout,QListWidget,QListWidgetItem,QSpinBox,QPushButton,QComboBox,QStackedWidget,QTabWidget
from .panels import HexBox,Page,flag_text,Technical,form,heading,hint,row,stacked
from .ui_kit import mark,narrow,set_margins
from .private_dialogue import is_npc
from .event_names import person

# Field encodings verified against the area loader. Unexposed bits survive edits.
FIELDS={"X":(3,0x3f,0),"Y":(2,0x3f,0),"Facing":(3,0xc0,6),
        "Palette":(4,0xe0,5),"Sprite":(6,0x7f,0),"Visibility flag":(0,0xff,0),
        "Behavior index":(4,0x1f,0),"Interaction class":(5,0x18,3),"Interaction ID":(1,0xff,0),
        "Traversal class":(5,7,0),"Pass through":(5,0x20,5),"Push flag":(5,0x40,6)}


KINDS=('NPC','Enemies','Chest','Special')

class ChoiceField(QComboBox):
    """Named choices with the same value interface as the raw property fields."""
    def __init__(self):super().__init__();narrow(self)
    def value(self):return self.currentIndex()
    def setValue(self,value):self.setCurrentIndex(value)


def field_changes(project,area_id,index,values):
    area=project.rom.areas[area_id]
    original=project.objects(area_id)[index];edited=bytearray(original)
    for name,value in values.items():
        byte,mask,shift=FIELDS[name]
        maximum=254 if name=="Visibility flag" else 127 if name=="Behavior index" else mask>>shift
        if type(value) is not int or not 0<=value<=maximum:raise ValueError(f"Invalid {name}")
        if name=="Behavior index":
            edited[2]=(edited[2]&63)|((value&96)<<1)
            edited[4]=(edited[4]&224)|(value&31)
        else:edited[byte]=(edited[byte]&(~mask&255))|(value<<shift)
    return {project.object_key(area_id,index,b):(original[b],value)
            for b,value in enumerate(edited) if value!=original[b]}


class ObjectEditor(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.area_id=None
        self.loading=False
        # Which of the two buttons in the bar is on: select, or place.
        self.mode=QComboBox();self.mode.addItems(['Select','Place'])
        self.list=QListWidget();self.list.setIconSize(QSize(24,24));self.list.setUniformItemSizes(True)
        self.list.currentRowChanged.connect(self.show_record);self.list.currentRowChanged.connect(self.open_content);self.list.itemDoubleClicked.connect(lambda *_:self.edit_event())
        self.pages=QStackedWidget();self.pages.addWidget(self.list)
        from .object_palette import ObjectPalette
        self.palette=ObjectPalette(self);self.pages.addWidget(self.palette);self.mode.currentIndexChanged.connect(self.change_mode)
        self.tabs=QTabWidget();self.tabs.addTab(self.object_page(),'Object')
        from .content_editor import ContentEditor
        self.content=ContentEditor(window,self.tabs)
        self.split=stacked(self.pages,self.tabs,(330,470));set_margins(QVBoxLayout(self),0,0).addWidget(self.split)

    def object_page(self):
        """Edits apply as soon as they are made. Only the raw interaction waits for its button."""
        window=self.window;page=Page();box=page.box;self.fields={}
        self.title=heading();box.addWidget(self.title);self.summary=hint();box.addWidget(self.summary)
        self.event_button=mark(QPushButton('Edit event…'),primary=True);self.event_button.clicked.connect(lambda *_:self.edit_event());self.event_button.setToolTip('What this person says and does. You can also double-click them on the map.');box.addWidget(self.event_button)
        for name,(_,mask,shift) in FIELDS.items():
            if name=='Facing':field=ChoiceField();field.addItems(['Up','Right','Down','Left'])
            elif name=='Palette':field=ChoiceField();field.addItems([f'Colours {i}' for i in range(8)]);field.setIconSize(QSize(24,24))
            elif name=='Pass through':field=ChoiceField();field.addItems(['Blocks the way','Can be walked through'])
            elif name=='Behavior index':
                from .object_behavior import ObjectBehavior,PROFILE_BASE,PROFILE_COUNT
                from .rom import pc
                field=ChoiceField()
                for i in range(128):
                    raw=window.rom.data[pc(PROFILE_BASE)+i*2:pc(PROFILE_BASE)+i*2+2]
                    field.addItem(f'{ObjectBehavior(i,raw,0).summary if i<PROFILE_COUNT else "Unknown"} · {i}')
                    if i>=PROFILE_COUNT:field.model().item(i).setEnabled(False)
            else:
                field=HexBox() if name in ('Sprite','Visibility flag','Interaction ID') else QSpinBox()
                field.setKeyboardTracking(False);field.setRange(0,254 if name=='Visibility flag' else mask>>shift)
            self.fields[name]=field
        fields=form();box.addLayout(fields);f=self.fields
        fields.addRow('Position',row(f['X'],f['Y']));fields.addRow('Facing',f['Facing']);fields.addRow('Colours',f['Palette'])
        self.safe_behavior=narrow(QComboBox());fields.addRow('Movement',self.safe_behavior);self.safe_behavior.currentIndexChanged.connect(self.choose_safe_behavior)
        fields.addRow('Walking',f['Pass through']);fields.addRow('Shown while',f['Visibility flag'])
        self.visibility_name=hint();fields.addRow('',self.visibility_name)
        f['X'].setToolTip('Tiles from the left. You can also drag the object on the map.');f['Y'].setToolTip('Tiles from the top. You can also drag the object on the map.')
        f['Facing'].setToolTip('Which way it looks at first. Events can turn it later.')
        f['Visibility flag'].setToolTip('The object is on the map while this story flag is on.')
        self.safe_behavior.setToolTip('Movements that fit this sprite. Events can still move it in other ways.')
        def button(text,callback,tip=''):
            b=QPushButton(text);b.clicked.connect(lambda *_:callback());b.setToolTip(tip);box.addWidget(b);return b
        self.appearance_button=button('Change the sprite…',lambda:self.mode.setCurrentIndex(1),'Pick a sprite above, then choose "Give the selected object this look".')
        from .sprite_set_editor import open_interactions
        self.interaction_button=button('Choose interaction…',lambda:open_interactions(self),'Make it do what another object does when the player touches or talks to it.')
        self.technical_box=Technical();box.addWidget(self.technical_box);inner=self.technical_box.box
        raw=form();inner.addLayout(raw)
        raw.addRow('Sprite',f['Sprite']);raw.addRow('Behaviour',f['Behavior index']);self.behavior_note=hint();raw.addRow('',self.behavior_note)
        raw.addRow('Traversal',f['Traversal class']);raw.addRow('Push flag',f['Push flag'])
        raw.addRow('Interaction',row(f['Interaction class'],f['Interaction ID']))
        self.apply=QPushButton('Apply interaction');self.apply.clicked.connect(self.commit);raw.addRow('',self.apply)
        f['Sprite'].setToolTip("Number in this map's sprite set. Some may be empty.")
        f['Interaction class'].setToolTip('0 NPC, 1 encounter, 2 chest, 3 special. The number beside it means something else for each of them.')
        f['Interaction ID'].setToolTip('Which event, encounter or reward this is.')
        self.technical=hint();inner.addWidget(self.technical)
        inspect=QPushButton('Open the inspector…');inspect.clicked.connect(self.inspect);inner.addWidget(inspect)
        for name,field in f.items():
            if name in ('Interaction class','Interaction ID'):continue
            (field.currentIndexChanged if isinstance(field,QComboBox) else field.valueChanged).connect(self.field_edited)
        f['Behavior index'].currentIndexChanged.connect(self.explain_behavior)
        f['Visibility flag'].valueChanged.connect(lambda value:self.visibility_name.setText(flag_text(value)))
        return page

    def field_edited(self,*_):
        if not self.loading:self.commit(skip=('Interaction class','Interaction ID'))

    def explain_behavior(self,*_):
        from .object_behavior import ObjectBehavior,PROFILE_BASE,PROFILE_COUNT
        from .rom import pc
        index=self.fields['Behavior index'].value();self.populate_safe_behaviors(index)
        if index>=PROFILE_COUNT:self.behavior_note.setText('Nothing is known about this one.');return
        raw=self.window.rom.data[pc(PROFILE_BASE)+index*2:pc(PROFILE_BASE)+index*2+2]
        shown=ObjectBehavior(index,raw,self.fields['Facing'].value())
        self.behavior_note.setText('\n'.join(f'{k}: {v}' for k,v in shown.fields() if k in ('Movement speed','Animation layout','Sprite position adjustment')))

    def populate_safe_behaviors(self,index):
        from .object_behavior import compatible_profiles
        self.safe_behavior.blockSignals(True);self.safe_behavior.clear()
        for profile in compatible_profiles(self.window.rom,index):
            name=('Wanders','Moves at first','Stands still','Moves in place')[profile.state]+', '+('slow','medium','fast','fast')[profile.raw[0]>>6]
            if self.safe_behavior.findText(name)>=0:name+=f' ({profile.index})'
            self.safe_behavior.addItem(name,profile.index)
        self.safe_behavior.setCurrentIndex(self.safe_behavior.findData(index))
        self.safe_behavior.setEnabled(self.selected>=0 and self.safe_behavior.count()>1)
        self.safe_behavior.blockSignals(False)

    def choose_safe_behavior(self,index):
        value=self.safe_behavior.itemData(index)
        if value is not None:self.fields['Behavior index'].setValue(value)

    def change_mode(self,index):
        self.window.end_stroke();self.window._drag_object=-1
        self.window.canvas.object_preview=None;self.window.canvas.viewport().update()
        self.pages.setCurrentIndex(index)
        if index:self.palette.refresh()

    def edit_event(self):
        from .event_window import open_person
        open_person(self.window,self.window.area_id,self.selected)

    def placing(self):return self.mode.currentIndex()==1

    @property
    def selected(self):return self.list.currentRow()

    def inspect(self):
        from .event_inspector import open_object
        open_object(self.window,self.selected)

    def open_content(self,index):
        if self.placing():return
        objects=self.window.project.objects(self.window.area_id)
        if 0<=index<len(objects) and ((objects[index][5]>>3)&3) in (1,2):
            self.window.content_editor.open_object(index)

    def refresh(self):
        w=self.window;previous=self.selected if self.area_id==w.area_id else -1
        self.area_id=w.area_id
        self.list.blockSignals(True);self.list.clear()
        for i,obj in enumerate(w.project.objects(w.area_id)):
            hidden='' if obj[0] in w.project.flags else ' · hidden now'
            item=QListWidgetItem(self.icon(obj),f'{i:02X} · {person(w.project,w.area_id,i).removesuffix(f" {i:02X}") if is_npc(obj) else KINDS[(obj[5]>>3)&3]} · {obj[3]&63}, {obj[2]&63}{hidden}')
            if hidden:item.setForeground(self.palette_color())
            self.list.addItem(item)
        self.list.setCurrentRow(previous if previous<self.list.count() else -1)
        self.list.blockSignals(False);self.show_record(self.selected)
        if self.placing():self.palette.refresh()

    def palette_color(self):
        from PySide6.QtGui import QColor
        from .ui_kit import COLORS
        return QColor(COLORS['text_dim'])

    def icon(self,obj):
        """A small picture, kept for as long as the map shows the same sprites."""
        w=self.window;place=(id(w.renderer),w.area_id,frozenset(w.project.flags),repr(w.project.sprite_sets.get(w.area_id)))
        if getattr(self,'_icons_for',None)!=place:self._icons_for=place;self._icons={}
        # Where it stands does not change how it looks.
        key=(obj[2]&192,obj[3]&192,*obj[4:7])
        if key not in self._icons:self._icons[key]=self.palette.thumbnail(obj,24)
        return self._icons[key]

    def show_record(self,index):
        self.loading=True
        try:self.load_record(index)
        finally:self.loading=False
        if hasattr(self.window,'render_timer'):self.window.refresh_map()

    def load_record(self,index):
        from .event_window import key_of
        w=self.window;objects=w.project.objects(w.area_id);valid=0<=index<len(objects)
        area=w.rom.areas[w.area_id];structural=area.offset in w.rom.structural_object_sets
        self.remove.setEnabled(structural and bool(objects))
        self.add.setEnabled(structural and len(objects)<w.project.object_capacity(w.area_id))
        self.add.setText('Duplicate' if valid else 'Add object')
        room=len(objects)<w.project.object_capacity(w.area_id)
        self.add.setToolTip('This map shares its list with others, so it cannot grow' if not structural else 'All object slots of this map are used' if not room else 'Add a copy of the selected object' if valid else 'Add an object to this map')
        self.remove.setToolTip('Remove the last object of the list. The others keep their numbers' if structural and objects else 'There is nothing to remove' if structural else 'This map shares its list with others, so it cannot shrink')
        self.apply.setEnabled(valid)
        npc=valid and is_npc(objects[index]);self.event_button.setVisible(npc or not valid);self.event_button.setEnabled(npc)
        if npc:self.event_button.setText('Edit event…' if key_of(w.project,w.area_id,index) else 'Write an event…')
        for spin in (*self.fields.values(),self.appearance_button,self.interaction_button):spin.setEnabled(valid)
        if not valid:
            self.safe_behavior.setEnabled(False)
            self.title.setText('No object selected');self.summary.setText('Click one on the map or in the list.' if objects else 'This map has no objects. Choose Place to add one.')
        else:
            area=w.rom.areas[w.area_id];obj=w.project.objects(w.area_id)[index]
            for name,(byte,mask,shift) in FIELDS.items():self.fields[name].setValue(((obj[2]&192)>>1)|(obj[4]&31) if name=="Behavior index" else (obj[byte]&mask)>>shift)
            self.explain_behavior()
            for color in range(8):
                preview=bytearray(obj);preview[4]=(preview[4]&31)|(color<<5)
                self.fields['Palette'].setItemIcon(color,self.icon(preview))
            offset=area.offset+8+index*7;refs=w.rom.object_references.get(offset,[(a.id,index) for a in w.rom.areas if a.offset==area.offset]) if index<len(area.objects) else [(a.id,index) for a in w.rom.areas if a.offset==area.offset]
            location=f"Original record ${offset:06X}" if index<len(area.objects) else "Expanded record"
            self.technical.setText(location+" · shared by areas "+", ".join(f"${a:02X}" for a,_ in refs)+
                                 f"\nRaw: {obj.hex(' ').upper()}\nSlots: {len(objects)}/{w.project.object_capacity(w.area_id)}"+(" · new expanded record" if index>=len(area.objects) else ""))
            kind=KINDS[(obj[5]>>3)&3];self.title.setText(person(w.project,w.area_id,index) if kind=='NPC' else f'{kind} {index:02X}')
            self.summary.setText(f'{len(objects)} of {w.project.object_capacity(w.area_id)} slots used'+(f'. Shared by {len(refs)} setups, which change together' if len(refs)>1 else ''))

    def commit(self,*_,skip=()):
        w=self.window
        if self.selected<0:return
        attrs=w.rom.attributes[w.rom.areas[w.area_id].attributes_id]
        values={name:spin.value() for name,spin in self.fields.items() if name not in skip}
        if values["X"]>=attrs.width or values["Y"]>=attrs.height:
            w.error(f"This map is {attrs.width} by {attrs.height} tiles.");self.show_record(self.selected);return
        changes=field_changes(w.project,w.area_id,self.selected,values)
        if not w.commit_changes(changes,"Edit object"):self.show_record(self.selected)

    def remove_last(self):
        w=self.window;area=w.rom.areas[w.area_id];count=len(w.project.objects(w.area_id))
        if area.offset not in w.rom.structural_object_sets or not count:return
        w.commit_changes({("object_count",area.offset,0):(count,count-1)},"Remove final object")

    def append_copy(self):
        w=self.window;area=w.rom.areas[w.area_id];objects=w.project.objects(w.area_id);count=len(objects)
        if area.offset not in w.rom.structural_object_sets or count>=w.project.object_capacity(w.area_id):return
        offset=area.offset+8+count*7
        raw=objects[self.selected] if self.selected>=0 else bytes(w.project.get(w.project.object_key(w.area_id,count,i)) for i in range(7))
        changes={w.project.object_key(w.area_id,count,i):(w.project.get(w.project.object_key(w.area_id,count,i)),v) for i,v in enumerate(raw)}
        changes[("object_count",area.offset,0)]=(count,count+1)
        if w.commit_changes(changes,"Append object copy"):self.list.setCurrentRow(count)
