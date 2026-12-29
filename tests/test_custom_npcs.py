"""Custom NPC events belong to one map, so there is no small limit for the project."""
import json

import pytest

from cpu import CPU
from ffmq_editor import new_maps, private_dialogue as npc
from ffmq_editor.event_editing import event_rom, tokens
from ffmq_editor.events import decode, npc_entry
from ffmq_editor.expanded_content_editor import commit
from ffmq_editor.layout_storage import cpu_address
from ffmq_editor.project import PROJECT_VERSION, Project
from ffmq_editor.rom import FormatError, pc
from helpers import add_npc, floor_tile, npcs, roundtrip, same


def text_of(project, area, index):
    rom = event_rom(project)
    rows = decode(rom, npc_entry(rom, project.objects(area)[index][1], area), follow_calls=False)
    return tokens(rom, b''.join(r.raw for r in rows[:-1]))


@pytest.fixture
def many(expanded):
    """Dialogue for the first NPC of every map, plus every NPC of the Ship Dock."""
    people = {}
    for area, index in npcs(expanded):
        if area == 6 or not any(a == area for a, _ in people):
            people[area, index] = f'Map {area} person {index}'
            npc.assign(expanded, area, index, people[area, index])
    return expanded, people


def test_far_more_than_six(many, folder):
    project, people = many
    assert len(people) > 40 and sum(a == 6 for a, _ in people) == 11
    for (area, index), text in people.items():
        assert text_of(project, area, index) == text
    opened = roundtrip(project, folder)
    assert same(opened, project) and opened.build()[0] == project.build()[0]


def test_game_code_finds_every_event_and_nothing_else(many):
    project, _ = many
    rom = project.build()[0]
    entries = npc.plan(project)[0]
    assert rom[pc(0x009B8A):pc(0x009B8A)+5] == b'\x22'+cpu_address(npc.HOOK).to_bytes(3, 'little')+b'\x60'
    for area in (*range(0, 108, 9), 6, 16, 17, 107, 115, 127):
        for ident in range(256):
            cpu = CPU(rom)
            cpu.write(0x20, ident, 2)
            cpu.write(0x0E91, area)
            before = cpu.sp, cpu.y, cpu.db
            cpu.run(cpu_address(npc.HOOK))
            table = project.rom.find(0x03D636)+ident*2
            wanted = entries.get(npc.npc_key(area, ident), 0x030000 | int.from_bytes(rom[table:table+2], 'little'))
            assert cpu.read(0x17, 3) == wanted, (area, ident)
            assert (cpu.x, cpu.a, cpu.sp, cpu.y, cpu.db, cpu.p & 0x30) == (ident*2, wanted & 0xFFFF, *before, 0)


def test_routine_fits_before_the_lists(many):
    writes = {at: raw for at, raw, _ in npc.writes(many[0])}
    assert npc.HOOK+len(writes[npc.HOOK]) <= npc.LISTS
    assert npc.LISTS+len(writes[npc.LISTS]) <= npc.DATA


def test_new_ids_avoid_everything_on_the_map(many):
    project, _ = many
    for key in project.private_dialogues:
        area, ident = npc.split_key(key)
        assert ident not in npc.reserved_ids(project)
        assert ident not in {o[1] for o in project.base_rom.areas[area].objects}
        assert sum(o[1] == ident for o in project.objects(area)) == 1


def test_same_id_on_two_maps_is_two_conversations(expanded):
    a, b = [next(p for p in npcs(expanded) if p[0] == area) for area in (6, 16)]
    assert npc.assign(expanded, *a, 'One') == npc.assign(expanded, *b, 'Two')
    assert (text_of(expanded, *a), text_of(expanded, *b)) == ('One', 'Two')


def test_storage_full_is_refused(expanded):
    people = list(npcs(expanded))
    npc.assign(expanded, *people[0], 'a'*8000)
    before = expanded.document()
    with pytest.raises(FormatError, match='full'):
        npc.assign(expanded, *people[1], 'a'*8000)
    assert expanded.document() == before


@pytest.fixture
def old_file(expanded, folder):
    """A version 15 file: one list of IDs for all maps, here with an ID used on two."""
    a, b = [next(p for p in npcs(expanded) if p[0] == area) for area in (6, 16)]
    for person in (a, b):
        expanded.set(expanded.object_key(*person, 1), 227)
    document = expanded.document()
    document.update(version=15, private_dialogues=[[227, {'text': 'Hello'}], [241, {'text': 'Nobody'}]])
    path = folder/'old.json'
    path.write_text(json.dumps(document))
    return path, a, b


def test_old_projects_are_converted(expanded, old_file, folder):
    path, a, b = old_file
    opened = Project.load(expanded.base_rom, path)
    assert text_of(opened, *a) == text_of(opened, *b) == 'Hello'
    assert len(opened.private_dialogues) == 2
    npc.assign(opened, *a, 'Changed')
    assert text_of(opened, *b) == 'Hello'
    assert opened.document()['version'] == PROJECT_VERSION
    assert same(roundtrip(opened, folder), opened)


@pytest.mark.parametrize('records', [[[6, 227]], [[6, {'text': 'x'}]], [[6, 227, {'text': 'x'}]]*2, [[6, 300, {'text': 'x'}]],
                                     [[6, 124, {'text': 'x'}]], [[200, 227, {'text': 'x'}]], [['6', 227, {'text': 'x'}]]])
def test_damaged_records_are_reported(expanded, folder, records):
    document = expanded.document()
    document['private_dialogues'] = records
    path = folder/'bad.json'
    path.write_text(json.dumps(document))
    with pytest.raises(FormatError):
        Project.load(expanded.base_rom, path)


def test_original_interaction_comes_back(expanded):
    person = next(npcs(expanded))
    clean = expanded.document()
    npc.assign(expanded, *person, 'Hello')
    npc.restore_original(expanded, *person)
    assert expanded.document() == clean


def test_added_npc_has_nothing_to_go_back_to(expanded):
    index = add_npc(expanded, 6)
    npc.assign(expanded, 6, index, 'Hello')
    assert not npc.restorable(expanded, 6, index)
    with pytest.raises(FormatError):
        npc.restore_original(expanded, 6, index)


def test_event_of_a_removed_npc_is_not_exported(expanded, folder):
    area = expanded.rom.areas[6]
    empty = expanded.build()[0]
    index = add_npc(expanded, 6)
    npc.assign(expanded, 6, index, 'Hello')
    expanded.set(('object_count', area.offset, 0), index)
    assert not npc.plan(expanded)[0]
    assert roundtrip(expanded, folder).build()[0] is not None and len(empty) == len(expanded.build()[0])


def test_custom_npc_on_a_new_map(expanded, folder):
    area = new_maps.create(expanded, 6, 'Test', floor_tile(expanded, 6))
    index = add_npc(expanded, area)
    npc.assign(expanded, area, index, 'New here')
    assert text_of(roundtrip(expanded, folder), area, index) == 'New here'


# The windows

def test_original_size_is_possible_again_after_removing_the_npc(make_window, messages):
    from ffmq_editor.expansion_editor import set_expansion
    window = make_window(6, True)
    project = window.project
    offset = project.rom.areas[6].offset
    count = len(project.objects(6))
    assert commit(window, lambda: npc.assign(project, 6, 0, 'Hello'), 'dialogue')
    assert not set_expansion(window, False)
    window.commit_changes({('object_count', offset, 0): (count, 0)}, 'remove')
    assert set_expansion(window, False) and not project.private_dialogues
    window.stack.undo()
    window.stack.undo()
    assert text_of(project, 6, 0) == 'Hello'
