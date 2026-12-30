"""Saving, opening and exporting. Work must never be lost between the three."""
import json

import pytest

from ffmq_editor import expanded_content as content, map_geometry, new_maps, private_dialogue, sprite_sets, story_scenes
from ffmq_editor.project import Project
from ffmq_editor.rom import FormatError, Rom, pc
from helpers import add_npc, door_tile, floor_tile, npcs, roundtrip, same


def test_unedited_export_is_the_original(project):
    assert project.build()[0] == project.rom.data


def test_every_setup_draws(base_rom, project):
    from ffmq_editor.render import Renderer
    renderer = Renderer(base_rom)
    for area in base_rom.areas:
        renderer.area(project, area.id, base_rom.initial_flags)


def movable_npc(project):
    """An NPC on a map with room for another object."""
    return next((a, i) for a, i in npcs(project) if len(project.rom.areas[a].objects) < 12 and project.rom.areas[a].offset in project.rom.structural_object_sets)


@pytest.mark.parametrize('action', ['walk_object', 'turn_object', 'say'])
def test_event_using_an_added_object_opens_again(expanded, folder, action):
    area, index = movable_npc(expanded)
    added = add_npc(expanded, area)
    node = {'walk_object': {'kind': 'walk_object', 'direction': 0, 'tiles': 1, 'actor_area': area, 'actor_object': added},
            'turn_object': {'kind': 'turn_object', 'direction': 0, 'actor_area': area, 'actor_object': added},
            'say': {'kind': 'say', 'text': 'Hi', 'speaker': 'object', 'speaker_area': area, 'speaker_object': added}}[action]
    private_dialogue.assign_record(expanded, area, index, {'actions': [node]})
    expanded.build()
    opened = roundtrip(expanded, folder)
    assert same(opened, expanded)
    assert opened.build()[0] == expanded.build()[0]


def test_event_on_a_new_map_opens_again(expanded, folder):
    area = new_maps.create(expanded, 6, 'Test', floor_tile(expanded, 6))
    index = add_npc(expanded, area)
    private_dialogue.assign_record(expanded, area, index, {'actions': [{'kind': 'walk_object', 'direction': 0, 'tiles': 1, 'actor_area': area, 'actor_object': index}]})
    opened = roundtrip(expanded, folder)
    assert same(opened, expanded)
    assert opened.build()[0] == expanded.build()[0]


def test_entrance_added_where_another_was_dragged_away(expanded, folder):
    door = door_tile(expanded, 16)
    first = content.add_entrance(expanded, 16, 20, 20, bytes((2, 5, 5)), door)
    expanded.set(('coordinate', content.coordinate_id(first), 0), 22)
    content.add_entrance(expanded, 16, 20, 20, bytes((2, 6, 6)), door)
    assert same(roundtrip(expanded, folder), expanded)


def test_entrance_retargeted_before_its_old_target_shrinks(expanded, folder):
    area = new_maps.create(expanded, 16, 'Big', floor_tile(expanded, 16), 64, 64)
    entrance = content.add_entrance(expanded, 16, 20, 20, bytes((area, 60, 60)), door_tile(expanded, 16))
    for byte, value in enumerate((area, 3, 3)):
        expanded.set(('destination', content.destination_id(entrance), byte), value)
    expanded.set(('destination', content.destination_id(expanded.newmaps[area]['entry']), 1), 4)
    expanded.set(('destination', content.destination_id(expanded.newmaps[area]['entry']), 2), 4)
    map_geometry.resize(expanded, area, 16, 16, floor_tile(expanded, 16))
    assert same(roundtrip(expanded, folder), expanded)


def test_entrance_moved_before_its_own_map_shrinks(expanded, folder):
    area = new_maps.create(expanded, 16, 'Big', floor_tile(expanded, 16), 64, 64)
    entrance = content.add_entrance(expanded, area, 60, 60, bytes((16, 5, 5)), door_tile(expanded, 16))
    for byte in (0, 1):
        expanded.set(('coordinate', content.coordinate_id(entrance), byte), 3)
    entry = content.destination_id(expanded.newmaps[area]['entry'])
    expanded.set(('destination', entry, 1), 4)
    expanded.set(('destination', entry, 2), 4)
    map_geometry.resize(expanded, area, 16, 16, floor_tile(expanded, 16))
    expanded.validate_expansion()
    assert same(roundtrip(expanded, folder), expanded)


def test_axe_scene_opens_again(expanded, folder):
    record = story_scenes.defaults(expanded)
    record['axe'] = [12, 9]
    record['approach'] = [[12, story_scenes.xy(expanded.objects(16)[1])[1]], [12, 10]]
    record['return'] = [[12, 14], [10, 14]]
    story_scenes.apply(expanded, record)
    assert same(roundtrip(expanded, folder), expanded)


def damage(document, how):
    how(document)
    return document


