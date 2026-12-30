"""Original event scripts as nested steps, and those steps back as a script.

A script is a row of commands with jumps between them. read() turns it into a
tree: what happens under a condition is inside that condition, and what follows
both ways comes once, after it. Paths that do not nest (loops, shared endings)
use a marker and a "continue at" step, so nothing is left out or doubled.

An edited event is stored as such a tree and exported to the expanded half of
the ROM. The original entry leads there, so everyone who used it still does.
"""
from copy import copy,deepcopy
from .rom import pc,read as read_bytes,FormatError
from .events import decode,npc_entry,world_entry,opening_entry,fragments
from .event_editing import index,tokens
from .scene_commands import pairs
from .layout_storage import cpu_address

CALLS=('call','fragment','bounded')
# Commands whose length depends on the running game, except where these scripts use them.
RUNTIME={3:2,0x11:2,0x17:2,0x19:2,0x18:5,0xea:3}
FACING=bytes.fromhex('0f8b0e')   # Load the direction the hero is facing.
ITEMS=b'\x2f'                    # The next condition is about a key item.
REWARD=0x03878a                  # Gives the item in $015F, with the game's own message.

def base_script(p):
    """The original ROM with the fixed-size text and parameter edits, for reading."""
    if not p.event_edits:return p.base_rom
    signature=tuple((a,r['bytes']) for a,r in sorted(p.event_edits.items()));cached=getattr(p,'_base_script',None)
    if cached is None or cached[0]!=signature:
        rom=copy(p.base_rom);data=bytearray(rom.data)
        for at,record in p.event_edits.items():
            raw=bytes.fromhex(record['bytes']);data[pc(at):pc(at)+len(raw)]=raw
        rom.data=bytes(data);rom._scripts={};cached=p._base_script=(signature,rom)
    return cached[1]

def scan(rom,entry):
    """address -> command, for all that a script reaches without the events it calls."""
    cache=rom.__dict__.setdefault('_scripts',{})
    if entry in cache:return cache[entry]
    if type(entry) is not int or entry>>16!=3:raise FormatError('Choose an event of the game.')
    if entry in dict(fragments(rom)):raise FormatError('This is a piece of text that the game inserts in many places, not an event.')
    rows={};covered={}
    for row in decode(rom,entry,limit=8192,follow_calls=False,follow_redirects=False):
        if row.address in rows:
            if rows[row.address].raw!=row.raw:raise FormatError(f'The script at ${row.address:06X} can be read in two ways.')
            continue
        fixed=len(row.raw)>1 and row.raw[0]==5 and len(row.raw)==RUNTIME.get(row.raw[1])
        if not row.raw or not row.complete and not fixed:raise FormatError(f'The script has an unknown command at ${row.address:06X}.')
        rows[row.address]=row
        for byte in range(row.address,row.address+len(row.raw)):
            if covered.setdefault(byte,row.address)!=row.address:raise FormatError(f'Commands overlap at ${row.address:06X}.')
    cache[entry]=rows;return rows

def shared_calls(p):
    """Events that the original scripts call. Only these can be called."""
    cached=getattr(p.base_rom,'_shared_event_calls',None)
    if cached is None:
        rom=p.base_rom;found=set();pieces=dict(fragments(rom))
        for row in index(p).rows.values():
            found.update(t for k,t in row.edges if k=='call' and t>>16==3)
        for at,size in pieces.items():
            raw=read_bytes(rom.data,pc(at),size)
            if size==3 and raw[0]==8:found.add(0x030000|int.from_bytes(raw[1:],'little'))
        cached=rom._shared_event_calls=frozenset(t for t in found if t>=0x038000 and t not in pieces)
    return cached

def entries(p):
    """Every event that something other than another script starts."""
    cached=getattr(p.base_rom,'_event_roots',None)
    if cached is None:
        rom=p.base_rom
        cached=rom._event_roots=frozenset({npc_entry(rom,i) for i in range(124)}|{world_entry(rom,i) for i in range(80)}|{opening_entry(rom)})-{None}
    return cached

def is_npc(p,entry):
    """Whether talking to someone starts this. The game then opens a message box by itself."""
    return entry in {npc_entry(p.base_rom,i) for i in range(124)}

def opens_box(p,entry):return is_npc(p,entry) and read_bytes(p.base_rom.data,pc(entry),1)!=b'\x04'

