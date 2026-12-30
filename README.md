# MysticForge (Early Alpha)

**A ROM editor for Final Fantasy Mystic Quest (SNES)**  
*Current Version: 0.2 (September, 2026)*

> **Warning:** This is an early alpha release. Use at your own risk! Not everything is complete, and some features are currently read-only. Always keep backups of your ROM and save files.

<p align="center">
  <img width="908" height="703" alt="MysticForge Preview" src="https://github.com/user-attachments/assets/506db728-769a-4cbb-b1b6-ee6ede5d339c" />
</p>

---

## Compatibility

* **Target ROM:** USA 1.0 or USA 1.1 (Rev 1), unheadered. A project works with the version it was made with.
* **Life Spell Bug:** Includes an optional built-in patch/fix for the Life spell targeting bug, which is in both versions.

---

## Latest Updates

### Dec 29, 2026
* **Tile Graphics:** One window for drawing the tiles of a map (Graphics menu → *Tile graphics…*, Ctrl+T). Draw straight on the whole tile, on its own, next to itself or in its place on the map, see which other tiles and maps change with it, put tiles together from other pieces, and export or import one tile or all of them as a PNG.
* **Fixes:** Item rewards of battlefields now reach the exported ROM. The Events window keeps text that cannot be stored yet, follows undo and other opened projects, and no longer accepts endless loops. Deleting a map also looks at your own events. Windows fit small screens.
* **Speed:** Events, the script list and painting with other windows open are two to six times faster.

### Oct 30, 2026
* **Battle Enemy Graphics:** Draw the large enemies of the battles (Graphics menu → *Battle enemy graphics…*). Every enemy is shown in all its poses with the colours of the game. Paint tile by tile, or export a pose as a PNG and import it again.

### Sept 19, 2026
* **Map/Overworld Editing:** Various enhancements and additions to map and overworld editing. Tile sizes are bigger and easier to see. you can add new overworld locations and maps, change their name on the overworld. change map sizes, etc. 

* **General:** Prepping for 0.3 release. Added a scene edtior and currently allows editing of a few of the cutscenes. the scene where Kaeli goes to get her axe and then joins the party is almost fully editable, except for the mothers destination. A few other scenes are somewhat editable. Be very wary when using the scene editor right now, I know the Kaeli axe scene works, but I am unsure about the rest, it looks fine, but I havent tested everything yet.

### Sept 18, 2026
* **Events & Scripts:** Added a bunch of event editing tools. You can now create new NPCs, assign them custom dialogue, or write an entire event sequence. Actions are currently limited, but the basics are there.
* **General:** Various additions and bug fixes throughout. Just play around with it to see what's new. Make sure to back up your files first!

---

## Current Status & Known Issues

* **Known Issue:** Editor can be a bit sluggish, I am working through to improve performance, some stuff has been improved, but start up can be a bit slow sometimes. 
* **Scripting/Events:** Everything people say and every scene can be edited step by step in the Events window (Ctrl+Shift+E, or double-click a person with the Objects tool). Changed events need the 1 MiB ROM size. A few effects of the game are listed by number because it is not known what they do.
* **Testing:** I've tested everything I could, but I haven't completed a full playthrough to verify every edge case. Expect bugs or potential game-breaking issues.
* **UI/Labels:** Some labels, menus, or terms might be named oddly. I plan on doing a pass soon to clean up the wording and interface.

---

## Screenshots

<table>
  <tr>
    <td width="50%"><img width="908" height="703" alt="Interface preview 1" src="https://github.com/user-attachments/assets/9de2fb02-fd87-4a11-b4f0-0168cda2d5b1" /></td>
    <td width="50%"><img width="908" height="703" alt="Interface preview 2" src="https://github.com/user-attachments/assets/137426fb-6093-4a18-b3d7-c52b57d7b23a" /></td>
  </tr>
  <tr>
    <td width="50%"><img width="908" height="703" alt="Interface preview 3" src="https://github.com/user-attachments/assets/c795abd0-185c-48ff-8226-432642c0c2df" /></td>
    <td width="50%"><img width="1002" height="703" alt="Interface preview 4" src="https://github.com/user-attachments/assets/b1223955-467a-45a5-8635-33f95cd3a8ce" /></td>
  </tr>
  <tr>
    <td width="50%"><img width="658" height="495" alt="Interface preview 5" src="https://github.com/user-attachments/assets/0c5ad72e-3067-4bb2-8d79-925c2e63a355" /></td>
    <td width="50%"><img width="1280" height="775" alt="Interface preview 6" src="https://github.com/user-attachments/assets/75b540a3-5859-4d40-ba16-1c45494067c1" /></td>
  </tr>
</table>

---

## Development Notes

I know some people have mixed feelings about it, but AI was used to assist in the development of this software. Without it, this tool wouldn't exist. I’ve always been surprised by the lack of tools for Mystic Quest, and AI has become pretty great at SNES assembly, reverse engineering, and comparing code directly against the ROM. Sure, I could have tackled it manually, but work and life mean that would have taken months or years.

---

## Credits & Thanks

* [FFMQRando](https://github.com/wildham0/FFMQRando/) – Great project, used parts of their documentation and findings during development.
* [ffmq-info](https://github.com/TheAnsarya/ffmq-info) – Helped a ton, especially the disassembled assembly code (although there were discrepancies against the clean 1.0 ROM, but those were sorted out).

---

## License / Disclaimer

No formal license provided—treat this as public domain / do whatever you want with it. Modify it, fork it, sell it, or claim it as your own; I really don't care lol. 

Just don't blame me if it corrupts your ROM or breaks your save. I'll do my best to push fixes and update the editor as time allows, but no guarantees!
