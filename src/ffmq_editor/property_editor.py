"""Shared tile properties and a deliberately scoped terrain movement preview."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QSpinBox,QPushButton,QComboBox,QCheckBox
from .panels import HexBox,Note,Page,Technical,form,heading,hint,stacked
from .ui_kit import narrow,set_margins
from .resources import terrain_passage

class PropertyEditor(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window
        self.point=None;self.copied=None
        # The bar has a button for each of these.
        self.mode=QComboBox();self.mode.addItems(['Inspect','Start here','Block','Copy rule','Paint rule'])
        self.mode.currentIndexChanged.connect(lambda _:self.window.tool.setCurrentText('Tile behavior'))
        self.overlay=QComboBox();self.overlay.addItems(["Nothing","Levels"]+[f"Where you can go from level {i}" for i in range(7)]);self.overlay.setCurrentIndex(2)
        self.overlay.setToolTip('Green tiles can be walked on, red ones cannot. Yellow ones do something else as well.');self.overlay.currentIndexChanged.connect(lambda:self.window.refresh_map())
        top=Page();box=top.box;self.title=heading('No tile selected');box.addWidget(self.title)
        self.summary=QLabel();self.summary.setWordWrap(True);box.addWidget(self.summary)
        self.variant_label=hint('Other tiles that look the same, with another rule');box.addWidget(self.variant_label)
        self.variant=narrow(QComboBox());box.addWidget(self.variant);self.variant.currentIndexChanged.connect(self.describe_variant)
        self.variant_note=hint();box.addWidget(self.variant_note)
        self.variant_button=QPushButton('Use it here');self.variant_button.clicked.connect(self.apply_variant);box.addWidget(self.variant_button)
        self.feedback=Note();box.addWidget(self.feedback)
        bottom=Page();box=bottom.box;box.addWidget(heading('Every use of a tile'))
        box.addWidget(hint('This changes the rule of the tile itself, on every map with the same tile set.'))
        fields=form();box.addLayout(fields)
        self.tile=HexBox();self.tile.setRange(0,127);fields.addRow('Tile',self.tile)
        self.level=QSpinBox();self.level.setRange(0,7);self.level.setToolTip('0 to 6 are heights. 7 blocks walking.');fields.addRow('Level',self.level)
        self.bridge=QCheckBox('Can be entered from level 1');fields.addRow('',self.bridge)
        button=QPushButton('Change this tile everywhere');button.clicked.connect(self.commit);box.addWidget(button)
        technical=Technical();box.addWidget(technical);raw=form();technical.box.addLayout(raw);self.raw=[]
        for i in range(2):
            spin=HexBox();spin.setRange(0,255);self.raw.append(spin);raw.addRow(f'Property byte {i}',spin)
        self.raw[0].valueChanged.connect(self.decode);self.level.valueChanged.connect(self.encode);self.bridge.toggled.connect(self.encode)
        self.info=hint();technical.box.addWidget(self.info)
        audit=QPushButton('Check for unused tiles…');audit.clicked.connect(self.audit_slots);technical.box.addWidget(audit)
        self.split=stacked(top,bottom,(400,400));set_margins(QVBoxLayout(self),0,0).addWidget(self.split);self.show_variants()
        self.tile.valueChanged.connect(lambda:self.refresh())

    def decode(self):
        for widget in (self.level,self.bridge):widget.blockSignals(True)
        self.level.setValue(self.raw[0].value()&7);self.bridge.setChecked(bool(self.raw[0].value()&8))
        for widget in (self.level,self.bridge):widget.blockSignals(False)

    def encode(self):
        self.raw[0].setValue((self.raw[0].value()&0xf0)|self.level.value()|(8 if self.bridge.isChecked() else 0))

    def refresh(self):
        w=self.window
        if getattr(self,'inspected_area',None)!=w.area_id:
            self.inspected_area=w.area_id;self.point=None;self.variant.clear();self.show_variants()
            self.title.setText('No tile selected');self.summary.setText('Click a tile on the map to see its rule.');self.feedback.clear()
        tileset=w.project.tileset(w.area_id)
        tile=self.tile.value();self.resource=tileset
        for i,spin in enumerate(self.raw):spin.setValue(w.project.get(("properties",tileset,tile*2+i)))
        self.decode()
        refs=[a.id for a in w.rom.areas if w.project.tileset(a.id)==tileset]
        self.info.setText(f"Tile set ${tileset:02X}, used by {len(refs)} areas: "+", ".join(f"{a:02X}" for a in refs))

    def commit(self):
        p=self.window.project;tile=self.tile.value()
        changes={( "properties",self.resource,tile*2+i):(p.get(("properties",self.resource,tile*2+i)),spin.value()) for i,spin in enumerate(self.raw)}
        self.window.commit_changes({k:v for k,v in changes.items() if v[0]!=v[1]},"Edit shared tile behavior")

    def click(self,x,y,pick=False,drag=False):
        from .collision import describe,variants,replacement
        w=self.window;p=w.project;attrs=w.rom.attributes[w.rom.areas[w.area_id].attributes_id]
        if not (0<=x<attrs.width and 0<=y<attrs.height):return
        mode=0 if pick else self.mode.currentIndex()
        if drag and mode not in (2,4):return
        index=w.terrain_source(x,y);cell=w._state.cells[index];tile=cell&127
        props=p.fixed('properties',p.tileset(w.area_id));sources=list(range(128))
        for dest,source in w._state.remaps:sources[dest]=sources[source]
        effective=sources[tile]
        value=props[effective*2]
        if mode==1:
            if value&7==7:self.feedback.setText('This tile cannot be walked on. Choose another one to start from.');return
            self.overlay.setCurrentIndex((value&7)+2);self.feedback.setText(f'Showing where you can go from {x}, {y}, on level {value&7}.');self.mode.setCurrentIndex(0);return
        if mode==3:
            self.copied=value;self.feedback.setText('Copied: '+describe(value));self.mode.setCurrentIndex(4);return
        if mode in (2,4):
            if mode==4 and self.copied is None:self.feedback.setText('Copy a rule first.');return
            try:
                movement=((value&0xf8)|7) if mode==2 else self.copied
                candidate=replacement(p,w.area_id,tile,movement)
                self.paint(x,y,candidate)
            except ValueError as error:self.feedback.setText(str(error))
            return
        self.tile.setValue(effective);self.refresh();self.point=(w.area_id,x,y)
        self.title.setText(f'Tile at {x}, {y}');self.summary.setText(describe(value)+('.\nIt starts an entrance or event.' if props[effective*2+1]&0xe0==0x80 else ''))
        self.variant.clear()
        for candidate in variants(p,w.area_id,tile):
            self.variant.addItem(describe(props[candidate*2])+f' · {candidate:02X}',candidate)
        self.show_variants();self.feedback.clear()

    def show_variants(self):
        found=self.variant.count()>0
        for widget in (self.variant,self.variant_button):widget.setVisible(found)
        self.describe_variant()
        self.variant_label.setVisible(self.point is not None)
        self.variant_label.setText('Tiles that look the same, with another rule' if found else 'No other tile looks the same with another rule.')

    def paint(self,x,y,candidate):
        w=self.window;p=w.project;key=w.edit_key(x,y)
        if key is None:raise ValueError('This tile is outside the change you are painting on.')
        attrs=w.rom.attributes[w.rom.areas[w.area_id].attributes_id];index=w.terrain_source(x,y)
        old=p.get(key)
        if old!=w._state.cells[index]:raise ValueError('A story change covers this tile. Choose that change under Paint on, in Tiles.')
        from .collision import reserved_remaps
        if old&127 in reserved_remaps(p,w.area_id) or candidate in reserved_remaps(p,w.area_id):raise ValueError('A story tile replacement references this tile; local substitution is not enabled here.')
        props=p.fixed('properties',p.tileset(w.area_id))
        if props[(old&127)*2+1]&0xe0==0x80:raise ValueError('Entrance triggers are edited with Entrances.')
        new=(old&128)|candidate
        if new==old:return
        w.stroke[key]=(w.stroke.get(key,(old,new))[0],new);p.set(key,new)
        w.refresh_map();self.feedback.setText(f'Changed {x}, {y} to tile ${candidate:02X}, which looks the same.')

    def apply_variant(self):
        w=self.window;candidate=self.variant.currentData()
        if self.point is None or self.point[0]!=w.area_id or candidate is None:self.feedback.setText('Click a tile on the map first.');return
        x,y=self.point[1:]
        try:
            from .collision import variants
            index=w.terrain_source(x,y);tile=w._state.cells[index]&127
            if candidate not in variants(w.project,w.area_id,tile):raise ValueError('The square changed; inspect it again.')
            w.end_stroke();self.paint(x,y,candidate);w.end_stroke()
        except ValueError as error:self.feedback.setText(str(error))

    def audit_slots(self):
        from .collision import allocation_audit
        from PySide6.QtWidgets import QMessageBox
        report=allocation_audit(self.window.project,self.window.area_id)
        candidates=', '.join(f'${i:02X}' for i in report['static_candidates']) or 'None'
        local=', '.join(f'${i:02X}' for i in report['absent_from_shared_base_layouts']) or 'None'
        QMessageBox.information(self,'Unused tile investigation',report['scope']+'\n\nAbsent from this set’s shared base layouts (not proof of safety): '+local+'\n\nConservative static candidates: '+candidates+'\nVerified safe to allocate: none\n\n'+'\n'.join(report['blockers']))

    def describe_variant(self):
        candidate=self.variant.currentData()
        if candidate is None:self.variant_note.hide();return
        props=self.window.project.fixed('properties',self.window.project.tileset(self.window.area_id))
        old=props[self.tile.value()*2];new=props[candidate*2]
        self.variant_note.setText('This also changes what else the tile does. Test it in the game.');self.variant_note.setVisible(bool((old^new)&0xf0))
