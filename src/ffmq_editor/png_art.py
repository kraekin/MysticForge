"""PNG pictures of tile art: numbered colours out, the closest colours in."""
import numpy as np
from PySide6.QtGui import QColor,QImage

def write_png(path,numbers,table):
    """Save colour numbers with their palette. Number 0 is see-through."""
    a=np.ascontiguousarray(numbers,dtype=np.uint8);image=QImage(a.tobytes(),a.shape[1],a.shape[0],a.shape[1],QImage.Format.Format_Indexed8).copy()
    image.setColorTable([QColor(*(int(v) for v in c),255 if i%8 else 0).rgba() for i,c in enumerate(table)]);return image.save(str(path),'PNG')

def read_png(path):
    """The picture as rows of red, green, blue and alpha, or None if it cannot be read."""
    image=QImage(str(path))
    if image.isNull():return None
    image=image.convertToFormat(QImage.Format.Format_RGBA8888);return np.frombuffer(bytes(image.constBits()),np.uint8).reshape(image.height(),-1,4)[:,:image.width()].astype(int)

def fit(part,now,colors):
    """Colour numbers for 8x8 pixels of a picture, and how many of them had no close colour."""
    distance=((part[:,:,None,:3]-np.array(colors,dtype=int)[None,None])**2).sum(3);distance[:,:,0]=1<<30;solid=part[:,:,3]>=128;nearest=distance.min(2)
    # Two colours of a palette can look alike, so a pixel that still fits keeps its number.
    new=np.where(np.take_along_axis(distance,now[:,:,None].astype(int),2)[:,:,0]==nearest,now,distance.argmin(2))
    return np.where(solid,new,0).astype(np.uint8),int((solid&(nearest>192)).sum())
