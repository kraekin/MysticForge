"""How the game builds its battle enemies: tiles, poses and colours, all read from the ROM.

Every enemy has a 5-byte record at $098460: art address (3 bytes) and two palette
numbers. $02D8BF gives the shape of each enemy and $02D96C the size of its shape's
masks. A pose has one bit per 8x8 cell at $0A8000 (this cell has a tile; tiles are
stored in that order) and one at $0A830C. With a tile the second bit picks the
enemy's second palette, without one it empties the cell. A cell with neither bit
keeps what the pose before it showed. See $02D597 and $02D80B.
"""
from dataclasses import dataclass
import numpy as np
from .render import color_rgb
from .rom import pc

ENEMIES=81;TILE=24
RECORDS,SHAPES,SIZES,MASKS,SECOND,PALETTES=map(pc,(0x098460,0x02D8BF,0x02D96C,0x0A8000,0x0A830C,0x098000))
GRIDS={5:(6,6),8:(8,8),13:(10,10),35:(28,10)} # mask bytes: columns, rows

@dataclass(frozen=True)
class Pose:
    cells: dict # cell: (tile offset, palette number), as the player sees the pose
    own: frozenset # tile offsets stored for this pose; the others belong to earlier poses

@dataclass(frozen=True)
class Enemy:
    id: int
    columns: int
    rows: int
    poses: tuple
    tiles: dict # tile offset: palette number, in stored order

def _word(data,at):return int.from_bytes(data[at:at+2],'little')

def read(data,enemy):
    shape=data[SHAPES+enemy];record=data[RECORDS+enemy*5:RECORDS+enemy*5+5]
    first,_,base,size,count=next(r for r in ([_word(data,SIZES+i*10+j*2) for j in range(5)] for i in range(4)) if shape<r[1])
    at=pc(int.from_bytes(record[:3],'little'));columns,rows=GRIDS[size];cells={};tiles={};poses=[]
    for number in range(count):
        mask=base+((shape-first)*count+number)*size;own=set()
        # The last enemy changes its second palette with its form ($02D89B).
        palettes=record[3:5] if record[4]!=0xFF else (40,41+min(number,2))
        for cell in range(columns*rows):
            tile,second=(data[start+mask+cell//8]>>7-cell%8&1 for start in (MASKS,SECOND))
            if tile:cells[cell]=(at,second);own.add(at);tiles[at]=palettes[second];at+=TILE
            elif second:cells.pop(cell,None)
        poses.append(Pose({c:(t,palettes[s]) for c,(t,s) in cells.items()},frozenset(own)))
    return Enemy(enemy,columns,rows,tuple(poses),tiles)

def colors(data,number):
    """The 8 colours of a battle palette. The first one is see-through."""
    return [color_rgb(_word(data,PALETTES+number*16+i*2)) for i in range(8)]

def indices(data,cells,columns,rows):
    """Picture of the cells: colour 0-7, plus 8 times the palette number."""
    picture=np.zeros((rows,columns,8,8),dtype=np.uint16)
    if cells:
        at=np.array([t for t,_ in cells.values()]);where=np.array(list(cells))
        raw=np.frombuffer(bytes(data),np.uint8)[at[:,None]+np.arange(TILE)]
        bits=[np.unpackbits(part[:,:,None],axis=2).astype(np.uint16) for part in (raw[:,0:16:2],raw[:,1:16:2],raw[:,16:])]
        pixels=bits[0]|bits[1]<<1|bits[2]<<2
        picture[where//columns,where%columns]=np.where(pixels,pixels+8*np.array([p for _,p in cells.values()])[:,None,None],0)
    return picture.transpose(0,2,1,3).reshape(rows*8,columns*8)

def picture(data,cells,columns,rows):
    """RGBA of the cells in the colours of the game."""
    table=np.zeros((512,4),np.uint8)
    for number in {p for _,p in cells.values()}:table[number*8+1:number*8+8]=[(*c,255) for c in colors(data,number)[1:]]
    return table[indices(data,cells,columns,rows)]
