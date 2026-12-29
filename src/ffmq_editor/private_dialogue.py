"""Expanded, bank-contained custom NPC interactions; original scripts stay in place.

An object stores one byte of interaction ID. Only the lookup at $00:9B8A turns it
into a script, and only while the talking map is current ($0E91), so a custom ID
belongs to one map: the same number can mean another conversation elsewhere.
Records are keyed by npc_key(area, ID).
"""
from .rom import pc,FormatError
from .layout_storage import cpu_address

START=0xfc000
TABLE=START        # 128 words: where each map's list starts in LISTS, 0 for none
HOOK=START+0x100
LISTS=START+0x180  # per map: ID byte and long pointer for each event, then 0
DATA=START+0x400
END=0x100000
ORIGINAL=bytes.fromhex('e220a9038519c230a5200aaabf36d603851760')

def compile_text(text):
    from .event_editing import atomize,atom_bytes
    if not isinstance(text,str) or not text.strip() or len(text)>8192:
        raise FormatError('Enter between 1 and 8,192 characters of dialogue.')
    # Use only the shared encoder's explicit text atoms, never dictionary calls.
    # Name opcodes select bank $03 explicitly; $05 $18 uses bank-$00 RAM.
    return b''.join(atom_bytes(atom) for atom in atomize(text))+b'\x00'

def runtime_ids(p):
    cached=getattr(p.base_rom,'_private_dialogue_reserved',None)
    if cached is None:
        import re
        from .event_editing import index
        from .event_context import interaction_note
        cached=set()
        for row in index(p).rows.values():
            note=interaction_note(row.raw,None)
            cached.update(int(v,16) for v in re.findall(r'reference (?:to )?\$([0-9A-F]{2})',(note or '')+' '+row.description))
        p.base_rom._private_dialogue_reserved=cached
    return cached

def npc_key(area,ident):return area*256+ident
def split_key(key):return key//256,key%256
def key_label(key):return 'NPC ${1:02X} on area ${0:02X}'.format(*split_key(key))

def is_npc(obj):return (obj[5]>>3)&3==0

def record_for(p,area,obj):
    """The custom event this object runs, or None."""
    return p.private_dialogues.get(npc_key(area,obj[1])) if is_npc(obj) else None

def owners(p,key):
    area,ident=split_key(key)
    return [i for i,o in enumerate(p.objects(area)) if o[1]==ident and is_npc(o)] if area<len(p.rom.areas) else []

def reserved_ids(p):
    """IDs that original NPCs or scripts use on any map."""
    cached=getattr(p.base_rom,'_reserved_npc_ids',None)
    if cached is None:cached=p.base_rom._reserved_npc_ids=frozenset(o[1] for a in p.base_rom.areas for o in a.objects if is_npc(o))|runtime_ids(p)
    return cached

def map_ids(p,area):
    """IDs in use on one map, also by chests, encounters and hidden objects."""
    used={o[1] for o in p.objects(area)}
    if area<108:used|={o[1] for o in p.base_rom.areas[area].objects}
    return used|{o[1] for o in p.sprite_sets.get(area,{}).get('presets',[])}

def convert_shared(p,records):
    """Project files before version 16 had one list of IDs for all maps."""
    for ident,record in records.items():
        for area in p.rom.areas:
            if any(o[1]==ident and is_npc(o) for o in p.objects(area.id)):p.private_dialogues[npc_key(area.id,ident)]=record

