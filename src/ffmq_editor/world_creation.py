"""Create a connected overworld location without changing existing IDs."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QFormLayout,QLabel,QComboBox,QSpinBox,QPushButton,QLineEdit
from .world import DIRECTIONS,position
from .world_expansion import nodes,add_node,node_label
from .expanded_content_editor import commit

def open_new_location(w,source,direction):
 if not w.project.expanded:
  from .expansion_editor import show_expansion
  show_expansion(w);return
 d=QDialog(w);d.setWindowTitle('Add overworld location');d.resize(610,440);box=QVBoxLayout(d)
 note=QLabel('This adds a location to the overworld, with a path there and back. Place its picture afterwards, in Artwork.');note.setWordWrap(True);box.addWidget(note)
 form=QFormLayout();box.addLayout(form);start=QComboBox()
 for n in nodes(w.project):start.addItem(f'{node_label(w.project,n)} · {position(w.project,n)}',n)
 start.setCurrentIndex(start.findData(source));form.addRow('Connect from',start)
 way=QComboBox();way.addItems(DIRECTIONS);way.setCurrentIndex(direction);form.addRow('Direction',way)
 distance=QSpinBox();distance.setRange(1,31);distance.setValue(2);form.addRow('Distance in tiles',distance)
 entry=QComboBox()
 for n in range(22,56):
  raw=w.project.fixed('world_action',n)
  if raw[1] not in (0,1,2,4,5):continue
  target=w.connections.destination(raw[1],raw[0])
  if target:entry.addItem(f'{w.rom.areas[target[0]].name} · node ${n:02X}',n)
 for n in sorted(w.project.newmaps):entry.addItem(f'{w.rom.areas[n].name} · NEW area ${n:02X}',n)
 entry.setCurrentIndex(max(0,entry.findData(23)));form.addRow('Destination',entry)
 flag=QSpinBox();flag.setRange(1,255);flag.setDisplayIntegerBase(16);flag.setPrefix('$');flag.setValue(6);form.addRow('Opens with',flag)
 name=QLineEdit();name.setMaxLength(16);name.setPlaceholderText('Optional');form.addRow('Name in the game',name)
 hint=QLabel('Without a name it uses the name of the destination. Flag $06 is on from the start of the game, so the path is open at once. The exit of the destination map has to lead back to the overworld.');hint.setWordWrap(True);box.addWidget(hint)
 box.addStretch(1);create=QPushButton('Add location');create.setDefault(True);box.addWidget(create)
 def apply():
  def operation():
   add_node(w.project,start.currentData(),way.currentIndex(),distance.value(),23 if entry.currentData() in w.project.newmaps else entry.currentData(),entry.currentData(),flag.value())
   if name.text().strip():
    from .world_expansion import rename_spot
    rename_spot(w.project,max(nodes(w.project)),name.text())
  if commit(w,operation,'Add overworld location and routes'):d.accept();w.world_editor.node.setValue(max(nodes(w.project)))
 create.clicked.connect(apply);w.new_world_dialog=d;d.setModal(True);d.show()
