"""The main window: painting, undo, autosave and the extra windows."""
import random

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QPushButton

from ffmq_editor import private_dialogue, story_scenes
from ffmq_editor.expanded_content import add_entrance, coordinate_id
from ffmq_editor.expanded_content_editor import commit
from ffmq_editor.expansion_editor import set_expansion
from ffmq_editor.new_maps import create
from ffmq_editor.project import Project
from helpers import add_npc, cells, changed, door_tile, floor_tile, npcs, paint_tiles, same


def size(window):
    attrs = window.rom.attributes[window.rom.areas[window.area_id].attributes_id]
    return attrs.width, attrs.height


def pencil(window, which=0):
    window.tool.setCurrentText('Pencil')
    window.brush = paint_tiles(window.project, window.area_id)[which]


# Painting

def test_dragging_off_each_edge_stays_in_line(make_window, mouse):
    window = make_window(16)
    width, height = size(window)
    before = cells(window)
    for path, expected in (
        (((20, 20), (width-1, 20), (width+3, 20)), {(x, 20) for x in range(20, width)}),
        (((20, 20), (0, 20), (-3, 20)), {(x, 20) for x in range(21)}),
        (((20, 20), (20, height+3)), {(20, y) for y in range(20, height)}),
        (((20, 20), (20, -3)), {(20, y) for y in range(21)}),
    ):
        pencil(window)
        mouse(window).drag(*path)
        assert changed(window, before) == expected
        window.stack.undo()
        assert cells(window) == before


def test_leaving_and_returning_does_not_cross_the_map(make_window, mouse):
    window = make_window(16)
    width, _ = size(window)
    before = cells(window)
    pencil(window)
    mouse(window).drag((width-2, 20), (width+2, 20), (width+2, 24), (width-2, 24))
    assert all(x >= width-2 for x, _ in changed(window, before))


def test_stroke_started_off_the_map_paints_nothing(make_window, mouse):
    window = make_window(16)
    width, _ = size(window)
    before = cells(window)
    pencil(window)
    mouse(window).drag((width+2, 20), (width-4, 20))
    assert not changed(window, before)
    assert not window.stack.count()


def test_selection_stops_at_the_edge(make_window, mouse):
    window = make_window(16)
    width, _ = size(window)
    window.tool.setCurrentText('Select')
    mouse(window).drag((20, 20), (25, 25), (width+3, 25))
    assert window.selection.rect == (20, 20, width-20, 6)


def test_thawed_aquaria_never_paints_the_hidden_frozen_half(make_window, mouse):
    window = make_window(25)
    before = cells(window)
    pencil(window)
    mouse(window).drag((36, 20), (10, 20))
    assert changed(window, before) == {(x, 20) for x in range(32, 37)}
    window.stack.undo()
    window.tool.setCurrentText('Select')
    mouse(window).drag((36, 20), (10, 22))
    assert window.selection.rect == (32, 20, 5, 3)


def test_object_is_not_dragged_by_a_press_outside(make_window, mouse):
    window = make_window(16)
    width, _ = size(window)
    window.tool.setCurrentText('Objects')
    obj = window.project.objects(16)[0]
    x, y = obj[3] & 63, obj[2] & 63
    pointer = mouse(window)
    pointer.press(x, y)
    pointer.release(x, y)
    pointer.drag((width+2, 5), (3, 3))
    assert window.project.objects(16)[0] == obj


# Undo

def test_undo_during_a_stroke_cancels_it(make_window, mouse):
    window = make_window(16)
    original = cells(window)
    pointer = mouse(window)
    pencil(window)
    pointer.drag((10, 10), (10, 10))
    first = cells(window)
    pencil(window, 1)
    pointer.press(10, 10)
    pointer.move(14, 10)
    window.stack.undo()
    assert cells(window) == first
    pointer.move(18, 10)
    pointer.release(18, 10)
    assert cells(window) == first and window.stack.count() == 1
    window.stack.undo()
    assert cells(window) == original
    assert window.stack.isClean() and not window.project.edits


def test_undo_menu_action_also_cancels(make_window, mouse, qapp):
    window = make_window(16)
    pointer = mouse(window)
    pencil(window)
    pointer.drag((10, 10), (10, 10))
    first = cells(window)
    pointer.press(12, 12)
    action = next(a for a in window.edit_menu.actions() if a.text().startswith('Undo'))
    assert action.isEnabled()
    action.trigger()
    assert cells(window) == first
    pointer.release(12, 12)
    action.trigger()
    assert not window.project.edits
    assert not action.isEnabled()