def native_pairs(p):
    """Field commands (value, command) that occur in the game."""
    cached=getattr(p.base_rom,'_native_pairs',None)
    if cached is None:cached=p.base_rom._native_pairs=frozenset((r.raw[i],r.raw[i+1]) for r in index(p).rows.values() for i in pairs(r.raw))
    return cached

def field_step(p,value,command):
    from .custom_events import MUSIC_IDS,SOUND_IDS
    high,low=value>>4,value&15
    if command>=0x80:return {'kind':'call_event','target':0x030000|command<<8|value}
    if command in (0,1,2,4,5,6):return {'kind':'go_to','command':command,'value':value}
    if command==0x26 and value in MUSIC_IDS:return {'kind':'music','id':value}
    if command==0x27 and value in SOUND_IDS:return {'kind':'sound','id':value}
    if command==0x20 and value in (0,3,6):return {'kind':'screen_native','effect':value}
    if high:
        if 0x50<=command<=0x53 and not low:return {'kind':'walk_player','direction':command-0x50,'tiles':high}
        if 0x57<=command<=0x5a and not low:return {'kind':'walk_player','direction':command-0x57,'tiles':high,'backwards':True}
        if 0x40<=command<=0x43:return {'kind':'walk_slot','slot':low,'direction':command-0x40,'tiles':high}
        if 0x47<=command<=0x4a:return {'kind':'walk_slot','slot':low,'direction':command-0x47,'tiles':high,'backwards':True}
    if command==0x54 and not low:return {'kind':'face_player','direction':high} if high<4 else {'kind':'hero_pose','pose':high}
    if command==0x44 and high<4:return {'kind':'turn_slot','slot':low,'direction':high}
    if command==0x46 and high in (3,4):return {'kind':'show_slot','slot':low,'shown':high==3}
    return {'kind':'field','value':value,'command':command}

def steps_of(p,rom,row,raw=None):
    """The plain steps of one command that does not branch."""
    raw=row.raw if raw is None else raw;op=raw[0]
    if op==4:return []
    text=tokens(rom,raw,pages=True)
    if text is not None:return [{'kind':'text','text':text}]
    if op in (0x1a,0x1b):return [{'kind':'text','text':'','box':op-0x1a,'ref':raw[1]}]
    if pairs(raw):return [field_step(p,raw[i],raw[i+1]) for i in pairs(raw)]
    if op in (0x23,0x2b):return [{'kind':'set_flag' if op==0x23 else 'clear_flag','flag':raw[1]}]
    if raw[:2]==b'\x05\xe1' and raw[2]:return [{'kind':'wait','frames':raw[2]}]
    if raw in (b'\x05\xe7',b'\x05\xe8'):return [{'kind':'recovery','clear_status':raw[1]==0xe8}]
    if raw[:2]==b'\x05\xe4':return [{'kind':'battle','encounter':raw[2],'setting':raw[3]}]
    if raw[:2]==b'\x05\xe6':return [{'kind':'companion','id':raw[2]}]
    if op==8 or 0x30<=op<0x80 and op!=0x7f:
        target=raw
        if op>=0x30:
            at,size=fragments(rom)[op-0x30];target=read_bytes(rom.data,pc(at),size)
        if len(target)==3 and target[0]==8:return [{'kind':'call_event','target':0x030000|int.from_bytes(target[1:],'little')}]
    if op==7 and raw[3]==3:return [{'kind':'call_event','target':int.from_bytes(raw[1:],'little')}]
    return [{'kind':'command','source':row.address}]

def condition(row,raw=None):
    """The step of a command that branches; its first way is taken when it is true."""
    raw=row.raw if raw is None else raw
    if raw[0]==0x2e:return {'kind':'if_flag','flag':raw[1],'is_set':True}
    if raw[:2]==b'\x05\x0b':return {'kind':'if_flag','flag':raw[2],'is_set':False}
    return {'kind':'if_command','source':row.address}

