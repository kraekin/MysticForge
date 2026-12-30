"""Connection navigation panel."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTableWidget,QTableWidgetItem,QAbstractItemView,QPushButton,QSpinBox
from .panels import Note,Page,Technical,form,heading,hint,row,stacked
from .ui_kit import set_margins,tidy_table
from .rom import pc
from .resources import changes

class ConnectionPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.entries=();self.area=None;self.shown=None
        self.table=QTableWidget(0,2);self.table.setHorizontalHeaderLabels(["At","Leads to"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);tidy_table(self.table,stretch_col=1)
        self.table.itemSelectionChanged.connect(self.locate);self.table.cellDoubleClicked.connect(lambda *_:self.choose_destination())
        page=Page();box=page.box;self.title=heading();box.addWidget(self.title);self.scope=hint();box.addWidget(self.scope)
        self.move_feedback=Note();box.addWidget(self.move_feedback)
        self.technical=Technical();box.addWidget(self.technical);inner=self.technical.box;self.record=hint();inner.addWidget(self.record)
        fields=form();inner.addLayout(fields);self.fields={};self.source_fields={}
        for name,maximum in (("Area",107),("X",63),("Y",63),("Facing",3)):spin=QSpinBox();spin.setRange(0,maximum);self.fields[name]=spin
        fields.addRow("Arrives in area",self.fields["Area"]);fields.addRow("At X, Y",row(self.fields["X"],self.fields["Y"]));fields.addRow("Facing",self.fields["Facing"])
        self.fields["Facing"].setToolTip("0 up, 1 right, 2 down, 3 left")
        self.apply=QPushButton("Apply destination");fields.addRow("",self.apply);self.apply.clicked.connect(self.commit_destination)
        for name,maximum in (("Source X",63),("Source Y",63),("Destination ID",255)):spin=QSpinBox();spin.setRange(0,maximum);self.source_fields[name]=spin
        fields.addRow("Entrance X, Y",row(self.source_fields["Source X"],self.source_fields["Source Y"]));fields.addRow("Destination",self.source_fields["Destination ID"])
        self.source_apply=QPushButton("Apply entrance record");fields.addRow("",self.source_apply);self.source_apply.clicked.connect(self.commit_source)
        self.incoming=QPushButton("Find other uses of this destination");self.incoming.clicked.connect(self.find_references);inner.addWidget(self.incoming)
        inspect=QPushButton("Open the inspector…");inspect.clicked.connect(self.inspect);inner.addWidget(inspect)
        self.selected_key=None;self.split=stacked(self.table,page,(380,420));set_margins(QVBoxLayout(self),0,0).addWidget(self.split)

    def update_entries(self,entries):
        words=[self.where(entry) for entry in entries];shown=(entries,self.window.area_id,len(self.window.rom.areas),words)
        if shown==self.shown:return
        self.shown=shown;self.move_button.setChecked(False)
        self.fields["Area"].setMaximum(len(self.window.rom.areas)-1)
        self.entries=entries;self.area=self.window.area_id
        row_before=self.table.currentRow()
        self.table.blockSignals(True);self.table.setRowCount(len(entries))
        for row,entry in enumerate(entries):
            target=words[row]
            for col,text in enumerate((f"{entry.x}, {entry.y}",target)):
                item=QTableWidgetItem(text);item.setToolTip(f'E{row_name(row)} · '+text);self.table.setItem(row,col,item)
        self.table.blockSignals(False)
        if 0<=row_before<len(entries):self.table.selectRow(row_before)
        self.update_form()

    def where(self,entry):
        """Where an entrance leads, in words."""
        if entry.target:
            from .map_setups import info
            area,x,y,facing=entry.target;w=self.window;name=w.rom.areas[area].name
            return f"{name}: {info(w.project,area)['name']}" if len(w.rom.shared_areas(w.rom.areas[area].layout_id))>1 else name
        return "Decided by the game" if entry.action==3 else "Decided by an event" if entry.action==8 else "Unknown"

    def locate(self):
        self.update_form()
        row=self.table.currentRow()
        if not 0<=row<len(self.entries):return
        entry=self.entries[row]
        if self.window.tool.currentText()=='Entrances':
            from PySide6.QtCore import QRectF
            self.window.arrival=None;self.window.canvas.arrival=None
            self.window.canvas.selection_rect=QRectF(entry.x*16,entry.y*16,16,16)
            self.window.canvas.viewport().update()
        if not getattr(self,"selecting_on_canvas",False):self.window.canvas.centerOn(entry.x*16+8,entry.y*16+8)

    def inspect(self):
        from .event_inspector import open_connection
        open_connection(self.window)

    def entry(self):
        row=self.table.currentRow()
        return self.entries[row] if 0<=row<len(self.entries) else None

    def destination_key(self,entry):
        if entry is None or entry.action not in self.window.connections.TABLES:return None
        base,count,size=self.window.connections.TABLES[entry.action]
        if entry.action in (0,4) and entry.value>=217 and entry.value-217 in (set(self.window.project.content['entrances'])|{c['entry'] for c in self.window.project.newmaps.values()}):
            from .expanded_content import destination_id
            return destination_id(entry.value-217)
        return pc(base)+entry.value*size if 0<=entry.value<count else None

    def added_entrance(self):
        from .expanded_content import entrance_index,coordinate_id
        entry=self.entry();i=entrance_index(entry.source,coordinate_id(0)) if entry else None
        return i if i in self.window.project.content['entrances'] else None

    def delete_entrance(self):
        i=self.added_entrance()
        if i is None:return
        from .expanded_content_editor import delete
        from .removal import remove_entrance
        if delete(self.window,lambda:remove_entrance(self.window.project,i),'Delete entrance'):self.table.clearSelection();self.table.setCurrentCell(-1,-1);self.update_form()

    def update_form(self):
        entry=self.entry();self.selected_key=self.destination_key(entry)
        movable=bool(entry and not entry.label.startswith("World node") and (entry.action==3 or entry.source in self.window.project.coordinate_offsets))
        self.move_button.setEnabled(movable);self.move_button.setToolTip('Click this, then the new tile. You can also drag the entrance on the map.\nThe door tile changes places with the tile that is there.' if movable else 'Overworld entrances move with their location. See Routes.' if entry and entry.label.startswith("World node") else 'Select an entrance first' if not entry else 'This entrance cannot be moved')
        self.delete_button.setEnabled(self.added_entrance() is not None)
        self.delete_button.setToolTip('Remove this added entrance and its door tile.' if self.delete_button.isEnabled() else 'Original entrances can be moved or sent somewhere else. Only added ones can be deleted.')
        valid=self.selected_key is not None;self.follow_button.setEnabled(bool(entry and entry.target))
        self.apply.setEnabled(valid);self.incoming.setEnabled(valid);self.destination_button.setEnabled(valid)
        self.destination_button.setToolTip("Choose a map and click the arrival square." if valid else "The game or an event decides where this one leads." if entry else "Select an entrance first")
        for spin in self.fields.values():spin.setEnabled(valid)
        if valid:
            raw=self.window.project.fixed("destination",self.selected_key);area,y,x=raw[-3:]
            for name,value in (("Area",area),("X",x&63),("Y",y),("Facing",x>>6)):self.fields[name].setValue(value)
            self.record.setText((f"Destination {entry.value:02X}, added" if self.selected_key>=0x210000 else f"Destination {entry.value:02X} at ${self.selected_key:06X} in the file")+(f"\nEntrance record at ${entry.source:06X}" if entry.source is not None and entry.source<0x200000 else "")+f"\n{entry.label}, action ${entry.action:02X}")
        else:self.record.setText(f"{entry.label}, action ${entry.action:02X}, value ${entry.value:02X}" if entry else "")
        if not entry:
            self.title.setText("No entrance selected" if self.entries else "No entrances");self.scope.setText("Click one on the map or in the list." if self.entries else "This map has no doors or exits that can be seen now.")
        else:
            self.title.setText(self.where(entry))
            self.scope.setText(f"From {entry.x}, {entry.y} on this map"+(f" to {entry.target[1]}, {entry.target[2]}." if entry.target else ".")+(" Other entrances can use the same destination, and then change too." if valid else " An event decides this. The place shown fits the story state you see now." if entry.action==8 and entry.target else ""))
        field_source=bool(entry and entry.source in self.window.project.coordinate_offsets and entry.action in self.window.connections.TABLES)
        world_source=bool(entry and entry.label.startswith("World node") and valid)
        self.source_apply.setEnabled(field_source or world_source)
        for name,spin in self.source_fields.items():spin.setEnabled(field_source or (world_source and name=="Destination ID"))
        if entry:
            for name,value in (("Source X",entry.x),("Source Y",entry.y),("Destination ID",entry.value)):self.source_fields[name].setValue(value)

    def choose_destination(self):
        from .entrance_destination import DestinationDialog
        key=self.selected_key
        if key is None:return
        w=self.window;project=w.project;original=bytes(project.fixed('destination',key))
        def apply(raw):
            if w.project is not project:w.error('The project changed. Reopen the destination picker.');return False
            updated=original[:-3]+raw
            return w.commit_changes(changes(project,'destination',key,updated),'Change entrance destination')
        dialog=DestinationDialog(w,original,apply,note='Choose a map and click the tile where the player arrives. Every entrance that uses this destination changes too. The way back is a separate entrance.')
        self.destination_dialog=dialog;dialog.setModal(True);dialog.show()

    def arm_move(self,enabled):
        if enabled:
            self.window.tool.setCurrentText('Entrances')
            self.window.statusBar().showMessage('Click the tile where the entrance should go. Click Move again to stop.')

    def move_to(self,x,y):
        entry=self.entry()
        if entry is None:return
        w=self.window
        try:
            edits=entrance_move_changes(w,entry,x,y)
        except ValueError as error:
            w.error(str(error));return
        self.move_button.setChecked(False)
        if not w.commit_changes(edits,'Move entrance and trigger tile'):return
        for row,e in enumerate(self.entries):
            if (e.x,e.y)==(x,y):self.table.selectRow(row);break
        w.statusBar().showMessage('Entrance moved. Check where the player arrives when coming back out.')

    def commit_destination(self):
        if self.selected_key is None:return
        w=self.window;v={name:s.value() for name,s in self.fields.items()};attrs=w.rom.attributes[w.rom.areas[v["Area"]].attributes_id]
        if v["X"]>=attrs.width or v["Y"]>=attrs.height:w.error("Arrival coordinates exceed the destination map");return
        raw=bytearray(w.project.fixed("destination",self.selected_key));raw[-3:]=bytes((v["Area"],v["Y"],v["X"]|(v["Facing"]<<6)))
        w.commit_changes(changes(w.project,"destination",self.selected_key,raw),"Edit shared exit destination")

    def commit_source(self):
        entry=self.entry()
        if not entry:return
        w=self.window;value=self.source_fields["Destination ID"].value()
        extra=entry.action in (0,4) and value>=217 and value-217 in (set(w.project.content['entrances'])|{c['entry'] for c in w.project.newmaps.values()})
        if entry.action not in w.connections.TABLES or (value>=w.connections.TABLES[entry.action][1] and not extra):w.error("Destination ID is outside this action's table");return
        if entry.label.startswith("World node"):
            node=entry.source-0x310000 if entry.source>=0x310000 else (entry.source-pc(0x07EFCB))//2+0x16
            w.commit_changes(changes(w.project,"world_action",node,bytes((value,entry.action))),"Change overworld location link");return
        if entry.source not in w.project.coordinate_offsets:return
        x=self.source_fields["Source X"].value();y=self.source_fields["Source Y"].value()
        attrs=w.rom.attributes[w.rom.areas[w.area_id].attributes_id]
        if x>=attrs.width or y>=attrs.height:w.error("Source coordinates exceed this map");return
        # The engine chooses the first matching coordinate, so reject ambiguity.
        if any(e.source!=entry.source and (e.x,e.y)==(x,y) for e in self.entries):w.error("Another transition already uses these coordinates");return
        if not w.commit_changes(changes(w.project,"coordinate",entry.source,bytes((x,y,value))),"Edit shared exit coordinate record"):return
        w.statusBar().showMessage("Coordinate record updated. Source terrain must carry the intended trigger property; shared coordinate uses also change.")

    def find_references(self):
        if self.selected_key is None:return
        w=self.window;found=[]
        for area in w.rom.areas:
            _,props,state=w.renderer.metatiles(w.project,area.id)
            for entry in w.connections.for_area(area.id,state,props):
                if self.destination_key(entry)==self.selected_key:found.append(f"${area.id:02X} ({entry.x},{entry.y})")
        self.record.setText("Entrances that lead here now: "+(", ".join(found) or "none")+".\nOther story states and events can add more.")

    def follow(self):
        row=self.table.currentRow()
        if not 0<=row<len(self.entries):return
        entry=self.entries[row]
        if entry.target is None:
            self.window.statusBar().showMessage("The game decides where this one leads.");return
        area,x,y,facing=entry.target;w=self.window
        w.select_area(area);w.arrival=(area,x,y)
        w.canvas.centerOn(x*16+8,y*16+8);w.refresh_map()
        w.statusBar().showMessage(f"The green circle is where the player arrives: {x}, {y}.")


def row_name(row):return f"{row:X}"

def entrance_move_changes(w,entry,x,y):
    """Atomic base-terrain swap plus coordinate lookup move; never changes destinations."""
    area=w.rom.areas[w.area_id];attrs=w.rom.attributes[area.attributes_id]
    if area.layout_id==0:raise ValueError('Move overworld nodes with the Routes editor.')
    if not (0<=x<attrs.width and 0<=y<attrs.height):raise ValueError('New entrance is outside this map.')
    if (x,y)==(entry.x,entry.y):return {}
    from .connections import NO_DOOR
    if entry.label==NO_DOOR:raise ValueError('This entrance has no door tile any more. Paint one here first, or delete the entrance.')
    target=w.target.currentData()
    if not isinstance(target,(tuple,list)) or tuple(target)!=('layout',w.project.layout_id(w.area_id)):raise ValueError('Choose Base terrain before moving an entrance.')
    points=((entry.x,entry.y),(x,y))
    for px,py in points:
        if w.terrain_source(px,py)!=py*attrs.width+px:raise ValueError('This position uses shifted terrain. Entrance movement here needs separate layer handling.')
        for action in w._state.applied:
            if action.opcode==0x22:
                patch=w.rom.changes[action.value]
                if patch.x<=px<patch.x+patch.width and patch.y<=py<patch.y+patch.height:raise ValueError('An active state change covers this position. Preview a state without that replacement before moving the base entrance.')
    _,props,state=w.renderer.metatiles(w.project,w.area_id)
    target_cell=state.cells[y*attrs.width+x]
    if int(props[target_cell&127,1])&0xE0==0x80:raise ValueError('The target is already a door/transition trigger. Paint an ordinary ground tile at that spot first, then drag the entrance there; the original working doorway will move with it.')
    if entry.action!=3 and entry.source not in w.project.coordinate_offsets:raise ValueError('This entrance has no editable coordinate record.')
    # Include inactive coordinate records and fallback records, not only visible triggers.
    cursor=pc(0x05F9F8)+int.from_bytes(w.rom.data[pc(0x05F920)+w.area_id*2:pc(0x05F920)+w.area_id*2+2],'little')
    while area.id<108 and cursor+3<=pc(0x05FFFF)+1:
        raw=w.project.fixed('coordinate',cursor) if cursor in w.project.coordinate_offsets else w.rom.data[cursor:cursor+3]
        rx,ry,_=raw
        if ry&128:break
        if cursor!=entry.source and (rx,ry)==(x,y):raise ValueError('Another coordinate record already uses this tile, including possible inactive entrances.')
        cursor+=3
    layout_id=w.project.layout_id(w.area_id)
    raw=bytearray(w.project.resource('layout',layout_id));a=entry.y*attrs.width+entry.x;b=y*attrs.width+x
    from .expanded_content import coordinate_id
    for i,e in w.project.content['entrances'].items():
        source=coordinate_id(i)
        if e['area']==w.area_id and source!=entry.source and tuple(w.project.fixed('coordinate',source)[:2])==(x,y):raise ValueError('Another new entrance occupies this tile.')
    raw[a],raw[b]=raw[b],raw[a]
    edits=changes(w.project,'layout',layout_id,raw)
    if entry.action!=3:edits.update(changes(w.project,'coordinate',entry.source,bytes((x,y,entry.value))))
    return edits
