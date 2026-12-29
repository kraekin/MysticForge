"""Explicit ROM-size choice and scoped terrain-copy operations."""
from copy import deepcopy
from PySide6.QtGui import QUndoCommand
from .panels import heading,hint
from .ui_kit import mark
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QMessageBox

def snapshot(project):
    return deepcopy((project.expanded,project.layout_copies,project.layout_bindings,project.content,project.world,project.landmarks,project.newmaps,project.sprite_sets,project.event_edits,project.private_dialogues,project.setup_labels,project.map_sizes,project.story_scene,project.rebuilt_events,project.edits))

def restore(project,state):
    project.expanded,project.layout_copies,project.layout_bindings,project.content,project.world,project.landmarks,project.newmaps,project.sprite_sets,project.event_edits,project.private_dialogues,project.setup_labels,project.map_sizes,project.story_scene,project.rebuilt_events,project.edits=deepcopy(state)
    from .new_maps import sync_catalog
    sync_catalog(project)

class StructureCommand(QUndoCommand):
    def __init__(self,w,before,after,label):
        super().__init__(label);self.w=w;self.before=before;self.after=after
    def apply(self,state):
        p=self.w.project;restore(p,state)
        p.validate_expansion()
        if hasattr(self.w,'event_browser'):self.w.event_browser.stale=True
        self.w.refresh()
    def undo(self):self.apply(self.before)
    def redo(self):self.apply(self.after)

def set_expansion(w,enabled):
    if not w.confirm_database_edits():return False
    w.end_stroke();p=w.project
    if p.expanded==enabled:return True
    from .expanded_content import active
    from .world_expansion import active as world_active
    from .private_dialogue import owners
    # Events whose NPC was removed do not count: nobody can see or delete them.
    talking=any(owners(p,key) for key in p.private_dialogues)
    if not enabled and (p.rebuilt_events or p.story_scene or talking or p.layout_copies or active(p) or world_active(p) or (p.landmarks is not None and len(p.landmarks)>143)):
        QMessageBox.information(w,'ROM size','This project has maps, events or objects that only fit in 1 MiB. Delete them first, or keep that size.');return False
    from .expanded_content_editor import commit
    def change():
        if not enabled:p.private_dialogues={}
        p.expanded=enabled
    return commit(w,change,'Use 1 MiB' if enabled else 'Keep 512 KiB')

def show_expansion(w,startup=False):
    dialog=QDialog(w);dialog.setWindowTitle('ROM size');dialog.resize(480,240)
    box=QVBoxLayout(dialog);box.addWidget(heading('How large may the exported ROM become?'))
    note=QLabel('With 1 MiB there is room for more terrain, new maps, more objects, new entrances and your own events. With 512 KiB the ROM keeps its original size, and only what is already there can be changed.');note.setWordWrap(True);box.addWidget(note)
    box.addWidget(hint('Your original ROM file is never changed. You can come back to this under File, ROM size.'));box.addStretch(1)
    row=QHBoxLayout();box.addLayout(row);row.addWidget(hint('Now: '+('1 MiB' if w.project.expanded else '512 KiB')),1)
    keep=QPushButton('Keep 512 KiB');expand=mark(QPushButton('Use 1 MiB'),primary=True);expand.setDefault(True);row.addWidget(keep);row.addWidget(expand)
    keep.clicked.connect(lambda:dialog.accept() if set_expansion(w,False) else None)
    expand.clicked.connect(lambda:dialog.accept() if set_expansion(w,True) else None)
    w.expansion_dialog=dialog;dialog.setModal(True);dialog.show()

def share_terrain(w):
    from .expanded_content_editor import delete
    from .removal import share_terrain as share
    area=w.area_id
    if delete(w,lambda:share(w.project,area),'Use the shared terrain',f'{w.rom.areas[area].name} goes back to the terrain and size it shares with its other setups. Changes made to its own terrain are lost.'):w.selection.reset();w.fit_views()

def copy_terrain(w):
    if w.area_id in w.project.layout_bindings:share_terrain(w);return
    if not w.confirm_database_edits():return
    w.end_stroke();p=w.project;area=w.rom.areas[w.area_id]
    if not p.expanded:
        show_expansion(w);return
    members=[a.id for a in w.rom.areas if a.offset==area.offset]
    from .workspace_ui import version_name
    labels='\n'.join(f'• {version_name(w,i)}' for i in members)
    note=('Copy current base terrain for:\n'+labels+'\n\nOther configurations retain their terrain. Objects, entrances, palettes, graphics and restoration changes remain shared. Restoration changes may still replace some tiles in this copy.')
    if len(members)>1:note+='\n\nThese configurations share one area record and must move together in this version.'
    if QMessageBox.question(w,'Make terrain independent?',note,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
    before=snapshot(p)
    try:
        p.copy_terrain(w.area_id);after=snapshot(p)
    except ValueError as error:
        restore(p,before);w.error(error);return
    restore(p,before)
    w.stack.push(StructureCommand(w,before,after,'Make terrain independent'))
