"""Steps of an event, what each may contain, and the script they become. No arbitrary bytecode input."""
from .rom import FormatError

# Tracks and sounds the editor offers. See event_names for where the game uses them.
MUSIC_IDS=tuple(range(0x1b))
SOUND_IDS=(0x00,0x04,0x05,0x06,0x07,0x08,0x0a,0x0b,0x0c,0x12,0x13,0x14,0x15,0x16,0x17,0x18,0x19,0x1b,0x1e,0x20,0x25,0x27,0x28,0x2a,0x2b,0x2c,0x2d,0x30,0x3b,0x3c,0x3f,0x40,0x53,0x55,0x83,0x9f,0xa9,0xf5)

# kind -> (required fields, optional fields). Lists of steps are named in branches().
KINDS={
 'say':({'text'},{'speaker','speaker_area','speaker_object'}),'choice':({'text','yes','no'},set()),'call_text':({'npc'},set()),
 'set_flag':({'flag'},set()),'clear_flag':({'flag'},set()),'if_flag':({'flag','then','otherwise'},{'is_set'}),
 'if_item':({'item','then','otherwise'},{'is_set'}),'if_facing':({'direction','then','otherwise'},{'is_set'}),
 'give_item':({'item','quantity','received','full'},set()),'reward':({'item','style'},set()),
 'recovery':({'clear_status'},set()),'battle':({'encounter','setting'},set()),'companion':({'id'},set()),
 'face_player':({'direction'},set()),'hero_pose':({'pose'},set()),'walk_player':({'direction','tiles'},{'backwards'}),
 'walk_object':({'direction','tiles','actor_area','actor_object'},set()),'turn_object':({'direction','actor_area','actor_object'},set()),
 'walk_slot':({'slot','direction','tiles'},{'backwards'}),'turn_slot':({'slot','direction'},set()),'show_slot':({'slot','shown'},set()),
 'music':({'id'},set()),'sound':({'id'},set()),'screen':({'effect'},set()),'screen_native':({'effect'},set()),
 'wait':({'frames'},set()),'go_to':({'command','value'},set()),'field':({'value','command'},set()),
 'call_event':({'target'},set()),'continue_event':({'target'},set()),'end':(set(),set()),
 'marker':({'id'},set()),'continue_at':({'id'},set()),
}
# Steps that only exist in changed original events: they continue its message box, or keep one of its commands.
SOURCE_KINDS={'text':({'text'},{'box','ref'}),'command':({'source'},set()),'if_command':({'source','then','otherwise'},set())}
CONDITION=(('then','Then'),('otherwise','Otherwise'))
BRANCHES={'if_flag':CONDITION,'if_item':CONDITION,'if_facing':CONDITION,'if_command':CONDITION,
 'choice':(('yes','Yes'),('no','No, or cancel')),
 'give_item':(('received','It fits'),('full','No room for it'))}

def branches(node):
 """(field, title) of the lists of steps inside a step."""
 if node['kind']=='switch':return tuple((k,'Otherwise' if k=='otherwise' else f'Case {int(k[4:])+1}') for k in node if k=='otherwise' or k.startswith('case'))
 return BRANCHES.get(node['kind'],())

