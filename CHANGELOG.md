# Changelog

All notable changes to this project will be documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [1.2.0] - 2026-12-14

### Added
- A Poser script, `poser_scripts/unhide_morphs_for_fbx.py`, to run before exporting a Millennium 4 figure. Poser's FBX export leaves out hidden morphs, and Victoria 4, Michael 4, Aiko 4 and Hiro 4 keep most full-body and head morphs in hidden per-body-part pieces. With the script, Hiro 4 arrives matching Poser to within 0.15 mm instead of up to 41 mm out. The manual's Import page has the steps.
- Poser's posed OBJ as the rest shape. Export the figure from Poser as an OBJ right after the FBX, under the same name in the same folder (`Hiro4.obj` beside `Hiro4.fbx`), and **Use Poser Pose as Rest** takes the rest shape from it instead of estimating it from the FBX's skin weights. The estimate pinches Hiro 4's groin, twists the ankles by up to 2 cm and leaves the upper teeth and gums behind the jaw; the OBJ matches Poser exactly. An OBJ saved elsewhere or under another name can be set as **Poser Pose OBJ** in the **Poser** tab's **Import** panel. An OBJ that doesn't match the FBX is ignored with a warning.
- Millennium 4 head dials resize and move the eyes and move the jaw in Blender, as they do in Poser. With **Figure CR2** set, the import adds drivers to the eye and jaw bones from the CR2's links: on Hiro 4, turning `FHMH4HiroBase` down and `FHMH4Realistic` up leaves the eyes, jaws and tongue within 0.02 mm of Poser's own export, where before the eyes stayed up to 23 mm out. The upper jaw's vertices are weighted fully to the upper jaw bone so the gums follow it. Not driven yet: the jaw rotation from some Aiko 4 / Victoria 4 head morphs, and eye movement from expression dials.
- Millennium 3 head dials move the eyes in Blender, as Millennium 4 ones do. With **Figure CR2** set, Aiko 3's `Realistic` and `HdStylized` and Hiro 3's `HdRealistic`, plus the eye dials (`EyeWidth`, `EyeHeight`, `EyeDepth`, `EyesSmall`), drive the eye bones from the CR2's links: `Realistic` at 1 brings Aiko 3's eyes 7.86 mm in, where before they stayed outside the narrower sockets. **Bake Morphs** locks the eyes in, as on Millennium 4. Not driven: Aiko 3's `HdFaceCheeky`, which also flattens the eyes. A Millennium 3 figure imported before this, or without its CR2, needs importing again with **Figure CR2** set.
- **Bake Morphs** in the **Shape Key Consolidation** panel folds the dialed shape keys into the mesh, for when a figure's look is set and it's time to rig or sculpt. It works on any mesh with shape keys. **Keep Undialed Shape Keys** (on by default) keeps the rest as working sliders; off, every key goes. A copy of the figure, still dialable, goes into a hidden **Poser Pre-Bake** collection first, and **Copy Shape Keys from Pre-Bake** brings chosen keys (expressions) back from it. On a Millennium 4 figure the bake also locks in the eye and jaw: a new rig (Rigify, CloudRig) drops the drivers that move them, so the eyes and jaws move to where the drivers had them, their bones' rest pose follows and the drivers are removed. Hiro 4 keeps its look exactly, and kept or copied-back keys move it as before.

