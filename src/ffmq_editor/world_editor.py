"""Route and condition editing without reallocating route streams."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QSpinBox,QComboBox,QCheckBox,QPushButton,QTableWidget,QHeaderView,QInputDialog,QListWidget,QListWidgetItem
from .panels import HexBox,Page,flag_text,Technical,form,heading,hint,row,stacked
from .ui_kit import narrow,set_margins
from .world import DIRECTIONS,points,position,gate,available,validate
from .resources import changes
from .world_expansion import routes,route_data,nodes

class PlaceField(QComboBox):
    """A location by name, with the value interface of a number field."""
    def value(self):return self.currentData() or 0
    def setValue(self,value):self.setCurrentIndex(max(0,self.findData(value)))

class WorldEditor(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.loading=False
        # The number of the selected location. The list shows it by name.
        self.node=QSpinBox(self);self.node.setRange(1,56);self.node.setValue(0x16);self.node.hide()
        self.list=QListWidget();self.list.setUniformItemSizes(True);self.list.currentItemChanged.connect(self.picked)
        page=Page();box=page.box;self.title=heading();box.addWidget(self.title);self.status=hint();box.addWidget(self.status)
        fields=form();box.addLayout(fields)
        self.direction=QComboBox();self.direction.addItems(DIRECTIONS);self.direction.setToolTip('Each location can have a path in four directions');fields.addRow('Going',self.direction)
        self.destination=narrow(PlaceField());follow=QPushButton('Select');follow.setToolTip('Select the location at the other end')
        follow.clicked.connect(lambda:self.node.setValue(self.destination.value() or self.node.value()));fields.addRow('Leads to',row(self.destination,follow))
        self.flag=HexBox();self.flag.setRange(0,255);fields.addRow('Opens with',self.flag)
        self.flag_name=hint();fields.addRow('',self.flag_name);self.preview=QCheckBox('Show the map with it open');fields.addRow('',self.preview)
        box.addWidget(QLabel('Path'))
        self.steps=QTableWidget(0,2);self.steps.setHorizontalHeaderLabels(['Direction','Tiles (1–31)']);self.steps.setMinimumHeight(156);self.steps.setShowGrid(False);self.steps.setSelectionMode(QTableWidget.SelectionMode.NoSelection);self.steps.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.steps.verticalHeader().setDefaultSectionSize(30);self.steps.verticalHeader().hide();self.steps.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);box.addWidget(self.steps)
        self.add_step=QPushButton('Add step');self.remove_step=QPushButton('Remove last');box.addWidget(row(self.add_step,self.remove_step))
        self.add_step.clicked.connect(lambda:self.append_segment(0,1));self.remove_step.clicked.connect(lambda:self.steps.removeRow(self.steps.rowCount()-1) if self.steps.rowCount() else None)
        apply=QPushButton('Apply path');apply.setToolTip('The path has to end at the location it leads to. The way back is a path of its own.');apply.clicked.connect(self.commit);box.addWidget(apply)
        technical=Technical();box.addWidget(technical);self.info=hint();technical.box.addWidget(self.info)
        self.split=stacked(self.list,page,(260,540));set_margins(QVBoxLayout(self),0,0).addWidget(self.split)
        for control in (self.node,self.direction):
            (control.valueChanged if control is self.node else control.currentIndexChanged).connect(self.selected)
        self.flag.valueChanged.connect(self.flag_changed);self.preview.toggled.connect(self.preview_changed)

    def picked(self,item,_=None):
        if item is not None and not self.loading:self.node.setValue(item.data(Qt.ItemDataRole.UserRole))

    def show_places(self):
        from .world_expansion import spot_name
        p=self.window.project;places=[(n,spot_name(p,n)) for n in nodes(p)]
        # Battlefields come first in the game. The named places are what one looks for.
        places.sort(key=lambda place:place[1]=='Battlefield')
        if places!=getattr(self,'_places',None):
            self._places=places;self.list.clear();self.destination.clear();self.destination.addItem('Nowhere',0)
            for n,name in places:
                item=QListWidgetItem(f'{name} · {n:02X}');item.setData(Qt.ItemDataRole.UserRole,n);self.list.addItem(item);self.destination.addItem(f'{name} · {n:02X}',n)
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole)==self.node.value() and i!=self.list.currentRow():self.list.setCurrentRow(i)
        self.title.setText(dict(places)[self.node.value()])

    def route(self):return next(r for r in routes(self.window.project) if (r.node,r.direction)==(self.node.value(),self.direction.currentIndex()))

    def selected(self):
        self.refresh()
        if hasattr(self.window,"render_timer"):
            self.window.refresh_map();x,y=position(self.window.project,self.node.value());self.window.canvas.centerOn(x*16+8,y*16+8)

    def flag_changed(self):
        self.flag_name.setText(flag_text(self.flag.value()) if self.flag.value() else "Never. There is no path this way.")
        self.preview.blockSignals(True);self.preview.setChecked(self.flag.value() in self.window.project.flags);self.preview.setEnabled(self.flag.value()!=0);self.preview.blockSignals(False)

    def preview_changed(self,enabled):
        if self.loading or not self.flag.value():return
        flags=self.window.project.flags
        (flags.add if enabled else flags.discard)(self.flag.value())
        self.window.refresh()

    def refresh(self):
        self.loading=True
        try:
            p=self.window.project
            self.node.blockSignals(True);self.node.setMaximum(max(nodes(p)))
            if self.node.value() not in nodes(p):self.node.setValue(0x16)
            self.node.blockSignals(False);self.show_places()
            
            for control in (self.add_step,self.remove_step):control.setEnabled(p.expanded);control.setToolTip('' if p.expanded else 'Paths can only become longer or shorter with the 1 MiB ROM size (File, ROM size)')
            self.delete_button.setEnabled(self.node.value() in p.world['nodes']);self.delete_button.setToolTip('Remove this location and the routes to it. Its map stays.' if self.delete_button.isEnabled() else 'Only locations you added can be deleted.')
            r=self.route();raw=route_data(p,r)
            self.destination.setValue(raw[0]);self.flag.setValue(gate(p,r));self.flag_changed()
            end=points(p,r)[-1];refs=[f"{x.node:02X}/{DIRECTIONS[x.direction]}" for x in routes(p) if x.offset==r.offset]
            self.info.setText(f"Path at ${r.offset:06X} in the file\nFrom {position(p,r.node)} to {end}\nShared by "+", ".join(refs))
            self.status.setText('No path this way.' if not raw[0] and len(raw)==1 else 'This path is open.' if available(p,r) else 'This path is closed at this point of the story.')
            self.steps.setRowCount(len(raw)-1)
            for i,step in enumerate(raw[1:]):
                direction=QComboBox();direction.addItems(DIRECTIONS);direction.setCurrentIndex((step>>5)&3)
                length=QSpinBox();length.setRange(1,31);length.setValue(step&31)
                self.steps.setCellWidget(i,0,direction);self.steps.setCellWidget(i,1,length)
        finally:self.loading=False

    def commit(self):
        p=self.window.project;r=self.route()
        raw=bytes([self.destination.value()]+[128|(self.steps.cellWidget(i,0).currentIndex()<<5)|self.steps.cellWidget(i,1).value() for i in range(self.steps.rowCount())])
        try:validate(p,r,raw)
        except ValueError as error:self.window.error(error);return
        if p.expanded:
            from .expanded_content_editor import commit
            def edit():
                if r.node<=56 and raw==p.fixed('world_route',r.offset):p.world['routes'].pop(r.node*4+r.direction,None)   # As it was.
                else:p.world['routes'][r.node*4+r.direction]=raw
                p.set(('world_gate',r.node,r.direction),self.flag.value())
            commit(self.window,edit,'Edit expanded overworld route');return
        edits=changes(p,"world_route",r.offset,raw)
        key=("world_gate",r.node,r.direction);old=p.get(key)
        if old!=self.flag.value():edits[key]=(old,self.flag.value())
        self.window.commit_changes(edits,"Edit overworld route")


    def append_segment(self,direction,length):
        if self.steps.rowCount()>=128:return
        row=self.steps.rowCount();self.steps.insertRow(row)
        d=QComboBox();d.addItems(DIRECTIONS);d.setCurrentIndex(direction)
        n=QSpinBox();n.setRange(1,31);n.setValue(length)
        for column,field in enumerate((d,n)):self.steps.setCellWidget(row,column,field)

    def new_location(self):
        from .world_creation import open_new_location
        open_new_location(self.window,self.node.value(),self.direction.currentIndex())


    def delete_location(self):
        from .expanded_content_editor import delete
        from .removal import remove_place
        p=self.window.project;n=self.node.value()
        if n in p.world['nodes']:delete(self.window,lambda:remove_place(p,n),'Delete overworld location')

    def rename_location(self):
        from .world_expansion import spot_name,rename_spot
        from .expanded_content_editor import commit
        p=self.window.project;n=self.node.value()
        text,ok=QInputDialog.getText(self,'Rename location','Name in the game, up to 16 characters',text=spot_name(p,n))
        if ok:commit(self.window,lambda:rename_spot(p,n,text),'Rename overworld spot')
