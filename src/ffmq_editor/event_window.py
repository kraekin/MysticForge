"""One window for events: what people say, scenes, and the pieces they share.

Left the events, in the middle the steps of the chosen one in plain words, on
the right the map at that moment and the settings of the selected step. Changes
go into the project at once and are undone like any other change.
"""
from copy import deepcopy
from PySide6.QtCore import Qt,QTimer,QSize
from PySide6.QtGui import QColor,QIcon,QKeySequence,QPixmap,QShortcut
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QLineEdit,QComboBox,QTreeWidget,QTreeWidgetItem,QPushButton,QToolButton,QMenu,
    QScrollArea,QMessageBox,QApplication,QHeaderView)
from .ui_kit import S,M,L,mark,set_margins,narrow,WindowState,COLORS
from .panels import heading,hint,Note
from .rom import FormatError
from .custom_events import branches,walk
from .expansion_editor import StructureCommand,snapshot,restore
from .private_dialogue import record_for,npc_key,is_npc,owners,restorable,restore_original,assign_record
from .event_editing import PAGE
from .event_stage import Stage
from .event_form import StepForm
from . import event_names as N
from . import event_steps as E
from . import event_play as P
from . import event_tree as T

ROLE=Qt.ItemDataRole.UserRole
SCOPES=('On this map','What people say','Scenes','Shared pieces','Changed','Everything')

class EventCommand(StructureCommand):
    """Typing in one setting is one step of Undo."""
    def __init__(self,w,before,after,label,place):super().__init__(w,before,after,label);self.place=place
    def id(self):return 0x4556
    def mergeWith(self,other):
        if self.place is None or other.place!=self.place:return False
        self.after=other.after;return True

def at(actions,path):
    for part in path:actions=actions[part]
    return actions

