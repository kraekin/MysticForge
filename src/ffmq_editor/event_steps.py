"""What each step of an event says in plain words, and the steps that can be added."""
import re
from .custom_events import SOUND_IDS
from .field_actions import field_action
from . import event_names as N
from . import event_tree as T

# (group, [(name in the menu, new step)])
def menu(p,area=None,index=None):
    """New steps by theme. index: the person the event belongs to, if there is one."""
    slot=0 if index is None else min(index,15)
    flag={'flag':0xfd};both={'then':[],'otherwise':[]}
    return [
     ('Talk',[('Message',{'kind':'say','text':'','speaker':'npc' if index is not None else 'hero'}),('Question with Yes and No',{'kind':'choice','text':'','yes':[],'no':[]}),
              ('Repeat another conversation',{'kind':'call_text','npc':None})]),
     ('Movement',[('Hero walks',{'kind':'walk_player','direction':2,'tiles':1}),('Hero turns',{'kind':'face_player','direction':2}),('Hero does a pose',{'kind':'hero_pose','pose':11}),
                  ('Someone walks',{'kind':'walk_slot','slot':slot,'direction':2,'tiles':1}),('Someone turns',{'kind':'turn_slot','slot':slot,'direction':2}),
                  ('Someone appears or disappears',{'kind':'show_slot','slot':slot,'shown':False})]),
     ('Story',[('Check a story flag',{'kind':'if_flag',**flag,'is_set':True,**both}),('Check a key item',{'kind':'if_item','item':0,'is_set':True,**both}),
               ('Check which way the hero looks',{'kind':'if_facing','direction':0,'is_set':True,**both}),('Turn a story flag on',{'kind':'set_flag',**flag}),('Turn a story flag off',{'kind':'clear_flag',**flag})]),
     ('Party',[('Give an item',{'kind':'give_item','item':16,'quantity':1,'received':[],'full':[]}),('Give an item with the game’s own message',{'kind':'reward','item':0,'style':1}),
               ('Recover the party',{'kind':'recovery','clear_status':True}),('Someone joins the party',{'kind':'companion','id':1}),('Start a battle',{'kind':'battle','encounter':0,'setting':8})]),
     ('Place, picture and sound',[('Go to a map',{'kind':'go_to','command':0,'value':0}),('Shake or fade the screen',{'kind':'screen','effect':'shake'}),('Play music',{'kind':'music','id':1}),
               ('Play a sound',{'kind':'sound','id':SOUND_IDS[0]}),('Wait',{'kind':'wait','frames':30}),('Other effect of the game',{'kind':'field','value':None,'command':None})]),
     ('Order',[('Use a shared piece',{'kind':'call_event','target':p.base_rom.at(0x03ff57)}),('Stop the event here',{'kind':'end'}),
               ('Marker to continue at',{'kind':'marker','id':None}),('Continue at a marker',{'kind':'continue_at','id':None})]),
    ]

EFFECTS={0:'Shake the screen',3:'Fade to black',6:'Fade back in'}

def speaker(p,node,state=None):
    """Who says a message, or '' if it goes on in the box that is open."""
    if node['kind']=='say':
        mode=node.get('speaker','npc')
        return 'Hero' if mode=='hero' else N.person(p,node['speaker_area'],node['speaker_object']) if mode=='object' else N.person(p,state.area,state.speaker) if state is not None and type(state.speaker) is int else 'This person'
    if 'ref' not in node:   # Goes on in the box that is open.
        who=state.speaker if state is not None else None
        return 'Hero' if who=='hero' else N.person(p,state.area,who) if type(who) is int else ''
    if node['ref']==0:return 'Hero'
    if state is not None and state.area is not None:
        found=[i for i,o in enumerate(p.objects(state.area)) if o[1]==node['ref'] and (o[5]>>3)&3==0]
        if found:return N.person(p,state.area,found[0])
    return 'Someone else'

