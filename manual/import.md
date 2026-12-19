---
title: Import
nav_order: 4
---

# Import

**Poser** tab → **Import** → **Import Poser FBX**, or **File → Import → Poser FBX (.fbx)**.

![The Import Poser FBX file browser, with the import options on the right: Custom Normals, the Armature section with the Use Poser Pose as Rest dropdown set to Auto-Detect and the Pose OBJ line under it, and the Shape Keys section with the Legacy Daz3D Figure and Joint Correctives dropdowns, ending with the Figure CR2 line naming Hiro 4.cr2](assets/import-dialog.png)

The importer is based on Blender's legacy FBX importer, which handles Poser's axes and bones better
than the current one. After loading the file it fixes the things Poser exports get wrong:

- puts Millennium 4 figures in the pose Poser shows. Poser exports a figure in its zero pose, so
  without this Victoria 4 and Michael 4 arrive with pointed feet and Aiko 4 and Hiro 4 with
  Victoria's and Michael's smaller eyes. A figure whose props Poser moves for its pose gets it too:
  AnimeDoll's eyes are separate props, and her zero pose sinks her into the floor. Other figures keep
  their zero pose, so LaFemme arrives with straight legs instead of her slightly bent default
  stance; set **Use Poser Pose as Rest** to **Force On** to get it. When the pose is used, whatever
  pose the figure is in when you export becomes its rest pose, so export from Poser's default pose.
  Clothing and hair conformed to the figure get the same pose, and props are moved, turned and scaled
  as Poser shows them;
- removes the `Face_Camera` camera-target bone Poser adds, and straightens the bones it bent;
- centers the neck bone (left where Poser has it if the pose you exported leans or twists the neck to a
  side);
- points fingertips, toe tips and thumbs along their finger or toe;
- recalculates bone rolls toward Global +Z;
- moves bones that Poser placed on the wrong side of the face back to their own side (on LaFemme,
  the lower cheek and lower lip bones); the status bar lists any it moved;
