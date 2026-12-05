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

![The Shape Key Consolidation panel in the Poser tab, expanded: the Legacy Daz3D Figure dropdown set to Auto-Detect and the Consolidate Shape Keys button](assets/shape-keys-panel.png)

## What happens to the shape keys

- **Split morphs are merged.** A parent and its children (named with Blender's `.001`, `.002`, …
  duplicate suffix) become one shape key with the parent's name.
- **Children without a parent are kept.** If the full-body parent isn't in the file, the child becomes
  an ordinary shape key of its own, renamed without the child marker.
- **Joint-corrective morphs (JCMs) are removed.** In Poser a bone's rotation drives them. The FBX
  export keeps the shape but not that link, so in Blender they would never move. Removing them clears
  a lot of clutter (156 of 196 shape keys on LaFemme).
- **Millennium 4 joint correctives (JSMs) are folded in, then removed.** They're the same kind of
  morph as JCMs, but Poser exports some of them already turned up by the figure's default pose (on
  Hiro 4, the feet and thighs). Their current amount is added to the base shape first, so the figure
  keeps Poser's shape, and then the sliders go.
- **Millennium 4 head morphs become one shape key.** An export made after the unhide script carries
  a head morph twice: the head part under the dial's name (`MouthLaugh`) and the neck, eye and
  chest parts under the internal name (`PHMH4MouthLaugh`). The parts are merged into the dial's key.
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

The add-on works out which shape keys belong together from their names alone, because the FBX doesn't
record it. It's right for every figure tested, but it's a reconstruction, not Poser's own data.

## The report

Each run writes a **Poser Shapekey Report** text block: what was merged into what, what was kept or
renamed, which JCMs, JSMs and empty morphs were removed, and whether the figure was treated as a legacy Daz3D figure. Open a
Text Editor and pick it from the list.

What was merged is also saved on the mesh (`poser_shapekey_merges` in the mesh's custom properties).

## Running it again

Select the figure mesh and click **Consolidate Shape Keys** in the **Shape Key Consolidation** panel. A mesh that's
already been consolidated is left alone, with a message saying so. To start over, re-import.

## Legacy Daz3D figures

Daz3D's Millennium 3 figures (Victoria 3, Michael 3, Aiko 3, Hiro 3, …) name their morph parts with
a `p` or `PBM` prefix instead of the numeric suffix. Millennium 4 figures don't: their `PBM` morphs
are whole morphs, and any Millennium 4 morph name (`PHM…`, `FBM…`, `JSM…`, …) makes Auto-Detect say
no. **Legacy Daz3D Figure** decides which naming to look for:

- **Auto-Detect** (default): works it out from the shape-key names. Leave it here unless the result
  looks wrong.
- **Force On** / **Force Off**: overrides detection.

The report says which way it went (`Legacy Daz3D naming: auto-detected yes/no`).
