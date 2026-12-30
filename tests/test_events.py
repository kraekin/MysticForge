"""The event window and the steps behind it."""
import json

import pytest
from PySide6.QtWidgets import QMessageBox

from cpu import CPU
from event_compare import compare
from ffmq_editor import event_names, event_play, event_tree as tree, event_window as ew, private_dialogue as npc
from ffmq_editor.custom_events import branches, walk
from ffmq_editor.event_editing import event_rom
from ffmq_editor.events import npc_entry
from ffmq_editor.project import Project
from ffmq_editor.rom import pc
from helpers import add_npc, npcs, roundtrip, same

KAELI = (16, 1)


def kaeli(project):
    return project.base_rom.at(0x03da2f)


# The steps

@pytest.mark.parametrize('part', range(4))
def test_every_event_does_the_same_after_a_round_trip(project, part):
    """Read as steps, written to the expanded half and compared through every branch."""
    project.expanded = True
    entries = sorted(tree.entries(project))
    assert len(entries) == 191
    for entry in entries[part::4]:
        project.rebuilt_events = {}
        project.rebuilt_events[entry] = {'actions': tree.read(project, entry)}
        rom = event_rom(project)
        # Short events are entered through a table, not by a jump at their old address.
        compare(project.base_rom, entry, rom, rom.event_redirects.get(entry, entry))


def test_changing_an_event_and_back_leaves_no_trace(expanded):
    clean = expanded.document()
    actions = tree.read(expanded, kaeli(expanded))
    tree.change(expanded, kaeli(expanded), [*actions, {'kind': 'wait', 'frames': 5}])
    assert tree.is_changed(expanded, kaeli(expanded))
    tree.restore(expanded, kaeli(expanded))
    assert expanded.document() == clean


def test_changed_events_survive_saving_and_export(expanded, folder):
    actions = tree.read(expanded, kaeli(expanded))
    say = next(n for n in walk(actions) if 'chop down' in n.get('text', ''))
    say['text'] = 'Something new.'
    tree.change(expanded, kaeli(expanded), actions)
    opened = roundtrip(expanded, folder)
    assert same(opened, expanded)
    assert any(n.get('text') == 'Something new.' for n in walk(tree.read(opened, kaeli(opened))))
    assert opened.build() == expanded.build()


def test_short_events_are_found_by_the_game(expanded):
    """Runs the added reader: a changed event starts at its new place, everything else reads as before."""
    short = [e for e in sorted(tree.entries(expanded)) if not tree.stub_size(expanded, e)][::12]
    for number, entry in enumerate(short):
        tree.change(expanded, entry, [{'kind': 'wait', 'frames': 5+number}, *tree.read(expanded, entry)])
    built = expanded.build()[0]
    assert built[pc(tree.FETCH)] == 0x22
    routine = int.from_bytes(built[pc(tree.FETCH)+1:pc(tree.FETCH)+4], 'little')
    places = event_rom(expanded).event_redirects
    for at in (*short, short[0]+1, 0x03d72e, 0x02fff0, 0x1f8000):
        cpu = CPU(built)
        cpu.p, stack = 0x00, cpu.sp
        cpu.write(0x17, at, 3)
        cpu.run(routine)
        now = places.get(at, at)
        assert (at in short) == (now != at)
        assert cpu.read(0x17, 3) == now+1 and cpu.a & 0xff == cpu.read(now) and cpu.sp == stack and not cpu.p & 0x30