def join_steps(p,out,step):
    """Add a step. Commands that only make sense together become one."""
    last=out[-1] if out else {};k=step['kind']
    if k=='text' and last.get('kind')=='text' and 'ref' not in step:last['text']+=step['text'];return
    source=index(p).rows.get(last.get('source')) if last.get('kind')=='command' else None
    if source is not None and k in ('if_command','call_event'):
        if k=='call_event':
            if step['target']==REWARD and source.raw[:3]==b'\x0d\x5f\x01' and source.raw[3]<64:
                out[-1]={'kind':'reward','item':source.raw[3],'style':source.raw[4]};return
        else:
            raw=index(p).rows[step['source']].raw
            if source.raw==ITEMS and raw[:2] in (b'\x05\x0c',b'\x05\x0d') and raw[2]<16:
                out[-1]={'kind':'if_item','item':raw[2],'is_set':raw[1]==0x0c};return
            if source.raw==FACING and (raw[0]==0x0b or raw[:2] in (b'\x05\x09',b'\x05\x7c')) and raw[-3]<4:
                out[-1]={'kind':'if_facing','direction':raw[-3],'is_set':raw[:2]!=b'\x05\x09'};return
    out.append(step)

class Flow:
    """Commands and where each leads. blocks: key -> (steps, condition or None, ways, next)."""
    def __init__(self,p,blocks,start):
        self.p=p;self.blocks=blocks;self.start=start;self.marks={}
        self.after=self.meeting_points()
        while True:
            # Jumps are only known once everything is placed; then their targets get a marker.
            self.done=set();self.jumps=set();tree=[];self.emit(start,None,frozenset(),tree)
            if self.jumps<=set(self.marks):break
            for at in sorted(self.jumps,key=str):self.marks.setdefault(at,len(self.marks)+1)
        while tree and tree[-1]=={'kind':'end'}:tree.pop()
        self.tree=tree
    def ways(self,at):
        _,test,ways,following=self.blocks[at];return [t for _,t in ways] if test else [following]
    def meeting_points(self):
        """key -> the first place that every way out of it passes."""
        order=[];seen=set();stack=[(self.start,iter(self.ways(self.start)))];seen.add(self.start)
        while stack:
            at,ways=stack[-1]
            for t in ways:
                if t is not None and t not in seen:seen.add(t);stack.append((t,iter(self.ways(t))));break
            else:order.append(at);stack.pop()
        post={a:None for a in order};changed=True   # None: not known yet, every place
        while changed:
            changed=False
            for a in order:
                known=[post[t] if t is not None else frozenset() for t in self.ways(a) if t is None or post[t] is not None]
                if not known:continue
                new=frozenset.intersection(*known)|{a}
                if new!=post[a]:post[a]=new;changed=True
        result={};sizes={a:len(places or ()) for a,places in post.items()}
        for a in order:
            choices=(post[a] or frozenset())-{a}
            if choices:result[a]=max(choices,key=sizes.__getitem__)
        return result
    def reach(self,at,stops):
        seen=set();todo=[at]
        while todo:
            a=todo.pop()
            if a is None or a in seen or a in stops:continue
            seen.add(a);todo.extend(self.ways(a))
        return seen
    def emit(self,at,stop,outer,out):
        while at!=stop:
            if at is None:out.append({'kind':'end'});return
            if at in self.done or at in outer:
                self.jumps.add(at);out.append({'kind':'continue_at','id':self.marks.get(at,0)});return
            self.done.add(at);steps,test,ways,following=self.blocks[at]
            if at in self.marks:out.append({'kind':'marker','id':self.marks[at]})
            for step in deepcopy(steps):
                join_steps(self.p,out,step)
                if step['kind']=='continue_event':return
            if not test:at=following;continue
            join_steps(self.p,out,dict(test));node=out[-1];targets=[t for _,t in ways];join=self.after.get(at)
            for key,_ in ways:node[key]=[]
            limits=outer|({stop} if stop is not None else frozenset())
            if join is not None:
                for key,target in ways:self.emit(target,join,limits,node[key])
                at=join;continue
            # The ways never meet again. The shorter one goes inside, and the other continues here.
            sizes=[len(self.reach(t,limits)) for t in targets];main=max(range(len(ways)),key=lambda i:sizes[i])
            for i,(key,target) in enumerate(ways):
                if i!=main:self.emit(target,targets[main],limits,node[key])
            at=targets[main]

# Conditional calls name an address in their own bank, so they only work where they are. Each has a
# branch with the same condition: a flag is on or off, the number is this or not, an engine bit is on or off.
COND_CALLS={b'\x05\x12':b'\x2e',b'\x05\x13':b'\x05\x0b',b'\x05\x7c':b'\x0b',b'\x05\x7d':b'\x05\x09',b'\x05\xfe':b'\x05\xfc',b'\x05\xff':b'\x05\xfd'}
def call_of(row):return next(t for k,t in row.edges if k=='call')