- removes the loose seam vertices Poser leaves behind;
- weights vertices Poser ties only to the figure's root to the bone of the vertices around them, so
  they follow a pose (the tops of AnimeDoll's shoes); the status bar lists the meshes it changed;
- removes unused material slots and restores Poser's body-part material order;
- splits conforming figures (hair, clothing) into their own armatures and parents their meshes to the
  main figure's armature;
- keeps props attached to a body part (a hair prop on the head, earrings, a hat) parented to that
  bone, where they sit in Poser; the status bar lists them;
- [consolidates the shape keys]({% link shape-keys.md %}).

The main armature is named `Armature`. Conforming figures' armatures are named after their mesh
(`Skirt_Armature` for `Skirt`) and hidden; their meshes follow the main one.

## Poser's FBX export options

These settings in Poser's FBX **Export Options** were tested:

- **Export standard units**: **Poser native units**, **Scale** 100 %. Keep the scale at 100 if you
  also export an OBJ (below), or the two don't line up.
- Ticked: **Include Normals**, **Include Rigging**, **Export every frame as keyframe**, **Embed
  Media** and **Include Geometry**.
- **Bake all morphs**: your choice. Unticked, every morph comes through as a shape key you can dial
  in Blender. Ticked, Poser applies the dialed-in morphs to the mesh and exports no shape keys. For
  Millennium 4 figures it decides more than that; see
  [Exporting Millennium 4 figures](#exporting-millennium-4-figures).
- Unticked: **Triangles Only**, **Bake diffuse color into diffuse texture**, **Bake transparency to
  diffuse texture alpha**, **Compile texture atlas** and **Maximum texture size**.
- **Invert transparency map** unticked. Ticked, it flips the figure's transparency maps, so what
  should be transparent (black) comes out opaque and the other way round; unticked keeps them as
  the figure's artist made them.
- **FBX File Type** Binary, **FBX Format Version** FBX 2019.

## Match Poser's shape exactly: export an OBJ too

**Use Poser Pose as Rest** has to work out the posed shape from the FBX's skin weights, and those
are only an approximation of how Poser bends a figure. Most of the figure comes out exact, but
around bent joints it can be off: on Hiro 4 the groin pinches and the ankles twist by up to 2 cm,
and the upper teeth and gums don't follow the jaw forward.

**When you need it:** when the figure's shape in Blender doesn't match Poser around bent joints. The
bones are in the right place; it's the skin around them that's off. Daz3D's Millennium 4 figures
(Victoria 4, Michael 4, Aiko 4, Hiro 4) are the main case, since their default pose bends the feet
and moves the eyes and jaw. So far only Hiro 4 has been measured. The OBJ is used only when the
pose is: for a figure **Auto-Detect** leaves in its zero pose, like LaFemme, set **Use Poser Pose as
Rest** to **Force On**, or the import says the OBJ wasn't used and why. A figure Poser exports in its
zero pose doesn't need one either: the import says so and leaves the OBJ unused.

Poser can tell you the real shape:

1. Right after exporting the FBX, without changing anything in the scene, export the same figure
   with **File → Export → Wavefront OBJ**. Save it in the FBX's folder under the FBX's name:
   `Hiro4.obj` beside `Hiro4.fbx`. Include only the figure, not its hair, clothing or props: the
   import finds the figure's mesh by its vertex count.
2. Poser's default **Export Options** work. These were tested: **Export object groups for each body
   part**, **Weld body part seams** and **Include body part names in polygon groups** ticked, the
   rest unticked, **Export Scale Percentage** 100. Keep the scale at 100: at any other scale the OBJ
   doesn't line up with the FBX and is ignored.
3. Import the FBX as usual. The import dialog says it will look for the OBJ under **Use Poser Pose
   as Rest**.

An OBJ saved elsewhere or under another name can be set as **Poser Pose OBJ** in the **Poser** tab's
**Import** panel instead (its folder button lists only `.obj` files); that field wins over a
same-name OBJ beside the FBX. It stays set for the
whole .blend, so clear it before importing another figure.

With an OBJ found, the import takes the figure's rest shape from it. The status bar says how much
that changed, and the **Poser Import Report** text block lists the difference by bone. An OBJ that
doesn't match the FBX (another figure, pose or export scale) is ignored with a warning, and the
shape is worked out from the skin weights as before. A small pose change between the two exports can
slip past that check, so export them back to back. Only the figure's own mesh uses the OBJ: hair and
clothing still come from the skin weights.

Posing the figure in Blender afterwards still uses the FBX's skin weights, so bending a joint far
from Poser's default pose can show the same kind of pinching.

## Exporting Millennium 4 figures

Poser's FBX export leaves out morphs marked hidden. Daz3D's Millennium 4 figures (Victoria 4,
Michael 4, Aiko 4, Hiro 4) keep most full-body and head morphs in hidden parts, one per body part,
driven by a visible dial, so those shapes never reach the FBX. First decide whether you'll dial
morphs in Blender:

- **No: tick Bake all morphs.** Poser applies every dialed-in morph to the mesh, hidden parts
  included, so the figure arrives as Poser shows it, with no shape keys. You don't need the script
  below or the figure's CR2, and the file is smaller and quicker to import (Hiro 4: 17 MB instead of
  46 MB). To change the figure's shape later, change it in Poser and export again.
- **Yes, for expressions or to reshape the figure in Blender: leave Bake all morphs unticked.** Then
  run the
  [Unhide Morphs for FBX](https://github.com/PsyDreamer-3D/poser_tools/blob/main/poser_scripts/unhide_morphs_for_fbx.py)
  script in Poser before exporting, and point the import at the figure's CR2 (below):

1. Download `unhide_morphs_for_fbx.py`
   ([raw file](https://raw.githubusercontent.com/PsyDreamer-3D/poser_tools/main/poser_scripts/unhide_morphs_for_fbx.py)).
2. In Poser, select the figure, then **File → Run Python Script** and pick the file. Poser's Python
   window says how many morph dials it unhid.
3. Export the FBX as usual. Don't save the scene afterwards unless you want those dials to stay
   visible in Poser.

On import, each morph's body-part pieces merge back into one shape key, set to the value Poser had.
A Hiro 4 exported this way matches the same figure exported with **Bake all morphs** to within
0.15 mm.

The script only changes the selected figure, so hair and clothing are left alone, and they don't
need it. Their morphs aren't hidden: none are in the Millennium 4 clothing and hair checked (H4
Urbane, Steam Cowboy for M4, Austin Hair). An item saved after injecting morphs into it might have
hidden ones. If a clothing mesh's section of the **Poser Shapekey Report** lists empty morphs
removed, select that item in Poser, run the script on it too, and export again.

### Point the import at the figure's CR2

Exported with its morphs (**Bake all morphs** unticked), a Millennium 4 figure also needs its
`.cr2`, the file Poser loads it from (Hiro 4's is
`Runtime/Libraries/Character/DAZ People/Hiro 4.cr2`). Set **Figure CR2** in the **Poser** tab's
**Import** panel before clicking **Import Poser FBX** (its folder button lists only `.cr2` files); the import dialog shows which file it will
use under **Shape Keys**. The CR2 says which shape keys are pieces of the same head morph, and which
dial a shared label belongs to. The FBX records neither, and guessing from the names merged morphs
that don't belong together. It stays set for the whole .blend, though: change it before importing a
different figure, or that figure gets the wrong CR2. One that doesn't match the figure (it names
fewer than half its JCMs, or its body parts aren't the armature's bones) is ignored for JCMs, with a
warning.

Any figure with joint-corrective morphs (JCMs), like LaFemme or Aiko 3, uses its CR2 too: with it
the JCMs follow the joints as in Poser, and without it they're folded into the mesh. See
[Joint correctives]({% link shape-keys.md %}#joint-correctives). On Aiko 3 and Hiro 3 it also makes
the head morphs that move the eyes in Poser (`Realistic`, `EyeWidth`, …) move them in Blender; see
[Shape keys]({% link shape-keys.md %}#what-happens-to-the-shape-keys).

#### Figures with injected morph packs

Morph packs like Morphs++ (for Victoria 4, Michael 4, Aiko 4 and Hiro 4) are injected into the
figure in Poser, so the figure's own `.cr2` doesn't have them. Their body morphs are split across body parts the same way head morphs
are, and without them in the CR2 each dial arrives as two shape keys (`WaistWidth` and
`PBMWaistWidth`). To fix that, save the figure as a new CR2 once its morphs are in:

1. In Poser, load the figure and inject the morph pack (and any others you use).
2. Add the figure to the library (the **+** button at the bottom of the **Figures** library). Poser
   writes a new `.cr2` with every injected morph in it. Saving before or after running the unhide
   script both work.
3. Set that `.cr2` as **Figure CR2**, then import the FBX.

The **Poser Shapekey Report** lists shape keys the CR2 doesn't have; if it lists your pack's
morphs, the CR2 was saved before injecting, or it's the figure's original one. A figure already
imported with the wrong CR2 needs importing again.

A full-body morph comes in under its internal name (`FBMH4HiroBody`), not the dial's label. A head
morph's pieces are merged into one shape key under the dial's label (`MouthLaugh`, `Stylized1`),
and so are the pieces of an injected pack's body morph (`WaistWidth` on Victoria 4 with Morphs++).
Where Daz3D gave a body dial and a head morph the same label, the head morph's shape key gets its
internal name instead, so it isn't mistaken for the body dial: on Hiro 4, `FHMH4HiroBase` (labelled
`Hiro4` in Poser) and `FHMH4Realistic` (`Realistic`); on Aiko 4, also `FHMA4Stylized`.

Without the CR2 the figure still imports, but head morphs stay split in two, the shared labels
aren't fixed, and turning a head morph doesn't move the eyes or jaw. The status bar and the **Poser Shapekey Report** say so. Set **Figure CR2** in the
**Shape Key Consolidation** panel afterwards and click **Consolidate Shape Keys** to finish; see
[Shape keys]({% link shape-keys.md %}#running-it-again).

Hair and clothing conformed to the figure don't need the CR2. Their morphs come out whole, so the
import merges them without it, and the warning is only about the figure.

The script leaves two things hidden. Daz3D's empty morph slots stay hidden, because unhiding them
exports thousands of empty shape keys. Body parts that are switched off, like Hiro 4's eyebrows, are
skipped too: Poser leaves out their geometry but would write their morphs onto another part's
vertices.

## Options

| Option | Default | What it does |
|---|---|---|
| Custom Normals | Off | Uses the FBX's normals instead of letting Blender compute them. |
| Use Poser Pose as Rest | Auto-Detect | Imports the figure in the pose Poser shows. **Auto-Detect** does it for Millennium 4 figures (flat feet on Victoria 4 and Michael 4, stylized eyes on Aiko 4 and Hiro 4) and for figures with props Poser moves for the pose (AnimeDoll); others keep their zero pose. **Force On** does it for every figure, **Force Off** for none. |
| Pose OBJ | Beside the FBX | Shows where the import looks for Poser's OBJ: a same-name `.obj` beside the FBX, or the file set as **Poser Pose OBJ** in the **Poser** tab's **Import** panel. See [Match Poser's shape exactly](#match-posers-shape-exactly-export-an-obj-too). |
| Ignore Leaf Bones | Off | Skips the last bone of each chain. |
| Force Connect Children | On | Connects child bones to their parent. |
| Automatic Bone Orientation | On | Points each bone toward its child. |
| Primary / Secondary Bone Axis | Y / X | Bone axis conversion, as in Blender's own FBX importer. |
| Separate Figures | On | Splits conforming hair and clothing into their own armatures. |
| Consolidate Shape Keys | On | Merges Poser's split morphs right after import. Turn off to get the raw shape keys. |
| Legacy Daz3D Figure | Auto-Detect | How shape keys are grouped for Millennium 3 / 4 figures. See [Shape keys]({% link shape-keys.md %}#legacy-daz3d-figures). |
| Joint Correctives (JCMs) | Drive with CR2 | Whether joint-corrective morphs are driven by the joints (with the CR2), kept as plain shape keys, or folded into the mesh. See [Shape keys]({% link shape-keys.md %}#choosing-what-happens-to-jcms). |
| Figure CR2 | None | Shows the `.cr2` the import will use. Set it in the **Poser** tab's **Import** panel, not here. Needed for Millennium 4 figures (Victoria 4, Michael 4, Aiko 4, Hiro 4), on any figure for JCMs to follow the joints, and on Aiko 3 and Hiro 3 for head morphs to move the eyes. See [Point the import at the figure's CR2](#point-the-import-at-the-figures-cr2). |

If something goes wrong partway through the armature fixes, Blender is returned to Object Mode and
the error is shown. Please [report it]({% link troubleshooting.md %}#reporting-a-problem).

## Animation

The importer doesn't import animation, even when the FBX has some. A still figure's export holds a
single frame, the pose Poser shows, and **Use Poser Pose as Rest** is how that pose is applied.
