"""Deleting added content: nothing is left behind, and nothing in use can go."""
import random

import pytest
from PySide6.QtWidgets import QPushButton

from ffmq_editor import map_geometry, new_maps, removal
from ffmq_editor import private_dialogue as npc
from ffmq_editor.connections import NO_DOOR
from ffmq_editor.expanded_content import KINDS, add_entrance, coordinate_id, copy_metatiles, destination_id
from ffmq_editor.expanded_content_editor import commit
from ffmq_editor.expansion_editor import restore, snapshot
from ffmq_editor.rom import FormatError
from ffmq_editor.world_expansion import add_node, rename_spot, route_data, routes
from helpers import add_npc, cells, door_tile, floor_tile, roundtrip, same

AREA = 28      # Wintry Cave: open floor, and terrain shared with three more setups


def plain_spot(project, area, skip=0):
    """A floor cell with floor next to it on the right."""
    attrs = project.rom.attributes[project.rom.areas[area].attributes_id]
    data = project.resource('layout', project.layout_id(area))
    props = project.fixed('properties', project.tileset(area))
    for y in range(1, attrs.height-1):
        for x in range(1, attrs.width-1):
            pair = data[y*attrs.width+x] & 127, data[y*attrs.width+x+1] & 127
            if all(props[tile*2] & 7 == 0 and props[tile*2+1] & 0xE0 != 0x80 for tile in pair):
                if not skip:
                    return x, y
                skip -= 1
    raise AssertionError('no plain floor')


def entrance(project, area=AREA, target=None, skip=0):
    x, y = plain_spot(project, area, skip)
    return add_entrance(project, area, x, y, bytes(target or (AREA, 5, 5)), door_tile(project, area))


def new_map(project, name='Test', source=6):
    return new_maps.create(project, source, name, floor_tile(project, source))


def place(project, source=None, entry=23, flag=1):
    """Add an overworld place somewhere it fits."""
    for start in (*range(22, 57), *project.world['nodes']) if source is None else (source,):
        for direction in range(4):
            for distance in range(1, 6):
                before = snapshot(project)
                try:
                    return start, direction, add_node(project, start, direction, distance, 23, entry, flag)
                except FormatError:
                    restore(project, before)
    raise AssertionError('no room for a place')


def refused(project, operation, words):
    before = project.document()
    kept = snapshot(project)
    with pytest.raises(FormatError, match=words):
        operation()
    restore(project, kept)
    assert project.document() == before


# Entrances

def test_deleted_entrance_leaves_nothing(expanded, folder):
    clean = expanded.document()
    i = entrance(expanded)
    expanded.set(('destination', destination_id(i), 1), 7)
    removal.remove_entrance(expanded, i)
    assert expanded.document() == clean
    assert same(roundtrip(expanded, folder), expanded)


def test_moved_entrance_takes_its_door_along(expanded):
    i = entrance(expanded)
    x, y = plain_spot(expanded, AREA, 40)
    attrs = expanded.rom.attributes[expanded.rom.areas[AREA].attributes_id]
    old = expanded.fixed('coordinate', coordinate_id(i))
    layout = expanded.layout_id(AREA)
    floor = expanded.get(('layout', layout, y*attrs.width+x))
    for index, value in enumerate((x, y)):
        expanded.set(('coordinate', coordinate_id(i), index), value)
    expanded.set(('layout', layout, y*attrs.width+x), expanded.get(('layout', layout, old[1]*attrs.width+old[0])))
    removal.remove_entrance(expanded, i)
    assert expanded.get(('layout', layout, y*attrs.width+x)) == floor


def test_door_on_a_copied_terrain_becomes_floor(expanded):
    i = entrance(expanded)
    x, y = expanded.fixed('coordinate', coordinate_id(i))[:2]
    expanded.copy_terrain(AREA)     # the copy starts with the door in it
    removal.remove_entrance(expanded, i)
    width = expanded.rom.attributes[expanded.rom.areas[AREA].attributes_id].width
    data = expanded.resource('layout', expanded.layout_id(AREA))
    props = expanded.fixed('properties', expanded.tileset(AREA))
    assert props[(data[y*width+x] & 127)*2] & 7 == 0 and props[(data[y*width+x] & 127)*2+1] & 0xE0 != 0x80
    assert data[y*width+x] in {data[b*width+a] for a in range(x-1, x+2) for b in range(y-1, y+2) if (a, b) != (x, y)}