def cases(row,ways):
    """The ways of a list of cases; the last one is for any other value."""
    return tuple(('otherwise' if i==row.raw[2] else f'case{i}',t) for i,t in enumerate(ways))

def call_condition(row,raw=None):
    """The condition of a conditional call."""
    raw=raw or row.raw;return {'kind':'if_flag','flag':raw[2],'is_set':raw[1]==0x12} if raw[1] in (0x12,0x13) else {'kind':'if_command','source':row.address}

def script_blocks(p,rom,entry):
    """Blocks of an original script. Kaeli's axe routes, if changed, are put in their place."""
    rows=scan(rom,entry);roots=entries(p)|shared_calls(p);blocks={};routes={}
    if p.story_scene:
        from . import story_scenes as scene
        a,b=scene.validate(p);at=lambda raw:[field_step(p,raw[i+1],raw[i+2]) for i in range(0,len(raw)-2,3)]
        routes={p.base_rom.at(scene.ENTRY):at(a),p.base_rom.at(scene.RETURN):at(b[:-1])}
    for at,row in rows.items():
        ways=[t for k,t in row.edges if k not in CALLS and k not in ('next','jump')];jump=next((t for k,t in row.edges if k=='jump'),None);after=at+len(row.raw)
        if row.raw[0]==0:blocks[at]=([],None,(),None)
        elif row.raw[0] in (0x1c,0x22):blocks[at]=([{'kind':'command','source':at}],None,(),None)
        elif jump is not None:blocks[at]=([{'kind':'continue_event','target':jump}] if jump in roots and jump!=entry else [],None,(),jump)
        elif len(ways)==2 and ways[1]==after:blocks[at]=([],condition(row),(('then',ways[0]),('otherwise',after)),None)
        elif ways:blocks[at]=([],{'kind':'switch','source':at},cases(row,ways),None)
        elif row.raw[:2] in COND_CALLS and call_of(row) in roots:
            # The call becomes a step inside a condition.
            blocks[at]=([],call_condition(row),(('then',(at,'call')),('otherwise',after)),None)
            blocks[at,'call']=([{'kind':'call_event','target':call_of(row)}],None,(),after)
        else:blocks[at]=(routes.get(at) or steps_of(p,rom,row),None,(),after)
    return blocks

def read(p,entry):
    """The steps of an event as it is in the project now."""
    if entry in p.rebuilt_events:return deepcopy(p.rebuilt_events[entry]['actions'])
    rom=base_script(p);key=(entry,repr(p.story_scene) if p.story_scene else '');cache=rom.__dict__.setdefault('_trees',{})
    if key not in cache:cache[key]=Flow(p,script_blocks(p,rom,entry),entry).tree
    return deepcopy(cache[key])

def compile_record(p,entry,record,address):
    from .custom_events import compile_actions
    if not p.expanded:raise FormatError('Changing original events needs the 1 MiB ROM size (File, ROM size).')
    if not p.base_rom.has(0x00a51e,'a717e617e617aae220a7178519861760') or not p.base_rom.has(0x00b355,'a717e617e617c900809007'):raise FormatError('The event engine of this ROM is not the original one.')
    if not isinstance(record,dict) or set(record)!={'actions'}:raise FormatError('Invalid event record.')
    return compile_actions(p,record['actions'],address,source=scan(p.base_rom,entry))

def stub_size(p,entry):
    """Bytes at the original entry that can hold a jump, or 0 if another script uses them."""
    size=5+(read_bytes(p.base_rom.data,pc(entry),1)==b'\x04');rows=scan(p.base_rom,entry);at=entry
    while at<entry+size:
        if at not in rows:return 0
        at+=len(rows[at].raw)
    ix=index(p);used=ix.incoming|entries(p)|{a for a,_ in ix.entries}
    return 0 if any(entry<a<entry+size for a in used) else size

def change(p,entry,actions):
    """Store new steps for an original event."""
    record={'actions':deepcopy(actions)};compile_record(p,entry,record,0x1fc400)
    from . import story_scenes as scene
    if p.story_scene and p.base_rom.at(scene.ENTRY) in scan(p.base_rom,entry):p.story_scene=None   # Now part of these steps.
    if actions==_original(p,entry):p.rebuilt_events.pop(entry,None);return
    p.rebuilt_events[entry]=record;size=stub_size(p,entry)
    for at in list(p.event_edits):
        if at<entry+size and at+len(bytes.fromhex(p.event_edits[at]['bytes']))>entry:del p.event_edits[at]

