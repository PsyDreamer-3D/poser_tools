# Handoff: UDIM conversion (`poser.convert_to_udim`)

Status: **integrated on `feature/udim_conversion` (targets `main`), verified headless on Blender 5.2.5 LTS
and 5.3.0 against a synthetic figure, a real textured Aiko 3 import (converted; render unchanged) and a
real LaFemme import (refused). Painting across seams, Ctrl+Z and Texture Format checked by hand by the
owner in Blender (2026-11-30); the exported tiles open in Krita and PhotoCraft (owner, 2026-12-01).
Figures whose UVs already use a UDIM layout (LaFemme) are detected and refused; supporting them is an
open question.**

## Why

Painting across seams. Millennium 3 figures (V3, M3, Aiko 3) give each texture its own 0–1 UV square,
so the head, body and limb maps all overlap in UV space and a brush stroke can't cross from one to the
next. UDIM puts each map on its own tile of one UV map, so a single tiled image covers the whole figure
(Genesis figures already ship that way). Exporting the textures with UDIM names is the other half: it
saves renaming and re-importing them by hand in Krita or PhotoCraft.

## What it does

`OT_ConvertToUdim_Operator` (`operators/convertToUdim.py`), button in the **Textures** panel of the
add-on's N-panel tab. Active mesh, Object Mode.

1. **Groups material slots by base-color image file.** Slots sharing a map (Aiko's torso/hip/neck zones →
   body map) become one tile group. A slot with no base-color map is grouped by its transparency map
   (`alpha`, then `mask`, then any image), so lashes, brows and corneas get tiles too, and a material
   with no images at all gets a tile of its own. Images are compared
   by file path, not datablock (see Decisions).
   The head's map goes on `start_tile` (default 1001); the other groups follow in slot order.
2. **Writes a new UV map** (`UDIM` by default) with each group shifted by whole tiles. The source map,
   vertex count/order, topology and shape keys are untouched.
3. **Exports every texture channel as a UDIM set**: `<prefix>_<channel>.<tile>.<ext>`. A material's
   images are the ones that reach its active Material Output, found by walking upstream through node
   groups (in through Group Output, back out through Group Input), so dead branches and a shared group's
   unused outputs don't count. Channels are found
   by walking each Image Texture's links downstream (`base_color`, `alpha`, `roughness`, `bump`, `normal`,
   `mask` for Poser-style Mix Shader transparency, `misc` fallback). **Texture Format** picks the file
   format: **PNG** (default), **JPEG** or **TIFF** converts any texture not already in that format;
   **Same as Source** copies each file byte for byte.
4. **Loads each set as a tiled Image** (colorspace copied from the source) and points the original Image
   Texture nodes at it, inside node groups too. Every UV read feeding a converted image (a UV Map node,
   or an Attribute node naming a UV map) is repointed to the UDIM map, whatever map it named before.
5. **Does not merge materials.** Lashes and eyes keep their own shader and blend settings.

Dry run is the default: the plan goes to the **Poser UDIM Report** text block and nothing changes.

## Files

| File | Role |
|---|---|
| `core/udim_math.py` | Pure numpy, no `bpy`: tile offsets, per-loop slot expansion, offset table, bounds check, existing-layout detection, naming. |
| `core/udim.py` | Blender side: material/channel inspection, plan building, UV read/write, texture export, tiled-image loading, rewiring. |
| `operators/convertToUdim.py` | The operator: options dialog, dry run, order of operations, report. |
| `ui/convertToUdim.py` | The **Textures** panel. |
| `tests/test_udim_math.py` | `.venv/bin/python -m pytest tests/` (no Blender needed). |

## Order of operations (apply)

plan → error checks → export files → load tiled images → **write UV map** → set it active/render →
rewire image nodes and UV reads → report.

