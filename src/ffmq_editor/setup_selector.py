"""Visible setup choices and the evidence behind their names."""
from html import escape
from .ui_kit import mark
from PySide6.QtCore import Qt,QRectF
from PySide6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,
    QLabel,QPushButton,QTabWidget,QTextBrowser,QTreeWidget,QTreeWidgetItem,QApplication,QLineEdit,QPlainTextEdit,QSizePolicy)
from .map_setups import info,audit,catalogue

def name_targets(w):
    """Say what each entry of "Paint on" is: the map itself, or a change the story makes to it."""
    from .event_flags import KNOWN_NAMES,flag_label
    combo=w.target;p=w.project;names=[]
    for index in range(1,combo.count()):
        resource=combo.itemData(index)[1];patch=w.rom.changes[resource]
        actions=[a for a in w.rom.area_actions[w.area_id] if a.opcode==0x22 and a.value==resource]
        name=' / '.join(dict.fromkeys(KNOWN_NAMES.get(a.flag,f'Flag ${a.flag:02X}') for a in actions))
        tip=f'Change ${resource:02X}: {patch.width} × {patch.height} tiles at {patch.x}, {patch.y}\n'+'\n'.join(flag_label(a.flag)+(' (shown now)' if a.flag in p.flags else ' (not shown now)') for a in actions)
        names.append((index,name,tip,resource))
    for index,name,tip,resource in names:
        # Several changes can belong to the same flag.
        if sum(n==name for _,n,_,_ in names)>1:name+=f' (${resource:02X})'
        combo.setItemText(index,name);combo.setItemData(index,tip,Qt.ItemDataRole.ToolTipRole)
    combo.setEnabled(bool(names));combo.setToolTip('Paint on the map itself, or on a change that the story makes to it' if names else 'The story does not change the tiles of this map')

def focus_objects(w):
    objects=w.project.objects(w.area_id)
    if not objects:w.canvas.set_zoom(None);return
    xs=[o[3]&63 for o in objects];ys=[o[2]&63 for o in objects]
    w.canvas.show_area(QRectF((min(xs)-3)*16,(min(ys)-3)*16,(max(xs)-min(xs)+7)*16,(max(ys)-min(ys)+7)*16))

