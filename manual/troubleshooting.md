---
title: Troubleshooting
nav_order: 8
---

# Troubleshooting

## Reading the reports

The add-on explains itself in text blocks, not in the system console. Open a **Text Editor** area and
pick one from its list:

- **Poser Import Report**: how far a posed OBJ moved the rest shape, bone by bone, or why it wasn't
  used; and why Poser's pose couldn't be applied, when the import warns about it.
- **Poser Shapekey Report**: what shape-key consolidation merged, kept, renamed and removed.
- **Poser Morph Bake Report**: what **Bake Morphs** baked into the mesh, which bones' rest pose it
  moved, and what **Copy Shape Keys from Pre-Bake** brought back.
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
When **Use Poser Pose as Rest** uses Poser's pose (always on **Force On**; on the default
**Auto-Detect**, for Millennium 4 figures and figures whose props Poser moves), the pose the figure
was in when you exported it becomes its rest pose. Export again from the figure's default pose, or
set **Use Poser Pose as Rest** to **Force Off** to get its zero pose. The zero pose gives Victoria 4
and Michael 4 pointed feet, and Aiko 4 and Hiro 4 smaller eyes.

### LaFemme's knees aren't bent as in Poser
**Auto-Detect** keeps the zero pose on figures other than Millennium 4 (unless Poser moved props
for the pose, as on AnimeDoll), so LaFemme, Jessi and Aiko 3 arrive with straight limbs. Set **Use
Poser Pose as Rest** to **Force On** for the stance Poser shows; an OBJ beside the FBX is used only
then.

