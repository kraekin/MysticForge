"""Plain names for what events use, and the list of all events of a project."""
from collections import Counter
from dataclasses import dataclass,field
import re
from .rom import FormatError
from .events import npc_entry,world_entry,opening_entry,inline_name
from .event_flags import flag_label
from .private_dialogue import is_npc,record_for
from . import event_tree as T
from .custom_events import walk

DIRECTIONS=('up','right','down','left')
# Shared pieces of the original scripts, by what their commands do.
KNOWN={0x038457:'Close the message box',0x0383e7:'Switch to the other person’s message box',0x0383f7:'Switch to the hero’s message box',
       0x03e67a:'Recover the whole party, with its sound',0x03fe46:'Rest in the bed and recover',0x038000:'Start the music that was chosen before',
       0x03fece:'Name of the item for sale',0x03ff7d:'Price of the item for sale',0x03fe54:'Shop: explain what is for sale',0x03fee2:'Shop: offer one item',
       0x03fbdd:'Inn: offer a night’s rest',0x038dac:'Let the player choose an answer'}

# Character graphics: the companions come first after the hero. The others go by their looks.
CAST={1:1,2:2,3:3,4:4}
LOOKS={5:'Old man',6:'Woman',7:'Old man',11:'Girl'}

def graphic(p,area,obj):
    """Which of the game's sprites an object uses, or None."""
    from .rom import u16
    from .sprite_sets import descriptor
    if p.rom.areas[area].header[2]==255:return None
    info=descriptor(p.rom,area);tile=(obj[6]&127)*4;cursor=12
    for slot in range(44):
        if info[6+slot//8]&(0x80>>(slot%8)):
            number=info[cursor];cursor+=1;at=0x90+u16(p.rom.data,p.rom.find(0x01A5DF)+slot*2)//32
            if at<=tile<at+(8 if number&128 else 16):return number
    return None

def person(p,area,index):
    """A name for an object: the companions by name, others by look and number."""
    objects=p.objects(area) if area is not None and 0<=area<len(p.rom.areas) else ()
    if not 0<=index<len(objects):return f'NPC {index:02X}'
    number=graphic(p,area,objects[index]);character=CAST.get(number)
    if character is None:return f'{LOOKS.get(number,"NPC" if is_npc(objects[index]) else "Object")} {index:02X}'
    twins=sum(graphic(p,area,o)==number for o in objects)
    return companion_name(p.base_rom,character)+(f' {index:02X}' if twins>1 else '')

def setting(p,actions,areas,here=None):
    """Which version of a map a scene is made for: the one that has the people it moves and lets speak. If several have, the open one."""
    slots=set();speakers=set()
    for n in walk(actions):
        if n['kind'] in ('walk_slot','turn_slot','show_slot'):slots.add(n['slot'])
        if n['kind']=='text' and n.get('ref'):speakers.add(n['ref'])
    def fits(a):
        objects=p.objects(a);return (bool(p.rom.areas[a].layout_id),sum(o[1] in speakers for o in {o[1]:o for o in objects if is_npc(o)}.values()),sum(s<len(objects) and is_npc(objects[s]) for s in slots),a==here)
    return max(areas,key=fits)

def plain(rom,text,limit=70):
    """Message text on one line, with names filled in."""
    from .dialogue_tokens import preview_text
    from .dialogue_preview import SAMPLES
    text=preview_text(rom,text)
    for token,sample in SAMPLES.items():text=text.replace(token,sample)
    text=re.sub(r'\[(?:Next page|line break or space)\]',' ',text);text=' '.join(re.sub(r'\[[^\]\n]*\]','…',text).split())
    return text if len(text)<=limit else text[:limit-1].rstrip()+'…'

def token_names(rom):
    """[Kaeli] for [Character:01] and so on, for writing messages. A name that means several things says which, except for the first."""
    cached=getattr(rom,'_token_names',None)
    if cached is None:
        from .event_editing import NAME_OPS
        found={f'[{kind}:{i:02X}]':name for kind,(op,count) in NAME_OPS.items() for i in range(count) if (name:=inline_name(rom,op,i)) and not re.search(r'[\[\]\n]',name)}
        first={};[first.setdefault(name,t) for t,name in found.items()]
        cached=rom._token_names={t:f'[{name}]' if first[name]==t else f'[{name}, {t[1:-1].lower().replace(":"," ")}]' for t,name in found.items()}
        rom._name_tokens={name:t for t,name in cached.items()}
    return cached

def friendly(rom,text):
    names=token_names(rom);return re.sub(r'\[(\w+):([0-9A-Fa-f]{2})\]',lambda m:names.get(f'[{m[1]}:{m[2].upper()}]',m[0]),text)

def stored(rom,text):
    token_names(rom);return re.sub(r'\[[^\]\n]*\]',lambda m:rom._name_tokens.get(m[0],m[0]),text)

# Flags with a use inside events, named after it.
EVENT_FLAGS={0xf3:'scene continues on the next map',0xfa:'item text with “et”',0xfb:'the player answered “Sorry”',0xfc:'item text with “s”',0xfd:'temporary flag of events',0xfe:'scene animation is running'}

def flag_name(flag):
    if flag in EVENT_FLAGS:return f'{EVENT_FLAGS[flag]} ({flag:02X})'
    name=flag_label(flag).split(' — ',1)[-1].removesuffix(' (verified use)')
    return f'flag {flag:02X}' if 'unnamed' in name.lower() else f'{name} ({flag:02X})'

def item_name(rom,item):return inline_name(rom,0x1e,item) or f'item {item:02X}'
def companion_name(rom,ident):return inline_name(rom,0x1d,ident) or f'companion {ident:02X}'

def battle_name(p,group):
    """The enemies of a group. In the game a battle has one of three line-ups; mostly they are alike."""
    if group>206:return f'group {group:02X}'
    seen=Counter()
    for enemy in p.fixed('formation',p.fixed('encounter',group)[0])[:3]:
        if enemy<83:seen[re.sub(r'\[\w+\]',' ',inline_name(p.base_rom,0x20,enemy) or f'enemy {enemy:02X}')]+=1
    return ', '.join(name+(f' × {n}' if n>1 else '') for name,n in seen.items()) or f'group {group:02X}'

def music_name(p,ident):
    """The game's tracks have no names, so say where they play. Map headers hold the number."""
    cached=getattr(p.base_rom,'_music_maps',None)
    if cached is None:
        cached={}
        for a in p.base_rom.areas[:108]:cached.setdefault(a.header[6]&31,Counter())[a.name]+=1
        p.base_rom._music_maps=cached
    maps=[name for name,_ in cached.get(ident&31,Counter()).most_common(2)]
    return 'No music' if ident==0 else f'Track {ident:02X} ({"music of "+" and ".join(maps) if maps else "not the music of any map"})'

def sound_name(p,ident):
    cached=getattr(p.base_rom,'_sound_uses',None)
    if cached is None:
        cached={}
        for entry in listing_entries(p):
            for n in walk(original(p,entry)):
                if n['kind']=='sound':cached.setdefault(n['id'],[]).append(entry)
        p.base_rom._sound_uses=cached
    uses=cached.get(ident,())
    return f'Sound {ident:02X}'+(f' (used in {len(uses)} event{"s" if len(uses)>1 else ""}, such as “{first_words(p,original(p,uses[0]),30)}”)' if uses else '')

def listing_entries(p):return sorted(T.entries(p))

def original(p,entry):
    """The steps of an event in the original game, or none if they cannot be read."""
    cache=p.base_rom.__dict__.setdefault('_original_steps',{})
    if entry not in cache:
        try:cache[entry]=T.Flow(p,T.script_blocks(p,p.base_rom,entry),entry).tree if not p.story_scene else T._original(p,entry)
        except FormatError:cache[entry]=[]
    return cache[entry]

def steps(p,entry):
    try:return T.read(p,entry)
    except FormatError:return []

def first_words(p,actions,limit=70):
    for n in walk(actions):
        if n['kind'] in ('say','text','choice') and re.search('[A-Za-z]',re.sub(r'\[[^\]]*\]','',n['text'])):return plain(p.base_rom,n['text'],limit)
    return ''

def call_name(p,target,depth=0,state=None):
    known=next((name for at,name in KNOWN.items() if p.base_rom.at(at)==target),None)
    if known:return known
    actions=steps(p,target);words=first_words(p,actions,50)
    if words:return f'Message: “{words}”'
    if not actions or depth>1 or actions[0]['kind'] in ('command','if_command'):return f'Game routine {target:06X}'
    from .event_steps import describe
    parts=[describe(p,n,state,depth+1) for n in actions[:2]]
    return '; '.join(parts)+(' and more' if len(actions)>2 else '')

def deeds(p,actions):
    """Names an event in which nobody says a word after what matters most in it."""
    from .event_steps import describe,is_technical
    for kind in ('battle','reward','give_item','companion','recovery','go_to'):
        found=next((n for n in walk(actions) if n['kind']==kind),None)
        if found:return describe(p,found)
    plainly=[n for n in walk(actions) if not is_technical(p,n) and n['kind'] not in ('if_flag','if_item','if_facing','marker','continue_at','end')]
    return re.sub(r'^Continue with: Message: “(.*)”$',r'\1','; '.join(describe(p,n) for n in plainly[:2])) or 'Does nothing'

@dataclass
class Listed:
    key:tuple                    # ('event', address) or ('own', area, interaction ID)
    title:str
    kind:str                     # person, scene, shared
    where:str=''
    areas:set=field(default_factory=set)
    people:list=field(default_factory=list)   # (area, object index)
    changed:bool=False
    search:str=''
    spot:tuple|None=None         # (area, x, y) where stepping starts it

def triggers(p):
    """world event -> places that start it: map squares and overworld places."""
    from .connections import Connections
    key=(frozenset(p.flags),{k:v for k,v in p.edits.items() if k[0] in ('coordinate','layout','change','properties','world_action','world_node')},p.rom,repr((p.layout_bindings,p.content,p.layout_copies,p.world['nodes'])))
    cached=getattr(p,'_event_triggers',None)
    if cached is not None and cached[0]==key:return cached[1]
    result={};connections=Connections(p.rom);connections.project=p
    for area in p.rom.areas:
        if area.layout_id==0:continue
        raw=p.fixed('properties',p.tileset(area.id));props={(i,1):raw[i*2+1] for i in range(128)}
        for action in p.rom.area_actions[area.id]:
            if action.opcode==0x23 and action.flag in p.flags:
                for destination,source in p.rom.remaps(action.value):props[destination,1]=props[source,1]
        if 0x88 not in props.values():continue   # Most maps have no square that starts an event.
        for e in connections.for_area(area.id,p.state(area.id,p.flags),props,8):
            if e.action==8 and e.source is not None and e.value<80:result.setdefault(e.value,[]).append((area.id,e.x,e.y))
    for node in range(0x16,0x38):
        value,action=p.fixed('world_action',node)
        if action==8 and value<80:result.setdefault(value,[]).append((0,*p.fixed('world_node',node)))
    if cached is not None and cached[1]==result:result=cached[1]
    p._event_triggers=(key,result);return result

# What these change has no part in the list of events, except where squares start one: see triggers.
SCENERY={'layout','change','properties','coordinate','terrain_graphic','metatile_graphics','metatile_attributes','palette','battle_graphic','world_route','world_gate'}

def listing(p):
    """Every event: what people say, scenes, and pieces that events share. The same list as before if nothing in it changed."""
    places=triggers(p);key=(places,p.rom,{k:v for k,v in p.edits.items() if k[0] not in SCENERY},repr((p.private_dialogues,p.rebuilt_events,p.event_edits,p.story_scene,p.sprite_sets,p.setup_labels)))
    cached=getattr(p,'_event_listing',None)
    if cached is None or cached[0]!=key:cached=p._event_listing=(key,_listing(p,places))
    return cached[1]

def _listing(p,places):
    from .scene_registry import available
    result={};rom=p.base_rom;names={s.entry:s for s in available(rom)}
    def add(key,kind,actions,title=''):
        words=first_words(p,actions)
        texts=' '.join(plain(rom,n['text'],10**6) for n in walk(actions) if 'text' in n)
        result[key]=Listed(key,title or words or deeds(p,actions),kind,search=(title+' '+texts).casefold());return result[key]
    for area in p.rom.areas:
        for index,obj in enumerate(p.objects(area.id)):
            if not is_npc(obj):continue
            record=record_for(p,area.id,obj);entry=npc_entry(rom,obj[1])
            if record is not None:
                key=('own',area.id,obj[1])
                if key not in result:add(key,'person',record.get('actions') or [{'kind':'say','text':record['text']}]).changed=True
            elif entry is None:continue
            else:
                key=('event',entry)
                if key not in result:add(key,'person',steps(p,entry),names[entry].title if entry in names else '').changed=T.is_changed(p,entry)
            result[key].areas.add(area.id);result[key].people.append((area.id,index))
    opening=opening_entry(rom)
    for entry,numbers in [(opening,()),*sorted({world_entry(rom,i):[j for j in range(80) if world_entry(rom,j)==world_entry(rom,i)] for i in range(80)}.items())]:
        if entry is None or ('event',entry) in result:continue
        item=add(('event',entry),'scene',steps(p,entry),names[entry].title if entry in names else '');item.changed=T.is_changed(p,entry)
        spots=[s for n in numbers for s in places.get(n,())];item.areas={s[0] for s in spots}
        item.spot=next((s for s in spots if s[0]),None)
        if entry in names:item.areas.add(names[entry].area)
    for i in range(124):
        entry=npc_entry(rom,i)
        if entry is not None and ('event',entry) not in result:add(('event',entry),'person',steps(p,entry)).changed=T.is_changed(p,entry)
    called={t for e in T.entries(p) for t in T.call_targets(original(p,e))}
    for target in sorted(T.shared_calls(p)):
        if ('event',target) in result or target not in called and target not in p.rebuilt_events:continue
        actions=steps(p,target);name=call_name(p,target)
        if not actions or name.startswith('Game routine'):continue
        item=add(('event',target),'shared',actions,name if not name.startswith('Message') else '');item.changed=T.is_changed(p,target)
    for item in result.values():
        maps=list(dict.fromkeys(p.rom.areas[a].name for a in sorted(item.areas)))
        item.where=', '.join(maps[:2])+(f' and {len(maps)-2} more' if len(maps)>2 else '') or ('Used inside other events' if item.kind=='shared' else 'Nobody on a map uses it')
        item.search+=' '+' '.join(maps).casefold()+f' {item.key[1]:06x}'
    return result

def users(p,entry):
    """The events that use a shared piece."""
    cached=getattr(p.base_rom,'_shared_users',None)
    if cached is None:
        cached={}
        for root in {*T.entries(p),*T.shared_calls(p)}:
            for target in set(T.call_targets(original(p,root))):cached.setdefault(target,set()).add(root)
        p.base_rom._shared_users=cached
    return sorted(cached.get(entry,()))
