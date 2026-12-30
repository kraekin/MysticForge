"""Shortcuts taken for speed give the same answers as the long way."""
import pytest

from ffmq_editor import events
from ffmq_editor.event_editing import event_rom
from ffmq_editor.layout_storage import ORIGINAL_SIZES
from ffmq_editor.project import Project
from ffmq_editor.rom import encode_map, pc, places

RECORDS = [('metatile_graphics', 3), ('metatile_attributes', 15), ('properties', 7), ('terrain_graphic', 40), ('treasure', 5), ('encounter', 9),
           ('formation', 12), ('world_node', 1), ('world_gate', 56), ('world_action', 0x16), ('monster_stat', 80), ('destination', pc(0x05F4A0)+9), ('destination', pc(0x05F89C)+4)]


@pytest.mark.parametrize('part', range(4))
def test_stored_layout_sizes(base_rom, part):
    assert len(ORIGINAL_SIZES) == len(base_rom.layouts) == 44
    for i in range(part, 44, 4):
        layout = base_rom.layouts[i]
        assert len(encode_map(layout.cells)) == ORIGINAL_SIZES[i] <= layout.end-layout.start


@pytest.mark.parametrize('kind,resource', RECORDS)
def test_whole_record_equals_its_bytes(base_rom, kind, resource):
    project = Project(base_rom)
    size = len(project.fixed(kind, resource))
    for index in (0, size-1):
        project.set((kind, resource, index), project.get((kind, resource, index)) ^ 1)
        assert project.fixed(kind, resource) == bytes(project.get((kind, resource, i)) for i in range(size))
    with pytest.raises(ValueError):
        project.get((kind, resource, size))


def test_text_dictionary_follows_the_rom_bytes(project):
    before = events.fragments(project.rom)
    assert events.fragments(project.rom) is before
    copy = event_rom(project)
    changed = type(project.rom).__new__(type(project.rom))
    changed.__dict__.update(copy.__dict__)
    data = bytearray(copy.data)
    data[copy.find(0x03BA86)] += 1
    changed.data = bytes(data)
    assert events.fragments(changed)[0][1] == before[0][1]+1
    assert events.fragments(project.rom) is before


@pytest.mark.parametrize('expanded', [False, True])
def test_opening_does_not_compress_untouched_layouts(make_window, monkeypatch, expanded):
    from ffmq_editor import expansion, layout_storage
    window = make_window(16, expanded)
    done = []
    real = layout_storage.compressed
    for module in (layout_storage, expansion):
        monkeypatch.setattr(module, 'compressed', lambda cells: done.append(cells) or real(cells))
    window.update_storage_budget()
    assert not done
    window.commit_changes({('layout', window.project.layout_id(16), 5): (window.project.get(('layout', window.project.layout_id(16), 5)), 77)}, 'paint')
    window.update_storage_budget()
    assert done and len({bytes(cells) for cells in done}) == 1   # only the painted one


@pytest.mark.parametrize('pattern', [b'\xbf\x35\x87\x0b', b'\xff\xff', b'\x00\x00\x00', b'never in this ROM'])
def test_searching_the_rom(base_rom, pattern):
    data = base_rom.data[:0x80000]
    assert places(data, pattern) == [i for i in range(len(data)) if data.startswith(pattern, i)]


def test_a_compressed_map_comes_back_the_same():
    from random import Random
    from ffmq_editor.rom import decode_map
    chance = Random(5)
    for kinds in (1, 2, 5, 256):
        for size in (1, 2, 3, 17, 18, 40, 400):
            cells = bytes(chance.randrange(kinds) for _ in range(size))
            packed = encode_map(cells)
            assert decode_map(packed, 0, size).cells == cells


def test_scripts_are_read_again_when_the_rom_bytes_change(project):
    from copy import copy
    rom = project.rom
    entry = events.world_entry(rom, 0)
    first = events.decode(rom, entry, follow_calls=False)
    assert events.decode(rom, entry, follow_calls=False) == first
    first.clear()   # A list of its own: changing it changes nothing else.
    before = events.decode(rom, entry, follow_calls=False)
    assert before
    changed = copy(rom)
    data = bytearray(rom.data)
    data[pc(entry)] = 0
    changed.data = bytes(data)
    assert [row.raw for row in events.decode(changed, entry, follow_calls=False)] == [b'\0']
    assert events.decode(rom, entry, follow_calls=False) == before


def test_squares_that_start_events_are_all_found(expanded):
    from ffmq_editor.connections import Connections
    from ffmq_editor.event_names import triggers
    for flags in (set(), {1, 2, 4, 0x13}, set(range(1, 60))):
        expanded.flags = flags
        connections = Connections(expanded.rom)
        connections.project = expanded
        slow = {}
        for area in expanded.rom.areas:
            if area.layout_id == 0:
                continue
            state = expanded.state(area.id)
            raw = expanded.fixed('properties', expanded.tileset(area.id))
            kinds = {(i, 1): raw[i*2+1] for i in range(128)}
            for destination, source in state.remaps:
                kinds[destination, 1] = kinds[source, 1]
            for way in connections.for_area(area.id, state, kinds):
                if way.action == 8 and way.source is not None and way.value < 80:
                    slow.setdefault(way.value, []).append((area.id, way.x, way.y))
        found = {value: [place for place in places if place[0]] for value, places in triggers(expanded).items()}
        assert {value: places for value, places in found.items() if places} == slow != {}


def test_painting_keeps_the_list_of_events(expanded):
    from ffmq_editor.event_names import listing
    first = listing(expanded)
    layout = expanded.layout_id(16)
    expanded.set(('layout', layout, 5), expanded.get(('layout', layout, 5)) ^ 1)
    assert listing(expanded) is first
    record = expanded.object_key(16, 0, 1)
    expanded.set(record, (expanded.get(record)+1) % 100)
    assert listing(expanded) is not first


def test_painting_leaves_the_database_window_alone(make_window, monkeypatch):
    from ffmq_editor.database_editor import open_database
    window = make_window(16)
    open_database(window)
    loaded = []
    real = window.database_window.load_record
    monkeypatch.setattr(window.database_window, 'load_record', lambda index: loaded.append(index) or real(index))
    key = 'layout', window.project.layout_id(16), 5
    window.commit_changes({key: (window.project.get(key), 77)}, 'paint')
    assert not loaded
    key = 'monster_stat', window.database_window.current_index, 0
    window.commit_changes({key: (window.project.get(key), 1)}, 'edit')
    assert loaded
    window.stack.undo()
    assert len(loaded) == 2


def test_a_special_space_in_a_name_is_kept():
    from ffmq_editor.database import Field, encode_name, name
    field = Field('Name', 'monster_name', 0, 8, text=True)
    old = bytearray(encode_name('Red Cap', 8))
    old[3] = 6
    assert name(bytes(old)) == 'Red Cap'
    assert field.encode(bytes(old), 'Red Cap') == bytes(old)
    assert field.encode(bytes(old), 'Red Hat')[3] == 6
    assert field.encode(bytes(old), 'Redcap')[3] != 6
