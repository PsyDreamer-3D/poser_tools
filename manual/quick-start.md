---
title: Quick start
nav_order: 3
---

# Quick start

From a Poser FBX to a Blender-ready rig in a few clicks.

1. **Export from Poser.** Export your figure as FBX from its default pose. A Millennium 4 figure
   (Victoria 4, Michael 4, Aiko 4, Hiro 4) is imported in the pose it's in, as its rest pose; other
   figures come in at their zero pose unless you ask for Poser's (see
   [Use Poser Pose as Rest]({% link import.md %}#options)). The tested export options are listed under
   [Poser's FBX export options]({% link import.md %}#posers-fbx-export-options). Hair and clothing
   conformed to the figure can come along in the same file. Two more things to know:
   - For a figure imported in Poser's pose, export the figure alone as an OBJ right after the FBX,
     into the same folder under the same name (`Hiro4.obj` beside `Hiro4.fbx`). The import then
     matches Poser's shape exactly; see
     [Match Poser's shape exactly]({% link import.md %}#match-posers-shape-exactly-export-an-obj-too).
   - For Victoria 4, Michael 4, Aiko 4 or Hiro 4, either tick **Bake all morphs** in Poser's FBX
     export options, if you won't dial morphs in Blender, or run the unhide script before exporting.
     Otherwise most of the figure's morphs are left out; see
     [Exporting Millennium 4 figures]({% link import.md %}#exporting-millennium-4-figures).
2. **Import it.** In Blender, open the sidebar (<kbd>N</kbd>), go to the **Poser** tab and click
   **Import Poser FBX** (or use **File → Import → Poser FBX (.fbx)**). Pick the `.fbx`. The defaults
   are right for most figures. Before you click, set **Figure CR2** in the same panel to the figure's `.cr2`:
   a Millennium 4 figure needs it, and on any figure it makes the joint-corrective morphs follow the
   joints (and on Aiko 3 and Hiro 3, the head morphs move the eyes). See
   [Point the import at the figure's CR2]({% link import.md %}#point-the-import-at-the-figures-cr2).
3. **Check the shape keys.** Select the figure mesh and look at **Object Data Properties → Shape
   Keys**. Poser's morphs are now one slider each. The **Poser Shapekey Report** text block (open a
   Text Editor to read it) lists what was merged and removed.
   Once the look is set, **Bake Morphs** in **Shape Key Consolidation** folds the dialed shape keys
   into the mesh, keeping a dialable copy. Do it before rigging (Rigify, CloudRig) a figure
   imported with its CR2 (Victoria 4, Michael 4, Aiko 4, Hiro 4, and Aiko 3 and Hiro 3): a new rig
   drops the drivers that move the eyes and jaw. See
   [Baking morphs into the mesh]({% link shape-keys.md %}#baking-morphs-into-the-mesh).
4. **Rename the rig.** Select the armature and, in **Rig Naming → Bones**, click **Add .L/.R
   Suffixes**. The figure's vertex groups are renamed to match.
5. **Optional: add a prefix.** Still in **Bones**, type a prefix (default `DEF-`) and click **Add
   Prefix**.
6. **Optional: UDIM.** For an older figure with overlapping texture maps (Victoria 3, Michael 3,
   Aiko 3), select the mesh, save the `.blend`, and click **Convert UVs to UDIM** in **Textures**.
   The first click is a dry run that only writes a plan; see [Textures]({% link textures.md %}).
   Do it now, before you build your own shaders, node groups or Ucupaint layers, so they start out
   on the UDIM map.

Every step can be undone with <kbd>Ctrl</kbd>+<kbd>Z</kbd>, except files the UDIM conversion has
already written to disk.