Everything that can fail runs before the mesh or any material changes. On a failure the operator
removes the tiled images it already loaded, writes the report with an `ABORTED …` line, and cancels: the
.blend is as it was. Files already exported stay on disk (they can't be rolled back); the report lists
them under `Written:`.

## Guards

| Situation | Behavior |
|---|---|
| Slot has no base-color image | Grouped by its transparency map (`alpha`, `mask`, then any image); the report labels the tile "no base color; grouped by …" |
| Slot has no image textures at all | Own tile per material, UVs only (report: "no textures; UVs only"); not counted by the existing-UDIM check |
| Slot has no material | Skipped; UVs stay 0–1 (warning: overlaps tile 1001) |
| Any material already uses a TILED image (full or partial re-run) | Error for the whole run, naming how many slots are converted; nothing written |
| Active UV is the UDIM map on re-run | Source falls back to the first non-UDIM map |
| UDIM map name already exists, Overwrite off | Error at plan time, before any export |
| Two materials in one tile disagree on a channel's image file | Error |
| One channel mixes formats across tiles, **Same as Source** | Error (`.jpg`/`.jpeg` and `.tif`/`.tiff` count as one format); pick a Texture Format to convert instead |
| Texture already in the chosen format | Copied byte for byte, not re-encoded |
| Non-JPEG texture converted to **JPEG** | Warning: lossy, alpha channel dropped |
| High-bit-depth (float) texture converted | Warning: 8-bit output not verified for these |
| Packed texture converted | Staged through a temporary file next to the output and loaded fresh (a packed image saves its packed bytes whatever its format setting) |
| UVs already in a UDIM layout: every group inside one whole tile, no two sharing, not all on 1001 (LaFemme) | Error, **even with Ignore Out-of-Bounds UVs**; the report lists each group's current tile |
| Source UVs outside 0–1 otherwise (eps 1e-4) | Error unless **Ignore Out-of-Bounds UVs** |
| Material shared with another mesh object | Warning (rewiring would break the other object) |
| `material_index` ≥ slot count | Clamped to the last slot, matching Blender's render behavior |
| Image textures inside node groups | Converted like top-level ones; the walk enters groups at any depth and leaves through Group Input / Group Output, and the report names nodes as `<group> / <node>` |
| Image or branch that doesn't reach the active Material Output (second output, unused group output, unconnected node) | Ignored: not grouped, exported or rewired |
| Node group rewired here is also used by a material outside this conversion (e.g. the tongue on its own object sharing the head group) | Error with **Export Textures** on: rewiring the group would break the other material, whose UVs aren't shifted; make the group single-user there first |
| One image node in a shared group feeds different channels in different materials | Error with **Export Textures** on: the node can only point at one tiled image |
| Material renders through a Ucupaint layer stack (root tree with Ucupaint's `yp.is_ypaint_node`, read through RNA or, with Ucupaint off, the tree's system properties) | Error for the whole run, listing the materials (see Decisions) |
| Two images in one channel of a material (layered shader) | Second one exported as `<channel>_2`, etc.; warning, once per group node |
| One channel's tiles come from images in different colorspaces | Warning: the tiled image uses the first image's colorspace for every tile |
| Mapping node with a non-identity transform feeding a converted image | Warning: the tile offset is transformed too |
| UV read (UV Map node, or Attribute node naming a UV map) feeding a converted image | Repointed to the UDIM map whatever it named (source map, a copy such as `UVMap_Body`, or empty); listed in the report with its old value |
| Attribute node feeding a converted image that names something other than a UV map on this mesh | Left as is; warning |
| Colorspace missing from the OCIO config | Warning; image left on the default |
| Output file already exists | Overwritten; marked `(overwrote)` in the report |
| Stale tile on disk from an earlier conversion | Removed from the tiled image; warning to delete the file |

## Decisions

- **New UV map, never edit the source.** Poser round-trips need the original layout, and keeping it makes
  the conversion repeatable and Ctrl+Z-safe.
- **Compare images by file, not datablock.** The FBX importer and MAT loading can each create a datablock
  for the same file (`body.png`, `body.png.001`); comparing datablocks raised false "one image per channel"
  errors.
- **Load tiled images before writing the UV map.** It's the last step that can fail, so it runs before
  the first one that changes the .blend.
- **No `REGISTER` in `bl_options`.** Its redo panel would re-run `execute()` on every tweak and export the
  textures again each time. The invoke dialog is the only place to set options.
- **Stale tiles are dropped from the image, not deleted from disk.** Blender's tiled-image load scans the
  folder, and `Image.reload()` scans it again (checked on 5.2.5 and 5.3), so tiles left by an earlier run
  get pulled in. Removing them has to happen after the reload, and a later manual Reload brings them back.
  Deleting the user's files would fix that but is the user's call, so the report says to.
- **Head's map on the first tile, the rest in slot order** (owner, 2026-11-30). Slot order alone doesn't
  give that: the importer's `sort_material_slots_by_face_order()` orders slots by first face, and on the
  textured Aiko 3 the torso is slot 0. The head material is found by name, `udim_math.is_head_material()`:
  a whole `Head` or `Face` token (`Figure_SkinHead`, `V4_Face`), so `EyeSurface`, `Headband` or
  `SkinScalp` don't match. Its base-color map's group gets `start_tile`. If nothing matches, tiles follow
  slot order and the report says so. Name matching was picked over geometry (topmost faces, head-bone
  weights) because eyes, teeth and lashes sit in the same region and would compete for it.
- **Left and right eyes keep separate tiles when their maps are separate files** (owner, 2026-11-30).
  On Aiko 3 their UVs are identical (all 958 UV coordinates match), so they could share a tile, but only
  with one image per channel. The two eye color maps are nearly the same picture (mean difference 0.008);
  the cornea transparency maps are mirror images (left matches flipped right at 0.011, unflipped at
  0.044), so one shared cornea map would put both catchlights on the same side. Separate tiles also keep
  per-eye looks possible and stop a stroke on one eye from painting the other. Grouping is by file, so
  eyes that use one file already share a tile; there's no option to force different files together.
- **v1 covers figures whose texture UVs overlap in 0–1, and refuses ones already laid out as UDIM**
  (owner, 2026-11-30). LaFemme-style figures only need their textures tiled, the easy half, but the
  pain point is Millennium 3 figures. The refusal ignores **Ignore Out-of-Bounds UVs** on purpose:
  that option exists for V3 islands that spill slightly past an edge, and on a pre-tiled figure it
  would export maps under the wrong tile numbers. `udim_math.existing_tile_layout()` tells the
  two apart: a group that overflows past a tile edge, two groups on one tile, or everything on 1001
  means it's not a UDIM layout.
- **No placeholder tiles.** The prototype had a **Fill Missing Tiles** option that wrote flat filler tiles
  where a channel had no map. It only matters once materials are merged into one shader, which v1 doesn't
  do, and painting doesn't need it: the base-color set covers every tile that has a color map, and the
  transparency-only tiles (lashes, corneas) have no color tile at all, so a color stroke that reaches
  them has nowhere to land. Cut from v1 (owner, 2026-11-30); bring it back with material merging.
- **Transparency-only slots get tiles** (owner, 2026-11-30). A slot without a base-color map used to be
  skipped, keeping its 0–1 UVs on top of tile 1001. On Aiko 3 that put the lashes, brows and corneas over
  the body map, so in Texture Paint's Single Image mode a stroke that touched them wrote into the body
  texture. They're now grouped by their transparency map (`_KEY_CHANNEL_ORDER` in `core/udim.py`).
- **Untextured materials get tiles too** (owner, 2026-11-30). Aiko 3's PubicHair has no images, so it was
  skipped and sat on tile 1001 under the head; painting it would write into the head map. Each such
  material now gets its own tile, keyed by material name since there's no image to share. They're left
  out of the existing-UDIM check (no maps to misplace; LaFemme's untextured eyebrows, eye surface and
  tearline would otherwise break its detection) and out of the "already converted" check (on a re-run
  they're all that's left to group).
- **Any converted slot refuses the whole run** (found in testing, 2026-11-30). After converting Aiko 3,
  the corneas were pointed back at their plain images (to swap in un-inverted maps) and the operator run
  again with **Overwrite Existing**. Only the corneas and PubicHair were planned, but the `UDIM` map is
  rewritten whole, so every converted slot went back to 0–1 on tile 1001 and the new groups were numbered
  from 1001 on top of them; the alpha set also picked up the old tiles from disk. Partial re-runs would
  need the plan to read the existing layout, which v1 doesn't do. To change a texture after converting,
  edit its tile file and Reload the image; to start over, Ctrl+Z or restore the original materials.
- **Texture Format: PNG by default; JPEG, TIFF or Same as Source on request** (owner, 2026-11-30).
  Conversion uses `Image.save(save_copy=True)` with the image's `file_format` swapped for the call and
  restored, so the user's image is never repointed. From 8-bit JPEG and PNG sources, PNG and TIFF come out
  pixel-identical (checked on 5.2.5 and 5.3). JPEG re-encoding is lossy even JPEG to JPEG, so a texture
  already in the target format is copied, never re-saved. PNG is the default because painting is the
  point: Blender re-saves painted tiles in the tile's own format, and every JPEG save loses detail again.
  Same as Source (byte-for-byte, the prototype's only behavior) stays available. EXR wasn't offered: Poser textures are 8-bit.
- **Converting several objects together was considered and not built** (owner, 2026-11-30). The case was
  Aiko 3 plus a separate ear prop with its own texture, where the head/ear join has to be seamless.
  Blender's tiled images can be shared across objects, and the file-based grouping would already put a
  prop that reuses the head texture on the head's tile. But Blender's Texture Paint paints only the
  active object (the owner's experience; not tested here), so for a prop with its own texture a shared
  UDIM set gives it a neighboring tile and nothing more: strokes still stop at the object's edge. The
  feature would be mostly plumbing (per-object plans and UV writes, shared numbering, per-object checks)
  for no gain in Blender. Instead: join the prop into the figure mesh (Ctrl+J, figure active) before
  converting, so it's one object with the prop on its own tile; the prop then needs `head` vertex-group
  weights to follow the head, and head morphs won't move it (as with a parented prop). The join route
  hasn't been tried on a real figure and prop. A painter that handles several meshes (e.g. Substance
  Painter) works without joining, using the exported tiles.
- **Images inside node groups are converted; Ucupaint layer stacks are refused** (owner, 2026-12-02).
  v1 only read a material's top-level nodes and warned about groups, so a figure shaded through
  hand-built groups (the owner's `Aiko3-Full-Rigged.blend`: `Aiko3_Body` shared by 12 materials,
  `Aiko3_Head` by 7, `Aiko3_Eyes` by 9) came out with every slot "no textures; UVs only" on a tile of
  its own. Images are now found by walking upstream from the active output, which also settles two cases
  a plain scan of the tree got wrong: a group with several outputs (`Aiko3_Eyes`: Cornea / Eyes /
  Lacrimal, each eye material wiring one) and a material with a second, inactive Material Output.
  A group is one datablock for all its users, so rewiring it is refused when a material outside the
  conversion uses it (the tongue, on its own object, shared `Aiko3_Head`). Ucupaint was ruled out for
  rewiring: it stores its layers as `yp` properties on its root tree and rebuilds the nodes from them
  (`check_uv_nodes`, `reconnect_layer_nodes` in Ucupaint 3.0), so changes made inside it would be
  fighting another add-on's state, and Ucupaint already has its own UDIM tools. Skipping those
  materials instead would leave their faces on top of another tile, so the whole run is refused.
  Detection reads the `yp` data, not tree names: on that file the trees named `Ucupaint …` are live
  stacks, but a tree's name proves nothing either way. With Ucupaint disabled the data is still there
  through `bl_system_properties_get()`; `tree.get('yp')` misses it on trees saved by 5.x.
- **Every UV read feeding a converted image is repointed to the UDIM map** (owner, 2026-12-02). v1
  repointed only UV Map nodes naming the source map and warned about any other, but the image is tiled
  either way, so a read left on another map sampled the overlapping 0–1 layout against tiled textures.
  The case was hand-split copies of the source map read through Attribute nodes (`UVMap_Body`,
  `UVMap_Head`, each identical to `DiffuseUV` on its own materials' faces). The converter already
  assumes every image in a converted material follows the source layout, so moving every read is
  consistent with that. Considered and not chosen: refusing until the user rewires by hand, and
  repointing only maps that match the source on the material's faces (it would have refused SkinHand,
  where 224 loops of `UVMap_Body` sit at (0,0)).
- **`scripts/build_standalone.py` isn't coming back.** The standalone Text Editor script made during
  prototyping names it as its generator, but it was never in this repository (no branch, PR or commit
  mentions it); it came from the out-of-repo prototyping session. For local testing, the symlinked
  extension plus **Reload Scripts** covers what a standalone copy did.

## Verification so far

- `tests/test_udim_math.py`: 10 passed.
- Headless, 5.2.5 LTS and 5.3.0, through the add-on's real `register()`, on a synthetic 4-slot figure
  (head, torso + hip sharing `body.png` via two datablocks, lashes with an alpha map):
  apply, existing UDIM map refused before export, failed tiled load (nothing changed, no orphans), bad
  colorspace warning, `.jpeg` + `.jpg` as one set, UV Map node repointed, scaled Mapping node warned,
  stale tile 1009 dropped and existing file marked `(overwrote)`, default invocation is a dry run.
- Real `Test_Poser_Assets/Aiko3.fbx`: imports with **no textures** (no image nodes, no image datablocks),
  so it can't test this; the converter reports "no material slot has an image texture".
- Real `Test_Poser_Assets/Aiko3_Textured.fbx`, both versions, dry run then apply:
  - 34 slots → 9 tiles, head first: head 1001, body 1002, lashes + brows 1003 (transparency map
    only), teeth 1004, left cornea 1005 (transparency only), left eye 1006, right cornea 1007
    (transparency only), right eye 1008, PubicHair 1009 (no textures, UVs only). Channels `base_color`, `specular_ior_level`, `alpha`.
    No conflicts, no out-of-bounds UVs.
  - 37 image datablocks for 8 files (each material gets its own specular datablock): grouped by file
    with no false conflicts, the case the file-not-datablock comparison exists for.
  - 13 files written, 62 image nodes rewired across 33 materials. Three tiled images: `base_color` and
    `specular_ior_level` on 1001/1002/1004/1006/1008, `alpha` on 1003/1005/1007; colorspaces kept
    (sRGB / Non-Color). `UDIM` map active and render-active; every shift is a whole tile.
  - Source map bit-identical, vertex and shape-key counts unchanged.
  - Cycles render (16 samples, fixed seed, head and torso framed) before vs after: pixel-identical with
    body first; with head first, the largest difference is one 8-bit step (0.0039) and no pixel differs
    by more than 0.02. Sub-texel float precision from the body's UVs moving to u 1–2, not a visible change.
  - Nothing skipped: every slot's `UDIM` UVs sit inside its own group's tile.
  - Re-run on the converted figure: refused as already converted. Partial re-run (corneas pointed back
    at their plain images, **Overwrite Existing** on): refused, `UDIM` map and files on disk unchanged.
  - Texture Format: **PNG** and **TIFF** converted all 13 tiles pixel-identical to their JPEG sources and
    loaded as tiled images; the PNG export renders the same as before conversion (largest difference
    one 8-bit step). **JPEG** copied all 13 byte for byte. A packed JPEG plus a PNG in one channel
    converted to PNG with no staging files left behind; with **Same as Source** that mix is refused.
- Real `Test_Poser_Assets/LaFemme.fbx`, both versions: 18 slots → 5 textured groups (plus 3 untextured:
  eyebrows, eye surface, tearline), detected as an existing UDIM layout (head group on 1001, torso 1002, limbs 1003, eyes 1004, lashes' transparency map 1005) and
  refused, both as a dry run and
  as an apply with **Ignore Out-of-Bounds UVs** on. No files written; UV maps, vertices and shape keys unchanged.

- Owner's `Aiko3-Full-Rigged.blend` (hand-built node groups, three UV maps, Ucupaint), headless on 5.3.0
  (2026-12-02), source map `DiffuseUV`:
  - As saved: refused, listing the 7 Ucupaint-active materials and `Aiko3_Head` being shared with
    `Figure_Tongue`; the same with Ucupaint 3.0.2 enabled and with it disabled. Before this change the
    same file gave 19 one-material tiles and "no material slot has an image texture".
  - Prepared in memory, never saved (hand-built outputs made active, Nipples given `Aiko3_Body`, the
    tongue given its own copy of `Aiko3_Head`), then applied: 19 slots → 2 tiles (head 1001, body
    1002), 10 image nodes rewired inside the two groups, 6 Attribute reads repointed from
    `UVMap_Body`/`UVMap_Head` to `UDIM`; the tongue's copy and `Aiko3_Eyes` untouched; every shift a
    whole tile. Cycles before vs after (512², 16 samples, fixed seed, whole figure): mean difference
    0, 5 pixels over two 8-bit steps (max 6), all at the fingertips. That fits the 224 `(0,0)` loops of
    `UVMap_Body` on SkinHand now sampling the real layout.
  - `GEO-A3_Eyes` (all 9 materials on the 3-output `Aiko3_Eyes` group), dry run: each material keyed by
    the output it wires (corneas by `A3_Cornea` alpha on one tile, eye surfaces by `A3_Eyes`, lacrimal
    by `A3_Lacrimal`).
  - Synthetic: UV Map node outside a group feeding an image inside it, the image leaving through Group
    Output to Base Color. Classified `base_color`, UV read found back out through Group Input; applied,
    the node reads `UDIM` and the image inside the group is the tiled set.
  - `Aiko3_Textured.fbx` dry-run report byte-identical to before the change; apply still rewires 62 nodes.

## Open questions

- **Supporting figures whose UVs are already spread across tiles.** LaFemme's head is in 0–1, torso
  1–2, limbs 2–3, eyes 3–4, with separate non-tiled maps that render because Image Texture repeats. The
  layout is already UDIM; only the textures aren't. v1 detects and refuses it (see Decisions). Supporting
  it means using `existing_tile_layout()`'s tiles as the target instead of slot order: no UV shift, just
  export each group's maps under its current tile and rewire.

## Manual test checklist (textured V3 / Aiko 3)

Checked headless on `Aiko3_Textured.fbx` (2026-11-30), see Verification:

- [x] Dry run lists the expected tiles and no channel conflicts
- [x] Out-of-bounds check passes
- [x] Apply: render matches the pre-conversion look (Cycles, at most one 8-bit step anywhere)
- [x] Lashes keep transparency (alpha channel tiled on 1003, own material)
- [x] Every group sits on its own tile, 1001–1009, in the `UDIM` map; nothing overlaps
- [x] Source UV map, vertex count and shape keys unchanged

Checked by hand in Blender by the owner (2026-11-30):

- [x] Texture Paint: a stroke crosses the head/body seam onto both tiles
- [x] Ctrl+Z restores UV maps and node images

Checked by hand by the owner (2026-12-01):

- [x] Exported tiles open individually in Krita and PhotoCraft

## Not in v1

- Merging all skin materials into one shader (would need placeholder tiles back; see Decisions)
- Custom tile order beyond head-first (see Decisions)
- Converting images inside node groups
- Write-back to Poser (keep the source map; Poser expects the original layout)
- Converting several selected objects into one shared UDIM set (see Decisions: join the prop instead)