class EventWindow(QDialog):
    clipboard=[]
    def __init__(self,window):
        super().__init__(window);self.main=window;window.event_window=self;self.project=window.project;self.key=None;self.who=None;self.area=None;self.actions=[];self.states={};self.route=[];self.path=();self.busy=False;self.playing=None;self.history=[];self.icons={};self.events={};self.rows={};self.items={};self.listed=False
        self.setWindowTitle('Events');self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint,True);self.setMinimumSize(1040,600);self.resize(1320,820)
        root=set_margins(QVBoxLayout(self),L,M);self.split=QSplitter();self.split.setChildrenCollapsible(False);self.split.setHandleWidth(L);root.addWidget(self.split,1)
        self._build_list();self._build_steps();self._build_right();self.split.setSizes([300,480,520])
        for i,stretch in enumerate((0,1,1)):self.split.setStretchFactor(i,stretch)
        self.typing=QTimer(self);self.typing.setSingleShot(True);self.typing.setInterval(500);self.typing.timeout.connect(self.flush);self.pending=None;self.refused=False;self.form_path=();self.turn=0;self.crowd=None;self.listing=self.listed_for=None
        self.player=QTimer(self);self.player.setSingleShot(True);self.player.timeout.connect(self.play_next)
        window.stack.indexChanged.connect(self.project_changed)
        self.saved=WindowState('events');self.saved.restore(self,[self.split,self.side]);self.search.setFocus()
        for keys,action in (('Delete',self.delete),('Ctrl+D',self.duplicate),('Ctrl+C',self.copy),('Ctrl+X',self.cut),('Ctrl+V',self.paste),('Ctrl+Up',lambda:self.move(-1)),('Ctrl+Down',lambda:self.move(1))):
            shortcut=QShortcut(QKeySequence(keys),self.tree);shortcut.setContext(Qt.ShortcutContext.WidgetShortcut);shortcut.activated.connect(action)
        for keys,action in (('Ctrl+Z',self.undo),('Ctrl+Y',self.redo),('Ctrl+Shift+Z',self.redo)):QShortcut(QKeySequence(keys),self).activated.connect(action)
        QShortcut(QKeySequence('Ctrl+S'),self).activated.connect(self.save)
        QShortcut(QKeySequence('Ctrl+F'),self).activated.connect(lambda:(self.search.setFocus(),self.search.selectAll()))

    # ---- layout ----
    def _build_list(self):
        side=QWidget();box=set_margins(QVBoxLayout(side),0,M);self.split.addWidget(side)
        self.search=QLineEdit();self.search.setPlaceholderText('Search what is said, or a map');self.search.setClearButtonEnabled(True);box.addWidget(self.search)
        self.scope=QComboBox();self.scope.addItems(SCOPES);box.addWidget(self.scope)
        self.list=QTreeWidget();self.list.setRootIsDecorated(False);self.list.setHeaderHidden(True);self.list.setColumnCount(1);self.list.setIconSize(QSize(24,24));self.list.setUniformRowHeights(False);self.list.setTextElideMode(Qt.TextElideMode.ElideRight);box.addWidget(self.list,1)
        self.empty=hint();box.addWidget(self.empty);side.setMinimumWidth(220)
        self.search.textChanged.connect(self.filter);self.scope.currentIndexChanged.connect(self.filter);self.list.currentItemChanged.connect(self.choose)

    def _build_steps(self):
        middle=QWidget();box=set_margins(QVBoxLayout(middle),0,M);self.split.addWidget(middle);middle.setMinimumWidth(410)
        top=set_margins(QHBoxLayout(),0,M);box.addLayout(top);self.back=QPushButton('Back');self.back.clicked.connect(self.go_back);top.addWidget(self.back);self.title=heading();top.addWidget(self.title,1)
        self.more=QPushButton('More');menu=QMenu(self.more);self.more.setMenu(menu);top.addWidget(self.more)
        self.restore_action=menu.addAction('Back to the original event…',self.restore);menu.addSeparator()
        menu.addAction('Story flags…',self.flags);menu.addAction('Script and technical details…',self.inspect);menu.addAction('All scripts, texts and their uses…',self.index)
        row=set_margins(QHBoxLayout(),0,M);box.addLayout(row);self.scope_note=hint();row.addWidget(self.scope_note,1)
        self.own=QPushButton('Separate this person');self.own.setToolTip('Gives this person a copy of the event, so that changes do not affect the others.');self.own.clicked.connect(self.separate);row.addWidget(self.own)
        bar=set_margins(QHBoxLayout(),0,S);box.addLayout(bar)
        self.message_button=QPushButton('Add message');mark(self.message_button,primary=True);self.message_button.clicked.connect(self.add_message);bar.addWidget(self.message_button)
        self.add_button=QPushButton('Add step');self.add_menu=QMenu(self.add_button);self.add_button.setMenu(self.add_menu);self.add_menu.aboutToShow.connect(self.fill_menu);bar.addWidget(self.add_button);bar.addStretch(1)
        for b in (self.message_button,self.add_button):b.setMinimumWidth(b.sizeHint().width())
        def small(text,tip,action):
            b=QToolButton();b.setText(text);b.setToolTip(tip);b.clicked.connect(lambda *_:action());bar.addWidget(b);return b
        self.up=small('Up','Move the step up (Ctrl+Up)',lambda:self.move(-1));self.down=small('Down','Move the step down (Ctrl+Down)',lambda:self.move(1))
        self.delete_button=small('Delete','Delete the step (Del)',self.delete)
        self.error=Note();mark(self.error,role='error');box.addWidget(self.error)
        self.tree=QTreeWidget();self.tree.setHeaderHidden(True);self.tree.setToolTip('Right-click to copy, cut, paste or duplicate a step, also between events.');self.tree.setIndentation(20);self.tree.setIconSize(QSize(18,18));self.tree.setExpandsOnDoubleClick(False);box.addWidget(self.tree,1)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.currentItemChanged.connect(self.select);self.tree.itemExpanded.connect(self.expand);self.tree.itemDoubleClicked.connect(self.double_click)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.tree.customContextMenuRequested.connect(self.context)

    def _build_right(self):
        self.side=QSplitter(Qt.Orientation.Vertical);self.side.setChildrenCollapsible(False);self.split.addWidget(self.side);self.side.setMinimumWidth(340)
        top=QWidget();box=set_margins(QVBoxLayout(top),0,M);self.side.addWidget(top);bar=set_margins(QHBoxLayout(),0,M);box.addLayout(bar)
        self.map=narrow(QComboBox(),14);self.map.setToolTip('The map to show this event on.');self.map.currentIndexChanged.connect(self.choose_map);bar.addWidget(self.map,1)
        self.play_button=QPushButton('Play');self.play_button.setToolTip('Shows the event from the selected step on. The game itself is not run: conditions follow the story flags that are on now.');self.play_button.clicked.connect(self.play);bar.addWidget(self.play_button)
        self.stage=Stage(self.main);self.stage.clicked.connect(self.stage_clicked);box.addWidget(self.stage,1)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);body=QWidget();inner=set_margins(QVBoxLayout(body),L,M)
        self.step_title=heading();inner.addWidget(self.step_title);self.form=StepForm(self.main);inner.addWidget(self.form,1);scroll.setWidget(body);self.side.addWidget(scroll);self.side.setSizes([460,320])
        self.form.changed.connect(self.edited);self.form.follow.connect(lambda target:self.open(('event',target),remember=True));self.form.preview.connect(self.stage.set_text)

    # ---- pictures ----
    def icon(self,area,obj):
        key=(area,bytes(obj[4:7]),obj[3]&192,obj[2]&192)
        if key not in self.icons:
            from .render import qimage
            import numpy as np
            raw=bytearray(obj);raw[2]=(raw[2]&192)|1;raw[3]=2<<6|1;pixels=np.zeros((48,48,4),dtype=np.uint8)
            if self.project.rom.areas[area].layout_id:self.main.renderer.sprites.draw(pixels,area,self.project.flags,True,objects=[bytes(raw)])
            self.icons[key]=QIcon(QPixmap.fromImage(qimage(pixels[8:32,12:36].copy())).scaled(24,24))
        return self.icons[key]
    def hero_icon(self):return QIcon(self.stage.hero(2))

    # ---- the list of events ----
    def refresh_list(self):
        if self.main.project is not self.project:self.icons.clear();self.stage.forget()
        self.project=self.main.project;QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:self.events=N.listing(self.project);self.listed=True
        finally:QApplication.restoreOverrideCursor()
        if self.listing is not self.events or self.listed_for!=self.main.area_id:self.filter()
    def shown(self,item):
        scope=self.scope.currentIndex();words=self.search.text().casefold().split()
        return all(w in item.search for w in words) and (self.main.area_id in item.areas if scope==0 else item.kind==('person','scene','shared')[scope-1] if scope<4 else item.changed if scope==4 else True)
    def filter(self,*_):
        self.listing=self.events;self.listed_for=self.main.area_id
        self.list.blockSignals(True);self.list.clear();self.rows={}
        for key,item in self.events.items():
            if not self.shown(item):continue
            here=self.scope.currentIndex()==0;people=[q for q in item.people if q[0]==self.main.area_id] or item.people
            row=QTreeWidgetItem([item.title+('' if not item.changed else '  (changed)')]);row.setData(0,ROLE,key)
            who=', '.join(N.person(self.project,*q) for q in people[:3])+(f' and {len(people)-3} more' if len(people)>3 else '') if here or item.kind=='person' else ''
            row.setText(0,(f'{who}\n' if here and who else '')+item.title+('\n'+(f'{item.where}' if not here else 'Scene') if not (here and who) else '')+(' · changed' if item.changed else ''))
            row.setToolTip(0,item.title+'\n'+item.where);
            if people:row.setIcon(0,self.icon(people[0][0],self.project.objects(people[0][0])[people[0][1]]))
            self.list.addTopLevelItem(row);self.rows[key]=row
        self.empty.setText('' if self.rows else 'Nothing matches the search.' if self.search.text() else 'Nobody on this map says anything yet. Select a person on the map to write an event.' if self.scope.currentIndex()==0 else 'Nothing here yet.');self.empty.setVisible(not self.rows)
        if self.key in self.rows:self.list.setCurrentItem(self.rows[self.key]);self.list.scrollToItem(self.rows[self.key])
        self.list.blockSignals(False)
    def choose(self,item,*_):
        if item is not None and not self.busy:self.open(tuple(item.data(0,ROLE)))

    # ---- opening an event ----
    def open(self,key,who=None,path=(0,),remember=False,area=None):
        """who: (map, object) of the person the event is opened for."""
        if not self.settle():return
        self.stop()
        if remember and self.key is not None:self.history.append((self.key,self.who,self.path,self.area))
        elif not remember:self.history.clear()
        self.key=key;self.show_event(who,path,area)
    def go_back(self):
        if self.history:
            if not self.settle():return
            key,who,path,area=self.history.pop();self.stop();self.key=key;self.show_event(who,path,area)
    def load(self):
        """Steps of the event as the project has them, and why they cannot be shown."""
        if self.key is None:return [],'Choose an event on the left.'
        if self.key[0]=='own':
            record=self.project.private_dialogues.get(npc_key(*self.key[1:]))
            return ([],'This event is not there any more.') if record is None else (deepcopy(record['actions']) if 'actions' in record else [{'kind':'say','text':record['text']}],'')
        try:return T.read(self.project,self.key[1]),''
        except FormatError as error:return [],f'This one cannot be shown as steps. {error}'
    def show_event(self,who=None,path=(0,),area=None):
        item=self.events.get(self.key);people=item.people if item else []
        self.who=who if who in people else next((q for q in people if q[0]==self.main.area_id),people[0] if people else None)
        if self.key and self.key[0]=='own' and self.who is None:self.who=next(((self.key[1],i) for i in owners(self.project,npc_key(*self.key[1:]))),None)
        areas=sorted(item.areas) if item else [];self.area=area if area is not None else self.who[0] if self.who else N.setting(self.project,self.load()[0],areas,self.main.area_id) if areas else self.main.area_id
        self.crowd=len(self.project.objects(self.who[0])) if self.who else None
        from .workspace_ui import version_name
        choices=areas if len(areas)>1 else [a.id for a in self.project.rom.areas] if not areas else areas
        self.map.blockSignals(True);self.map.clear()
        for a in dict.fromkeys([*choices,self.area]):self.map.addItem(f'{self.project.rom.areas[a].name}, {version_name(self.main,a)}',a)
        self.map.setCurrentIndex(self.map.findData(self.area));self.map.setEnabled(self.map.count()>1);self.map.blockSignals(False)
        self.busy=True;self.list.setCurrentItem(self.rows.get(self.key));self.busy=False
        self.reload(path)
    def choose_map(self,*_):
        if not self.settle():self.map.blockSignals(True);self.map.setCurrentIndex(self.map.findData(self.area));self.map.blockSignals(False);return
        self.stop();self.area=self.map.currentData();item=self.events.get(self.key)
        if item:self.who=next((q for q in item.people if q[0]==self.area),self.who)
        self.reload(self.path)

    def describe_scope(self):
        p=self.project;item=self.events.get(self.key);key=self.key
        self.title.setText('' if key is None else N.person(p,*self.who) if self.who else item.title if item else N.call_name(p,key[1]));text='';own=False
        if key and key[0]=='own':
            own=self.who is not None and item is not None and len(item.people)>1
            text='Several people on this map use this event, and all of them change together.' if own else f'Only {N.person(p,*self.who)} uses this event.' if self.who else ''
        elif key and item and item.people:
            others=len(item.people)-1;own=self.who is not None
            maps=len({p.rom.areas[a].name for a,_ in item.people})
            text='Only this person uses it.' if not others else f'{others+1} people on maps use it, and all of them change together.' if maps>1 or len({a for a,_ in item.people})==1 else f'The same person in {others+1} versions of the map.'
            own=own and others>0
        elif key and item and item.kind=='shared':n=len(N.users(p,key[1]));text=f'Part of {n} event{"s" if n!=1 else ""}, which change together.'
        elif key:text=('Starts at '+item.where+'.' if item and item.areas else 'Nothing on a map starts it.')
        self.scope_note.setText(text);self.own.setVisible(bool(own))
        changed=key is not None and (key[0]=='own' and self.who is not None and restorable(p,*self.who) or key[0]=='event' and T.is_changed(p,key[1]));self.restore_action.setEnabled(bool(changed));self.back.setVisible(bool(self.history))

    def reload(self,path=None):
        self.actions,problem=self.load();self.describe_scope();self.error.setText(problem if self.key else '');self.simulate(path or self.path);self.fill_tree(path or self.path)
        for b in (self.message_button,self.add_button):b.setEnabled(self.key is not None and not (problem and self.key))
        self.play_button.setEnabled(bool(self.actions))
    def places(self,command,value):
        E.destination_name(self.project,command,value);return self.project._event_places[1].destination(command,value)
    def simulate(self,focus=()):
        self.states={};self.route=[]
        if self.key is None:return
        index=self.who[1] if self.who and self.who[0]==self.area else None;item=self.events.get(self.key)
        self.begin=P.start(self.project,self.key,self.area,index,item.spot if item else None);P.run(self.project,self.actions,self.begin.copy(),self.places,tuple(focus),(),self.states,self.route)

    # ---- the steps ----
    def fill_tree(self,path):
        self.tree.blockSignals(True);self.tree.clear();self.items={};dim=QColor(COLORS['text_dim'])
        def fill(parent,nodes,here):
            for i,node in enumerate(nodes):
                key=here+(i,);state=self.states.get(key,(None,None))[0];row=QTreeWidgetItem([E.describe(self.project,node,state)]);row.setData(0,ROLE,('step',key));row.setToolTip(0,row.text(0));self.items[key]=row
                picture=self.picture(node,state)
                if picture is not None:row.setIcon(0,picture)
                if E.is_technical(self.project,node):row.setForeground(0,dim)
                parent.addChild(row) if isinstance(parent,QTreeWidgetItem) else parent.addTopLevelItem(row)
                for name,title in branches(node):
                    group=QTreeWidgetItem([title+('' if node[name] else ': nothing')]);group.setData(0,ROLE,('branch',key+(name,)));group.setForeground(0,dim);font=group.font(0);font.setItalic(True);group.setFont(0,font);row.addChild(group);self.items[key+(name,)]=group;fill(group,node[name],key+(name,))
                if node['kind'] in ('call_event','continue_event') and N.KNOWN.get(node['target']) is None and not N.call_name(self.project,node['target']).startswith('Game routine'):
                    row.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
        fill(self.tree,self.actions,())
        for key,row in self.items.items():
            if row.childCount():row.setExpanded(True)
        self.tree.blockSignals(False)
        if not self.actions and self.key:
            row=QTreeWidgetItem(['Nothing happens yet. Add a message or a step.']);row.setForeground(0,dim);row.setFlags(Qt.ItemFlag.NoItemFlags);self.tree.addTopLevelItem(row)
        path=tuple(path)
        while path and path not in self.items:path=path[:-1]+(path[-1]-1,) if type(path[-1]) is int and path[-1]>0 else path[:-1]
        self.tree.setCurrentItem(self.items.get(path));self.select()
    def picture(self,node,state):
        k=node['kind'];area=state.area if state else None
        who=None
        if k in ('say','text','choice'):
            after=state.copy() if state else None
            if after is None or area is None:return None
            P.apply(self.project,after,node,self.places);who=after.speaker
        elif k in ('walk_player','face_player','hero_pose'):who='hero'
        elif k in ('walk_slot','walk_object','turn_slot','turn_object','show_slot'):who=node.get('slot',node.get('actor_object'))
        if who=='hero':return self.hero_icon()
        objects=self.project.objects(area) if area is not None else ()
        return self.icon(area,objects[who]) if type(who) is int and who<len(objects) else None
    def expand(self,item):
        """Shared pieces show their steps when they are opened. Those are changed in the piece itself."""
        kind,path=item.data(0,ROLE)[:2]
        if item.childCount() or kind!='step':return
        state=self.states[path][0].copy() if path in self.states else P.State();dim=QColor(COLORS['text_dim']);target=at(self.actions,path)['target']
        def fill(parent,nodes):
            for node in nodes:
                row=QTreeWidgetItem([E.describe(self.project,node,state)]);row.setData(0,ROLE,('inner',path,target));row.setForeground(0,dim);parent.addChild(row)
                P.apply(self.project,state,node,self.places)
                for name,title in branches(node):
                    if node[name]:group=QTreeWidgetItem([title]);group.setData(0,ROLE,('inner',path,target));group.setForeground(0,dim);row.addChild(group);fill(group,node[name]);group.setExpanded(True)
                row.setExpanded(bool(branches(node)))
        fill(item,N.steps(self.project,target))
    def double_click(self,item,*_):
        data=item.data(0,ROLE)
        if not data:return
        node=at(self.actions,data[1]) if data[0]!='branch' else {}
        if isinstance(node,dict) and node.get('kind') in ('call_event','continue_event'):self.open(('event',node['target']),remember=True)
        elif self.form.message is not None:self.form.message.setFocus()
    def selected(self):
        item=self.tree.currentItem();data=item.data(0,ROLE) if item else None;return (data[0],tuple(data[1])) if data else ('',())
    def select(self,*_):
        if not self.flush():QTimer.singleShot(0,self.back_to_message);return
        kind,path=self.selected();self.path=self.form_path=path;step=kind in ('step','inner')
        for b in (self.up,self.down,self.delete_button):b.setEnabled(kind=='step')
        if not self.playing:self.simulate(path)
        if not step:
            state=self.begin.copy() if self.key and hasattr(self,'begin') else P.State();first=self.states.get(path+(0,))
            self.step_title.setText('' if not path else 'What happens then' if kind=='branch' else '');self.form.clear('New steps go here.' if kind=='branch' else '');self.stage.picking='';self.stage.show_state(first[0] if first else state);return
        node=at(self.actions,path);before,after=self.states[path];mover=self.mover(node)
        self.step_title.setText(E.describe(self.project,node,before).split(':')[0] if node['kind'] not in ('say','text','choice') else 'Question' if node['kind']=='choice' else 'Message')
        self.stage.picking='Click where to walk' if node['kind'] in ('walk_player','walk_slot','walk_object') else ''
        self.stage.show_state(after,before if mover is not None and node['kind'].startswith('walk') else None,mover)
        if node['kind'] in ('go_to',):self.stage.look(after,'hero',True)
        index=self.who[1] if self.who and self.who[0]==before.area else None
        self.form.show_step(node,before,index if self.key[0]=='own' else before.speaker if type(before.speaker) is int else None)
    def mover(self,node):return 'hero' if node['kind'] in ('walk_player','face_player') else node.get('slot',node.get('actor_object')) if node['kind'] in ('walk_slot','walk_object','turn_slot','turn_object','show_slot') else None
    def markers(self):return sorted(n['id'] for n in walk(self.actions) if n['kind']=='marker')

    # ---- changing ----
    def edited(self,node,setting):
        """A setting of the selected step. Typing waits for a pause."""
        if self.playing is not None:
            # The settings are those of the step where Play began, not of the one that is shown now.
            self.halt();self.mark(self.form_path);self.path=self.form_path
        self.pending=(self.path,node,setting)
        if setting=='text':self.typing.start()
        else:self.flush()
    def flush(self):
        """Put what was typed last into the project. False if the event cannot hold it: then it stays in its box."""
        if self.playing is not None:self.stop()
        self.form.finish_typing();self.typing.stop()
        if self.pending is None:return True
        path,node,setting=self.pending;self.pending=None;old=at(self.actions,path)
        if node==old:self.error.clear();return True   # Coloring the text also counts as a change of it.
        actions=deepcopy(self.actions);at(actions,path[:-1])[path[-1]]=node
        done=self.apply(actions,'Edit event',path,(id(self),self.key,path,setting) if setting in ('text','tiles','frames','encounter','setting','style','quantity') else None,rebuild=setting not in ('text','tiles','frames','encounter','setting','style','quantity','backwards'))
        if done or not self.refused:return True
        if node.get('text')!=old.get('text'):self.pending=(path,node,'text');return False
        why=self.error.text();self.select();self.error.setText(why);return True   # Show the setting as it still is.
    def settle(self):
        """Before the step is left: False if a message cannot be stored and the user wants to change it."""
        if self.flush():return True
        self.raise_()
        if QMessageBox.question(self,'Message not stored',self.error.text()+'\n\nCancel to go back and change the message, or discard what you typed.',QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Discard:self.drop();return True
        QTimer.singleShot(0,self.back_to_message);return False
    def drop(self):
        """Forget a message that cannot be stored."""
        self.pending=None;self.error.clear();self.select()
    def mark(self,path):
        self.tree.blockSignals(True);self.tree.setCurrentItem(self.items.get(path));self.tree.blockSignals(False)
    def back_to_message(self):
        if self.pending is None:return
        self.busy=True;self.list.setCurrentItem(self.rows.get(self.key));self.busy=False
        self.mark(self.pending[0])
        if self.form.message is not None:self.form.message.setFocus()
    def store(self,actions):
        p=self.project
        if self.key[0]=='own':
            record=p.private_dialogues[npc_key(*self.key[1:])];p.private_dialogues[npc_key(*self.key[1:])]={'actions':deepcopy(actions),**({'source':record['source']} if 'source' in record else {})}
        else:T.change(p,self.key[1],actions)
    def apply(self,actions,label,path=None,place=None,rebuild=True,operation=None):
        """Put the steps into the project. False if they cannot work; the reason is shown above them."""
        w=self.main;self.refused=False
        if w.project is not self.project or not w.confirm_database_edits():return False
        if not self.project.expanded and not self.enlarge():self.reload();return False
        w.end_stroke();before=snapshot(self.project)
        try:
            if operation:operation()
            else:self.store(actions)
            self.project.validate_expansion();after=snapshot(self.project)
        except (ValueError,IndexError,KeyError) as error:restore(self.project,before);self.refused=True;self.error.setText(str(error));return False
        restore(self.project,before);self.busy=True
        try:w.stack.push(EventCommand(w,before,after,label,place))
        finally:self.busy=False
        self.error.clear();self.events=N.listing(self.project)
        if operation:return True
        if rebuild:self.filter();self.reload(self.path if path is None else path)
        else:
            self.actions=self.load()[0];self.simulate(self.path);self.describe_scope()
            for key,row in self.items.items():
                if type(key[-1]) is int:row.setText(0,E.describe(self.project,at(self.actions,key),self.states[key][0]))
            if self.path in self.states:
                node=at(self.actions,self.path);before,after=self.states[self.path];page=self.stage.page;self.stage.show_state(after,before if node['kind'].startswith('walk') else None,self.mover(node),page)
        return True
    def enlarge(self):
        if QMessageBox.question(self,'Room for events','Changed events are stored in the second half of a 1 MiB ROM. Use that size for this project? You can undo this.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return False
        from .expansion_editor import set_expansion
        self.busy=True
        try:return set_expansion(self.main,True)
        finally:self.busy=False

    def place_for_new(self):
        """(list, position) where a new step goes: after the selected one, or in the selected branch."""
        kind,path=self.selected()
        if kind=='branch':return path,len(at(self.actions,path))
        return (path[:-1],path[-1]+1) if path else ((),len(self.actions))
    def insert(self,nodes,label='Add step'):
        if not self.flush():return False
        where,position=self.place_for_new();actions=deepcopy(self.actions);at(actions,where)[position:position]=deepcopy(nodes);return self.apply(actions,label,where+(position,))
    def add_message(self):
        """The same box goes on if what follows needs it; otherwise the message opens and closes its own."""
        if not self.flush():return
        where,position=self.place_for_new();nodes=at(self.actions,where);state=self.states.get(where+(position-1,),(None,None))[1] if position else self.states.get(where[:-1],(self.begin,)*2)[1] if where else self.begin
        following=nodes[position] if position<len(nodes) else {}
        original=self.key[0]=='event' or 'source' in self.project.private_dialogues.get(npc_key(*self.key[1:]),{})
        if original and state is not None and state.box and following.get('kind')=='text' and 'ref' not in following:node={'kind':'text','text':(PAGE+'\n') if position and nodes[position-1]['kind']=='text' else ''}
        else:
            node={'kind':'say','text':'','speaker':'hero'}
            if not original:node['speaker']='npc'
            elif self.who and state is not None and state.area==self.who[0]:
                from .custom_events import speaker_reference
                try:speaker_reference(self.project,*self.who);node.update(speaker='object',speaker_area=self.who[0],speaker_object=self.who[1])
                except FormatError:node['speaker']='npc'
        if node['kind']=='say':node['text']='...'   # A message cannot be empty; this is replaced by typing.
        if self.insert([node],'Add message') and self.form.message is not None:
            self.form.message.setFocus();self.form.message.selectAll() if node['kind']=='say' else self.form.message.moveCursor(self.form.message.textCursor().MoveOperation.End)
    def fill_menu(self):
        self.add_menu.clear()
        for group,entries in E.menu(self.project,self.area,self.who[1] if self.who else None):
            sub=self.add_menu.addMenu(group)
            for title,node in entries:sub.addAction(title,lambda n=node:self.add(n))
    def add(self,node):
        node=deepcopy(node);k=node['kind']
        if k=='say':self.add_message();return
        if k=='choice':node['text']='Is that all right?'
        elif k=='call_text':
            from .custom_events import text_calls
            node['npc']=next(iter(text_calls(self.project)))
        elif k=='music':node['id']=self.project.rom.areas[self.area].header[6]&31 or 1
        elif k=='marker':node['id']=max(self.markers(),default=0)+1
        elif k=='continue_at':
            if not self.markers():self.error.setText('There is no marker to continue at. Add a marker first (Add step, Order).');return
            node['id']=self.markers()[0]
        elif k=='field':
            node['value'],node['command']=min(((v,c) for v,c in T.native_pairs(self.project) if T.field_step(self.project,v,c)['kind']=='field'),key=lambda q:E.field_name(self.project,{'value':q[0],'command':q[1]},self.area))
        self.insert([node]);
        if self.form.message is not None:self.form.message.setFocus();self.form.message.selectAll()
    def delete(self):
        kind,path=self.selected()
        if kind!='step':return
        if not self.flush():
            if self.pending[0]!=path:return
            self.pending=None;self.error.clear()
        actions=deepcopy(self.actions);at(actions,path[:-1]).pop(path[-1]);self.apply(actions,'Delete step',path)
    def duplicate(self):
        kind,path=self.selected()
        if kind=='step' and self.flush():self.insert(self.fresh([at(self.actions,path)]),'Duplicate step')
    def fresh(self,nodes):
        """Copies of steps, with markers of their own."""
        nodes=deepcopy(nodes);number=max([*self.markers(),*(n['id'] for n in walk(nodes) if n['kind']=='marker')],default=0);names={}
        for n in walk(nodes):
            if n['kind']=='marker':number+=1;names[n['id']]=number;n['id']=number
        for n in walk(nodes):
            if n['kind']=='continue_at':n['id']=names.get(n['id'],n['id'])
        return nodes
    def copy(self):
        kind,path=self.selected()
        if kind!='step' or not self.flush():return False
        EventWindow.clipboard=[deepcopy(at(self.actions,path))];return True
    def cut(self):
        if self.copy():self.delete()
    def paste(self):
        if not self.clipboard or not self.key or not self.flush():return
        try:nodes=self.fitting(self.fresh(self.clipboard))
        except FormatError as error:self.error.setText(str(error));return
        self.insert(nodes,'Paste step')
    def fitting(self,nodes):
        """Copied steps as this event can hold them. A person's own event has no message box of the game to go on in."""
        p=self.project;source=self.key[1] if self.key[0]=='event' else p.private_dialogues.get(npc_key(*self.key[1:]),{}).get('source')
        rows=T.scan(p.base_rom,source) if source is not None else {}
        if any('source' in n and n['source'] not in rows for n in walk(nodes)):raise FormatError('This step has a command that only works in the event it was copied from.')
        if source is not None:return nodes
        from .custom_events import speaker_reference
        area=self.key[1];speaker={'speaker':'npc'}
        for n in walk(nodes):
            if n['kind']!='text':continue
            box,ref=n.pop('box',None),n.pop('ref',None)
            if box==1:speaker={'speaker':'hero'}
            elif box==0:
                speaker={'speaker':'npc'};who=next((i for i,o in enumerate(p.objects(area)) if o[1]==ref and is_npc(o)),None)
                if who is not None and (area,who)!=self.who:
                    try:speaker_reference(p,area,who);speaker={'speaker':'object','speaker_area':area,'speaker_object':who}
                    except FormatError:pass
            n.update(kind='say',text=n['text'].removeprefix(PAGE).lstrip('\n') or '...',**speaker)
        return nodes
    def move(self,delta):
        """Past the next step. At the end of a branch the step leaves it."""
        kind,path=self.selected()
        if kind!='step' or not self.flush():return
        actions=deepcopy(self.actions);nodes=at(actions,path[:-1]);i=path[-1]
        if 0<=i+delta<len(nodes):nodes.insert(i+delta,nodes.pop(i));new=path[:-1]+(i+delta,)
        elif len(path)>2:
            node=nodes.pop(i);parent=path[:-2];at(actions,parent[:-1]).insert(parent[-1]+(delta>0),node);new=parent[:-1]+(parent[-1]+(delta>0),)
        else:return
        self.apply(actions,'Move step',new)
    def context(self,point):
        item=self.tree.itemAt(point);menu=QMenu(self)
        if item is not None:self.tree.setCurrentItem(item)
        if self.selected()[0]=='step':
            for title,action in (('Copy\tCtrl+C',self.copy),('Cut\tCtrl+X',self.cut)):menu.addAction(title,action)
        paste=menu.addAction('Paste\tCtrl+V',self.paste);paste.setEnabled(bool(self.clipboard))
        if self.selected()[0]=='step':
            for title,action in (('Duplicate\tCtrl+D',self.duplicate),('Delete\tDel',self.delete)):menu.addAction(title,action)
        menu.exec(self.tree.viewport().mapToGlobal(point))
    def stage_clicked(self,x,y):
        """Walk to this tile. Around a corner it takes two steps."""
        if not self.flush():return
        kind,path=self.selected();node=at(self.actions,path) if kind=='step' else {}
        if not node.get('kind','').startswith('walk') or path not in self.states:return
        before=self.states[path][0];start=before.hero if self.mover(node)=='hero' else before.people.get(self.mover(node))
        if start is None:self.error.setText('Where the walk starts is not known here.');return
        dx,dy=x-start[0],y-start[1];parts=[(1 if dx>0 else 3,abs(dx))]*bool(dx)+[(2 if dy>0 else 0,abs(dy))]*bool(dy)
        if not parts:return
        if node['direction'] in (0,2):parts.reverse()
        new=[{**{k:v for k,v in node.items() if k!='backwards'},'direction':d,'tiles':n} for d,n in parts];actions=deepcopy(self.actions);at(actions,path[:-1])[path[-1]:path[-1]+1]=new;self.apply(actions,'Change walk',path[:-1]+(path[-1]+len(new)-1,))

    def separate(self):
        if self.who is None or self.key is None or not self.flush():return
        area,index=self.who;entry=self.key[1];actions=deepcopy(self.actions)
        if not self.may_renumber(area,index):return
        if self.key[0]=='own':record={**self.project.private_dialogues[npc_key(*self.key[1:])]};record.pop('text',None);record['actions']=actions
        else:
            from .custom_events import SOURCE_KINDS
            needs=T.opens_box(self.project,entry) or any(n['kind'] in SOURCE_KINDS or n['kind']=='switch' for n in walk(actions));record={'actions':actions,**({'source':entry} if needs else {})}
        if self.apply(None,'Separate event',operation=lambda:assign_record(self.project,area,index,record)):
            self.key=('own',area,self.project.objects(area)[index][1]);self.filter();self.show_event((area,index),self.path)
    def may_renumber(self,area,index):
        """An event of its own gives a person another number. Scenes of the game find people by that number."""
        p=self.project;objects=p.objects(area);ident=objects[index][1]
        if next(i for i,o in enumerate(objects) if o[1]==ident)!=index:return True
        found=[];own=key_of(p,area,index)
        def shown(actions,seen):
            for n in walk(actions):
                if n['kind']=='text' and n.get('box')==0 and n.get('ref')==ident:return True
                if n['kind'] in ('call_event','continue_event') and n['target'] not in seen:
                    seen.add(n['target'])
                    if shown(N.steps(p,n['target']),seen):return True
            return False
        for key,item in self.events.items():
            if key!=own and area in item.areas and shown(N.steps(p,key[1]) if key[0]=='event' else p.private_dialogues.get(npc_key(*key[1:]),{}).get('actions',[]),set()):found.append(item.title)
        return not found or QMessageBox.question(self,'Used in another scene',f'{N.person(p,area,index)} also speaks in “{found[0]}”'+(f' and {len(found)-1} more' if len(found)>1 else '')+'. With an event of its own, this person is no longer found there: those messages can appear at someone else.\n\nGo on? You can undo this.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes
    def restore(self):
        if not self.settle():return
        if QMessageBox.question(self,'Back to the original event','This event goes back to what it is in the original game. You can undo this.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        key=self.key;who=self.who
        if self.apply(None,'Restore event',operation=(lambda:restore_original(self.project,*who)) if key[0]=='own' else (lambda:T.restore(self.project,key[1]))):
            if key[0]=='own':
                from .events import npc_entry
                entry=npc_entry(self.project.base_rom,self.project.objects(who[0])[who[1]][1]);self.key=('event',entry) if entry is not None else None
            self.filter();self.show_event(who,(0,))
    def project_changed(self,*_):
        """Undo, or an edit in another window."""
        if self.busy or not self.isVisible():return
        if self.main.project is not self.project:self.history.clear();self.pending=None
        typed,key=self.pending,self.key;old=at(self.actions,typed[0]) if typed else None
        self.pending=None;self.typing.stop();self.halt();self.refresh_list();self.stage.forget()
        if self.key is not None and self.key not in self.events and self.who:
            # Someone who was removed leaves the place in the list to the next person.
            area,index=self.who;self.key=key_of(self.project,area,index) if area<len(self.project.rom.areas) and len(self.project.objects(area))==self.crowd else None
            if self.key is None:self.who=None
        self.show_event(self.who,self.path)
        if typed and typed[2]=='text' and self.key==key and self.path==typed[0] and self.form.message is not None and at(self.actions,self.path)==old:
            self.form.message.setPlainText(N.friendly(self.project.base_rom,typed[1]['text']))   # Still being written.
    def undo(self):
        if self.flush():self.main.stack.undo()
        else:self.drop()
    def redo(self):
        if self.flush():self.main.stack.redo()
    def save(self):self.main.save_project()

    # ---- playing ----
    def play(self):
        if self.playing is not None:self.stop();return
        if not self.flush():return
        kind,path=self.selected();self.simulate(path);start=self.route.index(path) if path in self.route else 0;self.turn+=1
        self.playing=self.route[start:];self.play_button.setText('Stop');self.play_next()
    def play_next(self):
        if not self.playing:self.stop();return
        path=self.playing.pop(0);node=at(self.actions,path);before,after=self.states[path];self.tree.blockSignals(True);self.tree.setCurrentItem(self.items[path]);self.tree.blockSignals(False);self.tree.scrollToItem(self.items[path]);self.path=path
        self.stage.picking=''
        if node['kind'].startswith('walk'):self.stage.animate(before,after,self.mover(node),self.play_next);return
        self.stage.show_state(after,None,self.mover(node))
        if node['kind'] in ('say','text','choice') and self.stage.pages:self.read_page(0,self.turn);return
        self.player.start({'wait':node.get('frames',0)*17,'go_to':700,'field':250,'show_slot':200,'face_player':150,'turn_slot':150,'turn_object':150,'battle':900}.get(node['kind'],60))
    def read_page(self,page,turn):
        """Long enough to read each page of the message."""
        if self.playing is None or turn!=self.turn:return
        if page>=len(self.stage.pages):self.stage.set_text('') if not self.states[self.path][1].box else None;self.play_next();return
        self.stage.page=page;self.stage.update();letters=sum(map(len,self.stage.pages[page]));QTimer.singleShot(700+35*letters,self.stage,lambda:self.read_page(page+1,turn))
    def stop(self):
        if self.playing is not None:self.halt();self.select()
    def halt(self):
        if self.playing is not None:self.playing=None;self.player.stop();self.stage.stop();self.play_button.setText('Play')

    # ---- other windows ----
    def flags(self):
        self.index();self.main.event_browser.show_flags()
    def index(self):
        if not self.settle():return
        from .event_browser import show_browser
        show_browser(self.main)
    def inspect(self):
        if not self.settle():return
        from_key=self.key
        if from_key is None:return
        from .event_inspector import EventInspector
        from .event_editing import event_rom
        address=from_key[1] if from_key[0]=='event' else event_rom(self.project).private_npc_entries[npc_key(*from_key[1:])]
        old=getattr(self.main,'event_inspector',None)
        if old is not None:old.close()
        self.main.event_inspector=EventInspector(self.main,self.title.text(),self.scope_note.text(),address);self.main.event_inspector.show()

    # ---- window ----
    def showEvent(self,event):super().showEvent(event);self.seen=self.main.area_id
    def changeEvent(self,event):
        # The list follows the map that is open in the main window.
        if event.type()==event.Type.ActivationChange and self.isActiveWindow() and hasattr(self,'seen') and self.seen!=self.main.area_id:
            self.seen=self.main.area_id;self.busy=True;self.filter();self.busy=False
        super().changeEvent(event)
    def closeEvent(self,event):
        # QDialog's own would call reject, which comes back here.
        if not self.settle():event.ignore();return
        self.stop();self.saved.save(self,[self.split,self.side]);event.accept()
    def reject(self):self.close()

def key_of(p,area,index):
    """The event of someone on a map, or None if there is none."""
    from .events import npc_entry
    objects=p.objects(area) if area<len(p.rom.areas) else ()
    if index>=len(objects) or not is_npc(objects[index]):return None
    obj=objects[index]
    if record_for(p,area,obj) is not None:return ('own',area,obj[1])
    entry=npc_entry(p.base_rom,obj[1]);return ('event',entry) if entry is not None else None

def show_events(w,key=None,who=None,scope=None,area=None):
    """Open the window, on an event if one is given. None if a message that cannot be stored has to be changed first."""
    window=getattr(w,'event_window',None)
    if window is None:window=EventWindow(w)
    if not window.settle():window.show();window.raise_();window.activateWindow();return None
    if scope is not None:window.scope.setCurrentIndex(scope)
    other=window.project is not w.project;again=other or not window.isVisible() or not window.listed
    if other:window.history.clear()
    if again:window.refresh_list()
    else:window.filter()
    window.show();window.raise_();window.activateWindow()
    if key is not None:
        if key not in window.rows:
            window.search.clear();window.scope.setCurrentIndex(0 if key in window.events and w.area_id in window.events[key].areas else 5);window.filter()
        window.open(key,who,area=area)
    elif window.key not in window.events:
        first=next(iter(window.rows),None);window.key=None
        window.open(first) if first else window.show_event()
    elif again:window.show_event(window.who,window.path)   # The project may have changed while the window was closed.
    return window

def open_person(w,area,index):
    """The event of a person. Someone who has none yet gets a first message."""
    p=w.project;objects=p.objects(area)
    if not 0<=index<len(objects) or not is_npc(objects[index]):w.error('Select a person first. Chests and enemies have their own settings.');return None
    key=key_of(p,area,index);window=show_events(w,key,(area,index))
    if key is None and window is not None:
        window.key=None
        if window.may_renumber(area,index) and window.apply(None,'Write event',operation=lambda:assign_record(p,area,index,{'actions':[{'kind':'say','text':'Hello!'}]})):
            window.filter();window.open(key_of(p,area,index),(area,index))
    return window