def test_door_shared_with_another_setup_stays(expanded):
    other = next(a for a in expanded.shared_areas(expanded.layout_id(AREA)) if a != AREA and expanded.tileset(a) == expanded.tileset(AREA))
    i = entrance(expanded)
    x, y = expanded.fixed('coordinate', coordinate_id(i))[:2]
    j = add_entrance(expanded, other, x, y, bytes((AREA, 5, 5)), door_tile(expanded, AREA))
    door = expanded.resource('layout', expanded.layout_id(AREA))
    removal.remove_entrance(expanded, i)
    assert expanded.resource('layout', expanded.layout_id(AREA)) == door
    removal.remove_entrance(expanded, j)
    assert not expanded.edits


def test_entrance_in_use_is_refused(expanded):
    i, j = entrance(expanded), entrance(expanded, skip=60)
    expanded.set(('coordinate', coordinate_id(j), 2), 217+i)
    refused(expanded, lambda: removal.remove_entrance(expanded, i), 'still used by the entrance at')
    removal.remove_entrance(expanded, j)
    removal.remove_entrance(expanded, i)
    assert not expanded.edits


def test_original_entrance_cannot_be_deleted(expanded):
    refused(expanded, lambda: removal.remove_entrance(expanded, 0), 'Only added')


# Overworld places

def test_deleted_place_leaves_nothing(expanded, folder):
    clean = expanded.document()
    _, _, n = place(expanded)
    rename_spot(expanded, n, 'Camp')
    removal.remove_place(expanded, n)
    assert expanded.document() == clean
    assert same(roundtrip(expanded, folder), expanded)
    expanded.build()


def test_place_on_the_way_to_another_is_refused(expanded):
    _, _, first = place(expanded)
    _, _, second = place(expanded, first)
    refused(expanded, lambda: removal.remove_place(expanded, first), 'no route would lead to')
    removal.remove_place(expanded, second)
    assert all(route_data(expanded, r)[0] != second for r in routes(expanded))
    assert expanded.fixed('world_gate', first).count(0) == 3      # only the way back
    removal.remove_place(expanded, first)
    assert not expanded.edits and not expanded.world['nodes'] and not expanded.world['routes']


def test_middle_place_can_go_and_its_number_is_reused(expanded, folder):
    numbers = [place(expanded)[2] for _ in range(3)]
    removal.remove_place(expanded, numbers[1])
    assert sorted(expanded.world['nodes']) == [57, 59]
    expanded.build()
    assert same(roundtrip(expanded, folder), expanded)
    assert place(expanded)[2] == 58


def test_changed_original_route_is_refused(expanded):
    source, direction, n = place(expanded)
    r = next(r for r in routes(expanded) if r.node <= 56 and expanded.fixed('world_route', r.offset)[0])
    expanded.world['routes'][r.node*4+r.direction] = bytes((n,))
    with pytest.raises(FormatError, match='original route'):
        removal.remove_place(expanded, n)


# Maps

def test_deleted_map_leaves_nothing(expanded, folder):
    clean = expanded.document()
    area = new_map(expanded)
    entrance(expanded, area, (area, 3, 3))
    npc.assign(expanded, area, add_npc(expanded, area), 'Hello')
    copy_metatiles(expanded, area)
    expanded.set(('properties', expanded.tileset(area), 3), 1)
    expanded.setup_labels[area] = ['Label', 'Meaning']
    expanded.set(('destination', destination_id(expanded.newmaps[area]['entry']), 1), 6)
    expanded.validate_expansion()
    removal.remove_map(expanded, area)
    expanded.validate_expansion()
    assert expanded.document() == clean and len(expanded.rom.areas) == 108
    assert same(roundtrip(expanded, folder), expanded)