def test_projects_of_the_other_copy(expanded, folder):
    """Flat event lists and the boulder scene become steps. Those projects are for USA 1.0."""
    if expanded.base_rom.at(0x03bc72) != 0x03bc72:
        pytest.skip('made for USA 1.0')
    # Calls with a condition only work in their own bank, so they have to become steps.
    conditional = [a for a, row in tree.scan(expanded.base_rom, 0x03da2f).items() if row.raw[:2] in tree.COND_CALLS]
    assert conditional
    old = expanded.document()
    old.pop('rebuilt_events')
    old['version'] = 19
    old['private_dialogues'] = [[227, {'text': 'Old and new'}]]
    old['boulder_event'] = {'flag': 19, 'facing': 0, 'actions': [
        {'kind': 'walk_object', 'actor_area': 13, 'actor_object': 2, 'direction': 0, 'tiles': 1}, {'kind': 'boulder_dialogue', 'text': 'Thanks!'},
        {'kind': 'boulder_reward', 'item': 1}, {'kind': 'set_flag', 'flag': 19}]}
    old['rebuilt_events'] = [[0x03da2f, {'actions': [{'kind': 'source_dialogue', 'origin': 0x03da2f, 'text': 'Off we go.'}, {'kind': 'set_flag', 'flag': 20},
        *({'kind': 'preserved', 'origin': at, 'source': at} for at in conditional)]}]]
    path = folder/'old.json'
    path.write_text(json.dumps(old))
    project = Project.load(expanded.base_rom, path)
    kinds = [n['kind'] for n in walk(tree.read(project, 0x03bc72))]
    assert {'if_flag', 'if_facing', 'text', 'reward', 'set_flag'} <= set(kinds) and 'walk_object' in kinds or 'walk_slot' in kinds
    assert [n.get('text') for n in walk(tree.read(project, 0x03da2f))][0] == 'Off we go.'
    assert 'call_event' in [n['kind'] for n in walk(tree.read(project, 0x03da2f))]
    assert same(roundtrip(project, folder), project)
    project.build()


def test_playing_reaches_the_end_of_every_event(project):
    from ffmq_editor import event_steps
    for key, item in event_names.listing(project).items():
        if key[0] != 'event':
            continue
        area = item.people[0][0] if item.people else next(iter(item.areas), 0)
        actions = tree.read(project, key[1])
        state = event_play.start(project, key, area, item.people[0][1] if item.people else None, item.spot)
        event_steps.destination_name(project, 5, 0)
        states, route = {}, []
        event_play.run(project, actions, state, project._event_places[1].destination, (), (), states, route)

        def check(nodes, path):
            for i, node in enumerate(nodes):
                assert path+(i,) in states
                for name, _ in branches(node):
                    check(node[name], path+(i, name))
        check(actions, ())


# The window

def texts(window):
    return [n['text'] for n in walk(window.actions) if 'text' in n]


def select(window, words):
    """Select the first step whose line has these words."""
    item = next(r for r in window.items.values() if words in r.text(0))
    window.tree.setCurrentItem(item)
    return window.path


@pytest.fixture
def events(make_window, qapp):
    main = make_window(16, True)
    window = ew.open_person(main, *KAELI)
    qapp.processEvents()
    yield window
    window.close()


def test_typing_changes_the_event_and_is_one_undo(events):
    main, project = events.main, events.project
    clean, start = project.document(), main.stack.index()
    select(events, 'I can help you with that')
    assert main.stack.isClean()
    for text in ('S', 'Su', 'Sure!'):
        events.form.message.setPlainText(text)
        events.flush()
    assert any(n.get('text') == 'Sure!' for n in walk(tree.read(project, kaeli(project))))
    assert main.stack.index() == start+1 and any('Sure!' in r.text(0) for r in events.items.values())
    assert events.restore_action.isEnabled()
    events.undo()
    assert project.document() == clean and 'Sure!' not in texts(events)
    events.redo()
    assert 'Sure!' in texts(events)


def test_the_last_words_are_not_lost(events, save_as, folder):
    select(events, 'I can help you with that')
    events.form.message.setPlainText('Typed a moment ago')
    save_as(folder/'typed.json')
    events.main.save_project()
    opened = Project.load(events.project.base_rom, folder/'typed.json')
    assert any(n.get('text') == 'Typed a moment ago' for n in walk(tree.read(opened, kaeli(opened))))


def test_names_are_written_as_names(events):
    select(events, 'tree blocking')
    text = events.form.message.toPlainText()
    assert '[Kaeli]' in text and 'Character:' not in text
    events.form.message.setPlainText(text.replace('north', 'south'))
    events.flush()
    assert '[Character:01]' in texts(events)[0] and 'south' in texts(events)[0]


