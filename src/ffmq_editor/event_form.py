"""The settings of one step of an event. Every change is reported at once; there is nothing to apply."""
from copy import deepcopy
import re
from PySide6.QtCore import Qt,Signal
from PySide6.QtGui import QSyntaxHighlighter,QTextCharFormat,QColor
from PySide6.QtWidgets import QApplication,QAbstractSpinBox,QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QSpinBox,QCheckBox,QPlainTextEdit,QPushButton,QMenu,QCompleter
from .ui_kit import M,set_margins,ACCENT
from .panels import form,hint
from . import event_names as N
from . import event_steps as E
from .custom_events import MUSIC_IDS,SOUND_IDS,speaker_reference,text_calls
from .event_editing import NAME_OPS,PAGE
from .rom import FormatError

DIRECTION_NAMES=('Up','Right','Down','Left')

def pick(items,current,changed,search=None,missing='Not in the list'):
    """A list of (name, value). Long ones can be searched by typing."""
    combo=QComboBox();combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);combo.setMinimumContentsLength(14);combo.setMaxVisibleItems(20)
    for item in items:
        combo.addItem(item[0],item[1])
        if len(item)>2 and item[2] is not None:combo.setItemIcon(combo.count()-1,item[2])
    at=next((i for i in range(combo.count()) if combo.itemData(i)==current),-1)
    if at<0:combo.insertItem(0,missing,current);at=0
    combo.setCurrentIndex(at)
    if search if search is not None else len(items)>20:
        combo.setEditable(True);combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert);completer=QCompleter(combo.model(),combo)
        completer.setFilterMode(Qt.MatchFlag.MatchContains);completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive);combo.setCompleter(completer);combo.setToolTip('Type a part of the name to find it.')
        combo.lineEdit().setCursorPosition(0)
        def settle():   # Typing that matches nothing goes back to what was chosen.
            if combo.currentText()!=combo.itemText(combo.currentIndex()):combo.setEditText(combo.itemText(combo.currentIndex()))
            combo.lineEdit().setCursorPosition(0)
        combo.lineEdit().editingFinished.connect(settle)
    last=[current]
    def choose(i):
        value=combo.itemData(i)
        if i>=0 and value!=last[0]:last[0]=value;changed(value)
    combo.currentIndexChanged.connect(choose);return combo

def number(value,low,high,changed,suffix=''):
    box=QSpinBox();box.setRange(low,high);box.setValue(value);
    def tail():box.setSuffix(suffix.removesuffix('s') if box.value()==1 else suffix)
    box.setKeyboardTracking(False);box.valueChanged.connect(tail);tail();box.valueChanged.connect(changed);return box

class Tokens(QSyntaxHighlighter):
    """Shows [names] in the message in the accent colour."""
    def highlightBlock(self,text):
        look=QTextCharFormat();look.setForeground(QColor(ACCENT))
        for m in re.finditer(r'\[[^\]\n]*\]',text):self.setFormat(m.start(),m.end()-m.start(),look)

class MessageBox(QPlainTextEdit):
    def __init__(self,text):
        super().__init__();self.setPlainText(text);self.setPlaceholderText('Type what is said. Long lines wrap by themselves.');self.setTabChangesFocus(True);self.setMinimumHeight(96);self.look=Tokens(self.document())
    def page(self):
        """Text up to the cursor, to show the page that is being written."""
        return self.toPlainText()[:self.textCursor().position()]

