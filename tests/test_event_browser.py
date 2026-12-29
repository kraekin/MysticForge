"""The event browser keeps its place while the project changes under it."""
import pytest

from ffmq_editor import private_dialogue
from ffmq_editor.event_browser import ROLE, EventBrowser
from ffmq_editor.event_editing import event_rom
from ffmq_editor.expanded_content_editor import commit


@pytest.fixture
def window(make_window):
    return make_window(6, True)


@pytest.fixture
def browser(window):
    browser = EventBrowser(window)
    window.event_browser = browser
    yield browser
    browser.close()


def assign(window, index, text):
    assert commit(window, lambda: private_dialogue.assign(window.project, 6, index, text), 'dialogue')


def entry(window, index):
    return event_rom(window.project).private_npc_entries[6*256+window.project.objects(6)[index][1]]


def show(browser, address):
    browser.list.setCurrentItem(next(i for k, i in browser.items.items() if k[0] == address))


def shown(browser):
    return browser.list.currentItem().data(0, ROLE)[0]


def test_selection_follows_a_custom_event_that_moves(window, browser):
    assign(window, 0, 'First')
    assign(window, 1, 'Second one')
    browser.refresh()
    old = entry(window, 1)
    show(browser, old)
    assign(window, 0, 'First has become a much longer line')
    assert entry(window, 1) != old
    browser.refresh()
    assert shown(browser) == entry(window, 1)


def test_first_click_after_an_unrelated_change_works(window, browser):
    kaeli = browser.window.rom.at(0x03DA2F)
    show(browser, kaeli)
    window.commit_changes({('palette', 0, 1): (window.project.get(('palette', 0, 1)), 5)}, 'color')
    browser.open_event()
    assert browser.inspector is not None
    assert shown(browser) == kaeli


def test_first_click_after_the_event_moved_opens_the_right_one(window, browser):
    assign(window, 0, 'First')
    assign(window, 1, 'Second one')
    browser.refresh()
    show(browser, entry(window, 1))
    assign(window, 0, 'First has become a much longer line')
    browser.open_event()
    assert browser.inspector is not None
    assert browser.inspector.viewer.entry == entry(window, 1)


def test_reference_stays_selected(window, browser, monkeypatch):
    import ffmq_editor.event_window as editor
    opened = []
    monkeypatch.setattr(editor, 'open_person', lambda w, *target: opened.append(target))
    key, target = next((k, r.target) for k, v in browser.catalog.records.items() for r in v.references if r.kind == 'Object'
                       and (window.project.objects(r.target[0])[r.target[1]][5] >> 3) & 3 == 0)
    browser.list.setCurrentItem(browser.items[key])
    row = next(browser.references.topLevelItem(i) for i in range(browser.references.topLevelItemCount())
               if getattr(browser.references.topLevelItem(i).data(0, ROLE), 'target', None) == target)
    browser.references.setCurrentItem(row)
    window.commit_changes({('palette', 0, 1): (window.project.get(('palette', 0, 1)), 5)}, 'color')
    browser.custom_event()
    assert opened == [target]


def test_event_that_is_gone_is_not_replaced_by_another(window, browser):
    assign(window, 0, 'First')
    browser.refresh()
    show(browser, entry(window, 0))
    window.stack.undo()
    browser.open_event()
    assert browser.inspector is None
    assert 'no longer' in browser.note.text()


def test_filter_and_refresh_together(window, browser):
    browser.search.setText('kaeli')
    browser.refresh()
    assert browser.list.currentItem() is None or not browser.list.currentItem().isHidden()
    browser.search.clear()
