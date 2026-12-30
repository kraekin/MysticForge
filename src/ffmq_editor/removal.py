"""Deleting content that was added to the original game.

Every function changes the project directly and raises FormatError, naming the
user, if something else still needs the item. Call them through
expanded_content_editor.delete, which rolls back a refusal and records Undo.
"""
from collections import Counter

from .rom import FormatError,pc
from .expanded_content import KINDS,coordinate_id,destination_id

ALIASED=(0,4)   # transition actions that read destinations 217 and up from the new records

def drop_edits(p,test):p.edits={key:value for key,value in p.edits.items() if not test(*key)}

def door_tiles(p,area):
    """Tiles that act as an entrance on this map, also after a story tile replacement."""
    props=p.fixed('properties',p.tileset(area));door={i for i in range(128) if props[i*2+1]&0xe0==0x80}
    return door|{a for a,b in p.state(area).remaps if b in door}

def coordinate_records(p,area):
    """(record, x, y) of every entrance coordinate the game can find from this map."""
    records=[]
    if area<108:
        data=p.base_rom.data;at=pc(0x05f9f8)+int.from_bytes(data[pc(0x05f920)+area*2:pc(0x05f920)+area*2+2],'little')
        # Like the game: keep going into the records of later maps, up to the end mark.
        while not data[at+1]&128:
            if at in p.rom.coordinate_offsets:records.append(at)
            at+=3
    records+=[coordinate_id(i) for i,e in p.content['entrances'].items() if e['area']==area]
    return [(r,*p.fixed('coordinate',r)[:2]) for r in records]

def working_entrances(p,areas):
    result={}
    for area in areas:
        attrs=p.rom.attributes[p.rom.areas[area].attributes_id];cells=p.resource('layout',p.layout_id(area));doors=door_tiles(p,area)
        result.update({(area,r):(x,y) for r,x,y in coordinate_records(p,area) if x<attrs.width and y<attrs.height and cells[y*attrs.width+x]&127 in doors})
    return result

def refuse_lost_entrances(p,areas,before):
    after=working_entrances(p,areas)
    lost=list(dict.fromkeys(f'({x}, {y}) on {p.rom.areas[a].name}' for (a,r),(x,y) in before.items() if (a,r) not in after))
    if lost:raise FormatError('These entrances would lose their door tile: '+', '.join(lost)+'. Move them back or delete them first.')

def events_with(p,test,ignore=None):
    """Names of the project's own and changed events that have such a step. ignore: a map whose people do not count."""
    from .custom_events import walk
    from .event_names import first_words,person
    from .private_dialogue import owners,split_key
    result=[]
    for key,record in p.private_dialogues.items():
        area=split_key(key)[0];who=owners(p,key)
        if area!=ignore and who and any(map(test,walk(record.get('actions',[])))):result.append(f'the event of {person(p,area,who[0])} on {p.rom.areas[area].name}')
    for entry,record in p.rebuilt_events.items():
        if any(map(test,walk(record['actions']))):result.append(f'the event “{first_words(p,record["actions"],40) or f"{entry:06X}"}”')
    return result

