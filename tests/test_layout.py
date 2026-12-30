"""The workspace: modes, the map list, zoom, panels and how forms react."""
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QDialog, QLabel, QMainWindow, QPushButton

from ffmq_editor.ui_kit import XL


def wheel(qapp, widget, step, modifiers=Qt.KeyboardModifier.NoModifier):
    at = QPointF(widget.rect().center())
    qapp.sendEvent(widget, QWheelEvent(at, QPointF(widget.mapToGlobal(at.toPoint())), QPoint(), QPoint(0, 120*step),
                                       Qt.MouseButton.NoButton, modifiers, Qt.ScrollPhase.NoScrollPhase, False))


def test_every_mode_shows_its_own_bar_and_panel(make_window):
    window = make_window()                      # The overworld has all modes.
    window.select_area(0)
    for name, action in window.mode_actions.items():
        assert action.isEnabled(), name
        action.trigger()
        assert window.panel_stack.currentWidget() is window.panels[name]
        assert [mode for mode, bar in window.bars.items() if bar.isVisible()] == [name]
        assert action.isChecked()


def test_overworld_modes_are_off_elsewhere(make_window):
    window = make_window()
    window.select_area(0)
    window.mode_actions['Routes'].trigger()
    window.select_area(16)
    assert not window.mode_actions['Routes'].isEnabled()
    assert not window.mode_actions['Artwork'].isEnabled()
    assert window.panel_stack.currentWidget() is not window.panels['Routes']


def test_setups_are_listed_under_their_map(make_window):
    window = make_window(16)
    first, second = window.area_items[16], window.area_items[17]
    assert first.parent() is second.parent() is not None
    window.areas.setCurrentItem(second)
    assert window.area_id == 17
    # Areas that are the same record twice only need one line.
    assert window.area_items[0].parent() is None
    assert window.area_items[0].data(0, Qt.ItemDataRole.UserRole) is not None


def test_searching_finds_setups(make_window):
    window = make_window(16)
    window.search.setText("kaeli's")
    assert not window.area_items[16].isHidden()
    assert not window.area_items[16].parent().isHidden()
    assert window.area_items[17].isHidden()
    window.search.clear()
    assert not window.area_items[17].isHidden()


def test_wheel_scrolls_and_ctrl_wheel_zooms(make_window, qapp):
    window = make_window(16)
    canvas = window.canvas
    canvas.set_zoom(3)
    qapp.processEvents()
    before = canvas.verticalScrollBar().value()
    wheel(qapp, canvas.viewport(), -1)
    assert canvas.zoom == 3 and canvas.verticalScrollBar().value() > before
    wheel(qapp, canvas.viewport(), 1, Qt.KeyboardModifier.ControlModifier)
    assert canvas.zoom == 4
    wheel(qapp, canvas.viewport(), -1, Qt.KeyboardModifier.ControlModifier)
    assert canvas.zoom == 3


def test_fit_follows_the_window_size(make_window, qapp):
    window = make_window(16)
    window.canvas.set_zoom(None)
    large = window.canvas.transform().m11()
    window.resize(1000, 640)
    qapp.processEvents()
    assert window.canvas.transform().m11() < large


def test_scrolling_a_panel_never_changes_a_field(make_window, qapp):
    window = make_window(16)
    window.tool.setCurrentText('Objects')
    window.object_editor.list.setCurrentRow(1)
    window.canvas.setFocus()
    before = window.project.objects(16)
    for field in window.object_editor.fields.values():
        value = field.value()
        wheel(qapp, field, 1)
        wheel(qapp, field, -1)
        wheel(qapp, field, -1)
        assert field.value() == value
    assert window.project.objects(16) == before


def test_object_fields_apply_at_once_and_undo(make_window):
    window = make_window(16)
    window.tool.setCurrentText('Objects')
    editor = window.object_editor
    editor.list.setCurrentRow(1)
    before = window.project.objects(16)[1]
    editor.fields['X'].setValue(editor.fields['X'].value()+1)
    after = window.project.objects(16)[1]
    assert (after[3] & 63) == (before[3] & 63)+1
    assert [i for i in range(7) if after[i] != before[i]] == [3]
    window.stack.undo()
    assert window.project.objects(16)[1] == before
    assert editor.fields['X'].value() == before[3] & 63


def test_selecting_objects_changes_nothing(make_window):
    window = make_window(16)
    window.tool.setCurrentText('Objects')
    for row in range(window.object_editor.list.count()):
        window.object_editor.list.setCurrentRow(row)
    assert not window.stack.count()


def test_raw_interaction_waits_for_its_button(make_window):
    window = make_window(16)
    window.tool.setCurrentText('Objects')
    editor = window.object_editor
    editor.list.setCurrentRow(1)
    before = window.project.objects(16)[1]
    editor.fields['Interaction ID'].setValue(before[1]+1)
    assert window.project.objects(16)[1] == before
    editor.apply.click()
    assert window.project.objects(16)[1][1] == before[1]+1


def test_position_outside_the_map_is_refused_and_shown_as_it_was(make_window, messages):
    window = make_window(16)                    # 48 tiles wide.
    window.tool.setCurrentText('Objects')
    editor = window.object_editor
    editor.list.setCurrentRow(1)
    before = window.project.objects(16)[1]
    editor.fields['X'].setValue(60)
    assert messages and window.project.objects(16)[1] == before
    assert editor.fields['X'].value() == before[3] & 63


def test_locations_are_chosen_by_name(make_window):
    window = make_window()
    window.select_area(0)
    window.tool.setCurrentText('Overworld routes')
    editor = window.world_editor
    for row in range(editor.list.count()):
        editor.list.setCurrentRow(row)
        assert editor.node.value() == editor.list.item(row).data(Qt.ItemDataRole.UserRole)
        assert editor.list.item(row).text().startswith(editor.title.text())
    assert not window.stack.count()