def test_a_bad_message_is_explained_and_not_stored(events):
    clean = events.project.document()
    select(events, 'I can help you with that')
    events.form.message.setPlainText('[Nonsense]')
    events.flush()
    assert events.error.text() and events.project.document() == clean and events.main.stack.isClean()
    events.form.message.setPlainText('Better')
    events.flush()
    assert not events.error.text() and 'Better' in texts(events)


def test_every_step_of_the_menu_can_be_added(events, qapp):
    from ffmq_editor import event_steps
    for group, entries in event_steps.menu(events.project, 16, 1):
        for title, node in entries:
            if node['kind'] == 'say':   # This goes on in the box that is open; see test_add_message.
                continue
            before = len(events.actions)
            events.tree.setCurrentItem(events.items[(0,)])
            events.add(node)
            if node['kind'] == 'continue_at' and not events.markers():
                assert events.error.text()
                continue
            assert not events.error.text(), (group, title, events.error.text())
            assert len(events.actions) == before+1, title
            assert events.path == (1,) and events.actions[1]['kind'] == node['kind']
            events.project.build()
            events.undo()
            qapp.processEvents()


def test_add_message(events):
    select(events, 'turns right')
    events.add_message()
    path = events.path
    events.form.message.setPlainText('Hey!')
    events.flush()
    node = ew.at(events.actions, path)
    assert (node['kind'], node['text']) == ('say', 'Hey!') and not events.error.text()


def test_moving_copying_and_deleting(events):
    names = [n['kind'] for n in events.actions]
    events.tree.setCurrentItem(events.items[(0,)])
    events.move(1)
    assert events.path == (1,) and events.actions[1]['kind'] == names[0] and events.actions[0]['kind'] == names[1]
    events.move(-1)
    assert [n['kind'] for n in events.actions] == names
    events.duplicate()
    assert events.actions[0] == events.actions[1] and events.path == (1,)
    events.delete()
    assert [n['kind'] for n in events.actions] == names
    # Out of a branch, and into another event.
    path = next(k for k in events.items if len(k) == 3 and type(k[2]) is int)
    events.tree.setCurrentItem(events.items[path])
    node = ew.at(events.actions, path)
    events.move(1)
    assert events.path == (path[0]+1,) and events.actions[path[0]+1] == node
    select(events, 'walks 2 tiles up')
    events.copy()
    step = ew.at(events.actions, events.path)
    ew.open_person(events.main, 16, 0)
    events.paste()
    assert step in list(walk(events.actions)) and not events.error.text()


def test_click_on_the_map_sets_the_walk(events):
    path = select(events, 'walks 2 tiles up')
    before = events.states[path][0].people[1]
    events.stage_clicked(before[0], before[1]-3)
    assert (events.actions[path[0]]['direction'], events.actions[path[0]]['tiles']) == (0, 3)
    events.stage_clicked(before[0]+2, before[1]-1)
    assert [(n['direction'], n['tiles']) for n in events.actions[path[0]:path[0]+2]] == [(0, 1), (1, 2)]
    assert not events.error.text()


def test_separate_and_restore(make_window, messages):
    main = make_window(16, True)
    project = main.project
    item = next(i for i in event_names.listing(project).values() if i.kind == 'person' and len(i.people) > 1)
    area, index = item.people[0]
    main.select_area(area)
    window = ew.open_person(main, area, index)
    clean = project.document()
    assert not window.own.isHidden()
    window.separate()
    assert window.key[0] == 'own' and not window.error.text()
    rom = event_rom(project)
    compare(project.base_rom, item.key[1], rom, npc_entry(rom, project.objects(area)[index][1], area))
    window.add_message()
    assert not window.error.text()
    other = ew.key_of(project, *next(q for q in item.people if q[0] != area or project.objects(q[0])[q[1]][1] != project.objects(area)[index][1]))
    assert other == item.key
    window.restore()
    assert window.key == item.key and project.document() == clean
    window.close()


def test_new_person_gets_a_first_message(make_window):
    main = make_window(16, True)
    index = add_npc(main.project, 16, ident=125)   # Only IDs below 124 have an event in the game.
    window = ew.open_person(main, 16, index)
    assert window.key[:2] == ('own', 16) and texts(window) == ['Hello!']
    window.add_message()
    window.form.message.setPlainText('And bye.')
    window.flush()
    assert texts(window) == ['Hello!', 'And bye.'] and not window.error.text()
    main.project.build()
    window.close()


