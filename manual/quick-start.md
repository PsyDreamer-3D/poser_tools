---
title: Quick start
nav_order: 3
---

# Quick start

From a Poser FBX to a Blender-ready rig in a few clicks.

1. **Export from Poser.** Export your figure as FBX from its default pose: the pose it's in becomes
   its rest pose in Blender. Hair and clothing conformed to the figure can come along in the same
   file.
2. **Import it.** In Blender, open the sidebar (<kbd>N</kbd>), go to the **Poser** tab and click
   **Import Poser FBX** (or use **File → Import → Poser FBX (.fbx)**). Pick the `.fbx`. The defaults
   are right for most figures.
3. **Check the shape keys.** Select the figure mesh and look at **Object Data Properties → Shape
   Keys**. Poser's morphs are now one slider each. The **Poser Shapekey Report** text block (open a
   Text Editor to read it) lists what was merged and removed.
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
