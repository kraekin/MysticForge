"""The preview follows the game's own font, wrapping and box size."""
import pytest

from ffmq_editor import dialogue_preview as preview


def words(rom, text):
    names = {i: preview.text_fragment(bytes([i])) for i in range(0x90, 0x100)}
    return [[''.join(names[c] for _, c in line).rstrip() for line in page] for page in preview.layout_message(rom, text)]


def end(rom, line):
    # A space may stick out: it is invisible and the game leaves it there too.
    x, code = [c for c in line if c[1] != preview.SPACE][-1]
    return x+preview.width(rom, code)


def test_routines_the_preview_copies_are_in_the_rom(base_rom):
    data, table = base_rom.data, base_rom.at(preview.GLYPHS) & 0xFFFF
    start = base_rom.find(0x00DE27)
    assert data[start:start+3] == b'\xbd'+table.to_bytes(2, 'little')
    assert base_rom.has(0x00DEC0, 'bf308007')      # glyph pixels
    assert base_rom.has(0x03A8FD, '0cb200010cb3000c0db4003400')   # 1 px gap, 12 px lines, 26 tiles
    assert base_rom.has(0x03A91D, '05425007')      # three lines of $0270 bytes
    assert 0x34//2*8 == preview.BOX_WIDTH and 0x750//(0x34*12) == preview.BOX_LINES


def test_letters_have_their_own_widths(base_rom):
    assert [preview.width(base_rom, preview.glyph_codes(c)[0]) for c in 'iItmM.'] == [2, 4, 5, 7, 7, 3]
    top, rows = preview.glyph_rows(base_rom, preview.glyph_codes('l')[0])
    assert len(rows) > 5 and all(r & ~0xE0 == 0 for r in rows) and any(rows)


def test_short_text_is_one_line(base_rom):
    assert words(base_rom, 'Hello there') == [['Hello there']]


def test_words_wrap_whole_and_none_are_lost(base_rom):
    text = 'Strange trees are growing in the Level Forest and nobody in the village knows why they appeared so suddenly this year'
    pages = words(base_rom, text)
    assert ' '.join(line for page in pages for line in page) == text
    laid = [line for page in preview.layout_message(base_rom, text) for line in page]
    assert len(laid) > 2
    for line, following in zip(laid, laid[1:]):
        assert end(base_rom, line) <= preview.BOX_WIDTH
        assert line[0][0] == following[0][0] == 0


def test_line_is_filled_to_the_last_pixel(base_rom):
    # Every M is 7 pixels and a gap of 1: 26 of them end at pixel 207.
    assert words(base_rom, 'M'*26) == [['M'*26]]
    assert words(base_rom, 'M'*27) == [['M'*26, 'M']]        # longer than a line: split
    assert words(base_rom, 'a '+'M'*26) == [['a', 'M'*26]]   # fits on its own line: moved


def test_three_lines_to_a_page(base_rom):
    assert words(base_rom, 'a\nb\nc\nd') == [['a', 'b', 'c'], ['d']]
    assert words(base_rom, 'a\n\nb') == [['a', '', 'b']]
    assert words(base_rom, 'a\nb\nc\n') == [['a', 'b', 'c']]
    assert words(base_rom, '') == [['']]


def test_names_are_shown_as_samples(base_rom):
    assert words(base_rom, 'Hi [Hero name], take [Number].') == [['Hi Benjamin, take 99.']]


def test_preview_window(qapp, base_rom):
    dialog = preview.DialoguePreview(None, 'a\nb\nc\nd', base_rom)
    assert dialog.page.count() == 2
    first = dialog.display.pixmap().toImage()
    dialog.page.setCurrentIndex(1)
    assert dialog.display.pixmap().toImage() != first
    assert first.width() == (preview.BOX_WIDTH+16)*3
