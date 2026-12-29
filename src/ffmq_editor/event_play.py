"""Where everyone is during an event: walks through the steps without running the game."""
from dataclasses import dataclass,field
from .custom_events import branches
from . import event_tree as T

STEP=((0,-1),(1,0),(0,1),(-1,0))

@dataclass
class State:
    area:int|None=None
    hero:tuple|None=None                    # x, y, direction
    people:dict=field(default_factory=dict) # object index -> (x, y, direction, visible)
    flags:frozenset=frozenset()
    box:bool=False                          # A message box is open.
    speaker:object=None                     # 'hero' or an object index
    text:str=''
    def copy(self):return State(self.area,self.hero,dict(self.people),self.flags,self.box,self.speaker,self.text)

def enter(p,state,area,hero):
    state.area=area;state.hero=hero;state.box=False;state.text='';state.speaker=None
    state.people={i:(o[3]&63,o[2]&63,o[3]>>6,o[0] in state.flags) for i,o in enumerate(p.objects(area))} if area is not None else {}

def start(p,key,area,index=None,spot=None):
    """How an event begins. The hero is assumed to stand in front of the person, or on the square that starts it."""
    state=State(flags=frozenset(p.flags));enter(p,state,area,None)
    if index is not None and index in state.people:
        x,y,_,_=state.people[index];attrs=p.rom.attributes[p.rom.areas[area].attributes_id]
        state.people[index]=(x,y,2,True)
        state.hero=(x,y+1,0) if y+1<attrs.height else (x,y-1,2);state.speaker=index
        state.box=key[0]=='event' and T.opens_box(p,key[1])
    elif spot is not None and spot[0]==area:state.hero=(spot[1],spot[2],0)
    return state

def apply(p,state,node,places,depth=0):
    """The state after one step, branches aside."""
    k=node['kind'];move=lambda at,n:(at[0]+STEP[n['direction']][0]*n['tiles'],at[1]+STEP[n['direction']][1]*n['tiles'],(n['direction']+2)%4 if n.get('backwards') else n['direction'])
    if k in ('say','choice'):state.box=False;state.speaker={'hero':'hero','object':node.get('speaker_object')}.get(node.get('speaker','npc'),state.speaker);state.text=node['text']
    elif k=='text':
        if 'ref' in node:
            state.speaker='hero' if node['ref']==0 else next((i for i,o in enumerate(p.objects(state.area)) if o[1]==node['ref'] and (o[5]>>3)&3==0),None) if state.area is not None else None
        state.box=True;state.text=node['text']
    elif k=='walk_player' and state.hero:state.hero=move(state.hero,node)
    elif k=='face_player' and state.hero:state.hero=(*state.hero[:2],node['direction'])
    elif k in ('walk_slot','walk_object','turn_slot','turn_object','show_slot'):
        slot=node.get('slot',node.get('actor_object'));at=state.people.get(slot)
        if at:state.people[slot]=(*at[:3],node['shown']) if k=='show_slot' else (*(move(at,node) if k.startswith('walk') else (*at[:2],node['direction'])),at[3])
    elif k=='set_flag':state.flags|={node['flag']}
    elif k=='clear_flag':state.flags-={node['flag']}
    elif k=='go_to':
        found=places(node['command'],node['value'])
        if found:enter(p,state,found[0],found[1:4])
    elif k=='reward':state.box=False
    elif k in ('call_event','continue_event'):
        if node['target']==p.base_rom.at(0x038457):state.box=False;state.text=''
        elif depth<4:
            try:inner=T.read(p,node['target'])
            except ValueError:inner=[]
            run(p,inner,state,places,depth=depth+1)

def chosen(p,state,node,depth):
    """The way a condition is assumed to go."""
    keys=[k for k,_ in branches(node)]
    if node['kind']=='if_flag':return 'then' if (node['flag'] in state.flags)==node.get('is_set',True) else 'otherwise'
    if node['kind']=='if_facing' and state.hero:return 'then' if (state.hero[2]==node['direction'])==node.get('is_set',True) else 'otherwise'
    if node['kind']=='if_item':return 'otherwise' if node.get('is_set',True) else 'then'
    if node['kind']=='if_command':return 'otherwise'
    return keys[0]

ENDS=('end','continue_at','continue_event')

def run(p,actions,state,places,focus=(),path=(),states=None,route=None,depth=0,on=True):
    """Go through the steps. states: path -> (before, after); route: the steps that are played, in order.

    The way to the step in focus is taken. False if the event ends here."""
    for i,node in enumerate(actions):
        here=path+(i,);before=state.copy();keys=branches(node);apply(p,state,node,places,depth)
        if states is not None:states[here]=(before,state.copy())
        if route is not None and on:route.append(here)
        if keys:
            wanted=focus[len(here)] if focus[:len(here)]==here and len(focus)>len(here) else None
            choice=wanted or chosen(p,state,node,depth);ends=lambda k:any(n['kind'] in ENDS for n in node[k][-1:])
            # What comes after a condition is only reached by a way that does not end.
            if wanted is None and i+1<len(actions) and ends(choice):choice=next((k for k,_ in keys if not ends(k)),choice)
            after=None
            for key,_ in keys:
                if states is None and key!=choice:continue
                branch=state.copy();going=run(p,node[key],branch,places,focus,here+(key,),states,route,depth,on and key==choice)
                if key==choice:after=(branch,going)
            branch,going=after;vars(state).update(vars(branch))
            if not going and wanted is None and i+1>=len(actions):return False
        elif node['kind'] in ENDS:
            if focus[:len(path)]==path and len(focus)>len(path) and focus[len(path)]>i:continue   # Something after it was chosen.
            for j in range(i+1,len(actions)):   # Reached from a marker only.
                run(p,actions[j:j+1],state.copy(),places,(),path,None,None,depth,False)
                if states is not None:_rest(p,actions,j,state,places,path,states,depth)
                break
            return False
    return True

def _rest(p,actions,start,state,places,path,states,depth):
    state=state.copy()
    for j in range(start,len(actions)):
        inner={};run(p,[actions[j]],state,places,(),(),inner,None,depth,False)
        states.update({path+(j,)+k[1:]:v for k,v in inner.items()})
