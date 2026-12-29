"""Monster attack lists: every action the game itself uses can be chosen."""
import pytest

from ffmq_editor import database
from ffmq_editor.rom import FormatError


def slots():
    return [f for f in database.fields('Monsters', 0) if f.label.startswith('Attack slot')]


def test_all_original_attacks_are_offered(project):
    for monster in range(83):
        raw = project.fixed('monster_attacks', monster)
        for field in slots():
            assert field.read(raw) in dict(field.choices), (monster, field.label)


def test_special_action_can_be_assigned(project):
    raw = bytearray(project.fixed('monster_attacks', 0))
    raw[1] = 0xAC
    database.validate_record(project, 'monster_attacks', 0, bytes(raw))


@pytest.mark.parametrize('value', [0xDB, 0xFE])
def test_action_the_game_never_uses_is_refused(project, value):
    raw = bytearray(project.fixed('monster_attacks', 0))
    raw[1] = value
    with pytest.raises(FormatError):
        database.validate_record(project, 'monster_attacks', 0, bytes(raw))


def test_database_window_names_actions_and_monsters(make_window):
    from ffmq_editor.database_editor import open_database
    window = make_window()
    open_database(window)
    editor = window.database_window
    editor.records.setCurrentRow(80)
    assert 'no separate name' not in editor.notice.text()
    editor.records.setCurrentRow(81)
    assert 'no separate name' in editor.notice.text()
    for monster in range(83):
        editor.records.setCurrentRow(monster)
        for field, widget, _ in editor.controls:
            if field.label.startswith('Attack slot'):
                assert 'Unknown' not in widget.currentText()
    assert not editor.dirty()
