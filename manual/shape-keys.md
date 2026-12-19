---
title: Shape keys
nav_order: 5
---

# Shape keys

Poser splits a full-body morph into a parent and one child per body part, and the FBX export keeps
them as separate shape keys: one morph turns into a dozen sliders that only work together. The add-on
puts each set back into a single shape key.

This runs on import (**Consolidate Shape Keys** in the import dialog, on by default). The **Shape Key Consolidation**
panel in the **Poser** tab is closed by default: you only need it to run consolidation again,
or on a mesh imported some other way.

![The Poser tab with the Import panel (Figure CR2 and Poser Pose OBJ fields, Import Poser FBX button) above the expanded Shape Key Consolidation panel: the Legacy Daz3D Figure dropdown set to Auto-Detect, the Joint Correctives dropdown set to Drive with CR2, the Figure CR2 field, the Consolidate Shape Keys button, and under Before rigging or sculpting the Bake Morphs button, with Copy Shape Keys from Pre-Bake greyed out until a bake has been done; the Joint Correctives sub-panel is closed below them](assets/shape-keys-panel.png)

## What happens to the shape keys

- **Split morphs are merged.** A parent and its children (named with Blender's `.001`, `.002`, …
  duplicate suffix) become one shape key with the parent's name.
- **Children without a parent are kept.** If the full-body parent isn't in the file, the child becomes
  an ordinary shape key of its own, renamed without the child marker.