@pytest.mark.parametrize('how', [
    lambda d: d.pop('world'),
    lambda d: d.pop('content'),
    lambda d: d.pop('expansion'),
    lambda d: d.update(edits=[['layout', 0]]),
    lambda d: d.update(edits=5),
    lambda d: d.update(newmaps=[[108, {}]]),
    lambda d: d.update(newmaps=[[108, None]]),
    lambda d: d.update(sprite_sets=[[1, None]]),
    lambda d: d.update(preview=[]),
    lambda d: d.update(expansion=[]),
], ids=['no world', 'no content', 'no expansion', 'short edit', 'edits not a list', 'empty map', 'null map', 'null sprites', 'bad preview', 'bad expansion'])
def test_damaged_project_is_reported_not_crashed(project, folder, how):
    path = folder/'damaged.json'
    path.write_text(json.dumps(damage(project.document(), how)))
    with pytest.raises(FormatError):
        Project.load(project.base_rom, path)


@pytest.mark.parametrize('text', ['[]', '5', '"x"', 'null', '{', ''])
def test_file_that_is_not_a_project(base_rom, folder, text):
    path = folder/'other.json'
    path.write_text(text)
    with pytest.raises(ValueError):
        Project.load(base_rom, path)


def test_failed_save_leaves_the_old_file(expanded, folder):
    area, index = movable_npc(expanded)
    path = folder/'kept.json'
    expanded.save(path)
    before = path.read_bytes()
    private_dialogue.assign(expanded, area, index, 'Hello')
    next(iter(expanded.private_dialogues.values()))['text'] = ''
    with pytest.raises(FormatError):
        expanded.save(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize('selector', range(sprite_sets.COUNT))
def test_every_original_sprite_set_can_be_chosen(base_rom, selector, folder):
    source = next((a.id for a in base_rom.areas if a.layout_id and a.header[2] == selector), None)
    if source is None:
        pytest.skip('no map uses this set')
    project = Project(base_rom)
    project.expanded = True
    sprite_sets.choose(project, 6, source)
    assert same(roundtrip(project, folder), project)


def test_invented_sprite_palette_is_still_refused(expanded):
    sprite_sets.choose(expanded, 6, 16)
    record = expanded.sprite_sets[6]
    record['data'] = bytes((0xF0,))+record['data'][1:]
    with pytest.raises(FormatError):
        expanded.validate_expansion()


def script_header_byte(rom, table_at, header_at, area):
    """Follow what the three area scripts do: table lookup, then one header byte."""
    def operand(at):
        assert rom[pc(at):pc(at)+2] == b'\x05\x43'
        return int.from_bytes(rom[pc(at)+2:pc(at)+5], 'little')
    record = pc(operand(table_at), expanded=True)+area*2
    offset = int.from_bytes(rom[record:record+2], 'little')
    return rom[pc(operand(header_at), expanded=True)+offset]


SCRIPTS = ((0x0382D1, 0x0382DE, 7), (0x038315, 0x038322, 5), (0x038351, 0x03835E, 5))


@pytest.mark.parametrize('table_at,header_at,byte', SCRIPTS)
def test_scripts_find_the_header_of_a_new_map(expanded, table_at, header_at, byte):
    area = new_maps.create(expanded, 16, 'Test', floor_tile(expanded, 16))
    rom = expanded.build()[0]
    for item in expanded.rom.areas:
        assert script_header_byte(rom, table_at, header_at, item.id) == item.header[byte], hex(item.id)
    assert area == 108


def test_no_other_script_reads_the_area_table(base_rom):
    found = [i for i in range(len(base_rom.data)-5) if base_rom.data[i:i+2] == b'\x05\x43' and base_rom.data[i+4] == 7
             and 0xAF3B <= int.from_bytes(base_rom.data[i+2:i+4], 'little') < 0xC200]
    assert found == sorted(pc(a) for t, h, _ in SCRIPTS for a in (t, h))


def test_headered_and_revision_roms_are_named(base_rom, folder):
    path = folder/'headered.smc'
    path.write_bytes(bytes(512)+base_rom.data)
    with pytest.raises(FormatError, match='512'):
        Rom(path)
    path.write_bytes(bytes(0x80000))
    with pytest.raises(FormatError):
        Rom(path)


def test_dialogue_accepts_typed_quotes(base_rom):
    from ffmq_editor.event_editing import encode_text, tokens
    assert tokens(base_rom, encode_text(base_rom, '"Hello" and "bye"')) == '“Hello” and “bye”'
    assert tokens(base_rom, encode_text(base_rom, 'Don’t')) == "Don't"


def test_battlefield_rewards_are_exported(expanded):
    """Also when the overworld tables move, because the rewards are part of one of them."""
    from ffmq_editor.world_expansion import ACTIONS, rename_spot
    for number, value in ((0, 0x22), (19, 0x35)):
        expanded.set(('battlefield', number, 0), value)
    rename_spot(expanded, 30, 'Test')
    built = expanded.build()[0]
    for number in range(20):
        assert built[ACTIONS+number*2:ACTIONS+number*2+2] == expanded.fixed('battlefield', number)
