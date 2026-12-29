"""Modeless event search and incoming-reference navigation."""
from .ui_kit import mark
from .event_editing import event_rom
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QComboBox,
    QPushButton,QSplitter,QWidget,QTreeWidget,QTreeWidgetItem,QPlainTextEdit,QApplication,QTabWidget)
from .event_catalog import EventCatalog
from .event_inspector import EventInspector

ROLE=Qt.ItemDataRole.UserRole

class EventBrowser(QDialog):
    def __init__(self,window):
        super().__init__(window);self.window=window;self.inspector=None;self.stale=False
        self.setWindowTitle('All scripts and their uses');self.resize(1200,820)
        box=QVBoxLayout(self)
        self.note=QLabel();self.note.setWordWrap(True);box.addWidget(self.note)
        bar=QHBoxLayout();box.addLayout(bar)
        self.search=QLineEdit();self.search.setPlaceholderText('Search dialogue, address, NPC ID, area name or reference…');bar.addWidget(self.search,1)
        self.category=QComboBox();self.category.addItems(['All events','NPC events','World / cutscene events','Text fragments','Linked routines / branches','With map references','Current map']);bar.addWidget(self.category)
        self.search.setClearButtonEnabled(True)
        refresh=QPushButton('Refresh');refresh.clicked.connect(lambda:self.refresh());bar.addWidget(refresh)
        flags=QPushButton('Flags…');flags.clicked.connect(self.show_flags);bar.addWidget(flags)
        split=QSplitter();box.addWidget(split,1)
        self.list=QTreeWidget();self.list.setRootIsDecorated(False);self.list.setHeaderLabels(['Event / NPC','Address','Uses']);self.list.setColumnWidth(0,285);self.list.setColumnWidth(1,100);split.addWidget(self.list)
        right=QWidget();layout=QVBoxLayout(right);split.addWidget(right);split.setSizes([500,700])
        self.heading=QLabel();self.heading.setWordWrap(True);layout.addWidget(self.heading)
        self.scope=QLabel();self.scope.setWordWrap(True);layout.addWidget(self.scope)
        self.details=QTabWidget();layout.addWidget(self.details,1)
        self.preview=QPlainTextEdit();self.preview.setReadOnly(True);self.details.addTab(self.preview,'Dialogue and actions')
        actions=QHBoxLayout();layout.addLayout(actions)
        self.dialogue_button=QPushButton('Preview…');self.dialogue_button.clicked.connect(self.preview_dialogue);actions.addWidget(self.dialogue_button)
        self.summary_button=QPushButton('Summary…');self.summary_button.clicked.connect(self.open_summary);actions.addWidget(self.summary_button)
        self.open_button=QPushButton('Event flow…');self.open_button.clicked.connect(self.open_event);actions.addWidget(self.open_button)
        self.edit_button=QPushButton('Edit…');self.edit_button.clicked.connect(self.edit_event);actions.addWidget(self.edit_button)
        self.reference_note=QLabel('Select an Object reference to go to that person or edit the event.');self.reference_note.setWordWrap(True);layout.addWidget(self.reference_note)
        self.references=QTreeWidget();self.references.setRootIsDecorated(False);self.references.setHeaderLabels(['Type','Source']);self.references.setColumnWidth(0,85);self.details.addTab(self.references,'Used by')
        self.visit_button=QPushButton('Go to selected reference');self.visit_button.clicked.connect(self.visit);navigation=QHBoxLayout();layout.addLayout(navigation);navigation.addWidget(self.visit_button)
        self.event_button=QPushButton('Edit this person’s event…');navigation.addWidget(self.event_button);self.event_button.clicked.connect(self.custom_event)
        self.count=QLabel();box.addWidget(self.count)
        close=QPushButton('Close');close.clicked.connect(self.close);box.addWidget(close)
        self.search.textChanged.connect(self.filter);self.category.currentIndexChanged.connect(self.filter)
        self.list.itemSelectionChanged.connect(self.select);self.list.itemDoubleClicked.connect(lambda *_:self.open_event())
        self.references.itemDoubleClicked.connect(lambda *_:self.visit())
        self.references.itemSelectionChanged.connect(self.reference_selected)
        window.stack.indexChanged.connect(self.mark_stale)
        self.refresh()

    def mark_stale(self,*_):
        self.stale=True;self.note.setText('Project changed. Refresh to update object and entrance references. This browser is a project snapshot.')

    def selected_key(self):
        item=self.list.currentItem();return tuple(item.data(0,ROLE)) if item else None

    def selected_reference(self):
        item=self.references.currentItem();ref=item.data(0,ROLE) if item else None
        return (ref.kind,ref.target) if ref is not None else None

    def refresh(self):
        """Rebuild from the project. True if the same event is still selected."""
        key=self.selected_key();reference=self.selected_reference()
        # Custom events move whenever an earlier one changes length, so follow
        # them by NPC ID. An address could by now belong to a different event.
        moved=next((i for i,a in getattr(self,'private_entries',{}).items() if key and a==key[0]),None)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:self.catalog=EventCatalog(event_rom(self.window.project),self.window.project)
        finally:QApplication.restoreOverrideCursor()
        self.project=self.window.project;self.snapshot_edits=dict(self.project.edits);self.snapshot_events=dict(self.project.event_edits);self.snapshot_private=dict(self.project.private_dialogues);self.stale=False
        self.private_entries=dict(getattr(event_rom(self.project),'private_npc_entries',{}))
        wanted=key
        if moved is not None:wanted=(self.private_entries[moved],key[1]) if moved in self.private_entries else None
        elif key and key[0] in self.private_entries.values():wanted=None
        self.note.setText('Search for words an NPC says, a map name, or an event ID. Select an event to read it; Used by shows where it is referenced. '+ ' '.join(self.catalog.notes))
        # Old rows must not reach select(): their keys are gone from the catalog.
        self.list.blockSignals(True);self.list.clear();self.items={}
        for key2,record in sorted(self.catalog.records.items(),key=lambda kv:(not any(r.kind=='Object' for r in kv[1].references),not bool(kv[1].aliases),kv[0][0],kv[0][1] or -1)):
            label=', '.join(sorted(record.aliases)) or 'Linked routine / branch'
            objects=[r for r in record.references if r.kind=='Object']
            display=objects[0].label if len(objects)==1 else label
            if record.address in getattr(event_rom(self.window.project),'private_npc_entries',{}).values():display='Custom NPC · '+display
            item=QTreeWidgetItem([display,f'${record.address:06X}',str(len(record.references))])
            item.setData(0,ROLE,key2);item.setToolTip(0,label+(f' · bounded to {record.extent} bytes' if record.extent is not None else ''))
            self.list.addTopLevelItem(item);self.items[key2]=item
        if wanted in self.items:self.list.setCurrentItem(self.items[wanted])
        self.list.blockSignals(False);self.filter()
        kept=key is None or (wanted is not None and self.selected_key()==wanted)
        if kept and key is not None:self.list.scrollToItem(self.list.currentItem())
        if kept and reference is not None:
            row=next((r for r in map(self.references.topLevelItem,range(self.references.topLevelItemCount())) if r.data(0,ROLE) is not None and (r.data(0,ROLE).kind,r.data(0,ROLE).target)==reference),None)
            if row is None:kept=False
            else:self.references.setCurrentItem(row)
        return kept

    def filter(self,*_):
        query=self.search.text().strip().lower().replace('$','');category=self.category.currentIndex();visible=[]
        for key,item in self.items.items():
            record=self.catalog.records[key];aliases=' '.join(record.aliases)
            category_ok=(category==0 or category==1 and 'NPC ' in aliases or category==2 and ('World /' in aliases or 'opening cutscene' in aliases) or category==3 and 'Text fragment' in aliases or category==4 and not record.aliases or category==5 and any(r.kind in ('Object','Entrance') for r in record.references) or category==6 and any(r.kind in ('Object','Entrance') and r.target[0]==self.window.area_id for r in record.references))
            match=category_ok and all(word in record.search_text.replace('$','') for word in query.split())
            item.setHidden(not match)
            if match:visible.append(item)
        self.count.setText(f'{len(visible)} shown / {len(self.items)} indexed entries · includes unreferenced table entries; no arbitrary ROM scan')
        current=self.list.currentItem()
        if current is None or current.isHidden():self.list.setCurrentItem(visible[0] if visible else None)
        self.select()

    def select(self):
        item=self.list.currentItem();self.references.clear();self.visit_button.setEnabled(False)
        self.event_button.setEnabled(False)
        self.scope.clear()
        self.open_button.setEnabled(item is not None)
        self.edit_button.setEnabled(item is not None)
        self.summary_button.setEnabled(item is not None)
        if item is None:self.heading.setText('No matching events');self.preview.clear();self.dialogue_button.setEnabled(False);return
        record=self.catalog.records[tuple(item.data(0,ROLE))]
        names=', '.join(sorted(record.aliases)) or 'Linked routine / branch'
        owners=[r.label for r in record.references if r.kind=='Object']
        if len(owners)==1:names=owners[0]+' · '+names
        mark(self.heading,role='heading')
        private=record.address in getattr(event_rom(self.window.project),'private_npc_entries',{}).values()
        objects=sum(r.kind=='Object' for r in record.references)
        self.scope.setText(('Separate event of one person.' if private else 'Shared event: edits affect every use of these bytes.')+f' {objects} direct object reference(s). Calls and runtime assignments may add other users.')
        if not private:
            from .event_editing import segments_for
            editable=self.window.project.expanded and record.extent is None or bool(segments_for(self.window.project,record.address,record.extent))
            self.edit_button.setEnabled(editable)
            self.edit_button.setToolTip('Edit the supported dialogue and parameter spans used by every caller.' if editable else 'No editable spans here. Open Event flow and expand its called events to find dialogue.')
        else:self.edit_button.setToolTip('Open this event.')
        self.details.setTabText(1,f'Used by ({len(record.references)})')
        self.heading.setText(f'{names} · ${record.address:06X}'+(f' · {record.extent}-byte extent' if record.extent is not None else ''))
        issues='\nInspection notes: '+', '.join(sorted(record.issues)) if record.issues else ''
        self.dialogue_button.setEnabled(bool(record.dialogues))
        self.preview.setPlainText(('Dialogue\n\n'+'\n\n'.join(record.dialogues)+'\n\n— Event steps —\n\n' if record.dialogues else '')+record.action_preview+issues)
        for ref in sorted(record.references,key=lambda r:(r.kind,r.label,r.target)):
            row=QTreeWidgetItem([ref.kind,ref.label]);row.setData(0,ROLE,ref);self.references.addTopLevelItem(row)
        if not record.references:self.references.addTopLevelItem(QTreeWidgetItem(['','No incoming references found in the indexed static sources.']))

    def fresh(self):
        if self.stale or self.project is not self.window.project or self.snapshot_edits!=self.window.project.edits or self.snapshot_events!=self.window.project.event_edits or self.snapshot_private!=self.window.project.private_dialogues:
            if self.refresh():return True
            self.note.setText('The project changed and that event or reference is no longer there. Choose another one.');return False
        return True

    def preview_dialogue(self):
        from .dialogue_preview import DialoguePreview
        if not self.fresh():return
        item=self.list.currentItem()
        if item is None:return
        record=self.catalog.records[tuple(item.data(0,ROLE))]
        if record.dialogues:
            self.dialogue_preview=DialoguePreview(self,'\n\n'.join(record.dialogues),self.window.project.base_rom);self.dialogue_preview.show()

    def open_event(self):
        if not self.fresh():return
        item=self.list.currentItem()
        if item is None:return
        record=self.catalog.records[tuple(item.data(0,ROLE))]
        if self.inspector is not None:self.inspector.close();self.inspector.deleteLater()
        overview='\n'.join([*sorted(record.aliases),f'Event ${record.address:06X}',f'{len(record.references)} static incoming references. Browse references in the event browser.'])
        self.inspector=EventInspector(self.window,f'Event ${record.address:06X}',overview,record.address,extent=record.extent)
        self.inspector.show()

    def edit_event(self):
        if not self.fresh():return
        item=self.list.currentItem()
        if item is None:return
        record=self.catalog.records[tuple(item.data(0,ROLE))];p=self.window.project
        from .event_window import show_events
        from .private_dialogue import split_key
        own=next((i for i,a in self.private_entries.items() if a==record.address),None)
        if own is not None:show_events(self.window,('own',*split_key(own)));return
        # Pieces of text have a fixed place and size. So does everything in a ROM that was not enlarged.
        from .event_tree import scan
        from .rom import FormatError
        try:whole=record.extent is None and p.expanded and bool(scan(p.base_rom,record.address))
        except FormatError:whole=False
        if whole:show_events(self.window,('event',record.address));return
        from .event_editor import show_editor
        show_editor(self.window,record.address,record.extent)
        self.refresh()

    def open_summary(self):
        self.open_event()
        if self.inspector is not None:self.inspector.tabs.setCurrentWidget(self.inspector.summary)

    def show_flags(self):
        from .flag_browser import FlagBrowser
        if not self.fresh():return
        old=getattr(self,'flag_browser',None)
        if old is not None:old.close();old.deleteLater()
        self.flag_browser=FlagBrowser(self);self.flag_browser.show()

    def reference_selected(self):
        item=self.references.currentItem();ref=item.data(0,ROLE) if item else None
        self.visit_button.setEnabled(ref is not None)
        npc=False
        if ref is not None and ref.kind=='Object':
            area,index=ref.target;objects=self.window.project.objects(area)
            npc=0<=index<len(objects) and ((objects[index][5]>>3)&3)==0
        self.event_button.setEnabled(npc)

    def custom_event(self):
        if not self.fresh():return
        item=self.references.currentItem();ref=item.data(0,ROLE) if item else None
        if ref is None or ref.kind!='Object':return
        from .event_window import open_person
        open_person(self.window,*ref.target)

    def visit(self):
        if not self.fresh():return
        item=self.references.currentItem();ref=item.data(0,ROLE) if item else None
        if ref is None:return
        if ref.kind=='Event':
            self.search.clear();self.category.setCurrentIndex(0)
            self.list.setCurrentItem(self.items[ref.target]);self.list.scrollToItem(self.items[ref.target]);return
        area,index=ref.target;w=self.window;w.select_area(area)
        if ref.kind=='Object':
            w.tool.setCurrentText('Objects');w.object_editor.list.setCurrentRow(index)
            obj=w.project.objects(area)[index];x,y=obj[3]&63,obj[2]&63
        else:
            w.show_connections.setChecked(True);w.refresh_map()
            x,y=w.project.fixed('world_node',index)
            for i,entry in enumerate(w.connection_panel.entries):
                if entry.label.startswith(f'World node ${index:02X}'):w.connection_panel.table.selectRow(i);break
        w.canvas.centerOn(x*16+8,y*16+8);w.raise_();w.activateWindow()

def show_browser(window):
    browser=getattr(window,'event_browser',None)
    if browser is None:
        browser=EventBrowser(window);window.event_browser=browser
    elif browser.stale or browser.project is not window.project or browser.snapshot_edits!=window.project.edits or browser.snapshot_events!=window.project.event_edits or browser.snapshot_private!=window.project.private_dialogues:browser.refresh()
    browser.show();browser.raise_();browser.activateWindow()

def show_flag_guide(window):
    show_browser(window);window.event_browser.hide();window.event_browser.show_flags()
