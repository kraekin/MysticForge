"""Battle enemy graphics: what is read from the ROM, and the window that edits it."""
import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QColor, QImage
from PySide6.QtTest import QTest

from ffmq_editor.battle_art import ENEMIES, colors, picture, read
from ffmq_editor.project import Project
from ffmq_editor.resources import BATTLE_ART, span
from ffmq_editor.rom import FormatError

DARK_KING = 80


@pytest.fixture(scope='module')
def enemies(base_rom):
    return [read(base_rom.data, i) for i in range(ENEMIES)]


@pytest.fixture
def editor(make_window, qapp):
    window = make_window()
    next(a for a in window.findChildren(QAction) if a.text() == 'Battle enemy graphics…').trigger()
    qapp.processEvents()
    return window.battle_window


def edits(editor):
    return {k: v for k, v in editor.w.project.edits.items() if k[0] == 'battle_graphic'}


def paint(editor, x, y):
    QTest.mouseClick(editor.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x*36+18, y*36+18))


# What the ROM says

def test_the_tiles_of_all_enemies_fill_the_art_exactly(enemies):
    """No tile missing and none too many, so nothing else can be drawn over."""
    stored = sorted({t for e in enemies for t in e.tiles})
    assert stored == [t for low, high in BATTLE_ART for t in range(low, high, 24)]
    assert all(span('battle_graphic', t) == (t, 24) for t in stored)


@pytest.mark.parametrize('place', [0x48460, 0x485F5-24, 0x485F6, 0x4FB9D, 0x50000, 0x50618-24, 0x57DD0, 0x5971C-24, 0x5EB4C])
def test_anything_outside_the_art_is_refused(project, place):
    with pytest.raises(FormatError):
        project.set(('battle_graphic', place, 0), 1)


def test_every_pose_only_uses_tiles_of_its_enemy(enemies):
    for enemy in enemies:
        assert len(enemy.poses) in (2, 3, 4)
        assert set().union(*(p.own for p in enemy.poses)) == set(enemy.tiles)
        for pose in enemy.poses:
            assert pose.cells and {t for t, _ in pose.cells.values()} <= set(enemy.tiles)
            assert max(pose.cells) < enemy.columns*enemy.rows


def test_enemies_have_their_own_colours(base_rom, enemies):
    """Brownie, Mintmint and Red Cap: one drawing with three palettes."""
    hats = []
    for enemy in enemies[:3]:
        rgba = picture(base_rom.data, enemy.poses[0].cells, enemy.columns, enemy.rows)
        hats.append(tuple(int(v) for v in rgba[14, 24, :3]))
    assert hats[0][0] > hats[0][1] > hats[0][2]
    assert hats[1][1] > max(hats[1][0], hats[1][2])
    assert hats[2][0] > 2*max(hats[2][1], hats[2][2])


def test_dark_king_uses_a_new_palette_for_his_forms(enemies):
    king = enemies[DARK_KING]
    assert (king.columns, king.rows, len(king.tiles)) == (28, 10, 598)
    assert [{p for _, p in pose.cells.values()} for pose in king.poses] == [{40, 41}, {40, 42}, {40, 43}, {40, 43}]


def test_a_later_pose_keeps_what_it_does_not_replace(enemies):
    first, second = enemies[0].poses
    assert len(second.own) == 10
    assert {t for t, _ in second.cells.values()} - second.own < first.own


# The window

def test_every_enemy_and_pose_can_be_shown(editor):
    for row in range(ENEMIES):
        editor.list.setCurrentRow(row)
        for pose in range(editor.pose.count()):
            editor.pose.setCurrentIndex(pose)
            assert editor.resource in editor.enemies[row].tiles
            assert len(set(editor.enemies[row].tiles) | {t for t, _ in editor.cells.values()}) == len(editor.enemies[row].tiles)
    assert not edits(editor)


def test_painting_changes_one_tile_and_undo_restores_it(editor, folder, base_rom):
    before = editor.w.project.build()[0]
    editor.choose_color((int(editor.pixels[0, 0])+1) % 8)
    paint(editor, 0, 0)
    after = editor.w.project.build()[0]
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b and not 0x7FDC <= i < 0x7FE0]
    assert changed and all(editor.resource <= i < editor.resource+24 for i in changed)
    editor.w.project.save(folder/'enemy.json')
    assert Project.load(base_rom, folder/'enemy.json').edits == editor.w.project.edits
    editor.undo()
    assert editor.w.project.build()[0] == before


