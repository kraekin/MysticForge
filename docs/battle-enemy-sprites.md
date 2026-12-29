# Battle enemy sprites: format and data notes

Notes for the **Battle enemy graphics** window (Graphics menu). Everything here is the same in USA 1.0 and USA 1.1, and all of it is read from the ROM by `battle_art.py`.

## ROM layout

* **Enemy records:** `$098460`, 5 bytes for each of the 81 enemies: art address (3 bytes), first palette number, second palette number. The index is the enemy number, the same as in the stats (`$02C275`) and names (`$0CCBA0`).
* **Palettes:** `$098000`, 70 palettes of 8 colours (16 bytes). Colour 0 is see-through.
* **Tiles:** 3bpp, 24 bytes per 8×8 tile. Bytes 0-15 hold planes 0 and 1 in turn for each row, bytes 16-23 hold plane 2. All tiles of an enemy are stored in one piece. Enemies that only differ in colour share the same art; there are 37 drawings.
* **Art areas** (file offsets): `$485F5-$4FB9C`, `$50618-$57DCF`, `$5971C-$5EB4B`. The 3,430 tiles of all enemies fill them exactly. The gaps hold other data, so the editor refuses changes there.
* **Shape:** `$02D8BF`, one byte per enemy (0-36).
* **Mask sizes:** `$02D96C`, 4 records of 5 words: first shape, last shape + 1, offset of the masks, bytes per mask, number of poses.

| Shapes | Bytes per mask | Tiles across × down | Poses |
|---|---|---|---|
| 0-23 | 5 | 6 × 6 | 2 |
| 24-31 | 8 | 8 × 8 | 3 |
| 32-35 | 13 | 10 × 10 | 4 |
| 36 (Dark King) | 35 | 28 × 10 | 4 |

## How a pose is put together

Each pose has two masks with one bit per cell, row by row, highest bit first: the tile mask at `$0A8000` and a second mask at the same position from `$0A830C`.

| Tile mask | Second mask | Meaning |
|---|---|---|
| 1 | 0 | Next stored tile, first palette |
| 1 | 1 | Next stored tile, second palette |
| 0 | 1 | Empty the cell |
| 0 | 0 | Keep what the pose before showed |

Dark King has `$FF` as second palette number. The game then uses palette 40 as the first one and 41, 42, 43, 43 as the second one for his four forms.

The code is at `$02D80B` (records and palettes), `$02D910` (mask sizes) and `$02D597` (masks).

## Editing

* Changes are stored as `battle_graphic` edits by the file offset of the tile, always 24 bytes.
* Which cell has a tile cannot be changed, so an enemy keeps its outline of 8×8 cells.
* An imported PNG has to have the size of the exported one. Colours the enemy does not have become the closest one it has.
