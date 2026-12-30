"""Walks two scripts side by side through every branch and compares what they do."""
from ffmq_editor.events import decode, fragments
from ffmq_editor.rom import pc, read


class Walker:
    def __init__(self, rom):
        self.rom = rom
        self.pieces = fragments(rom)

    def at(self, address, tail=()):
        """(what happens, [where it goes on]) at a place, one letter or action at a time."""
        while True:
            if tail:
                return tail[0], [(address, tail[1:])]
            row = decode(self.rom, address, limit=1, follow_calls=False, follow_redirects=False)[0]
            raw, after = row.raw, address+len(row.raw)
            if not raw:
                raise AssertionError(f'unreadable at {address:06X}')
            op = raw[0]
            if op == 0:
                return 'end', []
            if op in (0x1c, 0x22):
                return ('tail', op), []
            if op == 4:
                address = after
                continue
            if op == 0x0a:
                address = address & 0xff0000 | int.from_bytes(raw[1:], 'little')
                continue
            if raw[:2] == b'\x05\x02':
                address = int.from_bytes(raw[2:], 'little')
                continue
            call = next((t for k, t in row.edges if k == 'call'), None)
            test = {0x12: b'\x2e', 0x13: b'\x05\x0b', 0x7c: b'\x0b', 0x7d: b'\x05\x09',
                    0xfe: b'\x05\xfc', 0xff: b'\x05\xfd'}.get(raw[1]) if op == 5 else None
            if test:   # A conditional call is the same as a branch around a call.
                return test+raw[2:3], [(after, (('call', call),)), (after, ())]
            tail = self.expand(address, raw)
            if tail is None:
                ways = [t for k, t in row.edges if k not in ('call', 'fragment', 'bounded')]
                size = raw[2]*2 if raw[:2] == b'\x05\xdb' else 2
                branch = any(k not in ('call', 'fragment', 'bounded', 'next', 'jump') for k, _ in row.edges)
                return raw[:-size] if branch else (raw, call), [(t, ()) for t in (ways if branch else [after])]
            address = after

    def expand(self, address, raw, bank=None):
        op = raw[0]
        if op >= 0x80:
            return tuple(bytes([b]) for b in raw)
        if 0x30 <= op < 0x7f:
            at, size = self.pieces[op-0x30]
            result, i = [], 0
            while i < size:
                row = decode(self.rom, at+i, limit=1, follow_calls=False, extent=size-i, follow_redirects=False)[0]
                part = self.expand(at+i, row.raw)
                result.extend([row.raw] if part is None else part)
                i += len(row.raw)
            return tuple(result)
        if op == 2:
            return (b'\x01', b'\x01')
        if op in (0x2a, 0x2c):
            return tuple((raw[i], raw[i+1]) if raw[i+1] < 0x80 else ('call', 0x030000 | raw[i+1] << 8 | raw[i])
                         for i in range(1, 3 if op == 0x2c else len(raw)-2, 2))
        if op == 8:
            return (('call', address & 0xff0000 | int.from_bytes(raw[1:], 'little')),)
        if op == 7:
            return (('call', int.from_bytes(raw[1:], 'little')),)
        return None


def compare(rom_a, a, rom_b, b):
    """Raise AssertionError at the first difference. Returns how many places were compared."""
    one, two = Walker(rom_a), Walker(rom_b)
    todo, seen = [((a, ()), (b, ()))], set()
    while todo:
        pair = todo.pop()
        if pair in seen or pair[0] == pair[1] and rom_a is rom_b:
            continue
        seen.add(pair)
        (what, ways), (other, others) = one.at(*pair[0]), two.at(*pair[1])
        assert what == other and len(ways) == len(others), f'{pair[0][0]:06X}: {what} became {other}'
        todo.extend(zip(ways, others))
    return len(seen)