def _original(p,entry):
    """The steps this event has without its own changes."""
    bare=copy(p);bare.rebuilt_events={};return read(bare,entry)

def restore(p,entry):
    from . import story_scenes as scene
    p.rebuilt_events.pop(entry,None);rows=scan(p.base_rom,entry)
    if p.base_rom.at(scene.ENTRY) in rows:scene.clear(p)
    for at in list(p.event_edits):
        if at in rows:del p.event_edits[at]

def is_changed(p,entry):
    from . import story_scenes as scene
    if entry in p.rebuilt_events:return True
    if not (p.event_edits or p.story_scene) or entry>>16!=3 or entry in dict(fragments(p.base_rom)):return False
    rows=scan(p.base_rom,entry);return any(at in rows for at in p.event_edits) or bool(p.story_scene) and p.base_rom.at(scene.ENTRY) in rows

def call_targets(actions):
    from .custom_events import branches
    for node in actions:
        if node.get('kind') in ('call_event','continue_event'):yield node['target']
        for key,_ in branches(node):yield from call_targets(node[key])

def comes_back(p,entry,changed):
    """Whether an event leads to itself, also by way of events that are as the game has them."""
    cache=p.base_rom.__dict__.setdefault('_event_targets',{});seen=set();pending=[entry]
    while pending:
        at=pending.pop()
        if at in changed:targets=call_targets(changed[at]['actions'])
        else:
            if at not in cache:
                try:cache[at]=frozenset(call_targets(_original(p,at)))
                except FormatError:cache[at]=frozenset()
            targets=cache[at]
        for target in targets:
            if target==entry:return True
            if target not in seen:seen.add(target);pending.append(target)
    return False

NAME='Changed event $'

def writes(p,cursor):
    if not isinstance(p.rebuilt_events,dict):raise FormatError('Invalid event table.')
    result=[];hooked={}
    for entry,record in sorted(p.rebuilt_events.items()):
        raw=compile_record(p,entry,record,cpu_address(cursor))
        if comes_back(p,entry,p.rebuilt_events) and not comes_back(p,entry,{}):raise FormatError('An event would call itself again and again.')
        if cursor+len(raw)>0x100000:raise FormatError('There is no room left for more or longer events.')
        size=stub_size(p,entry);address=cpu_address(cursor);result.append((cursor,raw,f'{NAME}{entry:06X}'))
        # The game looks at the first byte: unless it is $04, talking opens a message box. Keep that.
        if size:result.append((pc(entry),b'\x04'*(size-5)+b'\x05\x02'+address.to_bytes(3,'little'),f'Way to changed event ${entry:06X}'))
        else:hooked[entry]=address
        cursor+=len(raw)
    return result+redirect_writes(p,hooked,cursor)

def redirects(items):
    """original entry -> new address, for the events that are reached without a jump in the script."""
    stubs={label.rsplit('$',1)[1] for _,_,label in items if label.startswith('Way to')}
    return {int(label.rsplit('$',1)[1],16):cpu_address(at) for at,_,label in items if label.startswith(NAME) and label.rsplit('$',1)[1] not in stubs}

FETCH=0x009dbd
FETCH_BYTES=bytes.fromhex('a717e617')

def redirect_writes(p,targets,cursor):
    """Send the script reader elsewhere at these entries, for events too short to hold a jump."""
    if not targets:return []
    if not p.base_rom.has(FETCH,FETCH_BYTES):raise FormatError('The event engine of this ROM is not the original one.')
    # Only for scripts in bank $03. Registers and flags are as the replaced LDA [$17] / INC $17 leaves them.
    finish=bytes.fromhex('c2206828a717e6176b')
    code=bytearray(bytes.fromhex('08c22048e220a519c903f009')+finish+bytes.fromhex('c220a517'))
    for entry,target in sorted(targets.items()):
        hit=b'\xa9'+(target&65535).to_bytes(2,'little')+bytes.fromhex('8517e220a91f8519')+finish
        code.extend(b'\xc9'+(entry&65535).to_bytes(2,'little')+bytes((0xd0,len(hit)))+hit)
    code.extend(finish)
    if cursor+len(code)>0x100000:raise FormatError('There is no room left for more or longer events.')
    return [(cursor,bytes(code),'Entries of short changed events'),(pc(FETCH),b'\x22'+cpu_address(cursor).to_bytes(3,'little'),'Event reader')]