def test_undo_while_dragging_an_object_puts_it_back(make_window, mouse):
    window = make_window(16)
    window.tool.setCurrentText('Objects')
    objects = window.project.objects(16)
    x, y = objects[0][3] & 63, objects[0][2] & 63
    pointer = mouse(window)
    pointer.press(x, y)
    selected = window.object_editor.selected
    pointer.move(x+2, y)
    assert window.project.objects(16)[selected] != objects[selected]
    window.stack.undo()
    pointer.move(x+4, y)
    pointer.release(x+4, y)
    assert window.project.objects(16) == objects
    assert not window.stack.count()


def test_redo_is_ignored_during_a_stroke(make_window, mouse):
    window = make_window(16)
    pointer = mouse(window)
    pencil(window)
    pointer.drag((10, 10), (10, 10))
    window.stack.undo()
    pencil(window, 1)
    pointer.press(10, 10)
    window.stack.redo()
    pointer.release(10, 10)
    window.stack.undo()
    assert not window.project.edits and window.stack.isClean()


@pytest.mark.parametrize('seed', range(4))
def test_random_strokes_and_undos_leave_nothing_behind(make_window, mouse, seed):
    window = make_window(16)
    width, height = size(window)
    pick = random.Random(seed)
    pointer = mouse(window)
    for _ in range(12):
        pencil(window, pick.randrange(4))
        pointer.press(pick.randrange(-2, width+2), pick.randrange(-2, height+2))
        for _ in range(pick.randrange(4)):
            pointer.move(pick.randrange(-2, width+2), pick.randrange(-2, height+2))
            if pick.random() < .25:
                pick.choice((window.stack.undo, window.stack.redo))()
        pointer.release(pick.randrange(-2, width+2), pick.randrange(-2, height+2))
        if pick.random() < .3:
            window.stack.undo()
    done, index = dict(window.project.edits), window.stack.index()
    while window.stack.canUndo():
        window.stack.undo()
    assert not window.project.edits
    while window.stack.index() < index:
        window.stack.redo()
    assert window.project.edits == done


# Edits that would leave a project that cannot be saved

@pytest.fixture
def speaking(make_window):
    """An NPC whose event makes another, added object speak."""
    window = make_window(0, True)
    project = window.project
    area, index = next((a, i) for a, i in npcs(project) if len(project.rom.areas[a].objects) < 12 and project.rom.areas[a].offset in project.rom.structural_object_sets)
    added = []
    commit(window, lambda: added.append(add_npc(project, area)), 'add')
    commit(window, lambda: private_dialogue.assign_record(project, area, index, {'actions': [
        {'kind': 'say', 'text': 'Hi', 'speaker': 'object', 'speaker_area': area, 'speaker_object': added[0]}]}), 'event')
    window.select_area(area)
    window.tool.setCurrentText('Objects')
    window.stack.setClean()
    return window


def test_removing_a_speaker_is_refused(speaking, messages, folder):
    project = speaking.project
    before = project.document()
    count = speaking.stack.count()
    speaking.object_editor.remove_last()
    assert messages[-1][0] == 'warning' and 'speaker' in messages[-1][1]
    assert project.document() == before
    assert speaking.stack.count() == count and speaking.stack.isClean()
    project.save(folder/'ok.json')


def test_copying_a_speaker_is_refused_and_keeps_the_selection(speaking, messages):
    editor = speaking.object_editor
    editor.list.setCurrentRow(editor.list.count()-1)
    selected = editor.selected
    objects = speaking.project.objects(speaking.area_id)
    editor.append_copy()
    assert messages and speaking.project.objects(speaking.area_id) == objects
    assert editor.selected == selected


def test_dragging_kaeli_after_the_axe_scene_is_refused(make_window, mouse, messages):
    window = make_window(16, True)
    project = window.project
    commit(window, lambda: story_scenes.apply(project, story_scenes.defaults(project)), 'scene')
    window.project.flags.add(project.objects(16)[1][0])
    window.tool.setCurrentText('Objects')
    window.object_editor.list.setCurrentRow(1)
    objects = project.objects(16)
    x, y = objects[1][3] & 63, objects[1][2] & 63
    mouse(window).drag((x, y), (x+2, y))
    assert messages[-1][0] == 'warning'
    assert project.objects(16) == objects
    project.document()


def test_every_refusal_still_allows_other_edits(speaking):
    speaking.object_editor.remove_last()
    count = speaking.stack.count()
    speaking.commit_changes({('palette', 0, 1): (speaking.project.get(('palette', 0, 1)), 5)}, 'color')
    assert speaking.stack.count() == count+1