@pytest.mark.parametrize('part', range(3))
def test_every_event_opens(make_window, qapp, part):
    main = make_window(16, True)
    window = ew.show_events(main, scope=5)
    assert len(window.rows) == len(window.events) > 200
    for key in list(window.rows)[part::3]:
        window.open(key)
        assert not window.error.text(), (key, window.error.text())
        assert window.title.text()
    assert main.stack.isClean()
    window.close()


def test_lists(events):
    assert KAELI in [q for key in events.rows for q in events.events[key].people]
    events.scope.setCurrentIndex(4)
    assert not events.rows and not events.empty.isHidden()
    events.scope.setCurrentIndex(5)
    events.search.setText('axe conversation')
    assert list(events.rows) == [('event', kaeli(events.project))]


def test_playing(events, qapp, monkeypatch):
    import time
    from PySide6.QtCore import QTimer
    real = QTimer.start
    monkeypatch.setattr(QTimer, 'start', lambda self, *ms: real(self, *[min(1, m) for m in ms]))
    single = QTimer.singleShot
    monkeypatch.setattr(QTimer, 'singleShot', lambda ms, *rest: single(0, *rest))
    events.play()
    until = time.time()+20
    while events.playing is not None and time.time() < until:
        qapp.processEvents()
    assert events.playing is None and events.play_button.text() == 'Play'
    assert events.main.stack.isClean()


def test_changes_elsewhere_are_followed(events):
    main = events.main
    select(events, 'I can help you with that')
    events.form.message.setPlainText('Changed')
    events.flush()
    main.stack.undo()
    assert 'Changed' not in texts(events)
    main.stack.setClean()
    main.new_project()
    assert not hasattr(main, 'event_window')


def test_small_rom_asks_for_more_room(make_window, monkeypatch):
    main = make_window(16)
    asked = []
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda parent, title, *rest: asked.append(title) or QMessageBox.StandardButton.Yes))
    window = ew.open_person(main, *KAELI)
    select(window, 'I can help you with that')
    window.form.message.setPlainText('Sure!')
    window.flush()
    assert asked == ['Room for events'] and main.project.expanded and 'Sure!' in texts(window)
    window.close()


def test_double_click_on_a_person(make_window, mouse, qapp):
    main = make_window(16, True)
    main.tool.setCurrentText('Objects')
    obj = main.project.objects(16)[1]
    main.begin_stroke(obj[3] & 63, obj[2] & 63)
    main.end_stroke()
    main.open_cell(obj[3] & 63, obj[2] & 63)
    assert main.event_window.isVisible() and main.event_window.who == KAELI
    main.event_window.close()


# What is typed or shown stays true

def bad_message(events):
    """A message in the first event that the game cannot show."""
    path = select(events, 'I can help you with that')
    events.form.message.setPlainText('Many words, and then 漢.')
    return path


def test_an_event_undone_while_the_window_is_closed(events):
    main, before = events.main, len(events.actions)
    events.add_message()
    events.close()
    main.stack.undo()
    window = ew.show_events(main)
    assert window is events and len(window.actions) == before
    window.duplicate()
    assert len(tree.read(events.project, kaeli(events.project))) == before+1


def test_a_message_that_cannot_be_stored_is_kept(events, qapp):
    path = bad_message(events)
    other = events.items[(0,)]
    events.tree.setCurrentItem(other)
    qapp.processEvents()
    assert events.path == path and events.tree.currentItem() is events.items[path]
    assert '漢' in events.form.message.toPlainText() and '漢' in events.error.text()
    for action in (events.duplicate, events.add_message, events.redo, lambda: events.move(1)):
        action()
        assert '漢' in events.form.message.toPlainText() and events.main.stack.isClean()
    events.form.message.setPlainText('Many words.')
    events.tree.setCurrentItem(other)
    assert 'Many words.' in texts(events) and events.path == (0,) and not events.error.text()


