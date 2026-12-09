# Poser Tools

Blender 5.2+ add-on (extension, `id = "poser_tools"`, GPL-3.0-or-later). All source lives in `poser_tools/`.

House conventions — no `bpy.ops` for data mutation, bmesh vertex-first deletion, diagnostics via
`bpy.data.texts` instead of `print()`, the `core/`/`operators/`/`properties/`/`ui/` split with
per-subpackage `register()`/`unregister()`, hot-reload markers, manifest-driven versioning — come
from the `blender-addon-scaffold` skill. There is no workspace-root `AGENTS.md` yet for the wider
PsyDreamer-3D set of add-ons; this file plus the skill are the guidance until one exists.

### Blender coding standards

The skill's conventions don't cite sources; Blender's own documentation is the reference behind them:

- Python API, [Using Operators](https://docs.blender.org/api/current/info_gotchas_operators.html):
  why operators are awkward to script (they act on the context, not data you pass; they return
  only finished/cancelled; a failed poll says less than an API exception). The basis of "no
  `bpy.ops` for data mutation".
- Python API, [Best Practice](https://docs.blender.org/api/current/info_best_practice.html):
  style conventions and performance advice for scripts.
- Developer Handbook, [Python Style Guide](https://developer.blender.org/docs/handbook/guidelines/python/)
  and, for extensions, [Add-on Guidelines](https://developer.blender.org/docs/handbook/extensions/addon_guidelines/).

Where the API has no data-level equivalent, a `bpy.ops` call stays, with a comment saying why
(the importer's exceptions are listed under Key design decisions).

## Layout

Standard scaffold layout. Four things worth knowing:

- Legacy `bl_info` in `__init__.py` coexists with `blender_manifest.toml`. It isn't load-bearing —
  don't remove it, don't add to it beyond what `scripts/bump_version.py` already touches.
- `vendor/io_scene_fbx/` is a vendored copy of Blender's legacy FBX importer (Blender Foundation,
  GPL-2.0-or-later), kept because Poser figures need axis/bone handling the current importer dropped.
  Left as-is with its own license headers; excluded from convention passes.
- `manual/` is the user manual (Jekyll 4.4 + Just the Docs 0.12, pinned in `manual/Gemfile` and
  `Gemfile.lock`), published to <https://psydreamer-3d.github.io/poser_tools/> by
  `.github/workflows/docs.yml`, which deploys only from a release tag (owner, 2026-12-06): after
  `release.yml` succeeds on a tag push (`workflow_run`), or by **Run workflow** with a tag, for a
  redeploy. The site documents the released add-on, and `main` can carry features no release has
  yet (merging #52 published the unreleased Millennium 4 pages that way). Pull requests still build
  it. Both deploy routes run on `main`, the one branch the `github-pages` environment allows; a
  `release` or tag-push trigger would run on the tag and need a tag rule there. It's user-facing;
  `docs/` stays developer-facing (handoff docs) and isn't published. A change to what a button does updates the matching manual page in the same commit, like the README. Screenshot slots
  are `<!-- SCREENSHOT: assets/… -->` comments, invisible on the site until an image replaces them.
  Local build: `cd manual && bundle install && bundle exec jekyll serve` (needs Ruby 3.3 with its
  headers, `ruby-dev` on Ubuntu, for the native `json` gem).
- `poser_scripts/` holds PoserPython scripts users run in Poser before exporting, linked from the
  manual and README. They're not part of the extension: the release zip is built from `poser_tools/`
  only. Keep them Python 2 and 3 compatible (Poser 11 and earlier embed Python 2).

## Key design decisions

- **Shape-key consolidation is a heuristic reconstruction, not authoritative.** `core/functionsShapeKeys.py`
  groups Poser's split parent/child morphs (full-body morph + per-body-part deltas) by matching
  Blender's `.001`/`.002`-style dedup suffixes (`_TRAILING_DIGITS_RE`) or, for legacy Daz3D M3/M4
  figures, a `p`-prefix (`is_daz=True`). This is necessarily a guess: FBX export bakes shape-key
  geometry but discards Poser's authored channel relationships (ERC / `valueOpDeltaAdd` links), so
  there's no ground-truth grouping available from the FBX alone. Cross-referencing the source `.cr2`
  for canonical names was evaluated and **ruled out** (`docs/handoff-shapekey-improvements.md`
  Phase 5): the CR2 a user has is usually the base figure, and the morphs came from external
  `.pmd`/`.pz2` injections that aren't in it — e.g. `Legacy-Aiko3.cr2` has 18 of the FBX's 638
  shape-key channels. The heuristic is as good as FBX-derived data allows. Millennium 4 is the
  exception (Phase 7, below): its CR2 `readScript`s in every morph channel, so there the CR2 is
  required and used.
- **Legacy Daz3D mode (`is_daz`) is a distinct code path**, not a variant of the same regex — M3/M4
  figures use a `p`/`PBM` prefix convention instead of Blender's numeric-suffix convention, and both
  can theoretically co-occur, so `is_child_shapekey()` checks both independently.
- **Legacy Daz3D detection is automatic, not a manual checkbox** (`docs/handoff-shapekey-improvements.md`
  Phase 6) — an FBX carries no figure identity, but the raw shape-key names do: real M3 exports
  are reliably `p`/`PBM`-prefixed (410/637 on Aiko3) where LaFemme has zero such names. Millennium 4
  names veto it (owner, 2026-12-04; `core/morph_names.py`'s `has_millennium4_names()`): an M4 export
  made with the unhide script carries whole morphs named `PBMH4HandsSmooth` (66 keys with their
  `.NNN` slices), which tripped detection and got renamed `H4HandsSmooth`. Any `PHM`/`FHM`/`FBM`/
  `JSM`/`MCM` name means M4; no M3 or LaFemme test FBX has one. A Kira
  export had none either, although Kira is a Hiro 3 morph (M3-era): detection reads the names an
  export actually carries, not the figure's generation, which is what consolidation needs.
  `core/functionsShapeKeys.py`'s `detect_legacy_daz()` sniffs this before consolidation runs; `resolve_legacy_daz()` turns an `'AUTO'`/`'ON'`/`'OFF'` mode into the bool
  `consolidate_poser_shapekeys()` uses, logging the decision either way. Both the import dialog and
  the manual re-run panel expose this as an `EnumProperty` defaulting to `AUTO` — kept as a real
  override, not removed outright, since 20 years of community Poser content can defy the heuristic.
- **Orphan promotion**: a child with no matching top-level parent present gets promoted to a
  standalone parent (`is_promoted_orphan`) and renamed post-consolidation to strip the child-marker
  prefix, so it reads as an ordinary full-body morph rather than disappearing or erroring. Applies
  equally to a `.NNN`-numbered orphan, a bare `p`-prefixed one with no digits at all, and a
  `PBM`-prefixed one (seen on injected Stephanie 3 morphs) — `get_parent_name()` is prefix-aware for
  both `p` and `PBM`, and the promotion step only cares about the computed missing-parent name, not
  which convention produced it. Verified for both prefixes and the no-top-level case with a scratch
  test (not committed — `tests/` doesn't exist yet).
- **Left/right naming lives in one place, `core/naming.py`** (pure Python, pytest-covered by
  `tests/test_naming.py`). The bone and vertex-group buttons both call `to_blender_side_name()`:
  an Armature modifier binds a group to the bone of the same name, and two separate converters had
  drifted apart (`lShldr` → `Shldr.L` for bones but `lShldr.L` for groups). Poser's FBX export
  writes display names (`Left_Lower_Cheek`), not CR2 actor names (`ldCheek`), on every test figure;
  both forms are handled, each keeping its own word style (`Lower_Cheek.L`, `LowerCheek.L`).
  LaFemme's `u`/`d` mean upper/lower (its CR2 names `ldLip` "Left Lower Lip"). Renaming a bone also
  renames the matching vertex groups on meshes deformed by that armature (Blender does that), so
  the vertex-group button is for meshes that aren't.
- **Mirrored face bones are fixed on import, not renamed.** LaFemme's `Left_/Right_Lower_Cheek` and
  `Left_/Right_Lower_Lip` heads sit just across the midline from the vertices they deform (x =
  ∓0.003 vs ±0.054/±0.018). Their names and weights agree, so the bone position is what's wrong.
  `mirror_wrong_side_bones()` flips head and tail X for any unconnected bone whose head is on the
  other side from both its name and its vertex-group centroid; a bone on the midline (the inner
  brows, x = 0) is left alone. Aiko 3 and Hiro 3 have none.
- **Poser's displayed pose is baked into the rest pose, in the parsed FBX, before import**
  (`core/fbx_rest_pose.py`, **Use Poser Pose as Rest**, default on; owner, 2026-12-04). Poser writes
  geometry and bind pose at the *zero* pose and puts the pose it shows (CR2 default pose plus
  ERC-driven joint channels) only in a one-key animation take, which the import never read. V4/M4's
  zero-pose mesh has pointed feet (toes 7 cm under the floor); the take's Foot -20° / Shin 3° / Thigh
  turn flattens them. A4/H4's stylized eyes aren't geometry: the take scales `lEye`/`rEye` 1.75× and
  moves them and the jaw. LaFemme's take is a stance (knees ~8°), so her rest now has it;
  `Aiko3_Textured.fbx`'s is a 1.6 mm hip shift. A figure exported *posed* gets that pose as rest
  (`Aiko3.fbx`: knees 27°, feet 3.7 cm under the floor). That can't be filtered out: an FBX doesn't
  mark default-pose channels apart from user ones, and M4's default stance is itself
  thigh/shin/foot rotations. So the option stays on by default and the manual tells users to export
  from Poser's default pose or untick it (owner, 2026-12-04). The pass deforms vertices, `ByVertice` normals and shape-key deltas with the
  FBX's own skin clusters and moves binds and `Lcl` values to the posed joints, matching bones by FBX
  uuid (conforming figures share bone names). Conformed items (clothing, hair) are their own
  skeletons in the FBX, with every take value at zero, while in Poser their bones follow the
  figure's; baked as written, Aiko 4's socks kept the zero pose (toes 6.5 cm under hers, the shin
  part 1.8 cm behind the leg). `conform_to_figure()` gives each all-zero skeleton the figure's
  rotation, scale and translation change by bone name, the figure being the skeleton with the most
  bones (as `suggest_primary_root()` decides); nothing in the FBX links an item to its figure. A
  skeleton with any rotation of its own is an independently posed figure and keeps it. Binds stay
  **rotation-free**, as Poser writes them: the
  importer orients leaf bones from the bind rotation, and rotated binds pointed `lToe` into the floor.
  Ruled out: `use_anim` (see the Import Animation bullet below); writing the
  frame-0 values into `Lcl` and letting the importer pose the bones (it poses this rig wrong: toes at
  -5.7 cm where the FBX math gives +1.6 cm); a post-import apply-pose-as-rest (needs that same wrong
  pose, and pose locations don't survive `transform_apply`'s 0.01 scale). The hook swaps the vendored
  `parse_fbx.parse` for the duration of `load()` so the vendored copy stays as shipped; planning
  errors are caught there (load() would otherwise report them as "Couldn't open file") and the figure
  imports unbaked with a warning and a **Poser Import Report** text block, while a failure mid-write
  cancels the import.
- **Poser's posed OBJ, when given, replaces the skinned rest mesh** (owner, 2026-12-05). The import
  takes the OBJ saved beside the FBX under the same name (`Hiro4.obj` for `Hiro4.fbx`,
  `sibling_obj_path()`), or the scene's `posed_obj_path` (sidebar Import panel) when that's set. The
  lookup exists because the owner found setting a field per import too much on top of the extra
  Poser export. The bake's bones are right (toes, eyes, head under
  0.4 mm against Poser's OBJ on Hiro 4), but Poser's FBX weights are a coarse stand-in for its joint
  zones: skinning put the groin 22 mm off, the ankles 21 mm (foot vertices weighted to the shin), and
  upper-jaw vertices weighted fully to `Head` missed the jaw's 11.7 mm move. Poser's OBJ export is
  the posed mesh in FBX vertex order minus the FBX's loose seam vertices (Hiro 4: 67,619 of 69,759),
  so `plan_pose_bake()` maps it onto the face vertices, ×262.128 (Poser units → FBX cm), and
  subtracts each dialed shape key's skinned delta × value, since the OBJ has the morphs applied and
  the keys would apply them again. Result on Hiro 4: 0.001 mm from Poser after consolidation and the
  JSM bake. Guard: a median ≤ 0.05 mm and ≥ 80 % of vertices within 1 mm of the skinned estimate, or
  the OBJ is ignored with a warning (`Hiro4_Realistic.obj` against the default FBX: 11.4 mm median,
  refused). A small pose change between the two exports passes; the **Poser Import Report** lists the
  difference per bone so it shows. One mesh only (the one whose face-vertex count matches): conforming
  items keep the estimate. Shape-key deltas and normals stay skinned. Ruled out: rebuilding Poser's
  joint-zone deformation from the CR2's joint parameters (same reasoning as weight-mapped rigging,
  below), and moving only the jaw rigidly (fixes the teeth, not the legs). Also ruled out as a
  replacement for the export: the runtime base mesh the CR2's `figureResFile` names
  (`blMilMan_m4b.obj` for Hiro 4, a Michael 4 morph, so there's no Hiro 4 OBJ in the runtime). It's
  the zero pose with no morphs; its groups match the FBX's vertices by position (~97 %), which could
  drive a rigid jaw fix but not the posed shape. Blender-side posing still uses the FBX weights.
- **Millennium 4 head dials drive the eye and jaw bones** (owner, 2026-12-05;
  `core/dial_transforms.py`, `core/m4_dial_drivers.py`; spike numbers in
  `docs/handoff-m4-drivers.md`, "Eye/jaw spike result"). FHM dials scale and move the eyes and move
  the jaws through ERC links into bone channels, which an FBX drops. With the CR2 set, after the M4
  pass the import (and the re-run button) adds `SCRIPTED` pose-bone drivers reading the head-dial
  keys: scale `(1 + Σ δ·v) / (1 + Σ δ·v_rest)`, location `Σ c·(v − v_rest)`, where `v_rest` is the
  export value when Poser's pose was baked into the rest and 0 when it wasn't
  (`mesh["poser_rest_from_poser_pose"]`, written by the import for the re-run). The first build saves
  the rest values in `mesh["poser_rest_dial_values"]`; a later one reuses them, because by then the
  user may have turned the dials and the keys no longer say what the rest was baked at. Hiro 4, Hiro4 → 0 and
  Realistic → 1: eyes, jaws and tongue within 0.02 mm of `Hiro4_Realistic.obj`, against 23 mm without.
  The upper jaw also gets rigid weights: weight held by a bone outside the part's own bone subtree
  moves to the part's bone (Hiro 4: 1,372 gum vertices partly on `Head`), membership from the posed
  OBJ's `g` groups (`mesh["poser_posed_obj_path"]`) or else the largest weight, which misses 260.
  That's an edit to one rigid part's weights, not weight-mapped rigging. Scope is what the spike
  measured: FHM `deltaAdd` into eye scale/translation and jaw translation. Left out and reported:
  A4/V4's jaw `xrot` (needs the rotation axis map, spike steps 2-4; on Aiko 4 it's `FHMA4Stylized`'s
  +6°, which the owner didn't see when comparing Stylized and Realistic against Poser by eye) and
  any non-FHM source. PHM
  expression dials also move the eyes, but with them an eye driver needs ~20 terms and Blender
  silently cuts a driver expression at 255 characters (checked on 5.3); the builder refuses a longer
  one rather than let it be cut. Assumes the head chain was unrotated at export, as in every M4
  default pose. A mesh with none of the head-dial keys leaves the drivers alone: conforming
  clothing is bound to the figure's armature and gets the M4 pass for its `FBM`/`PBM` names, and
  rebuilding from it removed the figure's 18 drivers (Hiro 4) and added none.
- **Morphs are baked into the mesh before rigging, with a dialable copy kept** (owner, 2026-12-05/06;
  `core/morph_bake.py`, **Bake Morphs**; spike in `docs/handoff-m4-drivers.md`, "Head-dial bake").
  It started as an M4 head-dial bake: the eye/jaw drivers read keys by name and write pose-bone
  channels, so a generated rig (Rigify, CloudRig) drops them. The owner then widened it to any
  dialed keys on any mesh, since locking a chosen look in is useful beyond M4. The current mix
  (Blender's own `shape_key_add(from_mix=True)`) becomes the mesh. **Keep Undialed Shape Keys**
  (default on; owner chose to offer both) keeps keys at 0 or muted, re-expressed against the new
  Basis; off, every key goes. Head-dial keys are always baked, even at 0: without their drivers a
  live one reshapes the face but not the eyes. With eye/jaw drivers, each vertex (and each kept
  key's delta) also moves by the driven pose with the mesh's own weights (linear blend skinning,
  as the Armature modifier does with Preserve Volume and envelopes off, which it refuses
  otherwise), the driven bones and their children get their driven positions as rest through edit
  bones, and the drivers are deleted. Hiro 4, Realistic dialed: under 0.001 mm from the pre-bake
  look either way, rest heads and tails within 0.0001 mm, kept keys respond exactly. Channels a
  driver doesn't write (the user's own pose) are zeroed while the deformation is read and restored
  after. Edit-bone positions are all computed before any is written: setting a connected bone's
  head moves its parent's tail, which double-moved the tongue chain. Before anything changes, the
  mesh, its armature and (with drivers) other meshes bound to it are duplicated into a hidden
  `Poser Pre-Bake` collection, drivers repointed to the copy's keys (`obj["poser_prebake_object"]`,
  the latest copy). **Copy Shape Keys from Pre-Bake** adds chosen keys from it at 0, each delta
  moved by the bake's per-vertex linear part, using the bone matrices, deform-bone list and
  bake-time values saved in `mesh["poser_morph_bake"]`. Prior art: without drivers, Blender's
  **Apply All Shape Keys** flattens too; the add-on's part is the kept copy, the copy-back and the
  keep option. Ruled out for the driver case: **Apply All** (drivers go invalid, eyes 23 mm off
  once the pose is cleared), and the native Save as Shape Key / Apply to Basis / Apply Pose as Rest
  recipe (exact, but six steps with two traps, and other keys' eye deltas unscaled, 0.35 mm). Bare
  Victoria 4 / Michael 4 have no eye/jaw drivers: their CR2 chains carry the A4/H4 links, but the
  head slots are `EMPTY-…` (hidden, no deltas), which the unhide script skips.
- **Import Animation was removed; the operator always passes `use_anim=False`** (owner, 2026-12-04).
  The vendored animation path calls `action.fcurves.new()`, gone with Blender 5's slotted actions, so
  it crashed on every supported Blender. Blender 5.3's bundled `io_scene_fbx` fixes that in four lines
  (`action.slots.new`, `animation_data.action_slot`, `anim_utils.action_ensure_channelbag_for_slot`,
  `channelbag.fcurves.new(group_name=…)`), and with those on a scratch copy V4 imports, but broken:
  the armature object gets object-level scale/location curves that re-apply the 0.01 import scale
  after `transform_apply` has baked it (mesh 3.5 mm tall on every frame); pose-bone location keys
  aren't rescaled; the roll / terminal-bone / mirror / neck fixes change bone rest orientation after
  keys were written relative to it; `delete_body_bone` and `separate_armatures` leave dangling curves;
  and with **Use Poser Pose as Rest** the key applies the pose twice. Every FBX in
  `Test_Poser_Assets/` has one key per curve, the displayed pose the rest-pose bake already uses, so
  there was nothing worth that work. Poser animation goes through Poser's BVH export and Blender's
  BVH importer (prior art). If it ever comes back: port those four lines, then per bone re-base on the baked rest with
  `B'(t) = K B(t) B(0)⁻¹ K⁻¹`, `K = R⁻¹ D_parent(0) R` (R the bone's armature-space rest,
  `D_parent(0)` the parent's frame-0 deformation), and re-express keys after the edit-bone fixes.
- **Two importer steps stay on `bpy.ops`** — `object.mode_set` (edit-bone access has no data-API
  equivalent) and `armature.separate` (no way to split an armature via `bpy.data`). Each is
  commented in place. Everything else that mutates data uses `bpy.data`/`bmesh` directly. The
  0.01 scale and axis rotation used to be applied with `object.transform_apply` too; it's now
  `apply_object_transforms()` (`core/functionsPoserFigure.py`: `Mesh.transform(…, shape_keys=True)`
  and `Armature.transform()` on each object's world matrix, then identity matrices, parents first).
  The operator was also what threw bone-parented props off (next bullet).
- **Props attached to a body part stay parented to their bone** (owner, 2026-12-07). Poser
  exports one (`ClassicBobHair` on Aiko 4's `Head`, LaFemme's `AmorHair`, NearMe's eye highlights)
  as a mesh under the limb, and the FBX importer bone-parents it, correctly placed. Bone parenting
  hangs an object off its bone's tail, and `transform_apply` doesn't correct a bone child when it
  shrinks the bones 100× and turns them 90°: Aiko 4's hair landed 69.45 m from her head (0.136 m
  from the head's centroid after the load, 69.45 m after the apply; no later armature fix moved
  it). So `detach_bone_parented()` unparents those meshes before the transforms are applied and
  `reattach_to_bones()` puts each back on its bone (the main armature's first, a `.NNN`-stripped
  name allowed) once the armature fixes are done; a bone that's gone leaves the prop on the
  armature as an object, with a warning. Ruled out (owner): binding props with a vertex group and
  an Armature modifier, or an Armature constraint for held items, which the scope had proposed
  (`docs/handoff-conforming-items.md`). Bone parenting is what Poser and the stock importer give.
- **Shape-key consolidation diagnostics** go to the `"Poser Shapekey Report"` `bpy.data.texts`
  block (full itemized log) plus a one-line `self.report(…)` summary — never `print()`.
  `consolidate_poser_shapekeys()` returns a summary dict carrying that `log`.
- **Child-delta accumulation is an unconditional sum** and stays that way — Poser splits a
  full-body morph into per-actor children with disjoint vertex sets (verified across every test
  figure). `_detect_child_overlap()` is a tripwire only: if a malformed export ever has two
  children moving one vertex, it's reported (`overlaps` key, `{'WARNING'}`), not silently doubled.
- **Consolidation writes a merge record** to `mesh["poser_shapekey_merges"]` (JSON: `version`,
  `merges` keyed by final shape-key name → `{children, promoted_orphan}`, `renamed`). It's for a
  future pass to resolve a pre-merge morph name back to the surviving key. `mesh`, not `ShapeKey` —
  the latter has no ID properties. `obj["morphs_consolidated"]` stays as the re-run guard.
- **JCM morphs are deleted during consolidation** — `is_jcm_shapekey()` (`name.startswith('JCM')`,
  deliberately not a substring test — LaFemme ships a `"ON <- Use JCM -> OFF"` control morph).
  `consolidate_poser_shapekeys()` removes them up front. FBX export bakes the corrective *shape*
  but discards the bone-rotation ERC link that drives it, so the key can never fire — keeping it
  is keeping dead weight. Poser's export uses both `"JCM Foo Bar"` and `"JCMrFooBar"` forms.
- **JSM morphs (Millennium 4 joint correctives) are baked into the Basis, then deleted** (owner,
  2026-12-04; `bake_and_remove_jsm_shapekeys()`). Same reason as JCMs, but an M4 export made with
  the unhide script carries 22 of Hiro 4's 219 JSM keys at non-zero values from the default pose
  (feet 0.44, thighs 0.02-0.06; 130 verts, up to 2.9 mm). Deleting them outright put the figure
  2.9 mm off Poser's no-morphs export, so their mix is added to the Basis, every other key and the
  mesh vertices first. Every JCM in that export is at 0, so JCMs need no bake.
- **Millennium 4 figures need their CR2, which decides head-morph pairing and label renames**
  (owner, 2026-12-05; `docs/handoff-shapekey-improvements.md` Phase 7). A head morph is a visible
  head channel under its label (`MouthLaugh`) plus hidden channels on other parts under its internal
  name (`PHMH4MouthLaugh`), so the unhide export gives two keys per dial. And DAZ gave some body
  dials and head channels one label (`Hiro4`, `Realistic` on Hiro 4; also `Aiko4`, `Stylized` on
  Aiko 4), so the key `Realistic` is the head morph. Neither is visible in the FBX:
  `core/morph_names.py`'s `millennium4_cr2_names()` reads both from the parsed CR2 chain, and
  `apply_millennium4_cr2_names()` (after the parent/child pass) merges each piece key into its head
  key and renames a colliding label to the internal name of the dial with geometry
  (`Realistic` → `FHMH4Realistic`, `Hiro4` → `FHMH4HiroBase`). Other labels stay (`Stylized1`).
  It replaced a prefix-stripping rule that missed `FHMH4HiroBase` and merged six unrelated
  `PHMBrow…` keys into Hiro 4's own brow morphs. No CR2 (or one that can't be read): the M4 pass is
  skipped with a warning and `obj["poser_m4_cr2_pending"]` is set; the re-run button with a CR2
  then runs only that pass (`finish_millennium4_names()`), giving the same keys and merge record.
  Conforming items never get the pass (owner, 2026-12-06; `docs/handoff-conforming-items.md`,
  gap 3): the import tags the meshes `reparent_conforming_meshes()` rebinds with
  `mesh["poser_conforming"]`. M4 clothing has `FBM`/`PBM` names, but its morphs are visible and
  linked to its own dial, so the parent/child pass merges them, and the figure's CR2 doesn't
  describe it; it was being flagged pending and warned about. With **Separate Figures** off there's
  no tag and clothing goes through the pass as before.
  The path is kept on the mesh as `poser_cr2_path`. The field is the scene's
  `poser_shapekeys_addon.cr2_path`, drawn in the sidebar's Import panel, not an import-operator
  property: the import dialog is a file browser and can't open a second one for a `FILE_PATH`
  field. That field and `posed_obj_path` are plain strings, not `FILE_PATH`, each drawn with a
  `poser.browse_figure_file` button (`core/utils._draw_file_field()`) whose browser lists only
  `.cr2` / `.obj` files (owner, 2026-12-06): a `FILE_PATH` property's own folder button runs
  `buttons.file_browse` with its defaults, which can't be filtered. The button stores paths
  relative to a saved .blend when the Relative Paths preference is on, as Blender's fields do;
  every reader resolves them with `bpy.path.abspath`. The merge record keeps the body dial's empty
  stub (`Realistic.002`) among the head key's children: the re-run works from the stored record and
  can't tell a stub from a real child, and both paths must write the same record.
- **Injected morph packs pair from a CR2 the user saves after injecting, not from a new input**
  (owner, 2026-12-06; `docs/handoff-shapekey-improvements.md`, Phase 7 follow-up). Victoria 4's
  Morphs++ body morphs are split like M4 head morphs (`WaistWidth` on the abdomen, hidden
  `PBMWaistWidth` pieces on hip/chest/thighs), but the pack is injected in Poser, so the shipped
  `Victoria 4.2.cr2` doesn't have them and 63 dials stayed two keys each. Saving the figure to
  Poser's library after injecting writes every channel inline, and the existing pass pairs all 63
  from that (the owner's save, `Mil4_Figures/Runtime/Libraries/Character/Custom/Victoria 4
  Morphs++.cr2`; the scene's `.pz3` and DAZ's `V4 Dev Example.cr2` agree). A CR2 saved *after*
  running the unhide script records the pieces as visible (`hidden 0`), each still tied to the
  carrier's channel by a `deltaAdd` (`hip:PBMWaistWidth` ← `abdomen:PBMWaistWidth`); the owner's
  Michael 4, Aiko 4 and Hiro 4 saves are that way, Victoria's was saved before (2026-12-07). So
  `millennium4_cr2_names()` counts a visible piece too, but only with that link: a visible
  channel that merely shares the carrier's internal name isn't swept in. Either save order now
  gives the same pairs (49 body morphs on each of the four). The report's not-in-the-CR2 line says so, as does the manual. Ruled out
  (owner's call: a saved CR2 needs no new field): the Figure CR2 field taking a `.pz3`, a sibling
  `.pz3` lookup like the posed OBJ, a separate Poser Scene field. A name rule stays out: on this
  figure it would merge body morph `FBMYoung` into `Young`, which is head morph `PHMHeadYoung`.
- **The CR2 parser (`core/cr2/`) came from `feature/poser-library`** (1e5941e, verbatim, then
  fixed here): it follows `readScript` (resolved case-insensitively against the CR2's Runtime,
  missing targets listed in `unresolved_scripts`), merges a channel seen again in a later file,
  reads M4's `valueOpTimes`/`Minus`/… and bare `Figure` targets, and stores `hidden` and
  `delta_count` (from `indexes`; `numbDeltas` is the actor's vertex count). `skip_deltas` keeps a
  full M4 chain to ~1 s and ~45 MB. That branch picks the fixes up on its next merge of `main`
  (`feature/m4-figures` landed there as #52 on 2026-12-06).
- **Empty morph dials are deleted during consolidation** (owner, 2026-12-04) — a parent whose own key
  and every child match the basis, listed in the report as `empty_removed` (was `empty_skipped`, which
  muted them and kept them). Poser's FBX export writes a visible dial with no deltas of its own as a
  one-vertex zero stub and skips `hidden 1` morph channels entirely. DAZ Millennium 4 builds most full-body and head morphs as a
  visible BODY/head dial driving hidden per-actor `targetGeom`s (checked against the Hiro 4 runtime's
  `InjDeltas.FBMH4HiroBody_ON.pz2`), so those dials arrive empty: 58–69 per M4-family test figure. A
  dialed-in one only partly applies: Hiro 4's head morph keeps its head deltas, but its hidden neck,
  chest, eye and eyebrow slaves, and the whole body morph, aren't in the file. The rest are control
  dials that drive bones (LaFemme's Grasp/Spread, Hiro 3's ScaleHand). The FBX can't recover the
  missing shapes; the fix is on the Poser side, below.
- **M4 hidden morphs are recovered by unhiding them in Poser before export, not by injection in
  Blender** (owner, 2026-12-04). `poser_scripts/unhide_morphs_for_fbx.py` unhides every hidden
  morph-target dial on the figure's visible body parts, skipping Daz3D's empty slots (`-`,
  `EMPTY-…`). Each body part's slice then exports with its driven value (1.0 for a dialed-in
  morph), and consolidation merges the `.NNN` slices into one key. Measured on Hiro 4 (zero pose,
  against Poser's `NoMorphs` export): `Test_Poser_Assets/H4_Morphs_Unhidden_H4Only-v2.fbx`, exported
  after this script, gives 0.149 mm worst vertex and 0 verts over 1 mm, raw or consolidated, versus
  40.99 mm and 28,677 verts without unhiding. Consolidated, that's 324 shape keys, none empty.
  That beat a Blender-side spike injecting the runtime's `InjDeltas` files through the poser-library
  injection (2.92 mm, 146 verts): the export also carries the rotation-driven JSM correctives at
  their default-pose values, and it needs no runtime files. The spike also needed three
  poser-library fixes (correspondence must refit translation; a `.pz2` with both `readScript` and
  its own deltas loses the deltas; OBJ geometry the FBX lacks lands on neighbors). Those are real
  bugs there regardless, left for `feature/poser-library` to fix.
  Two script rules come from measurement. Unhiding the empty slots too gave 8,578 shape keys, 7,617
  of them empty, and a ~30 min, 38 GB import. And body parts switched off (`off` in the CR2, Hiro 4's
  `eyeBrow`) are skipped: Poser leaves their geometry out of the FBX but writes their unhidden
  slices onto another part's vertices (the eyebrow slice of `FHMH4HiroBase` hit 879 right-eye verts,
  30 mm). The script's PoserPython calls (`Hidden`, `SetHidden`, `IsMorphTarget`, `Visible`) come
  from forum examples, not the Methods Manual; it is verified by running it in Poser. The body
  morph arrives as `FBMH4HiroBody` (its internal name, which the slices carry; the visible BODY dial
  is an empty stub).
- **Blender 5.1.2 crashes multi-figure FBX imports, and the add-on doesn't work around it.** Blender
  bug #156097 in `BM_mesh_bm_from_me()` (behind both `bm.from_mesh()` and entering Edit Mode)
  corrupts a mesh's UV / shape-key CustomData, so the 2nd or 3rd figure's `remove_loose_verts()`
  crashed. Fixed upstream in PR #156302 for 5.2, not backported. A May 2026 branch tried four
  workarounds (setting the active/render UV map, stripping UV layers, a sentinel UV layer plus
  stripped shape keys); all were dropped once 5.2 shipped, the crash having stopped on 5.2+. Keep
  `remove_loose_verts()` on plain BMesh. `blender_version_min` went to 5.2 (owner, 2026-11-20;
  planned for 1.0.2, which was folded into 1.1.0 untagged), so no supported Blender has the bug; don't
  revive the workarounds.
- **UDIM conversion adds a UV map; it never edits the source one.** `operators/convertToUdim.py` groups
  material slots by base-color image *file* (not datablock; the FBX importer and MAT loading can each
  make one for the same file; transparency-only slots like lashes fall back to their transparency map, and
  untextured materials get a tile of their own, so nothing sits on another group's tile; the head's map, found by a `Head`/`Face` name token, goes on the
  first tile), shifts each group onto its own tile in a new `UDIM` map, exports every
  texture channel as a UDIM set and points the image nodes at the tiled images. Images are the ones that
  reach the active Material Output, traced through node groups; every UV read feeding them (UV Map or
  Attribute node) moves to the UDIM map; Ucupaint layer stacks and groups shared outside the conversion
  are refused (owner, 2026-12-02). Materials aren't merged.
  The point is painting across seams on Millennium 3 figures, whose maps all overlap in 0–1. Everything
  that can fail (export, tiled-image load, UV-map creation) runs before the mesh or a material changes,
  so a failure leaves the .blend as it was; exported files stay on disk and the **Poser UDIM Report**
  lists them. No `REGISTER` in `bl_options`, because the redo panel would re-export on every tweak.
  Figures whose UVs are already a UDIM layout (LaFemme: head 1001, torso 1002, …, plain textures) are
  detected by `udim_math.existing_tile_layout()` and refused, even with **Ignore Out-of-Bounds UVs** on,
  since shifting them again scrambles the tile numbers; v1 is for overlapping 0–1 layouts (owner,
  2026-11-30). `docs/handoff-udim-conversion.md` has the guards, the decisions and the open questions.

## Out of scope (permanent)

Weight-mapped / TriAx rigging support. Ruled out after real evaluation — the Poser/DAZ ecosystem
already solved it and reimplementing it worse isn't worth the scope. Don't resurrect it here or in
`cr2_importer`.

Not covered by that ruling (owner, 2026-12-06): driving existing morphs (JCMs, control dials) from
bone rotations through the CR2's links, on any figure, weight-mapped ones included. That keeps the
FBX's skin weights as they are and rebuilds none of Poser's joint deformation, which is what the
ruling is about. Reconstructing zones, falloff, weight maps or TriAx bending stays out.

## Shape-key consolidation history

`docs/handoff-shapekey-improvements.md` — phased passes over the consolidation flow: diagnostics
(report text block), JCM deletion, overlap detection (tripwire), merge metadata on `obj.data`, a CR2
cross-reference that was spiked and ruled out, legacy Daz3D auto-detection, and Millennium 4
pairing and label collisions from the CR2 (Phase 7), all resolved. Read it before touching `core/functionsShapeKeys.py` — it records why each piece is shaped
the way it is.

`docs/handoff-m4-drivers.md` — rebuilding Millennium 4 morph links as Blender drivers from the CR2
chain, with a prefix-by-prefix trace of what drives what and the Diffeomorphic DAZ Importer as
prior art. Step 5 (the eye/jaw transforms head dials drive) is spiked and built; steps 2-4 (joint
correctives: JSM/JCM, then MCM and control dials) aren't started. Since 2026-12-06 that spike also
covers Aiko 3 and LaFemme ("Beyond Millennium 4"): their CR2s hold the JCM and control-dial links
too, which is the one thing a CR2 adds outside M4 (pairing gains nothing there, per Phase 5).
Spiked 2026-12-08 ("Spike result"): on LaFemme and Aiko 3, drivers reproduce Poser's JCM values
and close the JCM region down to the skinning residual (Aiko 3's collar: 994 → 427 verts over 1 mm).

`docs/handoff-conforming-items.md` — what the M4 work does with conforming hair and clothing on: what
already works (the rest-pose bake poses conformed clothing, #62; the M4 pass skips it, #61;
bone-parented props stay on their bone) and what's open: the posed OBJ fixes the body only
(decided: document, sculpt and mask), clothing morphs don't follow the body's dials (needs a
clothed export with a body dial up), and a per-mesh CR2 for clothing correctives (with the JCM
spike).

## Branching

`main` carries finished, releasable work only. A large feature that spans many PRs gets a long-lived
feature branch: its PRs target that branch (branch new work from it, not from `main`), and the
branch merges into `main` once the feature is done. Small fixes unrelated to a feature can still go
to `main` directly.

- `feature/poser-library` holds the CR2 parser, morph injection, the Poser asset library and MAT /
  material support (PRs #12 onward; its own CLAUDE.md and `docs/handoff-morph-injection.md` describe
  it). Those PRs had merged straight into `main`; on 2026-11-20 `main` was reset to before #12 (the
  merge of #11) plus PR #22's release-index commit, the one change from that range that stands on
  its own, and force-pushed (owner's call). Nothing was lost: the old `main` is that branch's history.
- `feature/m4-figures` holds Millennium 4 figure support (V4/M4/A4/H4): empty-dial removal, the
  Poser unhide script, M4 consolidation and CR2-backed naming, the posed-OBJ rest shape and the
  eye/jaw drivers (PRs #45-#50). Those were opened as a stack, each PR on the one before; on
  2026-12-05 the branch was cut from `main` and the stack merged into it in order (owner's call),
  so the work could be documented as a whole before it reaches `main`. Then, targeting the branch:
  the documentation pass (#51), Bake Morphs (#53), the `.cr2`/`.obj`-only file browsers (#54) and
  injected morph packs from a saved CR2 (#55), merged 2026-12-06. It merged into `main` as #52 the
  same day; follow-ups since (#57-#63) went to `main` directly as small fixes.

## Testing

`tests/` holds pytest tests for the pure-Python, no-`bpy` modules (`core/udim_math.py`,
`core/naming.py`, `core/morph_names.py`, `core/dial_transforms.py`, the CR2 parser in `core/cr2/`, and the numpy skinning helpers and frame-0 extraction in `core/fbx_rest_pose.py`,
whose tree bake needs Blender and is checked headless against `Test_Poser_Assets/`):
`.venv/bin/python -m pytest tests/`. The Millennium 4 CR2 cases read the DAZ runtime on the owner's
external drive and skip when it isn't mounted. Everything that touches `bpy` gets the manual smoke test:

1. Install via Blender Preferences → Extensions → Install from Disk, pointing at `poser_tools/` (or
   drag-and-drop a built zip). The add-on should enable with no registration errors.
2. Import a Poser-exported FBX via the **Poser** N-panel tab → **Import** → **Import Poser FBX**
   (and once via **File → Import → Poser FBX (.fbx)**, which runs the same operator).
   **Legacy Daz3D Figure** defaults to **Auto-Detect** and doesn't need to be touched for an M3/M4
   figure — only override it (**Force On**/**Force Off**) if detection guessed wrong. The dialog has
   no **Import Animation** checkbox, and no action is created (Dope Sheet empty). Check: mesh +
   armature import, material-slot order restored, loose verts gone, bone rolls sane, neck centered,
   conforming figures split into their own armatures, each named after its mesh
   (`Aiko4_Clothes.fbx`: `Skirt_Armature`, `Shirt_Armature`, `Cardigan_Armature`,
   `SocksShoes_Armature`); on LaFemme, the Info log lists the four lower
   cheek/lip bones moved back to their own side. A prop attached to a body part sits where it does
   in Poser, bone-parented, and follows that bone when posed: `Aiko4_Clothes.fbx`'s
   `ClassicBobHair` on `Head`, with an Info line naming it. On an M4 figure (V4/M4/A4/H4 in
   `Test_Poser_Assets/`), the Info log reports Poser's pose applied, feet sit flat with the toe bones
   pointing forward, and on A4/H4 the eyes fill their sockets; unticking **Use Poser Pose as Rest**
   gives the zero pose (pointed feet, V4-size eyes). Shape keys: parent/child morphs collapsed
   into single sliders, no `.001`-suffixed, `JCM…` or empty keys left, a **Poser Shapekey Report** text
   block written (including a `Legacy Daz3D naming: auto-detected yes/no` line),
   `mesh["poser_shapekey_merges"]` set.
   An M4 figure exported after `poser_scripts/unhide_morphs_for_fbx.py`, with **Figure CR2** in the
   **Import** panel set to its `.cr2` (its folder button lists only `.cr2` files, **Poser Pose
   OBJ**'s only `.obj`; the import dialog shows the CR2's name under Shape Keys) (Hiro 4: `Runtime/Libraries/Character/DAZ People/Hiro 4.cr2`): one full-body key
   (`FBMH4HiroBody` on Hiro 4) at its Poser value, no `JSM…` keys, no `PHMH4…`/`FHMH4…` piece beside
   its head key (`MouthLaugh`), `FHMH4Realistic` and `FHMH4HiroBase` instead of `Realistic` and
   `Hiro4`, `Stylized1` kept, `PBMH4…` names unrenamed, `auto-detected no (Millennium 4
   morph names)` in the report, no right-eye distortion from the eyebrow slice, and with **Use Poser
   Pose as Rest** off the mesh matches the figure's no-morphs export (0.149 mm on
   `H4_Morphs_Unhidden_H4Only-v2.fbx`). Importing `Hiro4.fbx` with **Poser Pose OBJ** empty picks
   up `Hiro4.obj` beside it; **Poser Pose OBJ** set to an OBJ of another name (`Hiro4.obj` for
   `Hiro4_2026-12-05@1249.fbx`) overrides that. Either way: an Info line naming the OBJ the rest shape came from, no groin pinch, upper teeth inside the lips, and a per-bone list in the **Poser Import
   Report**; `Hiro4_Realistic.obj` instead gives a warning and the skinned shape. With the CR2 set,
   the **Poser Shapekey Report** has `Eye/jaw drivers: 18 on lEye, lowerJaw, rEye, upperJaw`;
   setting `FHMH4HiroBase` to 0 and `FHMH4Realistic` to 1 shrinks the eyes and moves them and the
   jaw forward, the gums with the teeth. The same import with **Figure CR2** cleared: a warning that the
   figure needs its CR2, `Realistic`/`Hiro4` and the pieces left as they are, and the panel says so;
   set the panel's **Figure CR2** and press **Consolidate Shape Keys** to get the keys above.
   Then, Realistic dialed in: **Shape Key Consolidation** → **Bake Morphs** → **Bake** (Keep
   Undialed on). The figure looks the same, the dialed and `FHMH4…` keys and the drivers are gone,
   the undialed keys still work (`MouthLaugh` opens the mouth), the eye/jaw bones' rest heads sit
   on the posed eyes and jaw, and `Michael_4 (Pre-Bake)` with its armature sits in the hidden
   **Poser Pre-Bake** collection, still dialable. Undo and bake with Keep Undialed off: no keys left. **Copy Shape Keys from Pre-Bake**: the list marks
   `FHMH4Realistic` "baked at 1.00, head dial"; tick `MouthLaugh` → it comes back at 0 and opens the
   mouth as it did before. **Bake Morphs** is greyed on a mesh with no shape keys and refuses one
   with nothing dialed; on a non-M4 figure (Aiko 3) it bakes the dialed keys with no bone changes.
   Victoria 4 with Morphs++ (`Victoria4_Morphs++.fbx`) and the CR2 saved from Poser's library after
   injecting (`Libraries/Character/Custom/Victoria 4 Morphs++.cr2` in the M4 runtime): no `WaistWidth`/`PBMWaistWidth`-style pairs left (342 keys), `Young` renamed
   `PHMHeadYoung`, `FBMYoung` kept. With the shipped `Victoria 4.2.cr2` instead, the 63 pairs stay
   and the report says to save a CR2 after injecting. The same for `Michael4_`, `Aiko4_` and
   `Hiro4_Morphs++.fbx` with `Custom/{Michael,Aiko,Hiro} 4 Morphs++.cr2` (saved after unhiding,
   so their pieces are visible): 348, 476 and 488 keys, `ChestSize` → `PBMChestSize` and `Jeremy` →
   `PHMHeadJeremy` on Michael and Hiro; Aiko and Hiro keep `BrowInnerUpL` beside
   `PHMBrowInnerUpL` (separate morphs).
3. Re-run check: **Shape Key Consolidation** panel → **Consolidate Shape Keys** on the same mesh → "already
   consolidated" info, no-op (`obj["morphs_consolidated"]`). Untick **Consolidate Shape Keys** in a fresh import → raw shape
   keys, no report, then the button does the work.
4. **Rig Naming** → **Bones**, armature selected → **Add .L/.R Suffixes**. **Vertex Groups**, mesh
   selected → the same button applies the matching rename to vertex groups. With the wrong
   object type active, each sub-panel greys its buttons and says what to select.
5. Textured figure mesh selected → **Textures** panel → **Convert UVs to UDIM**. The default
   dry run writes the tile plan to the **Poser UDIM Report** and changes nothing; untick **Dry Run**
   to apply. Check: new `UDIM` UV map with non-overlapping tiles, source map and shape keys unchanged,
   Material Preview looks the same, a Texture Paint stroke crosses the head/body seam. Full checklist
   in `docs/handoff-udim-conversion.md`. Use `Test_Poser_Assets/Aiko3_Textured.fbx` (`Aiko3.fbx` has
   no textures); LaFemme exercises the already-UDIM refusal.

For a quick check without Blender: `python -m py_compile` the tree, or import `poser_tools` under a
stubbed `bpy` and call `register()`/`unregister()` — that catches class-tuple typos and bad import
paths, though not runtime behavior.
