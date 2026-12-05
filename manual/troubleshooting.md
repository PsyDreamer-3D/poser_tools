---
title: Troubleshooting
nav_order: 8
---

# Troubleshooting

## Reading the reports

The add-on explains itself in text blocks, not in the system console. Open a **Text Editor** area and
pick one from its list:

- **Poser Import Report**: why Poser's pose couldn't be applied, when the import warns about it.
- **Poser Shapekey Report**: what shape-key consolidation merged, kept, renamed and removed.
- **Poser UDIM Report**: the UDIM plan, the files written, and any warnings.

Short messages also show in the status bar, and every one is kept in the **Info** editor.

## Common questions

### A button is greyed out
It needs a different kind of object selected; the panel says which. The armature buttons need the
armature active, the mesh buttons a mesh.

### The Poser tab isn't in the sidebar
Check the add-on is enabled in **Edit → Preferences → Add-ons**, and that you're on Blender 5.2 or
later.

### The figure's rest pose has bent knees, raised arms or another pose
With **Use Poser Pose as Rest** on (the default), the pose the figure was in when you exported it
becomes its rest pose. Export again from the figure's default pose, or untick **Use Poser Pose as
Rest** to get its zero pose. The zero pose gives Victoria 4 and Michael 4 pointed feet, and Aiko 4
and Hiro 4 smaller eyes.

### "Poser pose not applied"
The importer couldn't apply Poser's pose, so the figure came in at its zero pose. The **Poser Import
Report** text block has the details; please [report it](#reporting-a-problem) with that text.

### My shape keys weren't merged
Check the import dialog had **Consolidate Shape Keys** on. If it was off, select the mesh and click
**Consolidate Shape Keys** in the **Shape Key Consolidation** panel. If a Millennium 3 / 4 figure's morphs still
look split, try **Legacy Daz3D Figure → Force On**.

### A morph is missing or only partly applied
Poser's FBX export leaves out morphs marked hidden. Daz3D's Millennium 4 figures (Victoria 4,
Michael 4, Aiko 4, Hiro 4) put most full-body and head morphs in hidden parts, one per body part,
driven by a visible dial. The dial comes through empty and is removed on import; the **Poser
Shapekey Report** lists it. A morph that was dialed in when you exported can arrive partly
applied: Hiro 4's head shape comes through, but not his body, neck or eye shape.

The add-on can't rebuild those shapes from the FBX, because they aren't in it. Export the figure
again after running the unhide script in Poser; see
[Exporting Millennium 4 figures]({% link import.md %}#exporting-millennium-4-figures). If you only
need the figure as Poser shows it, export it from Poser without morphs instead: the mesh then has
every dialed-in morph applied, but no shape keys to dial.

### Some vertex groups don't match their bones
Renaming the bones renames the groups on meshes the armature deforms. For any other mesh, select it
and click **Add .L/.R Suffixes** under **Rig Naming → Vertex Groups**.

### Convert UVs to UDIM refused
The **Poser UDIM Report** says why; see [when it refuses]({% link textures.md %}#when-it-refuses).

## Reporting a problem

Please [open an issue](https://github.com/PsyDreamer-3D/poser_tools/issues) with:

- the figure (and any morph packages applied in Poser) and your Poser version;
- your Blender version and Poser Tools version (**Edit → Preferences → Add-ons**);
- what you did and what went wrong;
- the contents of the relevant report text block, if there is one.

Tested so far with Aiko 3, Hiro 3, Victoria 4, Michael 4, Aiko 4, Hiro 4 and LaFemme. Reports about
other figures are especially welcome.