def slot_users(p,slot,ignore=(),without=None):
    """Names of entrances, overworld places and scripts that use a new destination."""
    value=217+slot;result=[]
    for (kind,resource,index),v in p.edits.items():
        if kind=='coordinate' and index==2 and v==value and resource not in ignore:
            x,y=p.fixed('coordinate',resource)[:2]
            from .connections import Connections
            area=p.content['entrances'][(resource-coordinate_id(0))//3]['area'] if resource>=coordinate_id(0) else next((a for a,found in enumerate(Connections(p.base_rom).records) if any(source==resource for _,source in found.values())),None)
            result.append(f'the entrance at ({x}, {y})'+(f' on {p.rom.areas[area].name}' if area is not None else ''))
    from .world_expansion import node_label
    for n in (*range(22,56),*p.world['nodes']):
        got,action=p.fixed('world_action',n)
        if got==value and action in ALIASED:result.append('the overworld place '+node_label(p,n))
    if any(b'\x2c'+bytes((value,action)) in bytes.fromhex(e['bytes']) for e in p.event_edits.values() for action in ALIASED):result.append('an edited event')
    return result+events_with(p,lambda n:n['kind']=='go_to' and n['command'] in ALIASED and n['value']==value,without)

def refuse_users(what,users):
    if users:raise FormatError(f'{what} is still used by '+', '.join(dict.fromkeys(users))+'. Change or delete that first.')

def remove_entrance(p,i):
    if i not in p.content['entrances']:raise FormatError('Only added entrances can be deleted. An original one can be moved or sent somewhere else.')
    refuse_users('This entrance’s destination',slot_users(p,i,{coordinate_id(i)}))
    area=p.content['entrances'][i]['area'];x,y=p.fixed('coordinate',coordinate_id(i))[:2]
    p.content['entrances'].pop(i)
    drop_edits(p,lambda kind,r,_:(kind,r) in (('coordinate',coordinate_id(i)),('destination',destination_id(i))))
    # Take the door tile away too, unless another entrance needs it.
    layout=p.layout_id(area);sharing=p.shared_areas(layout)
    if any((x,y)==(rx,ry) for a in sharing for _,rx,ry in coordinate_records(p,a)):return
    attrs=p.rom.attributes[p.rom.areas[area].attributes_id];cells=p.resource('layout',layout);at=y*attrs.width+x;doors=door_tiles(p,area)
    if cells[at]&127 not in doors:return
    replacement=p.layout_original(layout)[at]
    if replacement&127 in doors:
        props=p.fixed('properties',p.tileset(area))
        plain=lambda cell:cell&127 not in doors and not props[(cell&127)*2]&7 and props[(cell&127)*2+1]&0xe0!=0x80
        near=[cells[b*attrs.width+a] for b in range(max(0,y-1),min(attrs.height,y+2)) for a in range(max(0,x-1),min(attrs.width,x+2))]
        choices=next((c for c in ([v for v in near if plain(v)],[v for v in cells if plain(v)],[v for v in cells if v&127 not in doors]) if c),None)
        if choices is None:raise FormatError('This map has no other tile to put in place of the door.')
        replacement=Counter(choices).most_common(1)[0][0]
    p.set(('layout',layout,at),replacement)

def reachable(p,without=None):
    """Overworld places that routes lead to, starting from the original ones."""
    from .world_expansion import routes,route_data
    seen=set(range(1,57));links={}
    for r in routes(p):links.setdefault(r.node,set()).add(route_data(p,r)[0])
    queue=list(seen)
    while queue:
        for n in links.get(queue.pop(),()):
            if n and n!=without and n not in seen:seen.add(n);queue.append(n)
    return seen

def remove_place(p,n):
    from .world_expansion import routes,route_data,node_label
    if n not in p.world['nodes']:raise FormatError('Only added overworld places can be deleted.')
    cut=[m for m in sorted(reachable(p)-reachable(p,n)) if m!=n]
    if cut:raise FormatError('Without this place no route would lead to '+', '.join(node_label(p,m) for m in cut)+'. Delete that or give it another route first.')
    for r in routes(p):
        if r.node==n or route_data(p,r)[0]!=n:continue
        if r.node<=56 and p.fixed('world_route',r.offset)[0]:
            from .world import DIRECTIONS
            raise FormatError(f'The original route {DIRECTIONS[r.direction].lower()} from {node_label(p,r.node)} was changed to lead here. Give it another destination first.')
        p.world['routes'].pop(r.node*4+r.direction,None)
        if r.node<=56:p.edits.pop(('world_gate',r.node,r.direction),None)
        else:p.set(('world_gate',r.node,r.direction),0)
    for d in range(4):p.world['routes'].pop(n*4+d,None)
    p.world.get('names',{}).pop(n,None);p.world['nodes'].pop(n)
    drop_edits(p,lambda kind,r,_:kind in ('world_node','world_gate','world_action') and r==n)

def map_users(p,i):
    from .connections import Connections
    own={k for k,e in p.content['entrances'].items() if e['area']==i};ignore={coordinate_id(k) for k in own};result=[]
    # Its own entrances go with it, but others may borrow their destinations.
    for slot in (p.newmaps[i]['entry'],*own):result+=slot_users(p,slot,ignore,i)
    result+=events_with(p,lambda n:i in (n.get('actor_area'),n.get('speaker_area')),i)
    for k,e in p.content['entrances'].items():
        if k not in own and p.fixed('destination',destination_id(k))[0]==i:
            x,y=p.fixed('coordinate',coordinate_id(k))[:2];result.append(f'the entrance at ({x}, {y}) on {p.rom.areas[e["area"]].name}')
    for base,count,size in dict.fromkeys(Connections.TABLES.values()):
        for k in range(count):
            r=pc(base)+k*size
            if p.edits.get(('destination',r,size-3))==i:result.append(f'original destination ${k:02X}')
    return result

def remove_map(p,i):
    """Later new maps move down one ID, because the game needs them consecutive."""
    from .new_maps import sync_catalog
    from .private_dialogue import npc_key,split_key
    if i not in p.newmaps:raise FormatError('Only added maps can be deleted.')
    refuse_users('This map',map_users(p,i))
    own={k for k,e in p.content['entrances'].items() if e['area']==i};sets={k for k,c in p.content['sets'].items() if c['area']==i}
    layout=p.newmaps[i]['layout'];slots={destination_id(k) for k in own}|{destination_id(p.newmaps[i]['entry'])};marks={coordinate_id(k) for k in own}
    offset=lambda area:p.rom.areas[area].offset
    moved={offset(j):offset(j-1) for j in p.newmaps if j>i};gone=offset(i)
    drop_edits(p,lambda kind,r,_:kind=='layout' and r==layout or kind in KINDS and r in sets or kind=='destination' and r in slots or kind=='coordinate' and r in marks or kind in ('extra_object','object_count') and r==gone)
    p.layout_copies.pop(layout);p.map_sizes.pop(layout,None)
    for k in own:p.content['entrances'].pop(k)
    for k in sets:p.content['sets'].pop(k)
    down=lambda area:area-1 if area>i else area
    def shift(table):return {down(k):v for k,v in table.items() if k!=i}
    p.newmaps,p.layout_bindings,p.sprite_sets,p.setup_labels=map(shift,(p.newmaps,p.layout_bindings,p.sprite_sets,p.setup_labels))
    def rename(node):
        if isinstance(node,list):return [rename(n) for n in node]
        if isinstance(node,dict):return {k:down(v) if k in ('actor_area','speaker_area') else rename(v) for k,v in node.items()}
        return node
    p.private_dialogues={npc_key(down(split_key(k)[0]),split_key(k)[1]):rename(r) for k,r in p.private_dialogues.items() if split_key(k)[0]!=i}
    p.rebuilt_events={k:rename(r) for k,r in p.rebuilt_events.items()}
    for c in (*p.content['sets'].values(),*p.content['entrances'].values()):c['area']=down(c['area'])
    for c in p.content['entrances'].values():c['target']=bytes((down(c['target'][0]),))+c['target'][1:]
    from .connections import Connections
    # Which byte of a destination names the map. Four-byte records start with another.
    wide={pc(base)+k*size for base,count,size in Connections.TABLES.values() if size==4 for k in range(count)}
    edits={}
    for (kind,r,index),value in p.edits.items():
        if kind in ('extra_object','object_count'):r=moved.get(r,r)
        if kind=='destination' and index==(1 if r in wide else 0):value=down(value)
        edits[kind,r,index]=value
    p.edits=edits
    if p.area_id>=i:p.area_id=down(p.area_id) if p.area_id>i else 0
    sync_catalog(p)

def share_terrain(p,area):
    """Forget a map's separate terrain and use the original layout again."""
    if area not in p.layout_bindings:raise FormatError('This map already uses the shared terrain.')
    if area in p.newmaps:raise FormatError('An added map always has its own terrain.')
    from .new_maps import sync_catalog
    resource=p.layout_bindings[area];areas=p.shared_areas(resource);before=working_entrances(p,areas)
    if resource in p.map_sizes:
        from .map_geometry import blockers
        original=p.base_rom.attributes[p.base_rom.areas[area].attributes_id];problems=blockers(p,area,original.width,original.height)
        if problems:raise FormatError('The map goes back to its original size.\n'+'\n'.join(problems))
    p.layout_copies.pop(resource);p.map_sizes.pop(resource,None)
    p.layout_bindings={a:r for a,r in p.layout_bindings.items() if r!=resource}
    drop_edits(p,lambda kind,r,_:kind=='layout' and r==resource);sync_catalog(p)
    refuse_lost_entrances(p,areas,before)

def share_metatiles(p,area):
    """Forget a map's separate metatile set and use the original set again."""
    resource=p.tileset(area)
    if resource not in p.content['sets']:raise FormatError('This map already uses the shared tiles.')
    before=working_entrances(p,(area,))
    p.content['sets'].pop(resource);drop_edits(p,lambda kind,r,_:kind in KINDS and r==resource)
    refuse_lost_entrances(p,(area,),before)