GUARDS={
 0x00a03c:'f8a116a2',
 0x00a1f8:'2020a2e220ae1b108e1810ad1d108d1a10ae9b108e9810ad9d108d9a106020f8a19c21109ca11060ae16108e1410ae96108e9410a903001c2f101caf1060',
 0x00a06e:'a9a60e852e60',
 0x00a581:'20a1b180e8',
 0x00b1a1:'0ba717e61729ff00d42e2b225a97002b1a3a60',
 0x00dad1:'e220ce6601a59ec910902ac914901cc9dd9022f00badb010200adb8db0108015ad3010200adb8d3010800a226ada00200adb9d9f0eee660160c963900b9c6601a9801c6501a963606d6601c964900ce96349ff6d66018d6601a96360a59e226ada00c963009006a9ff00859e60a59e08c230da5ae230c910903cc9149026c9209040c92f904ac9dd9068d00cad3010c963b077ee30108072adb010c963b06beeb0108066a8226ada00c963b05d989d9e0efe9f0e80540bf4a60e2b224e97002b8048e9130bf438102b224e97002b803a48c926f03b38e9200bf432102b224e97002b688d3110a000201191a9040cd400801848e92e0bf435102b224e97002b68a000201191a9040cd400c2307afa286048a9021cb210',
 0x00da6a:'08e230c9fff020c9ddb025a200dd9e0ef019e8e8e008d0f5a9ffa200dd9e0ef006e8e8e008d0f5a9008013bd9f0e800ed007ad3010a2928005adb010a212286b',
 0x038dac:'29020f6001054a5f01057e1104000c0300010d010000000fb400054fb30012610110c40005a0c000d98d10c2001263010f5f01057f0550610105456301126301296a30176a051db6000208618e05e3100700055a8000050900278e05fd4b188e100700055a0080050900338e100700055a000c057d004f8e0af98d051eb60002083f8e0f020000051eb60002083f8e053bff000524b600ba00020cb800001702174b00',
 0x01b4d1:'adee1929ff000aaa7cdcb4f6b41ab51bb524b524b524b531b531b531b51ab51ab5f6b41ab5a01000ad0019aa8a38e902008d001920cf828a186902008d001920cf8288d0e78e00196060a90a008d2b194c02d6e220c21020d882ce1001d0f860e220c21020d882ad1001c90ff005ee100180f160',
 0x01ba91:'a9080f8d010508e220c210adee19291f8d00052860adee1929ff00da08e220c210a20f888e06058d050528fa60',

 0x00a168:'a717e61729ff00e220854fc230a90300a231a84c1ca7a717e61729ff00e220854fc230a90300a295a84c1ca7',
 0x00a874:'a717e617e617aaaf67337ea8a717e61729ff003a8b547e00ab98c9d93590034c1f9d8f67337e60',
 0x00a89b:'a717e617e617a8a717e61729ff004849ffff386f67337e8f67337eaa683a54007e60',
 0x00b355:'a717e617e617c900809007aaa903004c1ca7d417d4188dee19224bb2',
 0x01c0dc:'e220c2109c2919a9108d9319adee1929f04a4a4a4a8d8b0e20cc9460',

 0x00a563:'a717e61729ff0022769700d0a98025',
 0x00aea2:'a717e61729ff002260970060',
 0x00aec7:'a717e61729ff00226b970060',
 0x00a519:'a717851760',
 0x00a708:'a717e617e617aaa717e61729ff008004',
 0x00a29b:'a717e61729ff0022a096003ad0f960',
 0x009b9d:'31a803578403',
}

def verify(p):
 for at,h in GUARDS.items():
  if not p.base_rom.has(at,h):raise FormatError(f'Custom event handler guard failed at ${at:06X}.')

def text_calls(p):
 """Only original NPC routines consisting entirely of text plus return."""
 cached=getattr(p.base_rom,'_custom_text_calls',None)
 if cached is not None:return cached
 from .events import npc_entry,decode
 from .event_editing import tokens
 result={}
 for ident in range(124):
  entry=npc_entry(p.base_rom,ident)
  if entry is None:continue
  rows=decode(p.base_rom,entry,limit=8192,follow_calls=False)
  cursor=entry
  for row in rows:
   if not row.complete or row.address!=cursor:break
   cursor+=len(row.raw)
  else:
   if rows and rows[-1].raw==b'\x00':
    text=tokens(p.base_rom,b''.join(r.raw for r in rows[:-1]))
    if text:result[ident]=(entry,text)
 p.base_rom._custom_text_calls=result;return result

def speaker_reference(p,area,index):
 if type(area) is not int or not 0<=area<len(p.rom.areas) or type(index) is not int:raise FormatError('Invalid speaker map or object.')
 objects=p.objects(area)
 if not 0<=index<len(objects):raise FormatError('The speaker object no longer exists.')
 obj=objects[index];ident=obj[1]
 if (obj[5]>>3)&3 or ident==0:raise FormatError('Choose an NPC speaker with a nonzero interaction ID.')
 if sum(o[1]==ident for o in objects)!=1:raise FormatError('This speaker shares an interaction ID with another object; its speech position would be ambiguous.')
 return ident


def walk(actions):
 """Every step, also those inside others."""
 for node in actions:
  yield node
  for key,_ in branches(node):yield from walk(node[key])