def show_details(w):
    p=w.project;area_id=w.area_id;r=info(p,area_id)
    dialog=QDialog(w);dialog.setWindowTitle('Setups of this map');dialog.resize(1000,730)
    box=QVBoxLayout(dialog);heading=QLabel(f'{w.rom.areas[area_id].name} · {r["name"]}');mark(heading,role='heading');box.addWidget(heading)
    note=QLabel('A setup is one version of a map, with its own objects and entrances. Setups can share their terrain.');note.setWordWrap(True);box.addWidget(note)
    tabs=QTabWidget();box.addWidget(tabs,1)
    overview=QWidget();layout=QVBoxLayout(overview);tabs.addTab(overview,'Name')
    description=QTextBrowser();description.setHtml(f'<h3>{escape(r["name"])}</h3><p>{escape(r["meaning"])}</p><p>{escape(r["evidence"])}</p><p>Names describe the original game unless you assign a project label. Object or entrance edits may change that role.</p>');layout.addWidget(description)
    from .event_flags import flag_label
    from .field_actions import field_action
    changes=''.join('<li>'+escape(flag_label(a.flag)+': '+field_action(a.opcode,a.value))+'</li>' for a in p.rom.area_actions[area_id])
    description.append('<h3>Story-dependent changes within this setup</h3>'+('<ul>'+changes+'</ul>' if changes else '<p>No restoration actions in this area’s action list. Object visibility and scripts can still depend on flags.</p>'))
    label=QLineEdit(r['name']);label.setMaxLength(80);layout.addWidget(QLabel('Name in this project'));layout.addWidget(label)
    meaning=QPlainTextEdit(r['meaning']);meaning.setMaximumHeight(100);layout.addWidget(QLabel('Description (up to 400 characters)'));layout.addWidget(meaning)
    buttons=QHBoxLayout();layout.addLayout(buttons)
    save=QPushButton('Save');reset=QPushButton('Use original name');buttons.addWidget(save);buttons.addWidget(reset)
    def rename(clear=False):
        from .expanded_content_editor import commit
        def apply():
            if clear:p.setup_labels.pop(area_id,None)
            else:p.setup_labels[area_id]=[label.text().strip(),meaning.toPlainText()]
        if commit(w,apply,'Name map setup'):
            fresh=info(p,area_id);label.setText(fresh['name']);meaning.setPlainText(fresh['meaning']);heading.setText(f'{w.rom.areas[area_id].name} · {fresh["name"]}')
    save.clicked.connect(lambda:rename());reset.clicked.connect(lambda:rename(True))
    differences=QTreeWidget();differences.setHeaderLabels(['Other setup','Terrain','Object list','Area settings','Metatiles','Palette']);tabs.addTab(differences,'Compare')
    area=p.rom.areas[area_id]
    for i in p.rom.shared_areas(area.layout_id):
        if i==area_id:continue
        other=p.rom.areas[i];changed=[n for n,(a,b) in enumerate(zip(area.header,other.header)) if a!=b]
        fields={0:'terrain/flags',1:'graphics profile',2:'sprite set'}
        item=QTreeWidgetItem([info(p,i)['name'],'Yes' if p.layout_id(i)==p.layout_id(area_id) else 'Independent terrain',
             'Identical' if p.objects(i)==p.objects(area_id) else f'Different · {len(p.objects(i))} records',
             'Same record (alias)' if area.offset==other.offset and area.header==other.header else 'Different '+', '.join(fields.get(n,f'header byte {n}') for n in changed) if changed else 'Same header; separate record',
             'Shared set' if p.tileset(i)==p.tileset(area_id) else 'Different sets',
             'Shared palette' if p.state(i).palette==p.state(area_id).palette else 'Different palettes'])
        item.setToolTip(3,'Changed header byte indices: '+str(changed)+'. Identical headers do not imply identical coordinate tables.');differences.addTopLevelItem(item)
    if differences.topLevelItemCount()==0:differences.addTopLevelItem(QTreeWidgetItem(['No other setups share this original layout.']))
    for i in range(3):differences.resizeColumnToContents(i)
    entry_page=QWidget();entry_box=QVBoxLayout(entry_page);tabs.addTab(entry_page,'Entered from')
    entry_note=QLabel('This is how the original game gets here. Search this project to include your own changes.');entry_note.setWordWrap(True);entry_box.addWidget(entry_note)
    tree=QTreeWidget();tree.setHeaderLabels(['Source','Source tile','Arrival tile','Evidence']);tree.setColumnWidth(0,265);entry_box.addWidget(tree)
    def fill(record):
        tree.clear()
        for e in record.get('incoming',[]):
            source=(p.rom.areas[e['source_area']].name+' · '+info(p,e['source_area'])['name']) if e['kind']=='entrance' else f'Event ${e["address"]:06X}'
            item=QTreeWidgetItem([source,str(tuple(e['source_xy'])) if e.get('source_xy') else '—',str(tuple(e['arrival'])),'Coordinate-backed trigger' if e['kind']=='entrance' else 'Decoded field command'])
            item.setData(0,Qt.ItemDataRole.UserRole,e);item.setToolTip(3,'Preview samples: '+', '.join(e.get('samples',[])) if e['kind']=='entrance' else 'Execution depends on event callers and branches.');tree.addTopLevelItem(item)
        if not record.get('incoming'):tree.addTopLevelItem(QTreeWidgetItem(['No static incoming link found. Runtime entry remains possible.']))
    # The stored catalogue was made from USA 1.0; its event addresses differ in 1.1.
    stored=catalogue().get(area_id,{})
    fill(dict(stored,incoming=[dict(e,address=p.base_rom.at(e['address'])) if e['kind']=='event' else e for e in stored.get('incoming',[])]))
    controls=QHBoxLayout();entry_box.addLayout(controls);scan=QPushButton('Search this project');visit=QPushButton('Go to selected source');controls.addWidget(scan);controls.addWidget(visit)
    def inspect():
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:report=audit(p);fill(next(r for r in report['areas'] if r['id']==area_id));entry_note.setText('Current-project snapshot. All restoration combinations and individual relevant flags sampled. Unresolved/runtime-only entries are not guessed.')
        except (ValueError,IndexError) as error:w.error(error)
        finally:QApplication.restoreOverrideCursor()
    scan.clicked.connect(inspect)
    def go():
        item=tree.currentItem();e=item.data(0,Qt.ItemDataRole.UserRole) if item else None
        if not e:return
        if e['kind']=='entrance':
            dialog.accept();w.select_area(e['source_area']);w.tool.setCurrentText('Entrances');w.show_connections.setChecked(True)
            x,y=e['source_xy'];w.arrival=(e['source_area'],x,y);w.refresh_map();w.canvas.centerOn(x*16+8,y*16+8)
            w.statusBar().showMessage('Entry source highlighted. Its availability depends on story state and the reachable map section.')
        else:
            from .event_inspector import EventInspector
            dialog.accept();w.event_inspector=EventInspector(w,f'Entry command ${e["address"]:06X}','Static field command; callers determine when it executes.',e['address']);w.event_inspector.show()
    visit.clicked.connect(go);tree.itemDoubleClicked.connect(lambda *_:go())
    close=QPushButton('Close');close.clicked.connect(dialog.accept);box.addWidget(close);dialog.exec()
