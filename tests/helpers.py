"""Small ROM-aware lookups shared by the tests."""
from collections import Counter

from ffmq_editor.project import Project


def properties(project, area):
    return project.fixed('properties', project.tileset(area))


def floor_tile(project, area):
    props = properties(project, area)
    return next(i for i in range(128) if props[i*2] & 7 == 0 and props[i*2+1] == 0)


def door_tile(project, area):
    props = properties(project, area)
    return next(i for i in range(128) if props[i*2+1] == 0x80)


def paint_tiles(project, area):
    """Plain tiles that do not appear on the map yet, so every painted cell shows."""
    props = properties(project, area)
    cells = project.resource('layout', project.layout_id(area))
    present = {c & 127 for c in cells}
    return [i for i in range(1, 128) if props[i*2+1] == 0 and i not in present]


def cells(window, area=None):
    return window.project.resource('layout', window.project.layout_id(window.area_id if area is None else area))


def changed(window, before):
    rom = window.rom
    width = rom.attributes[rom.areas[window.area_id].attributes_id].width
    return {(i % width, i//width) for i, (a, b) in enumerate(zip(before, cells(window))) if a != b}


def npcs(project):
    """(area, index) of every NPC whose record belongs to one map setup only."""
    objects = {a.id: project.objects(a.id) for a in project.rom.areas}
    uses = Counter(project.object_key(area, i, 1) for area, found in objects.items() for i in range(len(found)))
    for area, found in objects.items():
        for index, obj in enumerate(found):
            if (obj[5] >> 3) & 3 == 0 and obj[1] and uses[project.object_key(area, index, 1)] == 1:
                yield area, index


def add_npc(project, area_id, ident=None, x=5, y=5):
    """Append an NPC with an interaction ID that nobody else on the map uses."""
    area = project.rom.areas[area_id]
    objects = project.objects(area_id)
    source = next(o for a in project.rom.areas[1:] for o in a.objects if (o[5] >> 3) & 3 == 0 and o[1])
    used = {o[1] for o in objects}
    raw = bytearray(source)
    raw[1] = next(i for i in range(1, 124) if i not in used) if ident is None else ident
    raw[2], raw[3] = (raw[2] & 192) | y, (raw[3] & 192) | x
    for byte, value in enumerate(raw):
        project.set(project.object_key(area_id, len(objects), byte), value)
    project.set(('object_count', area.offset, 0), len(objects)+1)
    return len(objects)


def roundtrip(project, folder):
    """Save, open again, and return the opened copy."""
    path = folder/'roundtrip.ffmq.json'
    project.save(path)
    opened = Project.load(project.base_rom, path)
    opened.validate_expansion()
    return opened


def same(a, b):
    """Two projects hold the same work."""
    ignore = {'preview'}
    return {k: v for k, v in a.document().items() if k not in ignore} == {k: v for k, v in b.document().items() if k not in ignore}
