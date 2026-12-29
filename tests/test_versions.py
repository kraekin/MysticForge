"""USA 1.0 and USA 1.1 hold the same game, with code and scripts moved a little.

The other tests run once per version. These compare the two with each other.
"""
import json
from dataclasses import replace

import numpy as np
import pytest

from cpu import CPU
from ffmq_editor import custom_events, expanded_content as content, rom_fixes, scene_commands, scene_registry, story_scenes, versions
from ffmq_editor.connections import Connections
from ffmq_editor.event_editing import index, tokens
from ffmq_editor.project import Project, project_release
from ffmq_editor.rom import FormatError
from ffmq_editor.sprites import Sprites
from helpers import door_tile, floor_tile, npcs, roundtrip, same


def test_maps_and_tables_are_the_same(usa_10, usa_11):
    for name in ('areas', 'attributes', 'layouts', 'routes', 'area_actions', 'initial_flags', 'coordinate_offsets', 'object_capacities'):
        assert getattr(usa_10, name) == getattr(usa_11, name), name
    # One map change is drawn at another row. The editor reads that from the ROM.
    changes = [(a, b) for a, b in zip(usa_10.changes, usa_11.changes) if a != b]
    assert [(a.id, a.y, b.y) for a, b in changes] == [(0x3A, 19, 58)]
    assert replace(changes[0][0], y=58) == changes[0][1]
    # Graphics, tilesets, palettes, battle and name tables.
    for start, end in ((0x020000, 0x030000), (0x038000, 0x058000)):
        assert usa_10.data[start:end] == usa_11.data[start:end]


def test_every_event_is_at_its_moved_address(usa_10, usa_11):
    old, new = index(Project(usa_10)), index(Project(usa_11))
    assert {usa_11.at(a) for a in old.rows} == set(new.rows) and len(new.rows) > 10000
    assert {usa_11.at(a) for a in old.segments} == set(new.segments) and len(new.segments) > 1000
    for address, a in old.segments.items():
        b = new.segments[usa_11.at(address)]
        assert (a.kind, len(a.raw)) == (b.kind, len(b.raw))
        if a.kind == 'text':
            assert tokens(usa_10, a.raw) == tokens(usa_11, b.raw)
    for address, row in old.rows.items():
        moved = {(label, usa_11.at(target)) for label, target in row.edges}
        assert moved == set(new.rows[usa_11.at(address)].edges), hex(address)


def test_checked_code_differs_only_in_the_listed_addresses(usa_10, usa_11):
    long = {**custom_events.GUARDS, **scene_commands.GUARDS}
    for address, words in versions.ADDRESSES.items():
        size = len(bytes.fromhex(long[address])) if address in long else words[-1][0]+2
        start = usa_10.find(address)
        original = usa_10.data[start:start+size]
        assert usa_10.has(address, original) and usa_11.has(address, original), hex(address)
        assert not all(usa_11.data[usa_11.find(address)+i] == original[i] for i in range(size)), hex(address)


def test_sprites_look_the_same(usa_10, usa_11):
    drawn = 0
    pair = [(rom, Sprites(rom)) for rom in (usa_10, usa_11)]
    for area in usa_10.areas:
        size = usa_10.attributes[area.attributes_id]
        images = []
        for rom, sprites in pair:
            canvas = np.zeros((size.height*16, size.width*16, 4), np.uint8)
            sprites.draw(canvas, area.id, set(rom.initial_flags), show_hidden=True)
            images.append(canvas)
        assert (images[0] == images[1]).all(), area.id
        drawn += bool(images[0].any())
    assert drawn > 95


def test_scenes_and_entrances_lead_to_the_same_places(usa_10, usa_11):
    old, new = (scene_registry.available(rom) for rom in (usa_10, usa_11))
    assert len(old) == len(scene_registry.SCENES)
    assert [replace(s, entry=usa_11.at(s.entry)) for s in old] == list(new)
    a, b = Connections(usa_10), Connections(usa_11)
    found = 0
    for flags in (set(), {2}, {4}, {0x13}, {1, 2, 3, 4, 5, 0x13}):
        for value in range(80):
            place = a.destination(8, value, flags)
            assert place == b.destination(8, value, flags)
            found += place is not None
    assert found >= 20