def test_leaving_asks_about_a_message_that_cannot_be_stored(events, messages, save_as, folder, qapp):
    main = events.main
    bad_message(events)
    messages.answer = QMessageBox.StandardButton.Cancel
    save_as(folder/'asked.json')
    key = events.key
    for leave in (main.save_project, main.export_rom, events.close, lambda: ew.open_person(main, 16, 0)):
        messages.clear()
        leave()
        qapp.processEvents()
        assert [kind for kind, _ in messages] == ['question'] and events.isVisible() and events.key == key
        assert '漢' in events.form.message.toPlainText()
    assert not (folder/'asked.json').exists()
    messages.answer = QMessageBox.StandardButton.Discard
    assert main.save_project() and (folder/'asked.json').exists()
    assert not events.error.text() and '漢' not in events.form.message.toPlainText()


def test_undo_and_delete_with_a_message_that_cannot_be_stored(events):
    before = len(events.actions)
    bad_message(events)
    events.undo()
    assert events.pending is None and 'I can help' in events.form.message.toPlainText() and not events.error.text()
    bad_message(events)
    events.delete()
    assert len(events.actions) == before-1 and not events.error.text()


def test_typing_survives_a_change_in_the_main_window(events):
    path = select(events, 'I can help you with that')
    events.form.message.setPlainText('Half a sen')
    main = events.main
    from ffmq_editor.app import EditCommand
    main.stack.push(EditCommand(main, {('layout', main.project.layout_id(16), 0): (main.project.get(('layout', main.project.layout_id(16), 0)), 5)}, 'Paint'))
    assert events.path == path and events.form.message.toPlainText() == 'Half a sen'
    events.flush()
    assert 'Half a sen' in texts(events)


def test_a_setting_changed_during_play_belongs_to_its_step(events):
    path = select(events, 'walks 2 tiles up')
    events.play()
    events.play_next()
    assert events.path != path
    events.form.set('tiles', tiles=5)
    assert events.playing is None and events.path == path and ew.at(events.actions, path)['tiles'] == 5
    assert not events.error.text()


def test_deleting_during_play(events, qapp):
    before = len(events.actions)
    events.tree.setCurrentItem(events.items[(0,)])
    events.play()
    events.delete()
    assert len(events.actions) == before-1 and events.playing is None
    events.play_next()
    events.play()
    turn = events.turn
    events.halt()
    events.play()
    left = list(events.playing)
    events.read_page(99, turn)   # A page of the first run comes too late.
    assert events.playing == left
    events.stop()


def test_moving_on_quickly_changes_only_the_step_that_was_typed_in(events, qapp):
    """The boxes of the last step are still there for a moment, and used to report into the next one."""
    path = select(events, 'walks 2 tiles up')
    from PySide6.QtWidgets import QSpinBox
    box = next(b for b in events.form.findChildren(QSpinBox) if b.suffix().startswith(' tile'))
    message = select(events, 'I can help you with that')
    old = events.form.message
    box.setValue(9)
    events.tree.setCurrentItem(events.items[path])
    old.setPlainText('Too late')
    events.flush()
    qapp.processEvents()
    assert events.main.stack.isClean() and not events.error.text() and message in events.items


def test_a_number_that_is_still_being_typed_is_saved(events, qapp):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QSpinBox
    path = select(events, 'walks 2 tiles up')
    box = next(b for b in events.form.findChildren(QSpinBox) if b.suffix().startswith(' tile'))
    events.activateWindow()
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, '4')
    qapp.processEvents()
    if qapp.focusWidget() is None:
        pytest.skip('this display gives nobody the focus')
    events.flush()
    assert ew.at(events.actions, path)['tiles'] == 4


def test_ctrl_s_saves_the_project(events, save_as, folder):
    events.add_message()
    save_as(folder/'saved.json')
    events.save()
    assert (folder/'saved.json').exists() and events.main.stack.isClean()


