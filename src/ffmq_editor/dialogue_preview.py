"""Dialogue preview drawn and wrapped the way the game does it."""
from pathlib import Path
import re
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QPixmap,QColor
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QScrollArea,QWidget,QGridLayout
from .events import text_fragment
from .rom import pc

FONT=Path(__file__).with_name('data')/'dialogue_font_80_ff.bin'

def glyph_name(code):
    if 0x80<=code<=0x89:return f'Small digit {code-0x80}'
    if code==0x8a:return 'LV label'
    if 0x8b<=code<=0x8e:return 'Status / meter component'
    if code==0x8f:return 'Circular status symbol'
    if 0xde<=code<=0xf6:return 'UI label component'
    if 0xf7<=code<=0xfe:return 'Window / border component'
    return text_fragment(bytes([code]))

def glyph_image(code,scale=3):
    data=FONT.read_bytes();a=(code-0x80)*16
    im=QImage(8,8,QImage.Format.Format_RGB32)
    colors=[QColor('#101c45'),QColor('#101c45'),QColor('#c4d0e5'),QColor('#ffffff')]
    for y in range(8):
        for x in range(8):
            k=((data[a+y*2]>>(7-x))&1)|(((data[a+y*2+1]>>(7-x))&1)<<1)
            im.setPixelColor(x,y,colors[k])
    return im.scaled(8*scale,8*scale,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.FastTransformation)

def glyph_codes(text):
    mapping={text_fragment(bytes([i])):i for i in range(0x90,0xde)};mapping[' ']=0xff
    keys=sorted(mapping,key=len,reverse=True);result=[];i=0
    while i<len(text):
        if text[i]=='\n':result.append(None);i+=1;continue
        marker=re.match(r'\[([0-9A-F]{2})\]',text[i:])
        if marker:
            code=int(marker[1],16)
            if code>=0x80:result.append(code);i+=4;continue
        found=next((key for key in keys if text.startswith(key,i)),None)
        result.append(mapping[found] if found else 0xcf);i+=len(found) if found else 1
    return result

# The proportional dialogue font (drawn by $00:DE14, wrapped by $00:E129).
# Four bytes per character: pixel offset and left shift, width and height, top.
GLYPHS=0x00E554
PIXELS=pc(0x078030)
# The ordinary message box, set up by the script at $03:A8F9.
BOX_WIDTH=208
LINE_HEIGHT=12
BOX_LINES=3
SPACE=0xff
SAMPLES={'[Hero name]':'Benjamin','[Companion name]':'Kaeli','[Number]':'99'}

def width(rom,code):return rom.data[rom.find(GLYPHS)+code*4+2]&7

def glyph_rows(rom,code):
    """(top line, one byte per line with the leftmost pixel in bit 7)."""
    a=rom.find(GLYPHS)+code*4;place=int.from_bytes(rom.data[a:a+2],'little');size=rom.data[a+2]
    mask=0xff00>>(size&7)&255;source=PIXELS+((place>>2)&0xffe)
    return rom.data[a+3],[((rom.data[source+y*64]^255)<<(place&7))&mask for y in range(size>>3&15)]

def message_codes(text):
    for token,sample in SAMPLES.items():text=text.replace(token,sample)
    text=text.replace('[line break or space]',' ').replace('[Line break or space]',' ')
    return glyph_codes(re.sub(r'\[(?![0-9A-F]{2}\])[^\]\n]*\]','???',text))

def layout_message(rom,text):
    """Pages of lines of (x, character), wrapped at the pixel where the game does."""
    lines=[[]];x=0;word=0   # word: index in the line of the first letter since a space
    for code in message_codes(text):
        if code is None:lines.append([]);x=word=0;continue
        line=lines[-1];line.append((x,code));x+=width(rom,code)
        if code==SPACE:word=len(line)
        if x<=BOX_WIDTH:x+=1;continue
        # The word that did not fit moves down. One longer than a line is split.
        start=word or len(line)-1
        moved=[c for _,c in line[start:]] if code!=SPACE else []
        del line[start:];lines.append([]);x=word=0
        for c in moved:lines[-1].append((x,c));x+=width(rom,c)+1
    while len(lines)>1 and not lines[-1]:lines.pop()
    return [lines[i:i+BOX_LINES] for i in range(0,len(lines),BOX_LINES)]

def message_pages(rom,text):
    """Pages of a message as it is written in the event editor, with its own page breaks."""
    from .dialogue_tokens import preview_text
    from .event_editing import PAGE
    result=[]
    for part in text.replace('\n'+PAGE,PAGE).replace(PAGE+'\n',PAGE).split(PAGE):result+=layout_message(rom,preview_text(rom,part))
    return result

def message_image(rom,lines):
    from PySide6.QtGui import QPainter,QPen
    im=QImage(BOX_WIDTH+16,BOX_LINES*LINE_HEIGHT+16,QImage.Format.Format_RGB32);im.fill(QColor('#101c45'))
    p=QPainter(im);p.setPen(QPen(QColor('#d7dfef'),1));p.drawRect(1,1,im.width()-3,im.height()-3);p.end()
    white=QColor('#ffffff')
    for row,line in enumerate(lines):
        for x,code in line:
            top,rows=glyph_rows(rom,code)
            for y,bits in enumerate(rows):
                for i in range(8):
                    if bits>>(7-i)&1:im.setPixelColor(8+x+i,8+row*LINE_HEIGHT+top+y,white)
    return im

class DialoguePreview(QDialog):
    def __init__(self,parent,text,rom):
        super().__init__(parent);self.setWindowTitle('Dialogue preview — read-only');self.resize(800,360)
        self.rom=rom
        box=QVBoxLayout(self);note=QLabel('Letters, word wrap and pages follow the game’s standard message box. The player presses a button between pages. Names and numbers are samples and colours are approximate; some scenes use other windows.');note.setWordWrap(True);box.addWidget(note)
        self.display=QLabel();self.display.setAlignment(Qt.AlignmentFlag.AlignCenter);box.addWidget(self.display,1)
        self.pages=layout_message(rom,text)
        bar=QHBoxLayout();box.addLayout(bar);self.page=QComboBox();self.page.addItems([f'Page {i+1} / {len(self.pages)}' for i in range(len(self.pages))]);bar.addWidget(self.page);bar.addStretch(1)
        close=QPushButton('Close');close.clicked.connect(self.close);bar.addWidget(close);self.page.currentIndexChanged.connect(self.render);self.render(0)

    def render(self,index):
        im=message_image(self.rom,self.pages[index]);self.display.setPixmap(QPixmap.fromImage(im.scaled(im.width()*3,im.height()*3)))

class GlyphViewer(QDialog):
    def __init__(self,parent):
        super().__init__(parent);self.setWindowTitle('Game glyph reference — read-only');self.resize(790,620)
        box=QVBoxLayout(self);note=QLabel('Text codes $80–FF, verified from the paused Foresta capture. Graphic components remain separate from prose; hover a tile for its code and description.');note.setWordWrap(True);box.addWidget(note)
        scroll=QScrollArea();scroll.setWidgetResizable(True);box.addWidget(scroll);content=QWidget();grid=QGridLayout(content);scroll.setWidget(content)
        for i in range(128):
            code=i+0x80;tile=QWidget();layout=QVBoxLayout(tile);pic=QLabel();pic.setPixmap(QPixmap.fromImage(glyph_image(code)));layout.addWidget(pic);layout.addWidget(QLabel(f'${code:02X}'));tile.setToolTip(glyph_name(code));grid.addWidget(tile,i//16,i%16)
        close=QPushButton('Close');close.clicked.connect(self.close);box.addWidget(close)