def describe(p,node,state=None,depth=0):
    k=node['kind'];rom=p.base_rom;d=N.DIRECTIONS
    area=state.area if state is not None else None;who=lambda key:N.person(p,node.get('actor_area',area),node[key])
    tiles=lambda:f'{node["tiles"]} tile{"s" if node["tiles"]!=1 else ""} {d[node["direction"]]}'+(', looking the other way' if node.get('backwards') else '')
    if k in ('say','text'):
        name=speaker(p,node,state);text=N.plain(rom,node['text'],90)
        return (f'{name}: ' if name else '')+(f'“{text}”' if text else 'empty message')
    if k=='choice':return f'Ask: “{N.plain(rom,node["text"],80)}”'
    if k=='call_text':
        from .custom_events import text_calls
        found=text_calls(p).get(node['npc']);return f'Repeat a conversation: “{N.plain(rom,found[1])}”' if found else 'Repeat a conversation'
    if k=='walk_player':return 'Hero walks '+tiles()
    if k=='walk_slot':return f'{who("slot")} walks '+tiles()
    if k=='walk_object':return f'{who("actor_object")} walks '+tiles()
    if k=='face_player':return 'Hero turns '+d[node['direction']]
    if k=='turn_slot':return f'{who("slot")} turns '+d[node['direction']]
    if k=='turn_object':return f'{who("actor_object")} turns '+d[node['direction']]
    if k=='hero_pose':return f'Hero does pose {node["pose"]:X}'
    if k=='show_slot':return f'{who("slot")} '+('appears' if node['shown'] else 'disappears')
    if k in ('set_flag','clear_flag'):return f'Turn {"on" if k=="set_flag" else "off"}: '+N.flag_name(node['flag'])
    if k=='if_flag':return f'If this is {"on" if node.get("is_set",True) else "off"}: '+N.flag_name(node['flag'])
    if k=='if_item':return f'If the player {"has" if node.get("is_set",True) else "does not have"} the '+N.item_name(rom,node['item'])
    if k=='if_facing':return f'If the hero {"looks" if node.get("is_set",True) else "does not look"} '+d[node['direction']]
    if k=='give_item':return f'Give {N.item_name(rom,node["item"])}'+(f' × {node["quantity"]}' if node['quantity']>1 else '')
    if k=='reward':return f'Give {N.item_name(rom,node["item"])}, with the game’s message'
    if k=='recovery':return 'Recover the party'+(' and cure it' if node['clear_status'] else '')
    if k=='companion':return f'{N.companion_name(rom,node["id"])} joins the party'
    if k=='battle':return 'Battle: '+N.battle_name(p,node['encounter'])
    if k=='music':return 'Play music: '+N.music_name(p,node['id'])
    if k=='sound':return f'Play sound {node["id"]:02X}'
    if k=='screen':return 'Shake the screen' if node['effect']=='shake' else 'Fade to black and back'
    if k=='screen_native':return EFFECTS.get(node['effect'],'Screen effect')
    if k=='wait':return f'Wait {node["frames"]/60:.1f} seconds'
    if k=='go_to':return 'Go to '+destination_name(p,node['command'],node['value'])
    if k=='field':return field_name(p,node,area)
    if k in ('call_event','continue_event'):return ('Continue with: ' if k=='continue_event' else '')+(N.call_name(p,node['target'],depth,state) if depth<3 else f'Shared piece {node["target"]:06X}')
    if k=='end':return 'Stop the event here'
    if k=='marker':return f'Marker {node["id"]}'
    if k=='continue_at':return f'Continue at marker {node["id"]}'
    row=T.index(p).rows.get(node.get('source'));text=simple(row.description,SIMPLE) if row is not None else 'Command of the game'
    if k=='if_command':return text
    return ('Depending on a number: ' if k=='switch' else 'Game command: ')+text

def field_name(p,node,area=None):
    text=field_action(node['command'],node['value']).split(' · reference ')[0];known=re.sub(r' \([^)]*not [^)]*\)','',text)
    said=simple(re.sub(r'runtime object slot (\d+)',lambda m:N.person(p,area,int(m[1])),known.replace(' · ',', ')),PLAIN)
    return said if known==text else f'{said} ({node["command"]:02X}-{node["value"]:02X})'

