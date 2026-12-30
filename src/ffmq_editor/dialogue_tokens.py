"""Common token insertion and text preview for dialogue editors."""
import re
from PySide6.QtWidgets import QComboBox, QPushButton
from .event_editing import SPECIAL, NAME_OPS
from .events import inline_name


def add_token_picker(row, editor, rom):
    picker=QComboBox();picker.setObjectName('dialogueTokenPicker')
    picker.setMinimumContentsLength(18)
    picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    for token in SPECIAL:picker.addItem(token,token)
    for text in ('“','”','…'):picker.addItem('Punctuation: '+text,text)
    for name,(op,count) in NAME_OPS.items():
        for i in range(count):
            picker.addItem(f'{name}: {inline_name(rom,op,i) or i} (${i:02X})',f'[{name}:{i:02X}]')
    picker.setToolTip('Names come from the game. Hero and companion use the current party; Number uses the current runtime number buffer.')
    button=QPushButton('Insert name / token');button.setObjectName('insertDialogueToken')
    button.setToolTip('Insert at the text cursor, replacing selected text. Undo restores the previous text.')
    def insert():
        editor.insertPlainText(picker.currentData());editor.setFocus()
    button.clicked.connect(insert);row.addWidget(picker,1);row.addWidget(button)
    return picker,button


def preview_text(rom,text):
    def resolve(m):
        name,i=m[1],int(m[2],16)
        return (inline_name(rom,NAME_OPS[name][0],i) if i<NAME_OPS[name][1] else None) or m[0]
    text=re.sub(r'\[(Character|Item|Location|Enemy):([0-9A-Fa-f]{2})\]',resolve,text)
    return re.sub(r'\[(?:Glyph|Draw glyph):([0-9A-Fa-f]{2})\]',r'[\1]',text).replace('[Spacing]',' ').replace('[Line break or space]','[line break or space]')