def insert_menu(button,editor,rom):
    menu=QMenu(button)
    def put(text):editor.insertPlainText(text);editor.setFocus()
    def add(place,title,text):place.addAction(title,lambda t=text:put(t))
    add(menu,'Next page','\n'+PAGE+'\n');add(menu,'Name of the hero','[Hero name]');add(menu,'Name of the companion','[Companion name]');menu.addSeparator()
    def fill(sub,name,op,count):
        if sub.isEmpty():
            for i in range(count):
                title=N.inline_name(rom,op,i)
                if title:add(sub,title,N.friendly(rom,f'[{name}:{i:02X}]'))
    for name,(op,count) in NAME_OPS.items():
        sub=menu.addMenu({'Character':'A character','Item':'An item','Location':'A place','Enemy':'An enemy'}.get(name,name))
        sub.aboutToShow.connect(lambda s=sub,a=(name,op,count):fill(s,*a))
    menu.addSeparator();marks=menu.addMenu('Quotation marks and dots')
    for text in ('“','”','…'):add(marks,text,text)
    add(menu,'Number that the game fills in','[Number]');button.setMenu(menu)

class StepForm(QWidget):
    changed=Signal(object,str)       # the new step, and which setting it was (typing in one setting is one Undo)
    follow=Signal(int)               # open a shared piece
    preview=Signal(str,int)          # message text, page

    def __init__(self,window):
        super().__init__();self.window=window;self.box=set_margins(QVBoxLayout(self),0,M);self.body=None;self.message=None
    def clear(self,text=''):
        self.message=None
        if self.body is not None:
            # Widgets on their way out still report changes, which would go into the next step.
            for old in self.body.findChildren(QWidget):old.blockSignals(True)
            self.box.removeWidget(self.body);self.body.hide();self.body.deleteLater()
        self.body=QWidget();self.column=set_margins(QVBoxLayout(self.body),0,M);self.box.addWidget(self.body,1);self.fields=form();self.column.addLayout(self.fields)
        if text:self.column.addWidget(hint(text))

    def finish_typing(self):
        """A number counts when it is complete, also while its box still has the cursor."""
        box=QApplication.focusWidget()
        if isinstance(box,QAbstractSpinBox) and self.isAncestorOf(box):box.interpretText()

    # ---- parts ----
    def set(self,setting,**values):
        for key,value in values.items():
            if value is None:self.node.pop(key,None)
            else:self.node[key]=value
        self.changed.emit(deepcopy(self.node),setting)
    def objects(self,area,npcs=False):
        p=self.window.project
        for i,obj in enumerate(p.objects(area)[:16] if area is not None else ()):
            if npcs:
                try:speaker_reference(p,area,i)
                except FormatError:continue
            yield i,obj
    def icon(self,area,obj):return self.window.event_window.icon(area,obj)
    def people(self,hero=True):
        area=self.state.area;result=[('Hero','hero',self.window.event_window.hero_icon())] if hero else []
        return result+[(N.person(self.window.project,area,i),i,self.icon(area,o)) for i,o in self.objects(area)]
    def direction(self,label='Direction'):self.fields.addRow(label,pick(list(zip(DIRECTION_NAMES,range(4))),self.node['direction'],lambda v:self.set('direction',direction=v)))
    def flag(self):
        names=[(f'{i:02X}  {name[:1].upper()+name[1:]}' if (name:=N.flag_name(i).rsplit(" (",1)[0])!=f'flag {i:02X}' else f'{i:02X}  no known use',i) for i in range(256)]
        self.fields.addRow('Story flag',pick(names,self.node['flag'],lambda v:self.set('flag',flag=v)))
    def yes(self,label,on,off,key='is_set'):self.fields.addRow(label,pick([(on,True),(off,False)],self.node.get(key,True),lambda v:self.set(key,**{key:v})))

    def text(self):
        rom=self.window.project.base_rom;self.message=box=MessageBox(N.friendly(rom,self.node['text']));self.column.addWidget(box,1)
        row=set_margins(QHBoxLayout(),0,M);self.column.addLayout(row);insert=QPushButton('Insert');insert_menu(insert,box,self.window.project.base_rom);row.addWidget(insert);self.count=hint();row.addWidget(self.count,1)
        def show():
            from .dialogue_preview import message_pages
            text=N.stored(rom,box.toPlainText());pages=message_pages(rom,text) if text else [];before=N.stored(rom,box.page());page=max(0,len(message_pages(rom,before))-1) if before else 0
            self.count.setText(f'{len(pages)} page{"s" if len(pages)!=1 else ""}, shown on the map as in the game');self.preview.emit(text,page)
        def typed():show();self.set('text',text=N.stored(rom,box.toPlainText()))
        self.show_message=show;box.textChanged.connect(typed);box.cursorPositionChanged.connect(show);show()

    # ---- one page per kind of step ----
    def show_step(self,node,state,own=None):
        """state: before the step. own: the object the event belongs to."""
        self.clear();self.node=deepcopy(node);self.state=state;self.own=own;getattr(self,'page_'+node['kind'],self.page_other)()
        if self.message is None:self.column.addStretch(1)

    def page_say(self):
        p=self.window.project;area=self.state.area;node=self.node
        people=[(N.person(p,area,i),('object',area,i),self.icon(area,o)) for i,o in self.objects(area,True) if not (self.own==i and node.get('speaker','npc')=='npc')]
        first=(N.person(p,area,self.own) if self.own is not None and area is not None else 'Whoever is talking',('npc',))
        now=('object',node['speaker_area'],node['speaker_object']) if node.get('speaker')=='object' else (node.get('speaker','npc'),)
        def choose(v):self.set('speaker',speaker=v[0],speaker_area=v[1] if len(v)>1 else None,speaker_object=v[2] if len(v)>1 else None)
        self.fields.addRow('Who speaks',pick([first,('Hero',('hero',),self.window.event_window.hero_icon()),*people],now,choose,missing='Someone who is not on this map'));self.text()
    def page_text(self):
        p=self.window.project;area=self.state.area;node=self.node
        people=[(N.person(p,area,i),(0,o[1]),self.icon(area,o)) for i,o in self.objects(area,True)]
        now=(node['box'],node['ref']) if 'ref' in node else None
        def choose(v):self.set('speaker',box=v[0] if v else None,ref=v[1] if v else None)
        self.fields.addRow('Who speaks',pick([('Same as before, in the same box',None),('Hero',(1,0),self.window.event_window.hero_icon()),*people],now,choose,missing='Someone who is not on this map'));self.text()
    def page_choice(self):self.text();self.column.addWidget(hint('Add steps under Yes and No. Cancel counts as No.'))
    def page_call_text(self):
        p=self.window.project
        self.fields.addRow('Conversation',pick([(N.plain(p.base_rom,text),i) for i,(_,text) in text_calls(p).items()],self.node['npc'],lambda v:self.set('npc',npc=v)))

    def moving(self,walk):
        node=self.node;slot=node.get('slot',node.get('actor_object'));hero=node['kind'] in ('walk_player','face_player')
        def choose(who):
            keep={'direction':self.node['direction']}
            if walk:keep['tiles']=self.node['tiles'];keep.update({'backwards':True} if self.node.get('backwards') else {})
            self.node={'kind':('walk_player' if walk else 'face_player') if who=='hero' else 'walk_slot' if walk else 'turn_slot',**({} if who=='hero' else {'slot':who}),**keep};self.set('who')
        self.fields.addRow('Who',pick(self.people(),'hero' if hero else slot,choose,missing=N.person(self.window.project,self.state.area,slot or 0)));self.direction()
        if walk:
            self.fields.addRow('Distance',number(node['tiles'],1,63,lambda v:self.set('tiles',tiles=v),' tiles'))
            if node['kind']!='walk_object':
                back=QCheckBox('Looks the other way while walking');back.setChecked(bool(node.get('backwards')));back.toggled.connect(lambda on:self.set('backwards',backwards=True if on else None));self.fields.addRow('',back)
            self.column.addWidget(hint('Or click where to walk on the map. The game does not check for walls.'))
    def page_walk_player(self):self.moving(True)
    page_walk_slot=page_walk_object=page_walk_player
    def page_face_player(self):self.moving(False)
    page_turn_slot=page_turn_object=page_face_player
    def page_hero_pose(self):self.fields.addRow('Pose',pick([(f'Pose {i:X}'+(' (looks '+N.DIRECTIONS[i&3]+' for a moment)' if i<8 else ''),i) for i in range(4,16)],self.node['pose'],lambda v:self.set('pose',pose=v)))
    def page_show_slot(self):
        self.fields.addRow('Who',pick(self.people(False),self.node['slot'],lambda v:self.set('who',slot=v),missing=N.person(self.window.project,self.state.area,self.node['slot'])));self.yes('What happens','Appears','Disappears','shown')
        self.column.addWidget(hint('This lasts until the player leaves the map. A story flag decides whether someone is there when the map loads.'))

    def page_if_flag(self):self.flag();self.yes('Is it','On','Off')
    def page_set_flag(self):self.flag();self.column.addWidget(hint('Flags remember what happened in the story. Other events and people on maps may depend on the same one.'))
    page_clear_flag=page_set_flag
    def items(self,count):return [(N.item_name(self.window.project.base_rom,i),i) for i in range(count)]
    def page_if_item(self):self.fields.addRow('Key item',pick(self.items(16),self.node['item'],lambda v:self.set('item',item=v)));self.yes('The player','Has it','Does not have it')
    def page_if_facing(self):self.direction('Hero looks');self.yes('Is that so','Yes','No')
    def page_give_item(self):
        def item(v):self.set('item',item=v,**({} if 16<=v<20 else {'quantity':1}));amount.setEnabled(16<=v<20);amount.setMaximum(99 if 16<=v<20 else 1)
        self.fields.addRow('Item',pick(self.items(64),self.node['item'],item));several=16<=self.node['item']<20
        amount=number(self.node['quantity'],1,99 if several else 1,lambda v:self.set('quantity',quantity=v));amount.setEnabled(several);amount.setToolTip('Only potions, seeds and refreshers come in numbers.');self.fields.addRow('How many',amount)
        self.column.addWidget(hint('Nothing is said by itself: add a message under “It fits”. Use a story flag to give something only once.'))
    def page_reward(self):
        self.fields.addRow('Item',pick(self.items(64),self.node['item'],lambda v:self.set('item',item=v)))
        self.fields.addRow('Kind of message',number(self.node['style'],0,255,lambda v:self.set('style',style=v)))
    def page_recovery(self):
        check=QCheckBox('Also cure poison and other conditions');check.setChecked(self.node['clear_status']);check.toggled.connect(lambda on:self.set('clear_status',clear_status=on));self.fields.addRow('',check)
    def page_companion(self):self.fields.addRow('Who joins',pick([(f'{N.companion_name(self.window.project.base_rom,i)} ({i})',i) for i in range(1,9)],self.node['id'],lambda v:self.set('id',id=v)))
    def page_battle(self):
        p=self.window.project;self.fields.addRow('Enemies',pick([(f'{N.battle_name(p,i)} ({i:02X})',i) for i in range(207)],self.node['encounter'],lambda v:self.set('encounter',encounter=v)));self.fields.addRow('Setting',number(self.node['setting'],0,255,lambda v:self.set('setting',setting=v)))
        self.column.addWidget(hint('Which enemies a group has is set under Game data, Enemy groups. The setting is a number the game keeps for each battle; try the one of a similar battle.'))
    def page_music(self):p=self.window.project;self.fields.addRow('Music',pick([(N.music_name(p,i),i) for i in MUSIC_IDS],self.node['id'],lambda v:self.set('id',id=v)))
    def page_sound(self):p=self.window.project;self.fields.addRow('Sound',pick([(N.sound_name(p,i),i) for i in SOUND_IDS],self.node['id'],lambda v:self.set('id',id=v)))
    def page_screen(self):self.fields.addRow('Effect',pick([('Shake','shake'),('Fade to black and back in','fade')],self.node['effect'],lambda v:self.set('effect',effect=v)))
    def page_screen_native(self):
        self.fields.addRow('Effect',pick([(name,i) for i,name in E.EFFECTS.items()],self.node['effect'],lambda v:self.set('effect',effect=v)))
        if self.node['effect']!=0:self.column.addWidget(hint('After a fade to black, something has to fade the picture back in.'))
    def page_wait(self):
        note=hint(f'{self.node["frames"]/60:.2f} seconds')
        def frames(v):note.setText(f'{v/60:.2f} seconds');self.set('frames',frames=v)
        self.fields.addRow('Wait for',number(self.node['frames'],1,255,frames,' frames'));self.fields.addRow('',note)
    def page_go_to(self):
        p=self.window.project;now=(self.node['command'],self.node['value']);places=[(E.destination_name(p,*d),d) for d in E.destinations(p)]
        if now[0] in (4,5) and now not in [d for _,d in places]:places.insert(0,(E.destination_name(p,*now)+', as now',now))
        self.fields.addRow('Go to',pick(sorted(places,key=lambda q:q[0]),now,lambda v:self.set('place',command=v[0],value=v[1]),missing=E.destination_name(p,*now)))
        self.column.addWidget(hint('These are the arrival points of the game’s entrances and of the ones you added.'))
    def page_field(self):
        from .event_tree import native_pairs,field_step
        p=self.window.project;pairs=[(E.field_name(p,{'value':v,'command':c},self.state.area),(v,c)) for v,c in native_pairs(p) if field_step(p,v,c)['kind']=='field']
        self.fields.addRow('Effect',pick(sorted(pairs),(self.node['value'],self.node['command']),lambda v:self.set('effect',value=v[0],command=v[1])))
        self.column.addWidget(hint('Everything the original events do that has no step of its own. Some of it is not fully understood; try it in the game.'))
    def page_call_event(self):
        from .event_tree import shared_calls
        p=self.window.project
        if self.node['kind']=='call_event':
            listed=[(N.call_name(p,t),t) for t in shared_calls(p)];known=sorted(q for q in listed if not q[0].startswith('Game routine'))
            self.fields.addRow('Shared piece',pick(known,self.node['target'],lambda v:self.set('target',target=v),missing=N.call_name(p,self.node['target'])))
        users=N.users(p,self.node['target']);button=QPushButton('Open it');button.clicked.connect(lambda:self.follow.emit(self.node['target']));line=set_margins(QHBoxLayout(),0,M);line.addWidget(button);line.addStretch(1);self.column.addLayout(line)
        self.column.addWidget(hint(f'{len(users)} events use this piece. Changing it changes all of them.' if len(users)>1 else 'Steps that are kept in another place. Open it to change them.'))
    page_continue_event=page_call_event
    def page_marker(self):self.column.addWidget(hint('Another step can continue here. That is how a part is repeated, or shared by two conditions.'))
    def page_continue_at(self):
        self.fields.addRow('Marker',pick([(f'Marker {i}',i) for i in self.window.event_window.markers()],self.node['id'],lambda v:self.set('id',id=v)))
    def page_end(self):self.column.addWidget(hint('Nothing after this happens, also outside of the condition it is in.'))
    def page_other(self):
        from .event_tree import index
        row=index(self.window.project).rows.get(self.node.get('source'));words={'if_command':'A check that the game makes itself. The steps under it can be changed.','switch':'The game goes one of several ways, depending on a number it worked out before. The steps under it can be changed.'}
        self.column.addWidget(hint(words.get(self.node['kind'],'A command of the original game that stays as it is. It can be moved or deleted.')))
        if row is not None:self.column.addWidget(hint(f'{row.description}\n${row.address:06X}: {row.raw.hex(" ").upper()}'))
