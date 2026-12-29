"""Shared treasure rewards, encounter groups and formation members."""
from PySide6.QtWidgets import QComboBox,QCheckBox,QPushButton
from .panels import HexBox,Page,Technical,form,heading,hint,row
from .ui_kit import narrow
from .rom import pc,read
from .resources import changes

ITEM_NAMES=("Elixir","Tree Wither","Wakewater","Venus Key","Multi Key","Mask","Magic Mirror","Thunder Rock","Captain's Cap","Libra Crest","Gemini Crest","Mobius Crest","Sand Coin","River Coin","Sun Coin","Sky Coin","Cure Potion","Heal Potion","Seed","Refresher","Exit Book","Cure Book","Heal Book","Life Book","Quake Book","Blizzard Book","Fire Book","Aero Book","Thunder Seal","White Seal","Meteor Seal","Flare Seal","Steel Sword","Knight Sword","Excalibur","Axe","Battle Axe","Giant's Axe","Cat Claw","Charm Claw","Dragon Claw","Bomb","Jumbo Bomb","Mega Grenade","Morning Star","Bow of Grace","Ninja Star","Steel Helm","Moon Helm","Apollo Helm","Steel Armor","Noble Armor","Gaia's Armor","Replica Armor","Mystic Robes","Flame Armor","Black Robe","Steel Shield","Venus Shield","Aegis Shield","Ether Shield","Charm","Magic Ring","Cupid Locket")

def enemy_name(rom,index):
    from .database import name
    raw=rom.fixed('monster_name',index) if hasattr(rom,'fixed') else read(rom.data,pc(0x0CCBA0)+index*16,16)
    return name(raw)