def test_project_that_is_already_invalid_can_still_be_edited(make_window):
    window = make_window(16)
    window.project.private_dialogues = {6*256+227: {'text': 'x'}}   # Needs expansion.
    window.commit_changes({('palette', 0, 1): (window.project.get(('palette', 0, 1)), 5)}, 'color')
    assert window.project.get(('palette', 0, 1)) == 5


# Autosave

def recovery_files(folder):
    return list(folder.glob('*.autosave.json'))


def test_autosave_reports_a_project_it_cannot_write(make_window, folder):
    window = make_window(16)
    window.commit_changes({('palette', 0, 1): (window.project.get(('palette', 0, 1)), 5)}, 'color')
    window.autosave()
    saved = recovery_files(folder)
    assert len(saved) == 1
    good = saved[0].read_bytes()
    window.project.private_dialogues = {6*256+227: {'text': 'x'}}
    window.autosave()
    assert 'Autosave failed' in window.statusBar().currentMessage()
    assert saved[0].read_bytes() == good


def test_autosave_can_be_recovered(make_window, folder, save_as, messages):
    window = make_window(16, True)
    commit(window, lambda: create(window.project, 16, 'New', floor_tile(window.project, 16)), 'map')
    window.autosave()
    expected = window.project
    messages.answer = QMessageBox.StandardButton.Discard
    save_as(recovery_files(folder)[0])
    window.recover_autosave()
    assert window.project is not expected and same(window.project, expected)
    assert window.project.path is None and not window.stack.isClean()


# Expansion

def test_original_size_is_refused_while_a_place_is_renamed(make_window, messages):
    from ffmq_editor.world_expansion import rename_spot
    window = make_window(0, True)
    commit(window, lambda: rename_spot(window.project, 23, 'Hill'), 'rename')
    assert not set_expansion(window, False)
    assert window.project.expanded and messages[-1][0] == 'information'
    window.project.document()


def test_original_size_can_be_restored_when_nothing_needs_it(make_window):
    window = make_window(0, True)
    assert set_expansion(window, False)
    assert not window.project.expanded
    window.stack.undo()
    assert window.project.expanded


def test_entrances_dragged_and_added_in_the_window_save_and_open(make_window, mouse, folder, save_as):
    window = make_window(16, True)
    project = window.project
    door = door_tile(project, 16)
    commit(window, lambda: add_entrance(project, 16, 20, 20, bytes((2, 5, 5)), door), 'first')
    window.tool.setCurrentText('Entrances')
    mouse(window).drag((20, 20), (22, 20))
    assert project.fixed('coordinate', coordinate_id(0))[:2] == bytes((22, 20))
    commit(window, lambda: add_entrance(project, 16, 20, 20, bytes((2, 6, 6)), door), 'second')
    save_as(folder/'doors.json')
    assert window.save_project()
    window.open_project()
    assert window.project is not project and same(window.project, project)


# Other windows

def new_map(window):
    assert commit(window, lambda: create(window.project, 16, 'New', floor_tile(window.project, 16)), 'map')
    return len(window.project.rom.areas)-1


def open_both(window):
    from ffmq_editor.metatile_editor import open_metatiles
    from ffmq_editor.pixel_editor import open_pixels
    open_metatiles(window)
    open_pixels(window, window.area_id, 3)


@pytest.mark.parametrize('closed', [False, True])
def test_graphics_windows_follow_new_maps(make_window, closed):
    window = make_window(16, True)
    open_both(window)
    if closed:
        window.metatile_window.close()
        window.pixel_window.close()
    area = new_map(window)
    window.select_area(area)
    open_both(window)
    assert window.metatile_window.area_id == area
    assert window.pixel_window.area.currentData() == area
    if closed:
        window.metatile_window.close()
        window.pixel_window.close()
    window.stack.undo()                       # Takes the map away again.
    assert window.area_id < 108 and not window._refreshing
    open_both(window)
    assert window.metatile_window.area_id < 108
    assert window.pixel_window.area.currentData() < 108
    window.stack.redo()
    window.select_area(area)
    assert window.heading.text() == 'New'


def test_graphics_windows_survive_opening_another_project(make_window, folder, save_as):
    window = make_window(16, True)
    new_map(window)
    window.select_area(108)
    open_both(window)
    Project(window.project.base_rom).save(folder/'plain.json')
    window.stack.setClean()
    save_as(folder/'plain.json')
    window.open_project()
    assert window.area_id == 0 and window.metatile_window.context.count() == 108
    open_both(window)


