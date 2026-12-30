"""Just enough of the SNES processor to run the short routines the editor writes.

An instruction that is not listed raises KeyError instead of being guessed.
"""


class CPU:
    def __init__(self, rom):
        self.rom, self.ram = rom, {}
        self.a, self.x, self.y, self.p, self.sp, self.db = 0x1242, 0x12, 0x345, 0x20, 0x1FFF, 1

    def read(self, address, size=1):
        value = 0
        for i in range(size):
            bank, low = address+i >> 16, address+i & 0xFFFF
            byte = self.rom[bank*0x8000+low-0x8000] if low >= 0x8000 else self.ram.get(low, 0)
            value |= byte << 8*i
        return value

    def write(self, address, value, size=1):
        for i in range(size):
            assert (address+i & 0xFFFF) < 0x2000
            self.ram[address+i & 0xFFFF] = value >> 8*i & 255

    def flags(self, value, size):
        self.p = self.p & ~0x82 | (0x80 if value >> 8*size-1 & 1 else 0) | (0 if value else 2)

    def load(self, value, size):
        self.a = value if size == 2 else self.a & 0xFF00 | value
        self.flags(value, size)

    def push(self, value, size):
        self.sp -= size
        self.write(self.sp+1, value, size)

    def pull(self, size):
        self.sp += size
        return self.read(self.sp-size+1, size)

    def run(self, pc, limit=5000, stop=None):
        """Run from pc to the matching RTL, or to the address in stop."""
        for _ in range(limit):
            if pc == stop: return
            op, m, x = self.read(pc), 1 if self.p & 0x20 else 2, 1 if self.p & 0x10 else 2
            size = {0xA9: m, 0x29: m, 0xC9: m, 0xBF: 3, 0xAF: 3, 0x5C: 3, 0xAD: 2, 0xBD: 2, 0xBC: 2, 0x8D: 2, 0x9C: 2, 0xCC: 2, 0xCD: 2}.get(
                op, 0 if op in (0x0A, 0xAA, 0xDA, 0xFA, 0xE8, 0x6B, 0x08, 0x28, 0x38, 0x48, 0x68, 0x5A, 0x7A, 0x8B, 0xAB, 0x98) else 1)
            arg = self.read(pc+1, size)
            pc += 1+size
            if op == 0x6B: return
            elif op == 0xE2: self.p |= arg
            elif op == 0xC2: self.p &= ~arg
            elif op == 0xA9: self.load(arg, m)
            elif op == 0x29: self.load(self.a & arg & (1 << 8*m)-1, m)
            elif op == 0xA5: self.load(self.read(arg, m), m)
            elif op == 0xAF: self.load(self.read(arg, m), m)
            elif op == 0xA7: self.load(self.read(self.read(arg, 3), m), m)
            elif op == 0xE6: value = self.read(arg, m)+1 & (1 << 8*m)-1; self.write(arg, value, m); self.flags(value, m)
            elif op == 0xBF: self.load(self.read(arg+self.x, m), m)
            elif op == 0x85: self.write(arg, self.a, m)
            elif op == 0x0A: self.load(self.a << 1 & (1 << 8*m)-1, m)
            elif op == 0xAA: self.x = self.a & (1 << 8*x)-1; self.flags(self.x, x)
            elif op == 0xE8: self.x = self.x+1 & (1 << 8*x)-1; self.flags(self.x, x)
            elif op == 0xC5: self.flags((self.a & (1 << 8*m)-1)-self.read(arg, m) & (1 << 8*m)-1, m)
            elif op == 0xDA: self.sp -= x; self.write(self.sp+1, self.x, x)
            elif op == 0xFA: self.x = self.read(self.sp+1, x); self.sp += x; self.flags(self.x, x)
            elif op == 0x5C: pc = arg
            elif op == 0x38: self.p |= 1
            elif op == 0x08: self.push(self.p, 1)
            elif op == 0x28: self.p = self.pull(1)
            elif op == 0x48: self.push(self.a & (1 << 8*m)-1, m)
            elif op == 0x68: self.load(self.pull(m), m)
            elif op == 0x5A: self.push(self.y, x)
            elif op == 0x7A: self.y = self.pull(x); self.flags(self.y, x)
            elif op == 0x8B: self.push(self.db, 1)
            elif op == 0xAB: self.db = self.pull(1); self.flags(self.db, 1)
            elif op == 0x98: self.load(self.y & (1 << 8*m)-1, m)
            elif op == 0xAD: self.load(self.read(self.db << 16 | arg, m), m)
            elif op == 0xBD: self.load(self.read((self.db << 16 | arg)+self.x, m), m)
            elif op == 0xBC: self.y = self.read((self.db << 16 | arg)+self.x, x); self.flags(self.y, x)
            elif op == 0x8D: self.write(self.db << 16 | arg, self.a, m)
            elif op == 0x9C: self.write(self.db << 16 | arg, 0, m)
            elif op in (0xC9, 0xCD): self.flags((self.a & (1 << 8*m)-1)-(arg if op == 0xC9 else self.read(self.db << 16 | arg, m)) & (1 << 8*m)-1, m)
            elif op == 0xCC: self.flags(self.y-self.read(self.db << 16 | arg, x) & (1 << 8*x)-1, x)
            elif op in (0xF0, 0xD0, 0x80, 0x10):
                if op == 0x80 or op == 0x10 and not self.p & 0x80 or op != 0x10 and (op == 0xF0) == bool(self.p & 2): pc += arg-256 if arg & 128 else arg
            else: raise KeyError(f'instruction ${op:02X} at ${pc-1-size:06X}')
        raise AssertionError('routine did not return')