def list_space(p,keys):
    """Free bytes left in LISTS."""
    return DATA-LISTS-1-len(keys)*4-len({k//256 for k in keys})

def assign(p,area,index,text):
    return assign_record(p,area,index,{"text":text})

def assign_record(p,area,index,record):
    if not p.expanded:raise FormatError('Custom NPC dialogue requires 1 MiB expanded export.')
    objects=p.objects(area)
    if not 0<=index<len(objects):raise FormatError('Select an NPC first.')
    obj=objects[index]
    if not is_npc(obj):raise FormatError('Choose an NPC interaction, not a chest or encounter.')
    key=p.object_key(area,index,1)
    shared=[(a.id,i) for a in p.rom.areas for i in range(len(p.objects(a.id))) if p.object_key(a.id,i,1)==key]
    if len(shared)!=1:raise FormatError('This object record is shared by map setups. An independent object-list copy is needed before changing just this NPC.')
    from .custom_events import record_bytes
    record_bytes(p,record,cpu_address(DATA))
    from .custom_events import validate_speaker_maps
    validate_speaker_maps(record,[area])
    current=obj[1]
    if record_for(p,area,obj) is not None and owners(p,npc_key(area,current))==[index]:ident=current
    else:
        used=reserved_ids(p)|map_ids(p,area)
        ident=next((i for i in range(124,256) if i not in used),None)
        if ident is None:raise FormatError('This map has no free interaction ID for another custom NPC.')
    prospective={k:r for k,r in p.private_dialogues.items() if owners(p,k)};prospective[npc_key(area,ident)]=record
    if list_space(p,prospective)<0:raise FormatError('The list of custom NPCs is full.')
    if sum(len(record_bytes(p,r,cpu_address(DATA))) for r in prospective.values())>END-DATA:raise FormatError('Custom NPC dialogue storage is full.')
    from copy import deepcopy
    p.private_dialogues=deepcopy(prospective);p.set(key,ident)
    return ident

def restorable(p,area,index):
    """An added NPC never had another interaction to go back to."""
    return p.object_key(area,index,1)[0]=='object'

def restore_original(p,area,index):
    objects=p.objects(area)
    if not 0<=index<len(objects) or record_for(p,area,objects[index]) is None:raise FormatError('This NPC has no custom event.')
    if not restorable(p,area,index):raise FormatError('This NPC was added, so it has no original interaction.')
    npc=npc_key(area,objects[index][1]);key=p.object_key(area,index,1);p.set(key,p.original(key))
    if not owners(p,npc):p.private_dialogues.pop(npc)

def validate(p):
    records=p.private_dialogues
    if not isinstance(records,dict):raise FormatError('Invalid independent dialogue table.')
    if not records:return
    if not p.expanded:raise FormatError('Custom NPC dialogue needs expanded export.')
    used=0;live=[]
    for key,r in records.items():
        if type(key) is not int or key<0 or not isinstance(r,dict):raise FormatError('Invalid independent dialogue record.')
        area,ident=split_key(key)
        if area>=len(p.rom.areas) or ident<124 or ident in reserved_ids(p) or area<108 and any(o[1]==ident for o in p.base_rom.areas[area].objects):
            raise FormatError('Invalid independent dialogue record or reserved interaction ID.')
        if not owners(p,key):continue   # Its NPC was removed. Not exported; Undo can bring it back.
        from .custom_events import record_bytes,validate_speaker_maps
        used+=len(record_bytes(p,r,cpu_address(DATA)));live.append(key)
        validate_speaker_maps(r,[area])
    if used>END-DATA:raise FormatError('Custom NPC dialogue storage is full.')
    if list_space(p,live)<0:raise FormatError('The list of custom NPCs is full.')
    if not p.base_rom.has(0x009b8a,ORIGINAL):raise FormatError('NPC dispatcher does not match the original ROM.')

def plan(p):
    validate(p);cursor=DATA;entries={};writes=[]
    for key,r in sorted(p.private_dialogues.items()):
        if not owners(p,key):continue
        from .custom_events import record_bytes
        raw=record_bytes(p,r,cpu_address(cursor));entries[key]=cpu_address(cursor)
        writes.append((cursor,raw,'Custom event of '+key_label(key)));cursor+=len(raw)
    from .event_tree import writes as original_writes
    writes.extend(original_writes(p,cursor))
    return entries,writes

def writes(p):
    if not p.private_dialogues and not p.rebuilt_events:return []
    from .expanded_content import Code
    entries,result=plan(p)
    if not entries:return result
    table=bytearray(256);lists=bytearray(1)
    for area in sorted({k//256 for k in entries}):
        table[area*2:area*2+2]=len(lists).to_bytes(2,'little')
        for key,address in entries.items():
            if key//256==area:lists+=bytes((key%256,))+address.to_bytes(3,'little')
        lists.append(0)
    def at(offset):return cpu_address(offset).to_bytes(3,'little').hex()
    # Run original pointer setup first. Preserve X=2*ID, return A=pointer,
    # M/X=16, and replace DP $17..$19 only if this map lists the ID.
    c=Code();c.emit(p.base_rom.code(0x009b8a,ORIGINAL)[:-1].hex());c.emit('da af910e00 29ff00 0a aa bf'+at(TABLE));c.branch(0xf0,'original');c.emit('aa e220')
    c.label('next');c.emit('bf'+at(LISTS));c.branch(0xf0,'original');c.emit('c520');c.branch(0xf0,'found');c.emit('e8e8e8e8');c.branch(0x80,'next')
    c.label('found');c.emit('bf'+at(LISTS+3)+'8519 c220 bf'+at(LISTS+1)+'8517');c.branch(0x80,'done')
    c.label('original');c.emit('c220 a517');c.label('done');c.emit('fa6b')
    result.extend([(TABLE,bytes(table),'Custom NPC map table'),(LISTS,bytes(lists),'Custom NPC lists'),(HOOK,c.done(),'Independent NPC pointer hook'),
        (pc(0x009b8a),b'\x22'+cpu_address(HOOK).to_bytes(3,'little')+b'\x60'+b'\xea'*(len(ORIGINAL)-5),'NPC pointer dispatch')])
    return result