def test_pick_colour_does_not_paint(editor):
    editor.choose_color((int(editor.pixels[7, 7])+1) % 8)
    editor.tool.setCurrentText('Pick colour')
    paint(editor, 7, 7)
    assert editor.color == editor.pixels[7, 7] and not edits(editor)


def test_a_click_on_the_picture_picks_that_tile(editor):
    cell = max(editor.cells)
    left, top, size = editor.view.place()
    QTest.mouseClick(editor.view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(left+cell % editor.columns*size+3, top+cell//editor.columns*size+3))
    assert editor.resource == editor.cells[cell][0] and editor.view.selected == cell


def test_the_picture_follows_the_brush(editor):
    editor.choose_color(1)
    shown = editor.view.image.copy()
    draft = np.full((8, 8), 1, np.uint8)
    editor.canvas.draft = draft
    editor.canvas._notify()
    x, y = editor.view.selected % editor.columns*8, editor.view.selected//editor.columns*8
    assert editor.view.image.pixelColor(x, y).getRgb()[:3] == tuple(editor.colors[1])
    editor.canvas.cancel()
    assert editor.view.image == shown and not edits(editor)


def test_copy_paste_flip_and_restore(editor):
    first = editor.pixels.copy()
    editor.copy()
    editor.pick_cell(max(editor.cells))
    original = editor.pixels.copy()
    editor.paste()
    assert (editor.pixels == first).all()
    editor.commit(editor.pixels[:, ::-1].copy(), 'Flip')
    assert (editor.pixels == first[:, ::-1]).all()
    editor.restore()
    assert (editor.pixels == original).all() and not edits(editor)


def test_names_and_search(editor):
    editor.search.setText('dark k')
    assert [i for i in range(ENEMIES) if not editor.list.item(i).isHidden()] == [DARK_KING]


def test_enemies_that_share_a_drawing_are_named(editor):
    assert 'Mintmint, Red Cap' in editor.info.text()


# PNG

@pytest.mark.parametrize('row,pose', [(0, 0), (0, 1), (0x35, 0), (0x4C, 3), (DARK_KING, 0), (DARK_KING, 3), (DARK_KING, 4)])
def test_an_exported_picture_imports_without_a_change(editor, folder, save_as, row, pose):
    editor.list.setCurrentRow(row)
    editor.pose.setCurrentIndex(pose)
    save_as(folder/'enemy.png')
    editor.export_png()
    editor.import_png()
    assert not edits(editor) and 'nothing changed' in editor.feedback.text()


def test_all_palettes_survive_a_round_trip(editor, folder, save_as):
    save_as(folder/'enemy.png')
    for row in range(0, ENEMIES, 4):
        editor.list.setCurrentRow(row)
        editor.export_png()
        editor.import_png()
        assert not edits(editor)


def test_a_painted_picture_is_imported_as_one_undo_step(editor, folder, save_as):
    save_as(folder/'enemy.png')
    editor.export_png()
    image = QImage(str(folder/'enemy.png')).convertToFormat(QImage.Format.Format_RGBA8888)
    cell = min(editor.cells)
    x, y = cell % editor.columns*8, cell//editor.columns*8
    palette = colors(editor.w.rom.data, editor.cells[cell][1])
    wanted = (int(editor.pixels[7, 7])) % 7+1
    image.setPixelColor(x+7, y+7, QColor(*palette[wanted]))
    image.setPixelColor(0, 0, QColor(255, 255, 255))
    image.save(str(folder/'enemy.png'))
    editor.import_png()
    assert editor.pixels[7, 7] == wanted
    assert 'no tile there: 1.' in editor.feedback.text()
    editor.undo()
    assert not edits(editor)


def test_a_picture_of_another_size_is_refused(editor, folder, save_as, messages):
    image = QImage(16, 16, QImage.Format.Format_RGBA8888)
    image.fill(0)
    image.save(str(folder/'small.png'))
    save_as(folder/'small.png')
    editor.import_png()
    assert messages and '48 × 48' in messages[-1][1] and not edits(editor)