def test_the_person_whose_event_is_open_is_removed(make_window):
    main = make_window(16, True)
    index = add_npc(main.project, 16, ident=125)
    window = ew.open_person(main, 16, index)
    main.tool.setCurrentText('Objects')
    main.object_editor.list.setCurrentRow(index)
    main.object_editor.remove.trigger()
    assert len(main.project.objects(16)) == index
    assert window.key is None and window.who is None and not window.actions
    main.stack.undo()
    assert ew.key_of(main.project, 16, index) == ('own', 16, main.project.objects(16)[index][1])
    assert ew.key_of(main.project, 16, 99) is None and ew.key_of(main.project, 200, 0) is None
    window.close()


def test_a_copied_person_can_say_something_else(make_window):
    main = make_window(16, True)
    project = main.project
    first = add_npc(project, 16, ident=125)
    window = ew.open_person(main, 16, first)
    ident = project.objects(16)[first][1]
    second = add_npc(project, 16, ident=ident, x=7)
    window.project_changed()
    window.open(('own', 16, ident), (16, second))
    assert not window.own.isHidden()
    window.separate()
    assert window.who == (16, second) and window.own.isHidden() and not window.error.text()
    window.form.message.setPlainText('Something else.')
    window.flush()
    said = [npc.record_for(project, 16, project.objects(16)[i])['actions'][0]['text'] for i in (first, second)]
    assert said == ['Hello!', 'Something else.']
    window.close()


def test_separating_someone_who_speaks_in_a_scene_asks_first(make_window, messages):
    main = make_window(0x20, True)
    project = main.project
    messages.answer = QMessageBox.StandardButton.No
    window = ew.show_events(main, ew.key_of(project, 0x20, 3), (0x20, 3))
    messages.clear()
    window.separate()
    assert [kind for kind, _ in messages] == ['question'] and window.key[0] == 'event' and main.stack.isClean()
    messages.answer = QMessageBox.StandardButton.Yes
    window.separate()
    assert window.key[0] == 'own'
    window.close()


def test_a_message_of_the_game_pasted_into_an_own_event(make_window):
    main = make_window(16, True)
    index = add_npc(main.project, 16, ident=125)
    window = ew.open_person(main, *KAELI)
    copied = []
    for path, item in window.items.items():
        if type(path[-1]) is int and ew.at(window.actions, path)['kind'] == 'text':
            window.tree.setCurrentItem(item)
            window.copy()
            copied.append(ew.EventWindow.clipboard)
    hero = [{'kind': 'text', 'text': 'Me.', 'box': 1, 'ref': 0}]
    command = [{'kind': 'command', 'source': 0x03ffff}]
    ew.open_person(main, 16, index)
    for steps in [*copied, hero]:
        ew.EventWindow.clipboard = steps
        window.paste()
        assert not window.error.text()
    assert all(n['kind'] == 'say' for n in window.actions) and window.actions[-1]['speaker'] == 'hero'
    main.project.build()
    count = len(window.actions)
    ew.EventWindow.clipboard = command
    window.paste()
    assert 'copied from' in window.error.text() and len(window.actions) == count
    window.close()


def test_events_that_lead_to_themselves_are_refused(expanded):
    """Also by way of an event that is as the game has it."""
    target, caller = next((t, e) for e in sorted(tree.entries(expanded)) for t in tree.call_targets(tree.read(expanded, e)) if t in tree.shared_calls(expanded))
    if caller not in tree.shared_calls(expanded) | tree.entries(expanded):
        pytest.skip('no such pair')
    tree.change(expanded, target, [{'kind': 'continue_event', 'target': caller}])
    with pytest.raises(ValueError, match='again and again'):
        expanded.validate_expansion()


def test_the_old_axe_routes_count_as_a_change(expanded):
    from ffmq_editor import story_scenes as scene
    clean = expanded.document()
    record = scene.defaults(expanded)
    x, y = record['axe']
    record['axe'] = [x, y-1]
    record['approach'] = scene.defaults(expanded)['approach'][:-1]+[[x, y]]
    record['return'] = [[x, 14], list(scene.END)]
    scene.apply(expanded, record)
    assert tree.is_changed(expanded, kaeli(expanded)) and not tree.is_changed(expanded, npc_entry(expanded.base_rom, 1))
    tree.restore(expanded, kaeli(expanded))
    assert expanded.document() == clean
