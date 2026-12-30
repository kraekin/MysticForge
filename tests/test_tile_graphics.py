"""The tile graphics window: drawing on whole tiles, putting them together, PNG pictures."""
import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QColorDialog, QFileDialog

from ffmq_editor.metatile_editor import ALONE, BESIDE, MAP, composition
from ffmq_editor.pixels import encode_3bpp, resource_for
from ffmq_editor.render import color_rgb, decode_3bpp

LEFT, RIGHT = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton
NONE = Qt.KeyboardModifier.NoModifier


@pytest.fixture
def editor(make_window, qapp):
    window = make_window(16)
    next(a for a in window.findChildren(QAction) if a.text() == 'Tile graphics…').trigger()
    qapp.processEvents()
    return window.metatile_window


def edits(editor, *kinds):
    return {k: v for k, v in editor.w.project.edits.items() if not kinds or k[0] in kinds}


def spot(editor, x, y):
    left, top, zoom = editor.canvas.place()
    return QPoint(left+x*zoom+zoom//2, top+y*zoom+zoom//2)


def click(editor, x, y, button=LEFT):
    QTest.mouseClick(editor.canvas, button, NONE, spot(editor, x, y))


def shown(editor):
    """The colour numbers of the tile, taken from the project and not from the window."""
    project, area = editor.w.project, editor.area_id
    graphics, bits = composition(project, project.tileset(area), editor.tile)
    out = np.zeros((16, 16), dtype=np.uint8)
    for q, slot in enumerate(graphics):
        a = decode_3bpp(project.fixed('terrain_graphic', resource_for(project.rom, area, slot)))
        out[q//2*8:q//2*8+8, q % 2*8:q % 2*8+8] = a[:, ::-1] if bits >> q & 1 else a
    return out


def find_tile(editor, wanted):
    return next(t for t in range(128) if wanted(editor.parts[t], int(editor.bits[t])))


def plain(parts, bits):
    return len(set(parts)) == 4 and not bits & 15


# What is shown

def test_opens_on_the_tile_of_the_main_window(make_window):
    from ffmq_editor.metatile_editor import open_metatiles
    window = make_window(16)
    window.tiles.setCurrentRow(7)
    open_metatiles(window)
    editor = window.metatile_window
    assert editor.area_id == 16 and editor.tile == 7 and editor.metatiles.currentRow() == 7
    window.tiles.setCurrentRow(9)
    open_metatiles(window)
    assert editor.tile == 9 and editor.heading.text() == 'Tile $09'


def test_every_map_shows_the_tiles_of_the_renderer(editor):
    """What is drawn on is what the map is drawn with, on every map."""
    editor.view.setCurrentIndex(MAP)
    for area in editor.w.rom.areas:
        editor.show_area(area.id, 1)
        atlas = editor.w.renderer.metatiles(editor.w.project, area.id)[0]
        plain_atlas = editor.tiles_sheet(np.arange(128).reshape(8, 16)).rgba(editor.pieces, editor.colors)
        for tile in range(128):
            seen = editor.shows[tile]
            y, x = seen//16*16, seen % 16*16
            assert (plain_atlas[y:y+16, x:x+16] == atlas[tile]).all()


def test_only_tiles_on_the_map(editor):
    editor.only_used.setChecked(True)
    used = set(np.unique(editor.map))
    assert {i for i in range(128) if not editor.metatiles.item(i).isHidden()} == used | {editor.tile}
    editor.only_used.setChecked(False)
    assert not any(editor.metatiles.item(i).isHidden() for i in range(128))


def test_looking_around_changes_nothing(editor):
    for tab in range(3):
        editor.tabs.setCurrentIndex(tab)
        for view in (ALONE, BESIDE, MAP):
            editor.view.setCurrentIndex(view)
            for tile in (0, 5, 7, 127):
                editor.metatiles.setCurrentRow(tile)
    editor.next_place()
    editor.lists.setCurrentIndex(1)
    for piece in (0, 0x92, 255):
        editor.pieces_list.setCurrentRow(piece)
    assert not edits(editor) and not editor.w.stack.count()


# Drawing

@pytest.mark.parametrize('view', [ALONE, BESIDE, MAP])
@pytest.mark.parametrize('x,y', [(0, 0), (15, 0), (3, 12), (9, 9)])
def test_a_click_paints_the_pixel_under_it(editor, view, x, y):
    editor.metatiles.setCurrentRow(7)
    editor.view.setCurrentIndex(view)
    before = shown(editor)
    left, top = {ALONE: (0, 0), BESIDE: (16, 16), MAP: (editor.cell[1]*16, editor.cell[0]*16)}[view]
    color = int(before[y, x]) % 7+1
    editor.pick(top//8+y//8, left//8+x//8)
    editor.choose_color(color)
    click(editor, left+x, top+y)
    after = shown(editor)
    assert editor.tile == 7 and after[y, x] == color
    assert (after != before).sum() == 1 and editor.w.stack.count() == 1
    editor.undo()
    assert (shown(editor) == before).all() and not edits(editor)


def test_mirrored_quarters_change_together_while_drawing(editor):
    for area in range(16, 108):
        editor.show_area(area, 1)
        try:
            tile = find_tile(editor, lambda p, b: p[0] == p[1] and b & 3 == 2 and not b & 128)
            break
        except StopIteration:
            continue
    editor.metatiles.setCurrentRow(tile)
    before = shown(editor)
    color = int(before[2, 1]) % 7+1
    editor.choose_color(color)
    QTest.mousePress(editor.canvas, LEFT, NONE, spot(editor, 1, 2))
    live = editor.canvas.sheet.numbers(editor.canvas.draft)
    assert live[2, 1] == live[2, 14] == color and not edits(editor)
    QTest.mouseRelease(editor.canvas, LEFT, NONE, spot(editor, 1, 2))
    after = shown(editor)
    assert after[2, 1] == after[2, 14] == color and (after != before).sum() == 2


def test_a_stroke_crosses_quarters_and_is_one_step(editor):
    tile = find_tile(editor, lambda p, b: plain(p, b) and len({int(editor.defaults[s]) for s in p}) == 1)
    editor.metatiles.setCurrentRow(tile)
    editor.choose_color(5)
    QTest.mousePress(editor.canvas, LEFT, NONE, spot(editor, 4, 4))
    QTest.mouseMove(editor.canvas, spot(editor, 11, 11))
    QTest.mouseRelease(editor.canvas, LEFT, NONE, spot(editor, 11, 11))
    assert all(shown(editor)[i, i] == 5 for i in range(4, 12)) and editor.w.stack.count() == 1


def test_a_quarter_with_other_colours_is_not_painted_by_surprise(editor):
    def two_palettes(parts, bits):
        return not bits & 128 and (editor.colors[editor.defaults[parts[0]]] != editor.colors[editor.defaults[parts[3]]]).any()
    for area in range(1, 108):
        editor.show_area(area, 1)
        try:
            tile = find_tile(editor, two_palettes)
            break
        except StopIteration:
            continue
    editor.metatiles.setCurrentRow(tile)
    editor.pick(0, 0)
    editor.choose_color(1)
    click(editor, 12, 12)
    assert not edits(editor) and editor.quarter == 3 and 'other colours' in editor.feedback.text()
    editor.choose_color(int(shown(editor)[12, 12]) % 7+1)
    click(editor, 12, 12)
    assert edits(editor)
    # A stroke stays among the quarters with its colours.
    editor.w.stack.undo()
    before = shown(editor)
    editor.choose_color(int(before[12, 12]) % 7+1)
    QTest.mousePress(editor.canvas, LEFT, NONE, spot(editor, 12, 12))
    QTest.mouseMove(editor.canvas, spot(editor, 3, 3))
    QTest.mouseRelease(editor.canvas, LEFT, NONE, spot(editor, 3, 3))
    assert (shown(editor)[:8, :8] == before[:8, :8]).all()


def test_fill_stays_inside_the_tile(editor):
    editor.metatiles.setCurrentRow(7)
    editor.view.setCurrentIndex(BESIDE)
    before = shown(editor)
    number = int(before[3, 5])
    editor.choose_color(number % 7+1)
    editor.tools.buttons()[2].click()
    click(editor, 16+5, 16+3)
    after = shown(editor)
    assert after[3, 5] == number % 7+1
    changed = after != before
    assert changed.sum() > 10 and (before[changed] == number).all()
    assert editor.w.stack.count() == 1


def test_picking_a_colour_never_paints(editor):
    editor.metatiles.setCurrentRow(7)
    editor.choose_color(0)
    click(editor, 5, 3, RIGHT)
    assert editor.color == shown(editor)[3, 5] != 0
    editor.tools.buttons()[3].click()
    click(editor, 5, 10)
    assert editor.color == shown(editor)[10, 5] and not edits(editor)


def test_escape_and_undo_drop_an_unfinished_stroke(editor):
    editor.metatiles.setCurrentRow(7)
    for stop in (lambda: QTest.keyClick(editor.canvas, Qt.Key.Key_Escape), editor.undo):
        editor.choose_color(int(shown(editor)[3, 5]) % 7+1)
        QTest.mousePress(editor.canvas, LEFT, NONE, spot(editor, 5, 3))
        assert editor.canvas.draft is not None
        stop()
        assert editor.canvas.draft is None
        QTest.mouseRelease(editor.canvas, LEFT, NONE, spot(editor, 5, 3))
        assert not edits(editor)


def test_clicking_a_neighbour_on_the_map_moves_on_to_it(editor):
    editor.metatiles.setCurrentRow(7)
    editor.view.setCurrentIndex(MAP)
    grid, center = editor.tile_grid(), editor.center
    r, c = next((r, c) for r in range(5) for c in range(5) if grid[r, c] != 7)
    editor.tools.buttons()[3].click()
    click(editor, c*16+3, r*16+3)
    assert editor.tile == grid[r, c] and editor.center == center and editor.cell == (r, c)
    assert editor.map[editor.spots[editor.spot]] == editor.tile


def test_the_tiles_that_change_too_are_named(editor):
    """Compared with drawing on the tile and looking at what really changed."""
    editor.metatiles.setCurrentRow(7)
    editor.set_whole(False)
    editor.pick(0, 0)
    told = {editor.also.item(i).data(Qt.ItemDataRole.UserRole) for i in range(editor.also.count())}
    before = [editor.w.renderer.metatiles(editor.w.project, a.id)[0] for a in editor.w.rom.areas]
    maps = {editor.references.item(i).data(Qt.ItemDataRole.UserRole) for i in range(editor.references.count())}
    sheet = editor.tiles_sheet(np.arange(128).reshape(8, 16))
    old = sheet.numbers(editor.pieces)
    editor.choose_color(int(shown(editor)[3, 5]) % 7+1)
    click(editor, 5, 3)
    new = editor.tiles_sheet(np.arange(128).reshape(8, 16)).numbers(editor.pieces)
    changed = {int(t) for t in range(128) if (new != old)[t//16*16:t//16*16+16, t % 16*16:t % 16*16+16].any()}
    assert changed == told | {7}
    really = {a.id for a, b in zip(editor.w.rom.areas, before) if (editor.w.renderer.metatiles(editor.w.project, a.id)[0] != b).any()}
    assert really and really <= maps


# Copying, turning, restoring

def test_copy_and_paste_a_tile(editor):
    tile = find_tile(editor, plain)
    editor.metatiles.setCurrentRow(7)
    wanted = shown(editor)
    QTest.keyClick(editor, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    editor.metatiles.setCurrentRow(tile)
    QTest.keyClick(editor, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert (shown(editor) == wanted).all() and editor.w.stack.count() == 1
    assert not edits(editor, 'metatile_graphics', 'metatile_attributes')


def test_paste_works_on_what_was_copied(editor):
    editor.metatiles.setCurrentRow(7)
    editor.set_whole(False)
    editor.pick(1, 0)
    wanted = shown(editor)[8:, :8]
    editor.copy()
    editor.pick(0, 1)
    editor.set_whole(True)
    editor.paste()
    assert not editor.whole and (shown(editor)[:8, 8:] == wanted).all()


@pytest.mark.parametrize('tile', [5, 7, 24, 41])
def test_mirroring_a_tile_changes_no_other_tile(editor, tile):
    editor.metatiles.setCurrentRow(tile)
    before = shown(editor)
    everything = editor.tiles_sheet(np.arange(128).reshape(8, 16)).numbers(editor.pieces)
    editor.mirror()
    assert (shown(editor) == before[:, ::-1]).all() and not edits(editor, 'terrain_graphic')
    now = editor.tiles_sheet(np.arange(128).reshape(8, 16)).numbers(editor.pieces)
    now[tile//16*16:tile//16*16+16, tile % 16*16:tile % 16*16+16] = everything[tile//16*16:tile//16*16+16, tile % 16*16:tile % 16*16+16]
    assert (now == everything).all()
    editor.mirror()
    assert not edits(editor)


def test_upside_down_and_restore(editor):
    editor.metatiles.setCurrentRow(find_tile(editor, plain))
    before = shown(editor)
    editor.flip()
    assert (shown(editor) == before[::-1]).all()
    editor.mirror()
    editor.set_whole(True)
    editor.restore()
    assert (shown(editor) == before).all() and not edits(editor)


def test_a_drawing_that_cannot_fit_is_reported(editor):
    """Two quarters with the same piece cannot be given different drawings."""
    editor.metatiles.setCurrentRow(next(t for t in range(1, 128) if len(set(editor.parts[t])) == 1))
    editor.clipboard = np.arange(256, dtype=np.uint8).reshape(16, 16)//40
    editor.paste()
    assert 'could not get the new drawing' in editor.feedback.text()


# Putting tiles together

def test_put_a_tile_together(editor):
    editor.metatiles.setCurrentRow(7)
    editor.tabs.setCurrentIndex(1)
    click(editor, 12, 3)
    assert editor.quarter == 1 and not edits(editor)
    editor.graphics.itemClicked.emit(editor.graphics.item(0x20))
    editor.mirrored.click()
    editor.palette_box.setCurrentIndex(4)
    graphics, bits = composition(editor.w.project, editor.tileset, 7)
    assert graphics[1] == 0x20 and bits >> 1 & 1 and bits & 0xF0 == 0x80 | 3 << 4
    assert not edits(editor, 'terrain_graphic') and editor.w.stack.count() == 3
    editor.restore_pieces()
    assert not edits(editor)


def test_pieces_are_looked_at_without_changing_the_tile(editor):
    """In the old window a click on a piece put it into the tile at once."""
    editor.lists.setCurrentIndex(1)
    editor.pieces_list.setCurrentRow(0x92)
    assert editor.heading.text() == 'Piece $92' and not editor.assembly.isEnabled() and not edits(editor)
    resource = int(editor.resources[0x92])
    before = decode_3bpp(editor.w.project.fixed('terrain_graphic', resource))
    editor.choose_color(int(before[6, 2]) % 7+1)
    click(editor, 2, 6)
    after = decode_3bpp(editor.w.project.fixed('terrain_graphic', resource))
    assert (after != before).sum() == 1 and after[6, 2] == editor.color
    assert {k[1] for k in edits(editor)} == {resource}


def test_frames_of_an_animation_can_be_reached(editor):
    animation = editor.w.renderer.animation
    area, slot, frames = next((a.id, p[0], p[3]) for a in editor.w.rom.areas for p in animation.tile_program(a.header[3] >> 4) if p[2] == 0 and p[3])
    editor.show_area(area, 1)
    editor.follow(f'piece:{slot}')
    assert editor.single and editor.piece == slot
    assert editor.animated.isVisible() and all(f'${f:02X}' in editor.animated.text() for f in frames)
    # Drawing on a frame changes the tiles that are animated with it.
    tiles = {t for t in range(128) if slot in editor.parts[t]}
    editor.follow(f'piece:{frames[-1]}')
    assert tiles <= {editor.also.item(i).data(Qt.ItemDataRole.UserRole) for i in range(editor.also.count())}


def test_changing_a_colour(editor, monkeypatch):
    editor.metatiles.setCurrentRow(7)
    editor.choose_color(3)
    row = editor.palette_row
    monkeypatch.setattr(QColorDialog, 'getColor', lambda *a, **k: QColor(255, 0, 0))
    editor.recolor.click()
    assert editor.w.project.get(('palette', editor.state.palette, row*8+3)) == 31
    assert tuple(editor.colors[row, 3]) == color_rgb(31)


# PNG

@pytest.mark.parametrize('single', [False, True])
@pytest.mark.parametrize('everything', [False, True])
def test_png_round_trip_changes_nothing(editor, folder, monkeypatch, single, everything):
    path = str(folder/'picture')
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **k: (path, ''))
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a, **k: (path+'.png', ''))
    for area in (1, 16, 60, 107):
        editor.show_area(area, 7)
        if single:
            editor.follow('piece:7')
        editor.export_png(everything)
        image = QImage(path+'.png')
        assert (image.width(), image.height()) == {(0, 0): (16, 16), (0, 1): (256, 128), (1, 0): (8, 8), (1, 1): (128, 128)}[single, everything]
        editor.import_png()
        assert not edits(editor)


def test_import_a_changed_picture(editor, folder, monkeypatch):
    path = str(folder/'all.png')
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **k: (path, ''))
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a, **k: (path, ''))
    tile = find_tile(editor, lambda p, b: plain(p, b) and not b & 128)
    editor.metatiles.setCurrentRow(tile)
    editor.export_png(True)
    before = shown(editor)
    color = int(before[2, 3]) % 7+1
    image = QImage(path).convertToFormat(QImage.Format.Format_RGBA8888)
    red, green, blue = (int(v) for v in editor.colors[editor.defaults[editor.parts[tile, 0]], color])
    image.setPixelColor(tile % 16*16+3, tile//16*16+2, QColor(red, green, blue))
    image.save(path)
    editor.import_png()
    after = shown(editor)
    assert tuple(editor.colors[editor.defaults[editor.parts[tile, 0]], after[2, 3]]) == (red, green, blue)
    assert (after != before).sum() == 1 and editor.w.stack.count() == 1


def test_a_picture_of_the_wrong_size_is_refused(editor, folder, monkeypatch, messages):
    path = str(folder/'wrong.png')
    QImage(20, 20, QImage.Format.Format_RGBA8888).save(path)
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a, **k: (path, ''))
    editor.import_png()
    assert not edits(editor) and '20 × 20' in str(messages) and '16 × 16' in str(messages) and '256 × 128' in str(messages)


# The project

def test_drawings_are_saved_and_exported(editor, base_rom, folder):
    from ffmq_editor.project import Project
    editor.metatiles.setCurrentRow(7)
    editor.choose_color(int(shown(editor)[3, 5]) % 7+1)
    click(editor, 5, 3)
    editor.mirror()
    wanted = shown(editor)
    project = editor.w.project
    project.save(folder/'t.json')
    assert Project.load(base_rom, folder/'t.json').edits == project.edits
    project.export(folder/'t.sfc')
    data = (folder/'t.sfc').read_bytes()
    resource = int(editor.resources[editor.parts[7, 1]])
    assert data[0x28C80+resource*24:0x28C80+resource*24+24] == encode_3bpp(wanted[:8, 8:][:, ::-1])


# Speed: a stroke only does what a drawing needs

def draw_a_pixel(editor):
    editor.metatiles.setCurrentRow(7)
    editor.choose_color(int(shown(editor)[3, 5]) % 7+1)
    click(editor, 5, 3)


def test_a_stroke_leaves_the_slow_work_for_later(editor, monkeypatch, qapp):
    window, calls = editor.w, []
    window.budget_timer.stop()
    monkeypatch.setattr(window, 'refresh_map', lambda: calls.append('map'))
    monkeypatch.setattr(window.project, 'validate_expansion', lambda: calls.append('checks'))
    icon = editor.metatiles.item(7).icon().cacheKey()
    draw_a_pixel(editor)
    assert edits(editor) and not calls and window.drawing_timer.isActive() and not window.budget_timer.isActive()
    assert editor.metatiles.item(7).icon().cacheKey() != icon and window.windowTitle().startswith('*')
    QTest.mousePress(editor.canvas, LEFT, NONE, spot(editor, 8, 8))
    window.show_drawings()                    # Never in the middle of a stroke.
    assert not calls and editor.canvas.draft is not None and window.drawing_timer.isActive()
    editor.canvas.cancel()
    window.show_drawings()
    assert 'map' in calls and not window.drawing_timer.isActive() and not window.budget_timer.isActive()


def test_the_main_window_catches_up(editor):
    window = editor.w
    before = window.tiles.item(7).icon().pixmap(32).toImage()
    draw_a_pixel(editor)
    window.show_drawings()
    after = window.tiles.item(7).icon().pixmap(32).toImage()
    assert after != before
    window.stack.undo()
    window.show_drawings()
    assert window.tiles.item(7).icon().pixmap(32).toImage() == before


def test_without_the_tile_window_the_map_follows_at_once(editor):
    draw_a_pixel(editor)
    editor.w.show_drawings()
    editor.close()
    drawn = editor.w.tiles.item(7).icon().pixmap(32).toImage()
    editor.w.stack.undo()
    assert not editor.w.drawing_timer.isActive() and editor.w.tiles.item(7).icon().pixmap(32).toImage() != drawn


def test_loaded_pieces(project):
    from ffmq_editor.metatile_editor import loaded
    for area in project.rom.areas:
        assert loaded(project, area.id).tolist() == [-1 if (r := resource_for(project.rom, area.id, s)) is None else r for s in range(256)]


def test_a_right_click_does_not_stop_a_stroke(editor):
    editor.metatiles.setCurrentRow(find_tile(editor, plain))
    editor.color = 1 if shown(editor)[2, 2] != 1 else 2
    QTest.mousePress(editor.canvas, LEFT, NONE, spot(editor, 2, 2))
    click(editor, 5, 5, RIGHT)
    QTest.mouseMove(editor.canvas, spot(editor, 4, 2))
    QTest.mouseRelease(editor.canvas, LEFT, NONE, spot(editor, 4, 2))
    assert (shown(editor)[2, 2:5] == editor.color).all()


def test_next_place_follows_the_map(editor):
    editor.view.setCurrentIndex(MAP)
    tile = next(t for t in range(128) if (editor.map == t).sum() > 2)
    editor.metatiles.setCurrentRow(tile)
    editor.next_place()
    before, place = len(editor.spots), editor.spots[editor.spot]
    w = editor.w
    wide = editor.map.shape[1]
    other = next(s for s in editor.spots if s != place)
    key = ('layout', w.project.layout_id(16), other[0]*wide+other[1])
    w.commit_changes({key: (w.project.get(key), next(t for t in range(128) if t != tile and editor.shows[t] == t))}, 'Paint')
    assert len(editor.spots) == before-1 and editor.spots[editor.spot] == place and other not in editor.spots


def test_turning_a_tile_with_two_sorts_of_colours_says_so(editor):
    def palettes(t): return editor.tiles_sheet([[t]]).palettes
    editor.metatiles.setCurrentRow(next(t for t in range(128) if (palettes(t)[0] != palettes(t)[1]).any() and plain(editor.parts[t], int(editor.bits[t]))))
    editor.flip()
    assert 'colours stayed' in editor.feedback.text()
    editor.undo()
    editor.metatiles.setCurrentRow(next(t for t in range(128) if (palettes(t) == palettes(t)[0, 0]).all() and plain(editor.parts[t], int(editor.bits[t]))))
    editor.flip()
    assert 'colours stayed' not in editor.feedback.text()
