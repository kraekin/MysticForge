"""Small, opt-in patches guarded against the original bytes."""
from .rom import FormatError
LIFE_OFFSET=0x1123D # CPU $02:923D, unheadered LoROM. The same mistake is in USA 1.0 and 1.1.

def life_patch(rom):
    # Player Life is action $A0: type $CC -> handler index $0C -> $9209.
    # $02:8B88 masks type to 6 bits; $02:85ED dispatches via $A1D7.
    guards={
        0x02C0D8:bytes.fromhex('08 80 00 cc d5 15 25'),
        0x028B88:bytes.fromhex('a5 de 29 3f 3f 85 de'),
        0x0285E9:bytes.fromhex('a5 de 0a aa fc d7 a1'),
        0x02A1EF:bytes.fromhex('09 92'),
        0x029234:bytes.fromhex('0b 20 2f 8f a5 2e 2b 29 04 d0 e5 20 d9 97'),
        0x029224:bytes.fromhex('4c 7f 97'),
    }
    if any(not rom.has(address,expected) for address,expected in guards.items()):
        raise FormatError('Life fix refused: the dispatch/instruction sequence does not match.')
    return LIFE_OFFSET,b'\xf0'

def show_fixes(w):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QCheckBox
    dialog=QDialog(w);dialog.setWindowTitle('Optional ROM fixes');dialog.resize(480,200)
    box=QVBoxLayout(dialog)
    label=QLabel('These change how the game behaves. They are saved in this project and only end up in the exported copy.');label.setWordWrap(True);box.addWidget(label)
    check=QCheckBox('Make Life work on undead enemies');box.addWidget(check)
    note=QLabel('The original game checks for them the wrong way round. The fix has not been tested in a full playthrough.');note.setWordWrap(True);box.addWidget(note)
    box.addStretch(1)
    key=('bugfix',0,0)
    def sync(*_):
        check.blockSignals(True);check.setChecked(bool(w.project.get(key)));check.blockSignals(False)
    sync()
    def toggle(enabled):
        if enabled:
            try:life_patch(w.rom)
            except ValueError as error:w.error(error);sync();return
        old=w.project.get(key);w.commit_changes({key:(old,int(enabled))},'Enable Life spell fix' if enabled else 'Disable Life spell fix')
    check.toggled.connect(toggle);w.stack.indexChanged.connect(sync)
    dialog.finished.connect(lambda *_:w.stack.indexChanged.disconnect(sync))
    w.rom_fixes_dialog=dialog;dialog.show()