def test_story_changes_have_names_to_paint_on(make_window):
    window = make_window(16)
    for area in window.rom.areas:
        window.select_area(area.id)
        names = [window.target.itemText(i) for i in range(window.target.count())]
        assert all(names) and len(set(names)) == len(names)
        assert window.target.isEnabled() == (len(names) > 1)


@pytest.mark.parametrize('open_it', ['database_editor.open_database', 'metatile_editor.open_metatiles', 'event_browser.show_browser',
                                     'event_window.show_events', 'terrain_links.show_terrain_uses', 'patch_editor.show_patch_export',
                                     'rom_fixes.show_fixes', 'expansion_editor.show_expansion'])
def test_dialogs_get_the_standard_margins(make_window, qapp, open_it):
    from importlib import import_module
    window = make_window(16)
    module, name = open_it.split('.')
    getattr(import_module('ffmq_editor.'+module), name)(window)
    qapp.processEvents()
    opened = [w for w in qapp.topLevelWidgets() if w.isVisible() and w.parent() is window and isinstance(w, (QDialog, QMainWindow))]
    assert len(opened) == 1
    outer = opened[0].centralWidget() if isinstance(opened[0], QMainWindow) else opened[0]
    margins = outer.layout().contentsMargins()
    assert {margins.left(), margins.top(), margins.right(), margins.bottom()} == {XL}
    # Enter presses the main button or none, never "Close" by accident.
    assert not any(b.autoDefault() and b.text() in ('Close', 'Cancel') for b in opened[0].findChildren(QPushButton))
    opened[0].close()


def test_panel_sizes_are_remembered(make_window, qapp):
    window = make_window(16)
    window.tiles_split.setSizes([200, 500])
    qapp.processEvents()
    sizes = window.tiles_split.sizes()
    window.stack.setClean()
    window.close()
    again = make_window(16)
    assert abs(again.tiles_split.sizes()[0]-sizes[0]) < 40


def test_start_page_explains_a_project_from_a_newer_copy(make_window, qapp, folder, rom_path, messages, monkeypatch):
    import json
    from ffmq_editor import session, startup
    window = make_window(16)
    path = folder/'newer.json'
    window.project.save(path)
    session.remember_project(window.project)
    document = json.loads(path.read_text(encoding='utf-8'))
    path.write_text(json.dumps(document | {'version': 99}), encoding='utf-8')
    before = path.read_bytes()
    page = startup.WelcomeWindow()
    page.show()
    page.start()
    assert not messages and page.editor is None             # No error box in the way.
    assert 'newer.json' in page.status.text() and '99' in page.status.text()
    assert not page.resume_button.isVisible() and page.open_button.isDefault()
    page.open_button.click()                                # And a new project still opens.
    assert page.editor is not None and not page.isVisible()
    page.editor.expansion_dialog.close()
    page.editor.autosave_timer.stop()
    page.editor.stack.setClean()
    page.editor.close()
    page.editor.deleteLater()
    assert path.read_bytes() == before


def test_a_new_project_skips_a_rom_that_is_not_the_game(make_window, folder, rom_path, messages):
    from ffmq_editor import session, startup
    from ffmq_editor.versions import RELEASES
    make_window(16)
    (folder/'other.sfc').write_bytes(b'another game')
    page = startup.WelcomeWindow(str(folder/'other.sfc'))
    session.settings().setValue('session/roms/'+startup.file_release(rom_path).name.replace(' ', '_'), str(rom_path))
    session.settings().sync()
    assert startup.file_release(page.find_rom()) in RELEASES
    page.deleteLater()


def test_dialogs_cannot_shrink_until_their_texts_are_cut(make_window, qapp):
    from ffmq_editor.expansion_editor import show_expansion
    window = make_window(16)
    show_expansion(window)
    dialog = window.expansion_dialog
    qapp.processEvents()
    dialog.resize(10, 10)
    qapp.processEvents()
    for label in dialog.findChildren(QLabel):
        assert label.height() >= label.heightForWidth(label.width()), label.text()
    dialog.close()


def test_saving_never_suggests_the_name_of_another_project(make_window, folder, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    window = make_window(16)
    (folder/'My map.ffmq.json').write_text('someone else', encoding='utf-8')
    suggested = []
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', staticmethod(lambda *a, **k: (suggested.append(a[2]), (a[2], ''))[1]))
    assert window.save_project()
    assert suggested[0].endswith('My map 2.ffmq.json')
    assert (folder/'My map.ffmq.json').read_text(encoding='utf-8') == 'someone else'
    window.save_project(save_as=True)                       # Its own name is fine.
    assert suggested[1].endswith('My map 2.ffmq.json')


def test_every_shortcut_does_one_thing(make_window):
    from PySide6.QtGui import QAction
    keys = [k.toString() for a in make_window(16).findChildren(QAction) for k in a.shortcuts()]
    assert len(keys) > 20 and len(set(keys)) == len(keys)


def test_windows_open_no_larger_than_the_screen(make_window):
    from ffmq_editor.battle_enemy_editor import open_battle_enemies
    from ffmq_editor.metatile_editor import open_metatiles
    window = make_window(16)
    open_metatiles(window)
    open_battle_enemies(window)
    for tool in (window.metatile_window, window.battle_window):
        room = tool.screen().availableGeometry()
        assert tool.height() <= max(tool.minimumHeight(), room.height())
        assert tool.minimumHeight() <= 620 and tool.minimumWidth() <= 1100   # 1280 × 720 with a taskbar
        tool.close()