- Joint-corrective morphs (JCMs) follow the joints. With **Figure CR2** set, each JCM the CR2 describes stays a shape key with drivers that turn it up as its joint bends, as Poser does: on Aiko 3 every JCM matches Poser's own value, and on LaFemme they match to Poser's rounding, except tables of more than two steps (`JCMlThighFwd80`, about 0.01 short). The figure's JCM dials, like LaFemme's `ON <- Use JCM -> OFF`, are in a new **Joint Correctives** sub-panel, with the live value of every driven key. The drivers follow bone renames and survive **Bake Morphs**. On Millennium 4 figures the JSMs (their joint correctives) and JCMs are driven the same way, and at rest give the amounts Poser exports for the default pose (Hiro 4's feet at 0.44), so the figure keeps Poser's shape.
- **Joint Correctives** option, in the import dialog and the **Shape Key Consolidation** panel: drive the JCMs (or bake them without a CR2, the default), keep them as plain shape keys at Poser's values, or always bake them.
- A warning when Poser moved, turned or scaled the whole figure with its BODY dials. The import doesn't apply them, so the figure comes in where BODY is at zero: NearMe, lifted onto the floor in Poser, came in 39.3 mm low, and an Aiko 3 at 96 % came in full size, both without a word. The warning names each figure and its dials; the manual's Troubleshooting page says how to match Poser.

### Fixed
- Props sit where Poser shows them, not at their zero position. Poser keeps a prop's own move, turn and scale with the figure's pose, which the importer didn't read: AnimeDoll's eyes, one centered mesh each that Poser moves 5.5 cm out to its side, turns and scales down, came in on top of each other in the middle of her face. Not with **Use Poser Pose as Rest** on **Force Off**.
- Conforming clothing whose body parts hang from other parents than the figure's follows the figure's matching parts, as in Poser. AnimeDoll's shoes hang their feet straight off the body, so when her default pose lifted her 4.3 cm, the shoes and the socks' feet stayed behind on the floor.
- Vertices that Poser's export ties only to a figure's root follow a pose. They came in with no vertex group, so they stayed put when the bones moved: posing AnimeDoll's foot left the top of her shoe, strap and buckle behind. Each now gets the bone of the vertices around it, and the status bar names the meshes changed.
- An FBX with a piece of clothing whose faces all use its first material no longer stops the import with `KeyError: ... "material_index" not found` (a V3 shirt on Aiko 3 did). Blender stores no material index for such a mesh, and the material-slot cleanup assumed it always had one.
- A figure exported in a twisted or sideways pose keeps its joints where Poser has them. The importer's two midline fixes read the pose as an export error: on a running Aiko 3 the left collar was flipped to the other side (leaving the shoulder 13 cm out) and the head joint pulled almost 3 cm to center. Both are now judged from the zero pose, so LaFemme's mirrored lip and cheek bones are still corrected, and the neck is centered only when the pose leaves it on the midline.
- Props attached to a body part, like a hair prop on the head, earrings or a hat, no longer land far from the figure (Aiko 4's hair came in 69 m below the floor). They stay parented to their bone, where they sit in Poser, and follow it when posed. The status bar lists them.
- Victoria 4 and Michael 4 (and Aiko 4 and Hiro 4, built on them) no longer import with their feet pointed down and their toes under the floor. Poser exports these figures in their zero pose and keeps the pose it displays separately; the importer now applies that pose to the rest pose, so the figure arrives as it looks in Poser.
- Body morphs from an injected morph pack, like Victoria 4's Morphs++, no longer arrive as two shape keys each (`WaistWidth` moving the waist and `PBMWaistWidth` the hips; 63 such pairs on Victoria 4). Poser splits these morphs across body parts like Millennium 4 head morphs, and the figure's own CR2 doesn't have an injected pack, so they couldn't be paired. Save the figure to Poser's library after injecting and set that `.cr2` as **Figure CR2**: every pair merges into the dial's shape key. The CR2 can be saved before or after running the unhide script; one saved after it left 62–68 pairs per figure on Michael 4, Aiko 4 and Hiro 4. The **Poser Shapekey Report** now says this when it finds shape keys the CR2 doesn't have, and the manual's Import page has the steps.
- Aiko 4 and Hiro 4 keep their stylized eyes. Their 1.75× eye scale and moved eye and jaw joints are part of that same pose, and were being dropped, leaving Victoria 4's and Michael 4's eyes in the sockets.

### Changed
- The armatures split off for conforming hair and clothing are named after their mesh (`Skirt_Armature` for `Skirt`) instead of `Body.001`, `Body.002`, … so the Outliner shows which belongs to which.
- New import option **Use Poser Pose as Rest**, on **Auto-Detect** by default: Millennium 4 figures, and figures with props Poser moves for the pose (AnimeDoll's eyes), import in the pose Poser shows. Other figures keep the zero pose the importer used before; **Force On** gives them Poser's pose too (LaFemme's default stance, with slightly bent knees), and **Force Off** keeps every figure in its zero pose. Conformed clothing and hair get the figure's pose. A figure exported in a custom pose gets that pose as its rest pose, so export from Poser's default pose. A posed OBJ is only used when the pose is.
- Without **Figure CR2**, JCMs are folded into the base shape at the amount Poser's pose gives them before their sliders are removed, instead of just being deleted (on LaFemme with **Use Poser Pose as Rest** on **Force On**, 10 were turned up by her default pose; on a figure kept in its zero pose they're 0, as its straight joints give them).
- Shape-key consolidation handles Millennium 4 morph names, for figures exported with the unhide script. Without **Figure CR2**, joint-corrective JSMs are removed like JCMs, after the amount Poser's default pose gives them is folded into the base shape. Legacy Daz3D detection no longer mistakes a Millennium 4 figure's `PBM` morphs for Millennium 3 children, which renamed them (`PBMH4HandsSmooth` → `H4HandsSmooth`).
- Millennium 4 figures need their `.cr2`, set in the new **Figure CR2** field in the **Poser** tab's **Import** panel (also drawn in the **Shape Key Consolidation** panel). The import dialog shows which file it will use; it can't hold the field itself, since Blender won't open a file browser from inside one. From it, a head morph's neck, eye and chest pieces (`PHMH4MouthLaugh`) merge into the head's shape key (`MouthLaugh`), including the character's own head shape (`FHMH4HiroBase`, labelled `Hiro4`). Where Daz3D gave a body dial and a head morph one label, the head morph's key takes its internal name: on Hiro 4, `Realistic` becomes `FHMH4Realistic`, so it's no longer mistaken for the body dial. Without the CR2 the figure imports with those steps skipped and a warning; the panel finishes the job once it's set. Conformed clothing and hair don't need the figure's CR2: they skip that step, aren't warned about it, and leave the figure's eye and jaw drivers in place. The **Figure CR2** and **Poser Pose OBJ** folder buttons list only `.cr2` and `.obj` files.
- Shape-key consolidation now removes empty shape keys instead of muting and keeping them, and the **Poser Shapekey Report** lists them with the reason. Poser's FBX export leaves out morphs marked hidden, so on Millennium 4 figures most full-body and head morph dials (Stylized, Built, the brow and mouth controls, …) arrived with nothing in them: 58–69 dead sliders per figure. Bone-driving dials such as LaFemme's Grasp and Spread go too.

### Removed
- The **Import Animation** import option. It crashed the import on every supported Blender, and a still figure's FBX holds only one frame, the pose **Use Poser Pose as Rest** now applies. Scripts that pass `use_anim` to `poser.import_poser_fbx` need to drop it.

## [1.1.1] - 2026-12-02

### Fixed
- **Convert UVs to UDIM** now converts textures inside node groups, including a group shared by many materials and groups nested in groups. Before, a figure shaded through its own node groups was treated as having no textures at all: every material landed on a tile of its own and nothing was exported.
- Every UV map a converted texture reads (through a **UV Map** node or an **Attribute** node) is switched to the `UDIM` map. Before, only UV Map nodes naming the source map were switched, so a texture reading a copy of it (for example a hand-made `UVMap_Body`) rendered the wrong part of the tiled image.

### Changed
- Only textures that reach the material's active output count. A second, inactive Material Output, or a node-group output the material doesn't use, no longer affects how the figure is tiled.
- **Convert UVs to UDIM** refuses to run when a material renders through a Ucupaint layer stack (Ucupaint manages those nodes itself and has its own UDIM tools), or when a node group it would change is also used by a material that isn't being converted. The report names the materials involved.
- The report warns when one exported texture set mixes colorspaces, and lists each layered-texture warning once per node group instead of once per material.
- The manual now recommends converting soon after import, before building your own shaders, node groups or Ucupaint layers.

## [1.1.0] - 2026-12-01

Includes everything planned for 1.0.2, which was never tagged or released.

### Added
- A user manual at <https://psydreamer-3d.github.io/poser_tools/>, one page per panel plus a quick start and troubleshooting. Blender's extension listing links to it, and the README is now a short landing page pointing there.
- **File → Import → Poser FBX (.fbx)**, the same importer as the sidebar's **Import Poser FBX** button.
- **Convert UVs to UDIM** (new **UDIM Conversion** panel), for painting across seams on older figures (Victoria 3, Michael 3, Aiko 3) whose texture maps overlap in UV space. Each texture map gets its own UDIM tile on a new `UDIM` UV map (the original map, vertices and shape keys are untouched), every texture channel is exported as a UDIM image set, and the materials are pointed at the tiled images without being merged. Dry run is the default and writes the plan to a **Poser UDIM Report** text block. Figures whose UVs already use a UDIM layout (LaFemme) are detected and left unchanged. **Texture Format** writes the tiles as PNG by default (lossless, safe to paint on), or JPEG, TIFF, or each texture's own format unchanged. If anything fails, the .blend is left as it was; exported files stay on disk and the report lists them.
- **Legacy Daz3D Figure** is detected automatically. Millennium 3 / 4 figures (Michael 4, Victoria 4, Aiko 3, …) name their morphs with a `p`/`PBM` prefix; the importer now spots that in the imported shape-key names, so the option (in the Import Poser FBX dialog and on **Fix Poser Shapekeys**) is a dropdown defaulting to **Auto-Detect**, with **Force On** / **Force Off** for when it guesses wrong. The decision is logged in the **Poser Shapekey Report** (`Legacy Daz3D naming: auto-detected yes/no`).
- Install and update from Blender through the PsyDreamer-3D extensions repository: add `https://psydreamer-3d.github.io/extensions/index.json` as a remote repository and new releases show up as updates. Each release also carries its own `index.json`, now generated with Blender's own `extension server-generate`; it replaces `scripts/generate_index.py`, whose index Blender refused to sync (no `schema_version` or `archive_size`).

### Changed
- The sidebar tab is now **Poser** (was **Poser FBX Importer**), with four panels instead of seven: **Import**; **Shape Key Consolidation**, closed by default, where **Fix Poser Shapekeys** is now **Consolidate Shape Keys**; **Rig Naming**, with **Bones** and **Vertex Groups** sub-panels that each hold an **Add .L/.R Suffixes** button and a prefix field with an **Add Prefix** button; and **Textures** (was **UDIM Conversion**). A greyed-out button's panel now says what to select. "Weight groups" are called vertex groups, as in Blender, and every button has a tooltip.
- The **Import Poser FBX** dialog's options no longer get cut off at the file browser's default width ("Automatic Bone Ori…"): checkboxes show their full labels, dropdowns have their label above them, and the options sit in collapsible **Armature** and **Shape Keys** sections.
- Blender's extension listing now links to the user manual, and shows at install that the add-on reads and writes files on disk (FBX files and textures in, UDIM texture tiles out).
- **Requires Blender 5.2 or later** (was 4.4). Blender 5.1.2 crashes when importing an FBX with several figures (Blender bug #156097, fixed in 5.2 and not backported), and 4.4 to 5.1 haven't been tested with this release. Stay on 1.0.1 for older Blender versions.
- Shape-key consolidation now runs **automatically on import** (new **Consolidate Shape Keys** option in the Import Poser FBX dialog, on by default). The standalone **Fix Poser Shapekeys** button is now for re-running or for meshes imported another way.
- **Fix Poser Shapekeys** now deletes joint-corrective morphs (JCMs, `JCM…`). FBX export bakes the shape but drops the bone-driven relationship that fires it, so a JCM shape key on the imported mesh can't function — it was only cluttering the list (156 of 196 keys on LaFemme). The report lists every one removed.
- **Fix Poser Shapekeys** now flags morphs whose split child deltas overlap on the same vertex (they get summed, which can over-shoot). Poser's exports haven't shown this in practice, but a malformed one is now reported instead of silently baked in.
- **Fix Poser Shapekeys** now records what it merged as JSON on the mesh (`mesh["poser_shapekey_merges"]`) — which shape keys absorbed which children, and any renames — so a later tool can map a pre-merge morph name back to the surviving one.
- Shape-key consolidation now reports through the Blender status bar and a **Poser Shapekey Report** text block instead of `print()` (invisible on Linux). Running **Fix Poser Shapekeys** on a mesh with no shape keys now shows an error message instead of failing with a traceback.
- Repository restructured to match the `blender-addon-scaffold` conventions: shared helpers moved to a `core/` package, `panels/` → `ui/` and `settings/` → `properties/`, each subpackage owns its own `register()`/`unregister()`, and the top-level `__init__.py` is orchestration only. SPDX headers on every source file; LF line endings throughout. No user-facing behavior change.
- `recalculate_bone_rolls` and `remove_unused_material_slots` now use the direct data API instead of `bpy.ops`.
- Release scripts and the GitHub Actions workflow re-synced with the scaffold template (package directory auto-detected; `BLENDER_VERSION` pinned in one place). Releases are packaged with Blender 5.2.5 (was 5.1.1, older than the add-on's own minimum).

### Fixed
- If one of the importer's armature corrections fails, Blender is returned to Object Mode instead of being left in Edit Mode on a half-corrected armature; the error is still reported.
- The bone and vertex-group **Add .L/.R Suffixes** buttons now rename the same way, so a renamed vertex group always matches its renamed bone. Before, a vertex group named in Poser's internal style (`lShldr`) became `lShldr.L` while its bone became `Shldr.L`, and the bone rename turned `leftEye` into `eftEye.L`. Internal names now convert to `Shldr.L` and `Eye.L`, and LaFemme's upper/lower face parts to `UpperLip.L` / `LowerCheek.L`; the display names Poser's FBX export uses (`Left_Upper_Lip`) become `Upper_Lip.L` as before.
- **Add Prefix** uses the prefix typed in its field; it always added `DEF-` before. It no longer renames sides as well (use **Add .L/.R Suffixes** for that), skips names that already start with the prefix so a second click doesn't stack it, and skips root bones and groups for both bones and vertex groups.
- The rename and prefix buttons can be undone with Ctrl+Z, and report how many names they changed.
- LaFemme's lower cheek and lower lip bones come out of Poser on the wrong side of the face (the left ones slightly right of center and vice versa). The importer now mirrors any bone whose head sits across the midline from both its name and the vertices it deforms, and lists the bones it moved in the status bar.
- The add-on's report text blocks no longer fail when Blender runs without a window (`--background`).
- **Prefix Armature Bones** button is no longer permanently greyed out — its `poll()` compared the active object to a string instead of checking `.type == 'ARMATURE'`.

---

## [1.0.1] - 2026-05-26
### Fixed
- Imported multi-figure FBX files with conforming hair and/or clothing now correctly handle the separated hair/clothing armatures, preventing errors during import and ensuring proper bone alignment and vertex group assignment.

## [1.0.0] - 2026-05-26

### Added
- Bundled legacy Blender FBX importer (`io_scene_fbx`) to support Poser-specific axis and bone handling that the current Blender importer no longer provides
- Progress indicator cursor during long-running operations
- Conforming figure separation: hair and clothing armatures are split from the main figure into their own armatures, their meshes are re-parented to the main armature, and the separated armatures are hidden from the viewport

### Fixed
- FBX importer now correctly handles leaf bones; eyes and toes are excluded from leaf-bone alignment to prevent incorrect orientations
- Several bugs in the shape-key consolidation process
- Add-on reloading compatibility with Blender 5.0 and newer
- Bundled FBX importer compatibility issues

### Changed
- Material slot order is corrected after import to restore Poser's original body-part grouping
- Post-import cleanup now runs automatically: loose (seam) vertices and unused material slots are removed
- Neck bone X position is zeroed on import
- Shape-key correction process improved for reliability
- Multi-figure FBX files (main figure with conforming hair and/or clothing) handled more robustly
- Codebase restructured to follow Blender extension conventions
- N-panel tab renamed to **Poser FBX Importer**

---

## [0.1.0] - 2026-03-24

### Added
- GitHub Actions release workflow for automated builds and publishing
- `bump_version.py` script for version management
- `strip_dev_blocks.py` script to remove development-only code blocks before a release build

### Changed
- Manifest file cleaned up and finalized
- Large codebase refactor (formatting and style consistency across all modules)

---

## Initial Development — 2025-06-28 to 2026-02-21

### Added
- Import Poser FBX operator with Poser-specific post-import armature and geometry corrections
- Bone alignment to Global +Z and bone roll recalculation after import
- Batch bone renaming: `Left_`/`Right_` prefixes and `lBone`/`rBone` camelCase prefixes converted to Blender's `.L`/`.R` suffix convention
- Batch bone prefixing (e.g. `DEF-`)
- Batch vertex group renaming to stay in sync with renamed bones
- Batch vertex group prefixing
- Shapekey consolidation operator: merges Poser's split parent/child morphs into single usable shapekeys; includes legacy Daz3D Millennium 3/4 figure support (`p`-prefix morphs)
- Operator to remove loose (seam) vertices left over from Poser's geometry
- N-panel UI in the 3D Viewport sidebar (tab: **Poser Tools**)
- Add-on reload support