- **Joint-corrective morphs (JCMs) follow the joints, given the figure's CR2.** In Poser a bone's
  rotation drives them. The FBX export keeps the shape but not that link; the CR2 has it, so with
  **Figure CR2** set the import adds drivers that turn each JCM up as its joint bends, as Poser
  does (see [Joint correctives](#joint-correctives) below). Without the CR2 they'd never move, so
  the amount Poser's pose gives them is folded into the base shape and the sliders are removed.
  That's only when the figure takes Poser's pose as its rest (see **Use Poser Pose as Rest** on the
  [Import]({% link import.md %}) page): a figure kept in its zero pose, like LaFemme on
  **Auto-Detect**, gets them at 0, since straight joints don't turn them up.
  **Joint Correctives** changes that (below).
- **Millennium 4 joint correctives (JSMs) are treated like JCMs.** With the CR2 they follow the
  joints. Poser exports some of them already turned up by the figure's default pose (on Hiro 4, the
  feet and thighs), and the drivers give them those same amounts at rest, so the figure keeps
  Poser's shape. Without the CR2 that amount is folded into the base shape and the sliders go.
- **Millennium 4 head morphs become one shape key.** An export made after the unhide script carries
  a head morph twice: the head part under the dial's name (`MouthLaugh`) and the neck, eye and
  chest parts under the internal name (`PHMH4MouthLaugh`). The parts are merged into the dial's key.
  Which parts belong to which dial comes from the figure's CR2, so this needs **Figure CR2** set.
  Body morphs from an injected pack like Morphs++ are split the same way (`WaistWidth`
  on the abdomen, `PBMWaistWidth` on the hips, chest and thighs) and are merged the same way, but
  only from a CR2 saved in Poser after injecting; see
  [Figures with injected morph packs]({% link import.md %}#figures-with-injected-morph-packs).
- **Millennium 4 labels used twice are renamed.** Daz3D gave some body dials and head morphs the
  same label. The shape key with that label is the head morph, so it takes the head morph's internal
  name: `Realistic` becomes `FHMH4Realistic` and `Hiro4` becomes `FHMH4HiroBase` on Hiro 4 (also
  `Aiko4` and `Stylized` on Aiko 4). The body dial is the `FBM…` key. This also needs the CR2.
- **Millennium 4 head dials move the eyes and jaw again.** In Poser, a full-head morph like
  `FHMH4Realistic` or `FHMH4HiroBase` also resizes and moves the eyes and moves the jaws, through
  the figure's bones rather than its shape. With the CR2 set, the import adds drivers to the eye and
  jaw bones, so turning one of those shape keys in Blender does the same (on Hiro 4, within 0.02 mm
  of Poser's own export). The upper jaw's vertices are given fully to the upper jaw bone, as Poser
  moves that part in one piece; the FBX had some gum vertices weighted to the head, which left them
  behind. With a [posed OBJ]({% link import.md %}#match-posers-shape-exactly-export-an-obj-too)
  that's exact; without one the add-on goes by each vertex's largest weight, which misses a few gum
  vertices. Two things aren't driven: the jaw rotation some Aiko 4 and Victoria 4 head morphs add,
  and the eye movement from expression dials (`PHM…`). The report lists the first.
- **Millennium 3 head dials move the eyes too.** On Aiko 3 and Hiro 3, `Realistic` (Hiro 3:
  `HdRealistic`), `HdStylized` and the eye dials (`EyeWidth`, `EyeHeight`, `EyeDepth`,
  `EyesSmall`) move the eyes in Poser as well as reshaping the head. With **Figure CR2** set, the
  import adds the same kind of drivers to the eye bones, so turning `Realistic` up on Aiko 3 brings
  the eyes 7.86 mm in to match the narrower sockets. Aiko 3's `HdFaceCheeky` also flattens the eyes
  slightly; that isn't driven, and the report says so. A Millennium 3 figure imported without its
  CR2, or before this version, has to be imported again with **Figure CR2** set to get them.
- **Empty morphs are removed.** Poser's FBX export leaves out morphs marked hidden and writes the
  dials that drive them as empty shape keys. Daz3D's Millennium 4 figures build most full-body and
  head morphs that way, so dials like Stylized or the brow and mouth controls arrive with nothing
  in them (58–69 on Victoria 4, Michael 4, Aiko 4 and Hiro 4). Dials that move bones rather than
  the shape, like Grasp or Spread, arrive empty too. The report lists every one removed. To keep
  the morphs, run the unhide script in Poser before exporting; see
  [Exporting Millennium 4 figures]({% link import.md %}#exporting-millennium-4-figures).
- **Overlaps are reported.** If two children of one morph move the same vertex, both moves are added
  together, which can overshoot. Poser exports haven't shown this, but if it happens the report says
  so and the status bar shows a warning.

The add-on works out which shape keys belong together from their names, because the FBX doesn't
record it. It's right for every figure tested, but it's a reconstruction, not Poser's own data.
Millennium 4 head morphs are the exception: there it reads Poser's own data from the figure's CR2.

## Joint correctives

With **Figure CR2** set, every JCM the CR2 describes stays a shape key, driven by the joints it
reads (the knee's bend, the thigh's side-to-side turn) through the same math Poser uses. Pose the
figure and the corrective shapes come in: on LaFemme, `JCMlThighSide89` reaches 1 with the left
thigh out to the side at 89°, and on Aiko 3 `JCMlCollarBend` reaches 1 with the collar raised 50°.
Driven keys show purple in the shape-key list; you don't set them by hand.

Where Poser drives one JCM differently on different body parts, it stays one shape key per part.
LaFemme's knee corrective comes in as `JCMlKneeBend90` and `JCMrKneeBend90`, after the dials that
turn each one up; parts that differ some other way get the body part's name added
(`JCMlArmUpBack.neck`).

The **Joint Correctives** sub-panel of **Shape Key Consolidation** lists each driven JCM (and JSM)
with its current value, greyed because the joints set it: pose the figure and watch them change.
The list scrolls, and its filter (the small arrow under it) finds a key by name; Hiro 4 has 124. Beside a
value is the Poser dial that JCM reads, which you set by hand as in Poser and which adds to what the
joint gives. Dials read by more than one JCM sit above the list: on LaFemme, her
`ON <- Use JCM -> OFF` switch, which turns every JCM off at 1, and the few dials her split JCMs share.
Aiko 3's JCMs read only her joints, so she has values and no dials.

![The Joint Correctives sub-panel on LaFemme with her left thigh turned out 45 degrees: 39 JCM keys driven by the joints, her shared dials (ON <- Use JCM -> OFF and the arm dials) above a scrolling list of driven keys, each with its live value and its own Poser dial; JCMlThighSide89 reads 0.467](assets/joint-correctives-panel.png)

The drivers follow bone renames (**Add .L/.R Suffixes**) and survive **Bake Morphs**, which never
bakes a driven JCM. They read the imported armature's bones, though, so a rig generator that builds
a new deforming armature (Rigify, CloudRig) leaves them reading the old one.

A JCM table with more than two steps (LaFemme's `JCMlThighFwd80`) is followed in straight lines
between its steps; Poser may curve between them, which leaves the shape up to about 1 % short.
On Hiro 4 and Michael 4, DAZ's left-thumb correctives (`JCMlThmbSBkTi`, `JCMlThmbSFwTi`) multiply
by the thumb's side-to-side amount twice where the right thumb's do it once, so the left one comes
in more slowly. That's how DAZ's CR2 is written and how Poser runs it, so it's kept.

### Choosing what happens to JCMs

**Joint Correctives**, in the import dialog under Shape Keys and in the **Shape Key Consolidation**
panel, picks one of three:

- **Drive with CR2** (the default): driven by the joints when **Figure CR2** is set. Without the
  CR2 there's nothing to drive them from, so they're folded in and removed, as described above.
- **Keep Without Drivers**: every JCM stays a plain shape key at the amount Poser's pose gave it (0
  on a figure kept in its zero pose), for
  driving it yourself or from a rig. Its pieces merge by name like any other morph, so LaFemme's knee
  corrective is one `JCMKneeBend90` key for both knees, not the two keys **Drive with CR2** makes.
- **Bake and Remove**: folded in and removed even with **Figure CR2** set. The CR2 is still used for
  Millennium 4 naming.

## The report

Each run writes a **Poser Shapekey Report** text block: what was merged into what, what was kept or
renamed, which JCMs and JSMs are driven by which joints (`JCM drivers: …`) and which were folded
in, which empty morphs were removed, and whether the figure was treated as a legacy Daz3D figure. Open a
Text Editor and pick it from the list.

On a Millennium 4 figure it also says whether the CR2 was read, which head-morph pieces were merged
and which labels renamed, which bones the head dials now drive (`Eye/jaw drivers: 18 on lEye,
lowerJaw, rEye, upperJaw` on Hiro 4), how many upper-jaw vertices were reweighted, and any link
that isn't driven. Aiko 3 and Hiro 3 get the drivers line too (`Eye/jaw drivers: 12 on Left_Eye,
Right_Eye`); Aiko 3's also lists `leftEye.zScale` and `rightEye.zScale` as not driven, the slight
eye flattening from `HdFaceCheeky`.

What was merged is also saved on the mesh (`poser_shapekey_merges` in the mesh's custom properties).

## Running it again

Select the figure mesh and click **Consolidate Shape Keys** in the **Shape Key Consolidation** panel. A mesh that's
already been consolidated is left alone, with a message saying so. To start over, re-import.
JCMs folded in because **Figure CR2** wasn't set can't come back that way: set it and import again
(or import with **Consolidate Shape Keys** off, set it, and click the button).

One exception: a Millennium 4 figure imported without its CR2. The panel says it needs one. Set
**Figure CR2** to the figure's `.cr2` and click **Consolidate Shape Keys**: only the Millennium 4
step runs (merging head-morph pieces, renaming shared labels and adding the eye and jaw drivers),
with the same result as importing with the CR2 set. If **Figure CR2** is empty, the CR2 the mesh was imported with is used.

On a figure baked with **Keep Undialed Shape Keys** off (below), there are no shape keys left to
consolidate: use **Copy Shape Keys from Pre-Bake** instead.

## Baking morphs into the mesh

Once you've chosen a figure's look, a plain mesh is easier to rig or sculpt than one held up by
dialed shape keys. **Bake Morphs** turns the dials you've set into the mesh itself, and keeps a
working copy of the figure in case you want a shape key back later. It works on any mesh with
shape keys, not only Poser figures.

1. Select the mesh. Dial the shape keys to the look you want. Anything dialed now becomes part of
   the mesh.
2. In **Shape Key Consolidation**, click **Bake Morphs**. Choose whether to keep the other shape
   keys, then click **Bake**.

- **Keep Undialed Shape Keys** (on by default): the dialed shape keys are folded into the mesh and
  removed; the ones at 0 stay as sliders, and still work as before.
- Off: every shape key goes, and the mesh is just the shape you see. Bring back the ones you want
  afterwards (below).

The figure looks exactly as it did. Before it changes anything, the bake copies the figure (the mesh
and its armature) into a hidden **Poser Pre-Bake** collection, named `… (Pre-Bake)`. The copy keeps
all its shape keys (and drivers), so it's still a working, dialable figure: show the collection in
the Outliner to use it, or delete it once you're done with it. Each bake makes a new copy.

### Eyes and jaw driven by head morphs

On a Victoria 4, Michael 4, Aiko 4 or Hiro 4 imported with its CR2, the head morphs also move the
eye and jaw bones, through drivers; on Aiko 3 and Hiro 3, the eye bones. A new rig (Rigify, CloudRig, your own) replaces those bones and
drops the drivers, so bake before rigging. The bake handles them too:

- The eyes and jaws move to where the drivers had them, their bones' rest pose moves with them (the
  eye bones take the new size as length), and the drivers are removed. On Hiro 4 the eyes and jaws
  stay within 0.02 mm of Poser's own export.
- The head morphs that drive them are always baked and removed, even at 0: without their drivers
  they would reshape the face but leave the eyes behind. On Hiro 4 that's `FHMH4Realistic`,
  `FHMH4HiroBase` and the other full-head morphs; on Aiko 3 it's `Realistic`, `HdStylized` and the
  eye dials `EyeWidth`, `EyeHeight`, `EyeDepth` and `EyesSmall`. Set them before baking.
- Shape keys you keep or copy back are fitted to the moved eyes and jaw, so they still move the
  mesh exactly as they did.
- A pose you'd given the figure, an opened jaw or a turned head, stays a pose: it isn't baked in.
  Other meshes bound to the same armature move with the eyes and jaw and keep their own shape keys.

Victoria 4 and Michael 4 on their own have no such drivers: their CR2s have the slots for Aiko 4's
and Hiro 4's head morphs, but empty (`EMPTY-Realistic`). The drivers only appear when those
morphs are injected in Poser before exporting.

For this step the bake needs the armature visible (it edits the rest pose) and the figure's
Armature modifier as the import left it: **Preserve Volume**, **Bone Envelopes** and **Multi
Modifier** off, no vertex group set. It refuses otherwise and says why.

### Bringing shape keys back

**Copy Shape Keys from Pre-Bake** opens a list of the copy's shape keys. Tick the ones you want
(expressions like `MouthLaugh`, usually) and click **Copy**; the filter under the list finds keys by
name. Each one moves the mesh exactly as it did before the bake. They come in at 0:

- A key that was dialed at the bake is already in the mesh at that value. The list marks it
  (`baked at 0.50`); turning it up adds on top.
- A head morph that drove the eyes or jaw (on Millennium 4, or Aiko 3's and Hiro 3's eye dials)
  comes back as a shape only. Its eye and jaw movement is part of the rest pose now, and turning it
  doesn't move them. The list marks it `head dial`.

A key that's already on the mesh is skipped. The **Poser Morph Bake Report** text block lists what
was baked and what was copied. <kbd>Ctrl</kbd>+<kbd>Z</kbd> undoes a bake or a copy.

## Legacy Daz3D figures

Daz3D's Millennium 3 figures (Victoria 3, Michael 3, Aiko 3, Hiro 3, …) name their morph parts with
a `p` or `PBM` prefix instead of the numeric suffix. Millennium 4 figures don't: their `PBM` morphs
are whole morphs, and any Millennium 4 morph name (`PHM…`, `FBM…`, `JSM…`, …) makes Auto-Detect say
no. **Legacy Daz3D Figure** decides which naming to look for:

- **Auto-Detect** (default): works it out from the shape-key names. Leave it here unless the result
  looks wrong.
- **Force On** / **Force Off**: overrides detection.

The report says which way it went (`Legacy Daz3D naming: auto-detected yes/no`).