def test_closed_windows_are_not_redrawn(make_window, monkeypatch):
    from ffmq_editor.database_editor import open_database
    window = make_window(16)
    open_both(window)
    open_database(window)
    seen = []
    for name in ('metatile_window', 'pixel_window', 'database_window'):
        child = getattr(window, name)
        method = 'project_changed' if name == 'database_window' else 'refresh'
        monkeypatch.setattr(child, method, lambda *a, name=name: seen.append(name))
    window.refresh()
    assert sorted(seen) == ['database_window', 'metatile_window', 'pixel_window']
    seen.clear()
    for name in ('metatile_window', 'pixel_window', 'database_window'):
        getattr(window, name).close()
    window.refresh()
    assert not seen


def test_reopened_database_shows_current_values(make_window):
    from ffmq_editor.database_editor import open_database
    window = make_window()
    open_database(window)
    window.database_window.close()
    old = window.project.get(('monster_stat', 0, 2))
    window.commit_changes({('monster_stat', 0, 2): (old, old ^ 1)}, 'attack')
    open_database(window)
    assert next(w.value() for f, w, _ in window.database_window.controls if f.label == 'Attack') == old ^ 1


# Destination picker

@pytest.fixture
def picker(make_window):
    from ffmq_editor.entrance_destination import DestinationDialog
    window = make_window(16)
    applied = []
    dialog = DestinationDialog(window, bytes((16, 5, 5)), lambda raw: applied.append(raw) or True)
    dialog.show()

    def type_name(text):
        line = dialog.target.lineEdit()
        line.selectAll()
        QTest.keyClicks(line, text)
    return dialog, applied, type_name


def test_picker_uses_a_typed_name(picker, base_rom):
    dialog, applied, type_name = picker
    type_name(dialog.target.itemText(40).lower())
    dialog.apply_button.click()
    assert applied[0][0] == 40


def test_picker_uses_the_only_match(picker):
    dialog, applied, type_name = picker
    type_name('$28')
    dialog.apply_button.click()
    assert applied[0][0] == 0x28


@pytest.mark.parametrize('text', ['e', 'no such place', ''])
def test_picker_refuses_an_unclear_name(picker, text):
    dialog, applied, type_name = picker
    type_name(text)
    if not text:
        dialog.target.lineEdit().clear()
    dialog.apply_button.click()
    assert not applied and dialog.isVisible()
    assert dialog.problem.text()


def test_picker_unchanged_keeps_its_map(picker):
    dialog, applied, _ = picker
    dialog.apply_button.click()
    assert applied == [bytes((16, 5, 5))]


def test_enter_in_the_name_box_does_not_apply(picker):
    dialog, applied, type_name = picker
    type_name('$28')
    QTest.keyClick(dialog.target.lineEdit(), Qt.Key.Key_Return)
    assert not applied and dialog.target.currentData() == 0x28


# Encounters

def test_edit_lineup_keeps_unapplied_changes(make_window):
    window = make_window()
    editor = window.content_editor
    editor.tabs.setCurrentIndex(2)
    editor.encounter.setValue(5)
    editor.variants[0].setValue(77)
    editor.edit_variant(editor.variants[1].value())
    assert editor.variants[0].value() == 77
    assert editor.formation.value() == editor.variants[1].value()
    editor.settings.setValue(editor.settings.value() ^ 1)
    changed_settings = editor.settings.value()
    editor.variants[2].setValue(78)
    editor.commit_encounter()
    assert editor.settings.value() == changed_settings
    assert window.project.fixed('encounter', 5)[0] == 77
    window.stack.undo()
    assert editor.variants[0].value() == window.project.fixed('encounter', 5)[0] != 77


# Labels and export

def test_png_of_aquaria_matches_the_screen(make_window, folder, save_as):
    from PySide6.QtGui import QImage
    window = make_window(25)
    save_as(folder/'aquaria')
    window.export_png()
    image = QImage(str(folder/'aquaria.png'))
    assert (image.width(), image.height()) == (512, 512)
    save_as(folder/'full.png')
    window.full_aquaria.setChecked(True)
    window.export_png()
    assert QImage(str(folder/'full.png')).width() == 1024


def test_labels_have_no_garbled_or_swallowed_characters(make_window):
    window = make_window()
    editor = window.world_editor
    text = editor.info.text()+editor.steps.horizontalHeaderItem(1).text()
    assert not set(text) & set('Ââ†€') - {'→'}
    for button in window.findChildren(QPushButton):
        assert ' & ' not in button.text(), button.text()


def test_typing_in_the_map_list_finds_a_map(make_window, qapp):
    window = make_window(16)
    window.activateWindow()
    window.areas.setFocus()
    QTest.keyClicks(window.areas, 'wi')
    assert window.tool.currentText() == 'Pencil'
    assert window.areas.currentItem().text(0).startswith('Wi')
    window.canvas.setFocus()
    QTest.keyClicks(window.canvas, 's')
    assert window.tool.currentText() == 'Select'
