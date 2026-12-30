"""The two supported games, USA 1.0 and USA 1.1 (Rev 1).

Both hold the same maps, objects, graphics and tables. 1.1 has a few small code
changes, so what follows them in four of the banks sits a little earlier or later.
Every address in this program is written as it is in USA 1.0. Rom.at() gives the
address of the same thing in the loaded ROM, and Rom.code() the bytes expected
there, because code and scripts contain addresses too.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Release:
    name:str
    sha256:str
    moves:tuple=()   # (first, last, distance) of each 1.0 address range that moved

    def at(self,address):
        for first,last,distance in self.moves:
            if first<=address<=last:return address+distance
        return address

    def code(self,address,original):
        """Original 1.0 bytes, with the addresses inside them moved as well."""
        raw=bytearray.fromhex(original) if isinstance(original,str) else bytearray(original)
        for offset,bank in ADDRESSES.get(address,()):
            if offset+2>len(raw):break   # A shorter piece of the same code.
            word=self.at(bank<<16|int.from_bytes(raw[offset:offset+2],'little'))&0xffff
            raw[offset:offset+2]=word.to_bytes(2,'little')
        return bytes(raw)

USA_10=Release('USA 1.0','6151389f33ce2e53db3cd99592440c0020f5f4668f581ce3bd615bc92077f255')
USA_11=Release('USA 1.1','f71817f55febd32fd1dce617a326a77b6b062dd0d4058ecd289f64af1b7a1d05',(
    (0x00bdfc,0x00be8d,-29),(0x00be96,0x00d3c1,-32),(0x00d3c5,0x00ffbf,-5),
    (0x01817a,0x01fffe,1),
    (0x0299ae,0x02bbeb,20),
    (0x03adba,0x03ffff,-81)))
RELEASES=(USA_10,USA_11)

def release_of(sha256):return next((r for r in RELEASES if r.sha256==sha256),None)

# The verified byte sequences that contain addresses of moved code or data:
# 1.0 address of the sequence -> (offset of the word in it, bank it points into).
ADDRESSES={
    0x009a6a:((1,3),),
    0x009b8a:((13,3),),
    0x009b96:((1,3),),
    0x00b355:((26,1),),
    0x00dad1:((25,0),(36,0),(44,0),(48,0),(95,0),(166,0)),
    0x01b4d1:(*((i,1) for i in range(9,36,2)),(53,1),(64,1),(81,1),(88,1),(101,1)),
    0x01bb95:((5,1),(45,1),(62,1),(65,1),(85,1)),
    0x01bbcf:((4,1),(7,1)),
    0x01bbf3:tuple((i,1) for i in range(11,24,2)),
    0x01c02f:((51,1),(54,1)),
    0x01c0dc:((25,1),),
    0x0285e9:((5,2),),
    0x03c179:((3,3),),
    0x03cdcc:((4,3),),
    0x03cedc:((2,3),),
}