class ContentEditor:
    """The Chest and Enemies tabs beside the object they belong to."""
    def __init__(self,window,tabs):
        self.window=window;self.tabs=tabs
        page=Page();box=page.box;tabs.addTab(page,'Chest');box.addWidget(heading('Chest reward'))
        fields=form();box.addLayout(fields)
        self.treasure=HexBox();self.treasure.setRange(0,250);fields.addRow('Reward',self.treasure)
        self.item=narrow(QComboBox())
        for i,name in enumerate(ITEM_NAMES):self.item.addItem(f'{name} · {i:02X}',i)
        self.item.addItem('Bomb refill · DD',0xdd);self.item.addItem('Projectile refill · DE',0xde);fields.addRow('Contains',self.item)
        button=QPushButton('Apply reward');button.clicked.connect(self.commit_reward);box.addWidget(button)
        box.addWidget(hint('The game decides how many you get. Chests with the same reward number change together.'))
        self.reward_uses=hint();box.addWidget(self.reward_uses)

        page=Page();self.encounter_scroll=page;box=page.box;tabs.addTab(page,'Enemies');box.addWidget(heading('Enemy group'))
        box.addWidget(hint('The game picks one of three line-ups for each battle.'))
        fields=form();box.addLayout(fields)
        self.encounter=HexBox();self.encounter.setRange(0,206);fields.addRow('Group',self.encounter)
        self.variants=[];self.variant_names=[]
        for i in range(3):
            spin=HexBox();spin.setRange(0,233);self.variants.append(spin)
            button=QPushButton('Edit');button.setToolTip('Show this line-up below');button.clicked.connect(lambda checked=False,s=spin:self.edit_variant(s.value()))
            fields.addRow(f'Line-up {i+1}',row(spin,button));label=hint();self.variant_names.append(label);fields.addRow(label)
            spin.valueChanged.connect(self.update_variant_names)
        button=QPushButton('Apply group');button.clicked.connect(self.commit_encounter);box.addWidget(button);self.encounter_uses=hint();box.addWidget(self.encounter_uses)
        box.addSpacing(8);box.addWidget(heading('Line-up'));fields=form();box.addLayout(fields)
        self.formation=HexBox();self.formation.setRange(0,233);fields.addRow('Line-up',self.formation)
        self.enemies=[];self.high=[]
        for i in range(3):
            combo=narrow(QComboBox());combo.addItem('Empty',255)
            for enemy in range(81):combo.addItem('',enemy)
            self.enemies.append(combo);fields.addRow(f'Enemy {i+1}',combo)
        self.formation_scope=hint();box.addWidget(self.formation_scope)
        button=QPushButton('Apply line-up');button.clicked.connect(self.commit_formation);box.addWidget(button)
        button=QPushButton('Use it for the whole group');button.setToolTip('All three line-ups of the group become this one');button.clicked.connect(self.use_for_all);box.addWidget(button)
        technical=Technical();box.addWidget(technical);raw=form();technical.box.addLayout(raw)
        self.settings=HexBox();self.settings.setRange(0,255);raw.addRow('Settings byte',self.settings)
        for i in range(3):
            check=QCheckBox(f'Bit 7 of enemy {i+1}');check.setToolTip('The battle engine reads this bit separately. Its meaning is not known.');self.high.append(check);raw.addRow('',check)
        self.treasure.valueChanged.connect(self.refresh);self.encounter.valueChanged.connect(self.refresh);self.formation.valueChanged.connect(self.refresh);tabs.currentChanged.connect(self.refresh)

    def update_variant_names(self):
        from collections import Counter
        for spin,label in zip(self.variants,self.variant_names):
            raw=self.window.project.fixed("formation",spin.value())
            counts=Counter(enemy_name(self.window.project,v&127) for v in raw[:3] if v!=255)
            label.setText(" + ".join(f"{count} × {name}" for name,count in counts.items()) or "Empty")

    def edit_variant(self,formation):
        self.formation.setValue(formation)
        self.encounter_scroll.ensureWidgetVisible(self.enemies[-1],0,90)
        self.enemies[0].setFocus()

    def use_for_all(self):
        raw=self.edited_formation()
        if all(v==255 for v in raw[:3]):self.window.error("A formation needs at least one enemy");return
        edits=changes(self.window.project,"formation",self.formation.value(),raw)
        edits.update(changes(self.window.project,"encounter",self.encounter.value(),bytes([self.formation.value()])*3))
        self.window.commit_changes(edits,"Use one formation for all encounter variants")

    def refresh(self,*_):
        p=self.window.project
        # Reload only the controls whose own record changed. Otherwise browsing a
        # lineup would discard variants that have not been applied yet.
        def changed(name,kind,index):
            record=(id(p),index,p.fixed(kind,index));loaded=getattr(self,'_loaded',{})
            if loaded.get(name)==record:return False
            self._loaded={**loaded,name:record};return True
        # Terrain painting, preview flags and selection do not change these
        # tables or references. Include sparse values so undo/redo invalidates too.
        kinds={'monster_name','treasure','encounter','formation','object','extra_object','object_count'}
        signature=(id(p),id(p.rom),tuple(sorted((k,v) for k,v in p.edits.items() if k[0] in kinds)),
                   self.treasure.value(),self.encounter.value(),self.formation.value(),self.tabs.currentIndex())
        if getattr(self,'_refresh_signature',None)==signature:return
        names=tuple(enemy_name(p,i) for i in range(81))
        for combo in self.enemies:
            for i in range(81):combo.setItemText(i+1,f'{names[i]} · {i:02X}')
        p=self.window.project
        if changed('treasure','treasure',self.treasure.value()):self.item.setCurrentIndex(self.item.findData(p.fixed("treasure",self.treasure.value())[0]))
        if changed('encounter','encounter',self.encounter.value()):
            for spin,value in zip(self.variants,p.fixed("encounter",self.encounter.value())):
                spin.blockSignals(True);spin.setValue(value);spin.blockSignals(False)
        if changed('formation','formation',self.formation.value()):
            raw=p.fixed("formation",self.formation.value())
            for combo,check,value in zip(self.enemies,self.high,raw):combo.setCurrentIndex(combo.findData(255 if value==255 else value&127));check.setChecked(value!=255 and bool(value&128))
            self.settings.setValue(raw[3])
        self.update_variant_names()
        users=[i for i in range(207) if self.formation.value() in p.fixed("encounter",i)]
        self.formation_scope.setText(f'Used by {len(users)} enemy groups, which change together.' if len(users)!=1 else 'Only one enemy group uses it.')
        for kind,resource,label in ((2,self.treasure.value(),self.reward_uses),(1,self.encounter.value(),self.encounter_uses)):
            refs=[f"{a.name} {i:02X}" for a in p.rom.areas for i,obj in enumerate(p.objects(a.id)) if ((obj[5]>>3)&3)==kind and obj[1]==resource]
            label.setText(('Used by: '+', '.join(refs[:6])+(f' and {len(refs)-6} more' if len(refs)>6 else '') if refs else 'No object on a map uses it')+'.')

        self._refresh_signature=signature

    def open_object(self,index):
        objects=self.window.project.objects(self.window.area_id)
        if not 0<=index<len(objects):return
        obj=objects[index];kind=(obj[5]>>3)&3
        if kind==2 and obj[1]<251:self.treasure.setValue(obj[1])
        elif kind==1 and obj[1]<207:
            self.encounter.setValue(obj[1]);self.formation.setValue(self.window.project.fixed("encounter",obj[1])[0])
        else:return
        # Stay on the tab that is open, unless it is about the other kind.
        if self.tabs.currentIndex() in (1,2):self.tabs.setCurrentIndex(1 if kind==2 else 2)
        self.refresh()

    def commit_reward(self):
        if self.item.currentData() is not None:self.window.commit_changes(changes(self.window.project,"treasure",self.treasure.value(),bytes([self.item.currentData()])),"Edit shared chest reward")

    def commit_encounter(self):
        self.window.commit_changes(changes(self.window.project,"encounter",self.encounter.value(),bytes(s.value() for s in self.variants)),"Edit encounter formations")

    def edited_formation(self):
        return bytes([255 if c.currentData()==255 else c.currentData()|(128 if h.isChecked() else 0) for c,h in zip(self.enemies,self.high)]+[self.settings.value()])

    def commit_formation(self):
        raw=self.edited_formation()
        if all(v==255 for v in raw[:3]):self.window.error("A formation needs at least one enemy");return
        self.window.commit_changes(changes(self.window.project,"formation",self.formation.value(),raw),"Edit formation enemies")
