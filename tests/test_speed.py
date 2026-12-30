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