def test_project_belongs_to_one_version(usa_10, usa_11, folder):
    for rom, other in ((usa_10, usa_11), (usa_11, usa_10)):
        path = folder/f'{rom.release.name}.json'
        Project(rom).save(path)
        assert project_release(path) is rom.release
        assert Project.load(rom, path).base_rom is rom
        with pytest.raises(FormatError, match=f'made with the {rom.release.name} ROM, and the open ROM is {other.release.name}'):
            Project.load(other, path)
    path.write_text(json.dumps({**json.loads(path.read_text()), 'base_sha256': '0'*64}))
    assert project_release(path) is None
    with pytest.raises(FormatError, match='does not support'):
        Project.load(usa_10, path)


def test_patch_names_its_version(project, folder):
    project.set(('metatile_attributes', 2, 0), project.get(('metatile_attributes', 2, 0)) ^ 1)
    project.export_patch(folder/'mod.bps')
    raw = (folder/'mod.bps').read_bytes()
    assert project.rom.release.name.encode() in raw and project.rom.sha256.encode() in raw


def test_life_fix(project):
    project.set(('bugfix', 0, 0), 1)
    out = project.build()[0]
    changed = [i for i, (a, b) in enumerate(zip(project.rom.data, out)) if a != b and not 0x7FDC <= i < 0x7FE0]
    assert changed == [rom_fixes.LIFE_OFFSET] and out[changed[0]] == 0xF0


def look_up(rom, data, area, x, y):
    """What the game's entrance search finds: ID and action."""
    cpu = CPU(data)
    cpu.p, cpu.sp, cpu.db = 0x20, 0x1FFF, 1
    cpu.write(0x0E91, area)
    cpu.write(0x192B, x | y << 8, 2)
    cpu.write(0x19EE, 0xEEEE, 2)
    cpu.run(rom.at(0x01F387), stop=rom.at(0x01F3B4))
    assert (cpu.sp, cpu.db, cpu.p & 0x30) == (0x1FFF, 1, 0x20)
    return cpu.read(0x19EE)


def test_game_code_finds_old_and_new_entrances(expanded):
    rom = expanded.rom
    records = Connections(rom).records
    before = {(area, x, y): look_up(rom, rom.data, area, x, y) for area in (16, 28, 40, 107) for x, y in records[area]}
    assert before and all(value == records[area][x, y][0] for (area, x, y), value in before.items())
    i = content.add_entrance(expanded, 16, 20, 20, bytes((2, 5, 5)), door_tile(expanded, 16))
    out = expanded.build()[0]
    assert look_up(rom, out, 16, 20, 20) == 217+i
    for (area, x, y), value in before.items():
        assert look_up(rom, out, area, x, y) == value


def test_custom_events_call_the_moved_game_code(expanded, folder):
    from ffmq_editor import private_dialogue as npc
    say = {'kind': 'say', 'text': 'Here.'}
    gift = {'kind': 'give_item', 'item': 0x10, 'quantity': 3, 'received': [say], 'full': [say]}
    npc.assign_record(expanded, *next(npcs(expanded)), {'actions': [gift]})
    rom, out = expanded.rom, expanded.build()[0]
    entry, = npc.plan(expanded)[0].values()
    start = (entry >> 16)*0x8000+(entry & 0x7FFF)
    raw = out[start:start+80]
    for routine in (0x00DB2D, 0x00DAD1):
        assert b'\x09'+rom.at(routine).to_bytes(3, 'little') in raw
    assert same(roundtrip(expanded, folder), expanded)