def describe(project, area):
    """Everything about a map except its number."""
    say = [r for k, r in project.private_dialogues.items() if k//256 == area]
    return (project.rom.areas[area].name, project.resource('layout', project.layout_id(area)), project.objects(area), project.setup_labels.get(area),
            [r['actions'][0]['text'] for r in say], [r['actions'][0]['speaker_object'] for r in say],
            [project.fixed(kind, project.tileset(area)) for kind in KINDS],
            [(e['x'], e['y'], project.rom.areas[project.fixed('destination', destination_id(i))[0]].name)
             for i, e in project.content['entrances'].items() if e['area'] == area])


def test_later_maps_move_down_with_everything(expanded, folder):
    first, second, third = [new_map(expanded, f'Map {i}') for i in range(3)]
    for area, target in ((second, third), (third, second)):
        entrance(expanded, area, (target, 3, 3))
        index = add_npc(expanded, area)
        npc.assign_record(expanded, area, index, {'actions': [{'kind': 'say', 'text': f'I am on {area}', 'speaker': 'object', 'speaker_area': area, 'speaker_object': index}]})
        expanded.setup_labels[area] = [f'Setup {area}', '']
    copy_metatiles(expanded, third)
    expanded.set(('properties', expanded.tileset(third), 9), 1)
    outside = entrance(expanded, AREA, (AREA, 5, 5))
    expanded.set(('destination', destination_id(outside), 0), third)
    x, y, n = place(expanded, entry=third)
    expanded.validate_expansion()
    before = describe(expanded, second), describe(expanded, third)
    removal.remove_map(expanded, first)
    expanded.validate_expansion()
    assert sorted(expanded.newmaps) == [108, 109]
    assert (describe(expanded, 108), describe(expanded, 109)) == before
    assert expanded.fixed('destination', destination_id(outside))[0] == 109
    from ffmq_editor.connections import Connections
    links = Connections(expanded.rom)
    links.project = expanded
    value, action = expanded.fixed('world_action', n)
    assert links.destination(action, value)[0] == 109
    opened = roundtrip(expanded, folder)
    assert same(opened, expanded) and opened.build()[0] == expanded.build()[0]


def test_map_in_use_is_refused(expanded):
    area = new_map(expanded)
    i = entrance(expanded, AREA, (area, 3, 3))
    refused(expanded, lambda: removal.remove_map(expanded, area), 'still used by the entrance at')
    removal.remove_entrance(expanded, i)
    n = place(expanded, entry=area)[2]
    refused(expanded, lambda: removal.remove_map(expanded, area), 'still used by the overworld place')
    removal.remove_place(expanded, n)
    from ffmq_editor.rom import pc
    expanded.set(('destination', pc(0x05F4A0)+9, 0), area)
    refused(expanded, lambda: removal.remove_map(expanded, area), 'original destination')
    expanded.edits.clear()
    removal.remove_map(expanded, area)


def test_original_map_cannot_be_deleted(expanded):
    refused(expanded, lambda: removal.remove_map(expanded, 6), 'Only added maps')


# Separate terrain and tiles

def test_shared_terrain_comes_back(expanded, folder):
    clean = expanded.document()
    layout = expanded.copy_terrain(AREA)
    expanded.set(('layout', layout, 5), expanded.get(('layout', layout, 5)) ^ 1)
    removal.share_terrain(expanded, AREA)
    expanded.validate_expansion()
    assert expanded.document() == clean


def test_resized_map_gets_its_size_back(expanded):
    area = next(a.id for a in expanded.rom.areas[1:] if map_geometry.supported(expanded, a.id) is None
                and expanded.rom.attributes[a.attributes_id].width < 64 and expanded.rom.attributes[a.attributes_id].height < 64)
    attrs = expanded.rom.attributes[expanded.rom.areas[area].attributes_id]
    clean = expanded.document()
    map_geometry.resize(expanded, area, 64, 64, floor_tile(expanded, area))
    index = add_npc(expanded, area, x=attrs.width+2)
    refused(expanded, lambda: removal.share_terrain(expanded, area), 'outside the map')
    expanded.set(('object_count', expanded.rom.areas[area].offset, 0), index)
    for byte in range(7):
        expanded.edits.pop(expanded.object_key(area, index, byte), None)
    removal.share_terrain(expanded, area)
    assert expanded.document() == clean


def test_terrain_with_an_entrance_is_refused(expanded):
    expanded.copy_terrain(AREA)
    i = entrance(expanded)
    refused(expanded, lambda: removal.share_terrain(expanded, AREA), 'lose their door tile')
    removal.remove_entrance(expanded, i)
    removal.share_terrain(expanded, AREA)
    assert not expanded.edits and not expanded.layout_copies


def test_shared_tiles_come_back(expanded):
    clean = expanded.document()
    resource = copy_metatiles(expanded, AREA)
    expanded.set(('metatile_graphics', resource, 9), 200)
    removal.share_metatiles(expanded, AREA)
    expanded.validate_expansion()
    assert expanded.document() == clean


def test_tiles_an_entrance_needs_are_refused(expanded):
    resource = copy_metatiles(expanded, AREA)
    tile = floor_tile(expanded, AREA)
    expanded.set(('properties', resource, tile*2+1), 0x80)
    x, y = 1, 1
    add_entrance(expanded, AREA, x, y, bytes((AREA, 5, 5)), tile)
    refused(expanded, lambda: removal.share_metatiles(expanded, AREA), 'lose their door tile')


# A long random session: whatever is added and deleted, the project stays usable.

@pytest.mark.parametrize('seed', range(4))
def test_random_adding_and_deleting(expanded, folder, seed):
    rng = random.Random(seed)
    done = refusals = 0
    for step in range(60):
        maps, nodes, doors = list(expanded.newmaps), list(expanded.world['nodes']), list(expanded.content['entrances'])
        anywhere = [AREA, 6, *maps]
        area = rng.choice(anywhere)
        actions = [lambda: new_map(expanded, f'Map {step}'), lambda: entrance(expanded, area, (rng.choice(anywhere), 3, 3), rng.randrange(20)),
                   lambda: place(expanded, rng.choice([None, *nodes]), rng.choice([23, *maps])),
                   lambda: npc.assign(expanded, area, add_npc(expanded, area, x=1+step % 14, y=1+step % 13), f'Step {step}'),
                   lambda: copy_metatiles(expanded, area), lambda: expanded.copy_terrain(area),
                   lambda: removal.share_terrain(expanded, area), lambda: removal.share_metatiles(expanded, area)]
        actions += [lambda: removal.remove_map(expanded, rng.choice(maps))]*2*bool(maps)
        actions += [lambda: removal.remove_place(expanded, rng.choice(nodes))]*2*bool(nodes)
        actions += [lambda: removal.remove_entrance(expanded, rng.choice(doors))]*3*bool(doors)
        before = snapshot(expanded)
        try:
            rng.choice(actions)()
            done += 1
        except (FormatError, AssertionError, StopIteration):
            restore(expanded, before)
            refusals += 1
        expanded.validate_expansion()
    assert done > 20
    opened = roundtrip(expanded, folder)
    assert same(opened, expanded)
    assert opened.build()[0] == expanded.build()[0]


# The buttons

def test_delete_entrance_button(make_window):
    window = make_window(AREA, True)
    project = window.project
    clean = project.document()
    panel = window.connection_panel
    window.tool.setCurrentText('Entrances')
    panel.table.selectRow(0)
    assert not panel.delete_button.isEnabled()
    assert commit(window, lambda: entrance(project), 'add')
    row = next(i for i, e in enumerate(panel.entries) if e.source == coordinate_id(0))
    panel.table.selectRow(row)
    panel.delete_button.trigger()
    assert project.document() == clean and all(e.source != coordinate_id(0) for e in panel.entries)
    window.stack.undo()
    assert 0 in project.content['entrances']


def test_entrance_whose_door_was_painted_over_can_be_deleted(make_window):
    window = make_window(AREA, True)
    project = window.project
    assert commit(window, lambda: entrance(project), 'add')
    key = next(k for k in project.edits if k[0] == 'layout')
    window.commit_changes({key: (project.get(key), project.original(key))}, 'paint')
    panel = window.connection_panel
    row = next(i for i, e in enumerate(panel.entries) if e.label == NO_DOOR)
    panel.table.selectRow(row)
    from ffmq_editor.connection_editor import entrance_move_changes
    with pytest.raises(ValueError, match='no door tile'):
        entrance_move_changes(window, panel.entries[row], 1, 1)
    panel.delete_button.trigger()
    assert not project.content['entrances'] and not project.edits


def test_delete_place_button(make_window):
    window = make_window(0, True)
    project = window.project
    clean = project.document()
    editor = window.world_editor
    editor.node.setValue(30)
    assert not editor.delete_button.isEnabled()
    assert commit(window, lambda: place(project), 'add')
    editor.node.setValue(57)
    editor.delete_button.trigger()
    assert project.document() == clean and editor.node.value() in range(1, 57)
    window.stack.undo()
    assert 57 in project.world['nodes']


def test_delete_map_button(make_window, messages):
    window = make_window(6, True)
    project = window.project
    assert not window.delete_map_button.isEnabled()
    for name in ('First', 'Second'):
        assert commit(window, lambda: new_map(project, name), 'add')
    window.select_area(108)
    assert window.delete_map_button.isEnabled()
    window.delete_map_button.click()
    assert [c['name'] for c in project.newmaps.values()] == ['Second'] and window.area_id == 6
    assert 'move' in messages[-1][1]
    window.stack.undo()
    assert [c['name'] for c in project.newmaps.values()] == ['First', 'Second']
    window.select_area(109)
    window.stack.redo()
    assert window.area_id == 0 and len(project.rom.areas) == 109


def test_refused_map_is_explained_without_a_question(make_window, messages, monkeypatch):
    window = make_window(6, True)
    said = []
    monkeypatch.setattr(window, 'error', lambda e: said.append(str(e)))
    assert commit(window, lambda: (new_map(window.project), entrance(window.project, AREA, (108, 3, 3))), 'add')
    window.select_area(108)
    messages.clear()
    before = window.project.document()
    window.delete_map_button.click()
    assert 'still used by' in said[0] and not messages and window.project.document() == before


def test_shared_terrain_button(make_window):
    window = make_window(AREA, True)
    clean = window.project.document()
    assert window.copy_terrain_button.text().startswith('Make')
    window.copy_terrain_button.click()
    assert window.project.layout_copies and window.copy_terrain_button.text().startswith('Use the shared')
    window.copy_terrain_button.click()
    assert window.project.document() == clean and window.copy_terrain_button.text().startswith('Make')
    window.stack.undo()
    assert window.project.layout_copies


def test_shared_tiles_button(make_window):
    from ffmq_editor.metatile_editor import open_metatiles
    window = make_window(AREA, True)
    clean = window.project.document()
    open_metatiles(window)
    editor = next(b for b in window.findChildren(QPushButton) if 'tile set' in b.text())
    editor.click()
    assert window.project.content['sets'] and editor.text().startswith('Use the shared')
    editor.click()
    assert window.project.document() == clean and editor.text().startswith('Give')


# Steps of events lead to places too

def test_a_place_that_an_event_leads_to_is_refused(expanded):
    from ffmq_editor import event_tree
    kaeli = expanded.base_rom.at(0x03da2f)
    area, i = new_map(expanded), entrance(expanded)
    index = add_npc(expanded, 16)
    for slot, operation in ((i, lambda: removal.remove_entrance(expanded, i)), (expanded.newmaps[area]['entry'], lambda: removal.remove_map(expanded, area))):
        steps = [{'kind': 'if_flag', 'flag': 5, 'then': [{'kind': 'go_to', 'command': 0, 'value': 217+slot}], 'otherwise': []}]
        npc.assign_record(expanded, 16, index, {'actions': steps})
        refused(expanded, operation, 'still used by the event of')
        npc.assign_record(expanded, 16, index, {'actions': [{'kind': 'end'}]})
        event_tree.change(expanded, kaeli, steps)
        refused(expanded, operation, 'still used by the event “')
        event_tree.restore(expanded, kaeli)
    # Its own people go with the map.
    own = add_npc(expanded, area)
    npc.assign_record(expanded, area, own, {'actions': [{'kind': 'go_to', 'command': 0, 'value': 217+expanded.newmaps[area]['entry']}]})
    removal.remove_map(expanded, area)
    removal.remove_entrance(expanded, i)


def test_changed_events_follow_maps_that_move_down(expanded):
    from ffmq_editor import event_tree
    kaeli = expanded.base_rom.at(0x03da2f)
    first, second = new_map(expanded, 'One'), new_map(expanded, 'Two')
    index = add_npc(expanded, second)
    say = {'kind': 'say', 'text': 'Here', 'speaker': 'object', 'speaker_area': second, 'speaker_object': index}
    event_tree.change(expanded, kaeli, [say])
    refused(expanded, lambda: removal.remove_map(expanded, second), 'still used by the event “Here')
    removal.remove_map(expanded, first)
    expanded.validate_expansion()
    assert expanded.rebuilt_events[kaeli]['actions'] == [say | {'speaker_area': first}]
    expanded.build()