def validate_speaker_maps(record,areas):
 """Call after record compilation, which validates the tree shape."""
 for node in walk(record.get('actions',[])):
  if node['kind'] in ('walk_object','turn_object') and any(area!=node['actor_area'] for area in areas):raise FormatError('The person who moves is on a different map setup.')
  if node['kind']=='say' and node.get('speaker')=='object' and any(area!=node['speaker_area'] for area in areas):raise FormatError('The person who speaks is on a different map setup. Choose someone on this map.')

MOST_STEPS,DEEPEST=2048,40

def compile_actions(p,actions,address,*,source=None,box=False):
 """The script of these steps. source: the commands of the original event they come from, if any."""
 from .private_dialogue import compile_text
 from .event_editing import encode_text
 if type(address) is not int or address>>16!=0x1f or not 0xc400<=address&65535<=0xffff:raise FormatError('Custom event address is outside its allocated bank.')
 # The first byte keeps the game from opening a message box by itself. With box, it should.
 verify(p);raw=bytearray(b'' if box else b'\x04');count=0;markers={};jumps=[]
 def native(at):return b'\x09'+p.base_rom.at(at).to_bytes(3,'little')
 def emit(data):raw.extend(data)
 def pointer():
  value=(address&65535)+len(raw)
  if value>65535:raise FormatError('This event is too long for the space that is left.')
  return value.to_bytes(2,'little')
 def field(node,key,lo,hi):
  v=node[key]
  if type(v) is not int or not lo<=v<=hi:raise FormatError(f'Invalid {key} value.')
  return v
 def yes_no(node,key,default=None):
  v=node.get(key,default)
  if type(v) is not bool:raise FormatError(f'Invalid {key} value.')
  return v
 def original(node):
  row=(source or {}).get(node['source']) if type(node['source']) is int else None
  if row is None:raise FormatError('An original command is not part of this event.')
  return row
 def called(node):
  from .event_tree import shared_calls,entries
  target=node['target']
  if type(target) is not int or target not in shared_calls(p)|(entries(p) if node['kind']=='continue_event' else frozenset()):raise FormatError('Choose one of the shared events of the game.')
  return target.to_bytes(3,'little')
 def split(test,first,second,depth):
  """test ends before its jump address. It jumps to the steps in first."""
  emit(test);at=len(raw);emit(b'\x00\x00');body(second,depth+1)
  if not first:raw[at:at+2]=pointer();return
  emit(b'\x0a');end=len(raw);emit(b'\x00\x00')
  raw[at:at+2]=pointer();body(first,depth+1);raw[end:end+2]=pointer()
 def body(nodes,depth):
  nonlocal count
  if not isinstance(nodes,list) or depth>DEEPEST:raise FormatError(f'Steps can be nested up to {DEEPEST} levels deep.')
  for n in nodes:
   count+=1
   if count>MOST_STEPS or not isinstance(n,dict):raise FormatError(f'An event can have up to {MOST_STEPS} steps.')
   kind=n.get('kind');allowed=KINDS.get(kind) or source is not None and SOURCE_KINDS.get(kind) or None
   if kind=='switch' and source is not None:allowed=({'source',*(k for k,_ in branches(n))},set())
   if not allowed or not allowed[0]|{'kind'}<=set(n) or set(n)-(allowed[0]|allowed[1]|{'kind'}):raise FormatError('Unsupported custom event action or fields.')
   if kind=='say':
    mode=n.get('speaker','npc')
    if mode not in ('npc','hero','object'):raise FormatError('Invalid dialogue speaker.')
    if mode!='object' and ('speaker_area' in n or 'speaker_object' in n):raise FormatError('Unexpected speaker object fields.')
    if mode=='object' and not {'speaker_area','speaker_object'}<=set(n):raise FormatError('Choose a speaker object.')
    if mode=='npc':emit(bytes.fromhex('0731a803'))
    else:
     # Preserve both bytes: window helpers copy $4F..$50 into their actor reference.
     emit(bytes.fromhex('051d4f0002'))
     ident=0 if mode=='hero' else speaker_reference(p,n['speaker_area'],n['speaker_object'])
     emit(bytes((0x1b if mode=='hero' else 0x1a,ident)))
    emit(compile_text(n['text'])[:-1]+bytes.fromhex('07578403'))
    if mode!='npc':emit(bytes.fromhex('051e4f0002'))
   elif kind=='text':
    if ('box' in n)!=('ref' in n) or not isinstance(n['text'],str):raise FormatError('Invalid message.')
    if 'ref' in n:emit(bytes((0x1a+field(n,'box',0,1),field(n,'ref',0,255))))
    emit(encode_text(p.base_rom,n['text']))
   elif kind=='choice':
    # Original band NPC $03EB2E: alternate window, two rows, $038DAC menu.
    # Close/restore on BOTH paths before user actions (including early returns).
    emit(bytes.fromhex('0731a803')+compile_text(n['text'])[:-1])
    emit(bytes.fromhex('051d4f00021b00070ea803'))
    emit(compile_text('   Yes\n   No')[:-1])
    emit(bytes.fromhex('0d5f010102174b07ac8d03'))
    emit(bytes.fromhex('0b00'));yes_at=len(raw);emit(b'\x00\x00')
    cleanup=bytes.fromhex('07578403051e4f0002')
    emit(cleanup);body(n['no'],depth+1);emit(b'\x0a');end_at=len(raw);emit(b'\x00\x00')
    raw[yes_at:yes_at+2]=pointer();emit(cleanup);body(n['yes'],depth+1);raw[end_at:end_at+2]=pointer()
   elif kind=='give_item':
    item=field(n,'item',0,63);quantity=field(n,'quantity',1,99)
    if item not in range(0x10,0x14) and quantity!=1:raise FormatError('Only potions, seeds and refreshers support quantities greater than one.')
    # Native $00DB2D checks 99 then grants the first item. $00DAD1 adds
    # the remainder, clamping consumables at 99. No chest collection flags.
    emit(bytes((0x0d,0x65,1,0,quantity,5,0x3b,item)))
    emit(native(0x00db2d)+bytes.fromhex('0bff'));full_at=len(raw);emit(b'\x00\x00')
    emit(native(0x00dad1));body(n['received'],depth+1)
    emit(b'\x0a');end_at=len(raw);emit(b'\x00\x00')
    raw[full_at:full_at+2]=pointer();body(n['full'],depth+1);raw[end_at:end_at+2]=pointer()
   elif kind=='reward':emit(bytes((0x0d,0x5f,1,field(n,'item',0,63),field(n,'style',0,255)))+bytes.fromhex('078a8703'))
   elif kind in ('music','sound'):
    ident=field(n,'id',0,255)
    if ident not in (MUSIC_IDS if kind=='music' else SOUND_IDS):raise FormatError('Choose music or a sound that the game has.')
    emit(bytes((0x2c,ident,0x26 if kind=='music' else 0x27)))
   elif kind=='screen':
    if n['effect']=='shake':emit(bytes.fromhex('2c0020'))
    elif n['effect']=='fade':
     # Start at full brightness: native fade-out decrements before testing.
     # A single paired action cannot strand subsequent dialogue in darkness.
     emit(bytes.fromhex('0c10010f2c032005e11e2c0620'))
    else:raise FormatError('Choose screen shake or fade out and back in.')
   elif kind=='screen_native':
    if n['effect'] not in (0,3,6):raise FormatError('Unsupported screen effect.')
    emit(bytes((0x2c,n['effect'],0x20)))
   elif kind in ('walk_player','walk_object','turn_object','walk_slot','turn_slot'):
    from .scene_commands import movement
    emit(movement(p,n))
   elif kind=='show_slot':emit(bytes((0x2c,(3 if yes_no(n,'shown') else 4)<<4|field(n,'slot',0,15),0x46)))
   elif kind=='face_player':emit(bytes((0x2c,field(n,'direction',0,3)<<4,0x54)))
   elif kind=='hero_pose':emit(bytes((0x2c,field(n,'pose',4,15)<<4,0x54)))
   elif kind=='go_to':
    if n['command'] not in (0,1,2,4,5,6):raise FormatError('Choose where to go.')
    emit(bytes((0x2c,field(n,'value',0,255),n['command'])))
   elif kind=='field':
    from .event_tree import native_pairs
    if (n['value'],n['command']) not in native_pairs(p):raise FormatError('The game does not use this command.')
    emit(bytes((0x2c,n['value'],n['command'])))
   elif kind=='recovery':emit(bytes((5,0xe8 if yes_no(n,'clear_status') else 0xe7)))
   elif kind=='battle':emit(bytes((5,0xe4,field(n,'encounter',0,255),field(n,'setting',0,255))))
   elif kind=='companion':emit(bytes((5,0xe6,field(n,'id',0,255))))
   elif kind=='end':emit(b'\x00')
   elif kind=='marker':
    if type(n['id']) is not int or n['id'] in markers:raise FormatError('Two markers have the same number.')
    markers[n['id']]=pointer()
   elif kind=='continue_at':emit(b'\x0a');jumps.append((len(raw),n['id']));emit(b'\x00\x00')
   elif kind in ('set_flag','clear_flag'):emit(bytes((0x23 if kind=='set_flag' else 0x2b,field(n,'flag',0,255))))
   elif kind=='wait':emit(bytes((5,0xe1,field(n,'frames',1,255))))
   elif kind=='call_text':
    ident=field(n,'npc',0,123);target=text_calls(p).get(ident)
    if target is None:raise FormatError('Only conversations that are nothing but text can be repeated here.')
    emit(bytes.fromhex('0731a803')+b'\x07'+target[0].to_bytes(3,'little')+bytes.fromhex('07578403'))
   elif kind=='call_event':emit(b'\x07'+called(n))
   elif kind=='continue_event':emit(b'\x05\x02'+called(n))
   elif kind=='command':
    row=original(n)
    # Calls in the same bank would go somewhere else from here.
    if row.raw[0]==8 or row.raw[0]==5 and any(k=='call' for k,_ in row.edges):raise FormatError('Unsupported original command.')
    emit(row.raw)
   elif kind=='switch':
    row=original(n);keys=[k for k in n if k.startswith('case')];size=len(keys)*2
    if row.raw[:2]!=b'\x05\xdb' or row.raw[2]!=len(keys):raise FormatError('Invalid list of cases.')
    emit(row.raw[:3]);table=len(raw);emit(bytes(size));body(n.get('otherwise',[]),depth+1);ends=[]
    for i,key in enumerate(keys):
     emit(b'\x0a');ends.append(len(raw));emit(b'\x00\x00');raw[table+i*2:table+i*2+2]=pointer();body(n[key],depth+1)
    for at in ends:raw[at:at+2]=pointer()
   else:
    # Conditions. Each jumps when it is true, or when it is false if the command only knows that.
    then,otherwise=n['then'],n['otherwise']
    if kind=='if_command':
     row=original(n);raw_test=row.raw[:-2]
     from .event_tree import COND_CALLS
     if raw_test[:2] in COND_CALLS:raw_test=COND_CALLS[raw_test[:2]]+raw_test[2:]   # The call is now a step.
     elif not any(k not in ('next','jump','call','fragment','bounded') for k,_ in row.edges):raise FormatError('This original command is not a condition.')
     split(raw_test,then,otherwise,depth);continue
    is_set=yes_no(n,'is_set',True)
    if kind=='if_flag':test=bytes((0x2e,field(n,'flag',0,255))) if is_set else bytes((5,0x0b,field(n,'flag',0,255)))
    elif kind=='if_item':test=bytes((0x2f,5,0x0c if is_set else 0x0d,field(n,'item',0,15)))
    else:test=bytes.fromhex('0f8b0e')+(b'\x0b' if is_set else b'\x05\x09')+bytes((field(n,'direction',0,3),))
    split(test,then,otherwise,depth)
 body(actions,0);emit(b'\x00')
 for at,ident in jumps:
  if ident not in markers:raise FormatError('A step continues at a marker that is not there any more. Delete or change that step first.')
  raw[at:at+2]=markers[ident]
 if (address&65535)+len(raw)>0x10000:raise FormatError('This event is too long for the space that is left.')
 return bytes(raw)

def record_bytes(p,record,address):
 from .private_dialogue import compile_text
 if not isinstance(record,dict):raise FormatError('Invalid custom NPC event.')
 if set(record)=={'text'}:return compile_text(record['text'])
 if set(record)=={'actions'}:return compile_actions(p,record['actions'],address)
 if set(record)=={'actions','source'}:   # A separate copy of an original event, with some of its commands.
  from .event_tree import scan,opens_box,entries
  if record['source'] not in entries(p):raise FormatError('Invalid original event.')
  return compile_actions(p,record['actions'],address,source=scan(p.base_rom,record['source']),box=opens_box(p,record['source']))
 raise FormatError('Invalid custom NPC event fields.')