def test_a_big_export_writes_the_same_things_in_both(usa_10, usa_11):
    from ffmq_editor import landmarks, new_maps, private_dialogue as npc
    from ffmq_editor.world_expansion import add_node, route_data, routes
    reports = []
    for rom in (usa_10, usa_11):
        project = Project(rom)
        project.expanded = True
        new_maps.create(project, 6, 'Test', floor_tile(project, 6))
        content.copy_metatiles(project, 16)
        content.add_entrance(project, 16, 20, 20, bytes((2, 5, 5)), door_tile(project, 16))
        npc.assign(project, *next(npcs(project)), 'Hello.')
        story_scenes.apply(project, story_scenes.defaults(project))
        free = next(r for r in routes(project) if route_data(project, r)[0] == 0)
        entry = next(n for n in range(22, 56) if project.fixed('world_action', n)[1] in (1, 2, 4, 5))
        add_node(project, free.node, free.direction, 1, 22, entry, 9)
        project.landmarks = [*landmarks.records(project), bytes((3, 3, 0, 0, 0))]
        project.set(('bugfix', 0, 0), 1)
        reports.append(project.build()[1])

    def moved(offset):
        if offset >= 0x80000: return offset
        address = usa_11.at((offset//0x8000) << 16 | 0x8000 | offset % 0x8000)
        return (address >> 16)*0x8000+(address & 0x7FFF)
    old, new = ([(r['resource'], r['offset'], r['bytes']) for r in report] for report in reports)
    assert [(name, moved(offset), size) for name, offset, size in old] == new
    assert len(new) > 60 and sum(a[1] != b[1] for a, b in zip(old, new)) > 15


def test_axe_scene_is_written_where_the_scene_is(expanded):
    story_scenes.apply(expanded, story_scenes.defaults(expanded))
    rom, out = expanded.rom, expanded.build()[0]
    entry, back = rom.at(story_scenes.ENTRY), rom.at(story_scenes.RETURN)
    stub = out[rom.find(story_scenes.ENTRY):][:12]
    assert stub[:1] == b'\x07' and stub[4:8] == b'\x0a'+(entry+len(story_scenes.ORIGINAL) & 0xFFFF).to_bytes(2, 'little')+b'\x07'
    assert out[rom.find(story_scenes.RETURN):][:3] == b'\x08'+(entry+7 & 0xFFFF).to_bytes(2, 'little')
    assert back-entry == 0x21


def test_window_changes_rom_for_a_project_of_the_other_version(usa_10, usa_11, make_window, base_rom, folder, qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from ffmq_editor import session, startup
    window = make_window(16)
    other = usa_11 if base_rom.release is versions.USA_10 else usa_10
    theirs = Project(other)
    theirs.area_id = 28
    theirs.save(folder/'theirs.json')
    asked = []

    def choose(parent, title, *_):
        asked.append(title)
        return str(folder/'theirs.json' if 'project' in title.lower() else other.path), ''
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', staticmethod(choose))
    window.open_project()
    editor = qapp.editor
    try:
        assert editor is not window and not window.isVisible() and editor.isVisible()
        assert editor.rom.release is other.release and editor.area_id == 28
        assert other.release.name in editor.windowTitle()
        assert len(asked) == 2 and other.release.name in asked[1]
        assert session.last_session() == (str((folder/'theirs.json').resolve()), str(other.path))
        # Known from now on: no second question.
        assert startup.rom_for(editor, other.release) == other.path and len(asked) == 2
    finally:
        editor.autosave_timer.stop();editor.budget_timer.stop();editor.stack.setClean();editor.close();editor.deleteLater()


def test_new_project_with_another_rom(usa_10, usa_11, make_window, base_rom, qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    window = make_window(16)
    other = usa_11 if base_rom.release is versions.USA_10 else usa_10
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', staticmethod(lambda *_: (str(other.path), '')))
    window.change_rom()
    editor = qapp.editor
    try:
        assert editor.project.base_rom.release is other.release and not editor.project.edits and not window.isVisible()
    finally:
        editor.autosave_timer.stop();editor.budget_timer.stop();editor.stack.setClean();editor.close();editor.deleteLater()


def test_wrong_file_leaves_the_window_open(make_window, folder, messages, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    window = make_window(16)
    (folder/'bad.sfc').write_bytes(b'no')
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', staticmethod(lambda *_: (str(folder/'bad.sfc'), '')))
    window.change_rom()
    assert window.isVisible() and any('Unsupported base ROM' in text for _, text in messages)