# ---- Projects of the other copy of the editor (project files 16 to 19) ----

def convert(p,document):
    """Load changed events. The other copy kept them as flat lists that name original addresses."""
    records={}
    try:
        for at,record in document.get('rebuilt_events',[]):
            if type(at) is not int or at in records:raise ValueError
            records[at]=record
    except (TypeError,ValueError) as error:raise FormatError('Invalid event table.') from error
    if document['version']>=20:p.rebuilt_events=records;return
    boulder=document.get('boulder_event');entry=0x03bc72
    if boulder and entry not in records:
        records[entry]={'actions':[{'kind':'entry_flag','flag':boulder['flag']},{'kind':'entry_facing','direction':boulder['facing']},*boulder['actions']]}
    for at,record in records.items():
        actions=record['actions'];terrain=at not in {npc_entry(p.base_rom,i) for i in range(124)}
        if any(n['kind'] in ('entry_flag','source_dialogue','preserved','source_continue') for n in actions):tree=Flow(p,flat_blocks(p,at,actions,terrain),0).tree
        else:tree=renamed(actions,terrain)
        p.rebuilt_events[at]={'actions':tree}
    from . import story_scenes as scene
    if p.story_scene and any(p.base_rom.at(scene.ENTRY) in scan(p.base_rom,at) for at in records):p.story_scene=None   # It had no effect there.

def renamed(actions,terrain):
    result=[]
    for old in actions:
        node={k:renamed(v,terrain) if isinstance(v,list) else v for k,v in old.items() if k!='origin'}
        if node['kind']=='say':node={'kind':'say','text':node['text'],'speaker':'hero'} if terrain else {'kind':'text','text':node['text']}
        elif node['kind']=='boulder_dialogue':node={'kind':'text','text':node['text'],'box':0,'ref':10}
        elif node['kind']=='boulder_reward':node={'kind':'reward','item':node['item'],'style':1}
        result.append(node)
    return result

def flat_blocks(p,entry,actions,terrain):
    rows=scan(p.base_rom,entry);places={n['origin']:i for i,n in enumerate(actions) if 'origin' in n};blocks={};count=len(actions)
    def place(target):
        """A deleted step continued at the next one that was still there."""
        if target in places:return places[target]
        later=[a for a in places if a>target];return places[min(later)] if later else count
    for i,n in enumerate(actions):
        k=n['kind'];following=i+1
        if k=='entry_flag':blocks[i]=([],{'kind':'if_flag','flag':n['flag'],'is_set':True},(('then',count),('otherwise',following)),None);continue
        if k=='entry_facing':blocks[i]=([],{'kind':'if_facing','direction':n['direction'],'is_set':False},(('then',count),('otherwise',following)),None);continue
        if k=='source_continue':blocks[i]=([],None,(),place(n['target']));continue
        if k=='source_dialogue':blocks[i]=([{'kind':'text','text':n['text']}],None,(),following);continue
        if k!='preserved':blocks[i]=(renamed([n],terrain),None,(),following);continue
        row=rows[n['source']];raw=row.raw
        if 'edit' in n:
            from .event_editing import replacement
            raw=replacement(p,index(p).segments[n['source']],n['edit'])
        ways=[t for e,t in row.edges if e not in CALLS and e not in ('next','jump')];jump=next((t for e,t in row.edges if e=='jump'),None)
        if raw[0]==0:blocks[i]=([],None,(),None)
        elif raw[0] in (0x1c,0x22):blocks[i]=([{'kind':'command','source':row.address}],None,(),None)
        elif jump is not None:blocks[i]=([],None,(),place(jump))
        elif len(ways)==2:blocks[i]=([],condition(row,raw),(('then',place(ways[0])),('otherwise',following)),None)
        elif ways:blocks[i]=([],{'kind':'switch','source':row.address},cases(row,[*map(place,ways[:-1]),following]),None)
        elif raw[:2] in COND_CALLS:
            blocks[i]=([],call_condition(row,raw),(('then',(i,'call')),('otherwise',following)),None)
            blocks[i,'call']=([{'kind':'call_event','target':call_of(row)}],None,(),following)
        else:blocks[i]=(steps_of(p,p.base_rom,row,raw),None,(),following)
    blocks[count]=([],None,(),None);return blocks