### The figure looks right in Poser, but its shape is off in Blender
When Poser's pose is used, the bones land where Poser has them, but the skin around bent
joints is worked out from the FBX's skin weights, which only approximate how Poser bends a figure.
On Hiro 4 that pinches the groin, twists the ankles and leaves the upper teeth behind the lips.
Export an OBJ beside the FBX to get Poser's exact shape; see
[Match Poser's shape exactly]({% link import.md %}#match-posers-shape-exactly-export-an-obj-too).
If the whole figure is in a pose it shouldn't have, that's the export pose instead; see the entry
above.

### Clothing doesn't quite fit, or skin pokes through it
Conformed clothing gets the figure's pose, but its shape around bent joints comes from the skin
weights, like the figure's own. The OBJ described above only corrects the figure, so clothing can
still be a little off around the feet and other bent joints, and skin can show through tight
clothing. Both are quick to fix in Blender:

- **Clothing out of shape:** select the clothing and smooth or push it back into place in
  **Sculpt Mode**.
- **Skin poking through:** on the figure's mesh, put the vertices that poke through into a new
  vertex group (in **Edit Mode**, select them, then **Object Data Properties → Vertex Groups → +**
  and **Assign**). Add a **Mask** modifier, set its vertex group to that one and tick **Invert**
  (the double arrow) so those vertices are hidden and the rest stay.

### "Poser pose not applied"
The importer couldn't apply Poser's pose, so the figure came in at its zero pose. The **Poser Import
Report** text block has the details; please [report it](#reporting-a-problem) with that text.

### "Poser's figure placement (BODY dials) isn't imported"
In Poser you can move, turn or scale a whole figure with its BODY dials (**Drop to Floor** moves
it with BODY's yTran too). The FBX keeps those apart from the figure, and the import doesn't
apply them, whatever **Use Poser Pose as Rest** is set to: the figure, with its clothing and hair,
comes in where BODY is at zero. The warning names each figure and the dials Poser had set, so
`near_me: yTran +39.3 mm` means it sits 39.3 mm lower than in Poser, and `Scale 96%` means it
comes in at full size. Either zero BODY's dials in Poser before exporting, or in Blender select
the figure's armature with its clothing and hair armatures and move them (Poser's yTran is
Blender's Z) or scale them (0.96 for 96%) together.

### "Poser Pose OBJ … not used"
The OBJ didn't match the FBX, so the rest shape was worked out from the skin weights instead. The
message says why. Usually the OBJ is of another figure or pose, was exported at a scale other than
100 %, or has hair, clothing or props in it, so no mesh in the FBX has its vertex count. Export the
OBJ again right after the FBX, of the figure alone; see
[Match Poser's shape exactly]({% link import.md %}#match-posers-shape-exactly-export-an-obj-too).

### My shape keys weren't merged
Check the import dialog had **Consolidate Shape Keys** on. If it was off, select the mesh and click
**Consolidate Shape Keys** in the **Shape Key Consolidation** panel. If a Millennium 3 / 4 figure's morphs still
look split, try **Legacy Daz3D Figure → Force On**.

### A head morph is two shape keys, or Realistic changes the face
On a Millennium 4 figure this means it was imported without its CR2: the **Poser Shapekey Report**
and the **Shape Key Consolidation** panel both say so. Set **Figure CR2** in that panel to the
figure's `.cr2` and click **Consolidate Shape Keys**. See
[Point the import at the figure's CR2]({% link import.md %}#point-the-import-at-the-figures-cr2).

If the report says the CR2 couldn't be read, or that some of its files weren't found, check the
`.cr2` is the one in the Runtime folder the figure's morph files are in: Daz3D's figures read most of
their morphs from other files in that Runtime.

### Turning a head morph doesn't move the eyes or jaw
The eye and jaw drivers are only added to a figure imported with its CR2: Millennium 4 figures get
eye and jaw drivers, Aiko 3 and Hiro 3 eye drivers. A figure imported without it has to be imported
again with **Figure CR2** set; pressing **Consolidate Shape Keys** on it does nothing. With the CR2 set, check the **Poser Shapekey Report** for its `Eye/jaw drivers` line. Two
things aren't driven yet: the jaw rotation from Aiko 4's (and Victoria 4's) Stylized head morph,
and the eye movement from expression dials (`PHM…`).

### JCMs don't move, or there are no JCM shape keys
JCMs are only driven when the figure was imported with **Figure CR2** set and **Joint Correctives**
on **Drive with CR2**; without the CR2 they're folded into the mesh and removed, and the **Poser
Shapekey Report** says so. Set it and import again. To keep them as plain shape keys with no CR2,
choose **Keep Without Drivers**. If
the report says `JCM drivers not built`, it gives the reason: usually the CR2 is another figure's,
or the armature was imported by an older version of the add-on. Millennium 4 JSMs work the same
way. If they're driven but stop following after rigging, the rig generator made a new
armature; the drivers read the imported one.

### A body morph is two shape keys (Morphs++ and other injected packs)
`WaistWidth` moves the waist and `PBMWaistWidth` moves the hips, or similar pairs: the morph pack
was injected in Poser, and the **Figure CR2** you set doesn't have it. The **Poser Shapekey Report**
lists those morphs as not in the CR2. Save the figure to Poser's library after injecting, set that
`.cr2` as **Figure CR2** and import again. See
[Figures with injected morph packs]({% link import.md %}#figures-with-injected-morph-packs).

### A morph is missing or only partly applied
Poser's FBX export leaves out morphs marked hidden. Daz3D's Millennium 4 figures (Victoria 4,
Michael 4, Aiko 4, Hiro 4) put most full-body and head morphs in hidden parts, one per body part,
driven by a visible dial. The dial comes through empty and is removed on import; the **Poser
Shapekey Report** lists it. A morph that was dialed in when you exported can arrive partly
applied: Hiro 4's head shape comes through, but not his body, neck or eye shape.

The add-on can't rebuild those shapes from the FBX, because they aren't in it. Export the figure
again after running the unhide script in Poser; see
[Exporting Millennium 4 figures]({% link import.md %}#exporting-millennium-4-figures). If you only
need the figure as Poser shows it, export it with **Bake all morphs** ticked instead: the mesh then
has every dialed-in morph applied, but no shape keys to dial.

### Some vertex groups don't match their bones
Renaming the bones renames the groups on meshes the armature deforms. For any other mesh, select it
and click **Add .L/.R Suffixes** under **Rig Naming → Vertex Groups**.

### Convert UVs to UDIM refused
The **Poser UDIM Report** says why; see [when it refuses]({% link textures.md %}#when-it-refuses).

## Reporting a problem

Please [open an issue](https://github.com/PsyDreamer-3D/poser_tools/issues/new?template=bug_report.yml).
The form asks for:

- the figure (and any morph packages applied in Poser) and your Poser version;
- your Blender version and Poser Tools version (**Edit → Preferences → Add-ons**);
- what you did and what went wrong;
- the contents of the relevant report text block, if there is one.

Tested so far with Aiko 3, Hiro 3, Victoria 4, Michael 4, Aiko 4, Hiro 4, LaFemme, DawnSE, Dusk,
NearMe, and the legacy Poser 4 figures The Dork and Posette. Reports about other figures are
especially welcome.