def destination_name(p,command,value):
    from .connections import Connections
    connections=Connections(p.rom) if getattr(p,'_event_places',(None,))[0] is not p.rom else p._event_places[1]
    p._event_places=(p.rom,connections);connections.project=p
    found=connections.destination(command,value)
    if found is None:return f'destination {value:02X}'
    return f'{p.rom.areas[found[0]].name} ({found[1]}, {found[2]})'

def destinations(p):
    """(command, value) of every place an event can send the player to."""
    from .connections import Connections
    destination_name(p,0,0);connections=p._event_places[1];result=[]
    for command,(base,count,size) in Connections.TABLES.items():
        if command in (4,5):continue   # The same places as 0 and 2, reached with another transition.
        for value in (*range(count),*(217+i for i in (*p.content['entrances'],*(c['entry'] for c in p.newmaps.values())) if command==0)):
            if connections.destination(command,value) is not None:result.append((command,value))
    return result

PLAIN=[(re.compile(a),b) for a,b in (
    (r'^Play directional pose for (.+) facing (\w+), then restore facing',r'\1 does a pose looking \2'),(r'^Play pose \$(\w+) for (.+)',r'\2 does pose \1'),
    (r'^Set (.+) facing (\w+) and refresh its sprite',r'\1 looks \2'),(r'^Set (.+) movement speed to (\d+) pixels? per update',r'\1 walks at speed \2'),
    (r'^Hide and release sprite for (.+)',r'\1 disappears and gives up the sprite'),(r'^Enable sprite for (.+)',r'Sprite of \1 on'),(r'^Disable sprite for (.+)',r'Sprite of \1 off'),(r'^Show with sprite disabled for (.+)',r'\1 appears with the sprite off'),
    (r'^Move (.+) (up|down|left|right), (\d+) tile\(s\) \(alternate movement animation\)',r'\1 walks \3 tiles \2, other animation'),(r'^Spin (.+) through all four directions',r'\1 turns around once'),(r'^Lift (.+) (\d+) pixels, spin, then lower back',r'\1 jumps \2 pixels and spins'),
    (r'^Apply map change \$(\w+)( and refresh terrain)?',r'Change the map: change \1'),(r'^Copy metatile definitions, copy list \$(\w+) and refresh terrain',r'Change tiles of the map: list \1'),(r'^Shake screen horizontally','Shake the screen'),(r'^Fade screen to black','Fade to black'),
    (r'^Native scene routine','Special effect'),(r'^Queue native visual effect \$(\w+) / mode \$(\w+) and wait',r'Special effect \1, mode \2'),(r'^Play native effect \$(\w+) for (.+)',r'\2 does special effect \1'),(r'^Show sprite effect (\w) beside (.+), position (\d+)',r'Effect \1 beside \2, position \3'),
    (r'^Service one field update / frame','Wait one frame'),(r'^(Set|Clear) game flag (\S+) and refresh player pose',r'\1 flag \2 and refresh the hero'),(r'^Coordinated two-object movement','Two people walk together'),(r'^Scripted player traversal.*',"The hero follows the game’s own route"),
    (r'\bplayer\b','hero'),(r'\b1 tiles\b','1 tile'))]
SIMPLE=[(re.compile(a),b) for a,b in ((r'\bworking value\b','the number'),(r'\bWorking value\b','The number'),(r' \((unsigned|context-dependent|runtime-dependent|assembly, not event bytecode)\)',''),(r'\b\d+-bit the number','the number'),(r' · address: ',' '),(r' · operand | · ',': '),(r'\bcurrent-context bit\b','flag of this place'),(r'\binterpreter control bit\b','engine switch'),(r'\bengine memory\b','memory'),(r'^Conditional call (if|when)','If'),(r'\$(\w+) \((\d+)\)',r'\2'),(r'\bnative engine routine\b','routine'))]
def simple(text,rules):
    for find,put in rules:text=find.sub(put,text)
    return text[:1].upper()+text[1:]

TECHNICAL={'command','if_command','switch','marker','continue_at','field'}

def is_technical(p,node):return node['kind'] in ('command','if_command','switch') or node.get('target')==p.base_rom.at(0x038457)
