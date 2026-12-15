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
  the developer docs are in Notion (below), not the repo. A change to what a button does updates the matching manual page in the same commit, like the README. Screenshot slots
  are `<!-- SCREENSHOT: assets/… -->` comments, invisible on the site until an image replaces them.
  In docs and UI text, the Millennium 4 generation is "Mil4" (Millennium 3 "Mil3"), never "M4":
  Poser users read M4 as Michael 4, which is how `V4/M4/A4/H4` and product names use it (owner,
  2026-12-11). Code identifiers (`m4_dial_drivers.py`, `poser_m4_cr2_pending`) keep `m4`.
  Local build: `cd manual && bundle install && bundle exec jekyll serve` (needs Ruby 3.3 with its
  headers, `ruby-dev` on Ubuntu, for the native `json` gem).
- `poser_scripts/` holds PoserPython scripts users run in Poser before exporting, linked from the
  manual and README. They're not part of the extension: the release zip is built from `poser_tools/`
  only. Keep them Python 2 and 3 compatible (Poser 11 and earlier embed Python 2).

## Developer docs (Notion)

The reasoning behind the rules below, with the measurements, the options ruled out and the
per-feature handoff records, lives in Notion under
[Poser Tools — Developer Docs](https://app.notion.com/p/431d79cbaa9181b3be5ed367149ec190) (moved
from the repo's `docs/` folder, owner, 2026-12-09). This file keeps the rules a change has to
respect; read the matching page before changing what a rule covers, and a change that shifts a
decision updates that page, with the PR saying so. Agents reach it through the Notion connector.

- [Design Decisions][dd]: every rule below in full (what, why, numbers, ruled-out options), plus
  the out-of-scope ruling.
- [Shape-Key Consolidation][sk]: the phased consolidation work (diagnostics, JCM deletion,
  overlap tripwire, merge record, the ruled-out CR2 cross-reference, legacy Daz3D detection,
  Millennium 4 naming from the CR2 and injected morph packs). Read it before touching
  `core/functionsShapeKeys.py`.
- [Millennium 4 Drivers & Joint Correctives][m4]: rebuilding Poser's ERC links as drivers. The
  CR2 prefix trace, Diffeomorphic as prior art, the eye/jaw spike (built), the head-dial bake
  (built as Bake Morphs), and the JCM spike on Aiko 3 and LaFemme (2026-12-08) with the build
  decisions of 2026-12-09.
- [Conforming Hair & Clothing][ci]: what the Mil4 work does with clothing on, and the open gaps.
- [UDIM Conversion][udim]: guards, decisions, verification and the manual checklist.
- [JCM Drivers (build plan)][jcm]: the plan for `feature/jcm-drivers` (2026-12-09).
- [1.1.0 Public Release][rel]: the release plan, N-panel restructure and manual decisions.

[dd]: https://app.notion.com/p/431d79cbaa9181959e56c87a1dc67ef4
[sk]: https://app.notion.com/p/431d79cbaa9181b7b5b5f42a3fa705ae
[m4]: https://app.notion.com/p/431d79cbaa918198955ddd59227a2c19
[ci]: https://app.notion.com/p/431d79cbaa918144a5edce7a5e44c0e7
[udim]: https://app.notion.com/p/431d79cbaa9181b8963fcde0ea1494e9
[rel]: https://app.notion.com/p/431d79cbaa9181b0b9e2ca61bd5089bf
[jcm]: https://app.notion.com/p/432d79cbaa91812ca1f7d365f6bb41a7

## Key design decisions

One line each; the reasoning and numbers are in [Design Decisions][dd], under the same bold lead.

- **Shape-key consolidation is a heuristic reconstruction, not authoritative.** It groups split
  morphs by Blender's `.NNN` suffixes, or `p`/`PBM` prefixes in legacy Daz3D mode; the FBX holds
  no ground truth. A CR2 cross-reference is ruled out for naming except for Millennium 4, where
  it's required; a CR2 also supplies the JCM links (below).
- **Legacy Daz3D mode (`is_daz`) is a distinct code path**, and `is_child_shapekey()` checks both
  conventions independently.
- **Legacy Daz3D detection is automatic** (`detect_legacy_daz()`, `resolve_legacy_daz()`), with an
  `AUTO`/`ON`/`OFF` override kept on purpose; Millennium 4 names (`has_millennium4_names()`) veto it.
- **Orphan promotion**: a child with no parent present becomes a standalone key, child marker
  stripped (`.NNN`, `p` or `PBM`).
- **Left/right naming lives in one place, `core/naming.py`** (`to_blender_side_name()`), shared by
  the bone and vertex-group buttons.
- **Mirrored face bones are fixed on import, not renamed** (`mirror_wrong_side_bones()`).
- **Both midline fixes are judged in the zero pose, never in a posed rest.** When the bake rewrites
  the file, wrong-side bones are found and mirrored there and carried by the parent's pose
  (`_wrong_side_bones()`), and neck centering is skipped if the pose moves the neck or head joint
  sideways (`_neck_posed_sideways()`). Without a bake both run on the armature.
- **Poser's displayed pose is baked into the rest pose, in the parsed FBX, before import**
  (`core/fbx_rest_pose.py`, **Use Poser Pose as Rest**, `poser_pose_mode`). Its default,
  **Auto-Detect**, bakes only a Millennium 4 skeleton (`is_millennium4_skeleton()`: `lEye`, `rEye`,
  `upperJaw`, `lowerJaw`) or a figure with props Poser moved (`plan_props_only()`, AnimeDoll); other
  figures keep the zero pose, where Poser's default pose is a stance (LaFemme, Jessi; owner,
  2026-12-14). Props aren't placed on an unbaked figure: they'd float or sink with it. A posed OBJ
  is read only when the pose is baked. **Force On**/**Force Off** override. On a zero-pose rest
  (`mesh["poser_rest_from_poser_pose"]` False) consolidation sets JCM/JSM values to 0 before
  baking or keeping them: Poser exported them for its pose. Conformed skeletons get the
  figure's pose by bone name (`conform_to_figure()`), in world space for a bone the item hangs
  off another parent (`_conform_reparented()`); props (unskinned meshes, on a bone or not) get
  their own frame-0 placement (`prop_frame0_values()`, `_place_props()`); skin weights on the
  figure's root (BODY) are left out of the skinning; binds stay rotation-free; the vendored
  `parse_fbx.parse` is swapped only for the duration of `load()`.
- **Vertices weighted only to a figure's root (BODY) get their neighbors' bone, in the parsed FBX,
  with or without the bake** (`assign_root_only_vertices()`, `spread_to_neighbors()`). BODY has
  no geometry in Poser and gets no vertex group, so they'd follow no pose; partly root-weighted
  vertices are left to Blender's normalizing. The Info log names each mesh.
- **Poser's whole-figure placement (BODY translate, rotate, scale) isn't imported; the import
  warns instead** (`root_placement()`, owner, 2026-12-14). It's only in the take, on the Root,
  read by nothing, in every bake mode: NearMe comes in 39.3 mm low (PZ3 `BODY:1` ytran 0.015), Syleth
  at full size (scale 0.96). Applying it was ruled out: the FBX writes conformed items' own BODY
  dials (zero), so the move would be carried onto them by `conformingTarget`, and a scale in the
  rest changes the drivers' units. Workaround in the manual's Troubleshooting page.
- **Poser's posed OBJ, when given, replaces the skinned rest mesh** (`plan_pose_bake()`,
  `sibling_obj_path()`), behind a median/coverage guard, on one mesh only.
- **Millennium 4 head dials drive the eye and jaw bones** (`core/dial_transforms.py`,
  `core/m4_dial_drivers.py`), relative to the baked rest, with rigid upper-jaw weights. A driver
  expression over 255 characters is refused, never left for Blender to cut. A mesh without
  head-dial keys leaves the drivers alone. **Millennium 3 head dials drive the eyes** the same way
  (owner, 2026-12-14; `add_mil3_eye_drivers()`): every head-channel `deltaAdd` into `leftEye`/
  `rightEye` (bones `Left_Eye`/`Right_Eye`), keys named by `head_dial_key_names()`, per-axis scale
  reported, not driven. The CR2 is read for the figure's own mesh whenever it's set; existing Mil3
  imports need re-importing, the re-run button stays a no-op on a consolidated mesh.
- **Morphs are baked into the mesh before rigging, with a dialable copy kept** (`core/morph_bake.py`,
  **Bake Morphs**, the hidden `Poser Pre-Bake` collection, **Copy Shape Keys from Pre-Bake**).
- **Import Animation was removed; the operator always passes `use_anim=False`.** Poser Tools is a
  rigging aid, so the docs name no route for Poser animation (owner, 2026-12-11).
- **Two importer steps stay on `bpy.ops`**: `object.mode_set` and `armature.separate`, each
  commented in place. Transforms are applied with `apply_object_transforms()`.
- **Props attached to a body part stay parented to their bone** (`detach_bone_parented()`,
  `reattach_to_bones()`).
- **Shape-key consolidation diagnostics** go to the **Poser Shapekey Report** text block plus a
  one-line `self.report(…)`, never `print()`.
- **Child-delta accumulation is an unconditional sum**; `_detect_child_overlap()` is a tripwire only.
- **Consolidation writes a merge record** to `mesh["poser_shapekey_merges"]`;
  `obj["morphs_consolidated"]` stays the re-run guard.
- **JCM morphs are driven from the joints when the CR2 is set, else baked into the Basis and
  deleted** (owner, 2026-12-09; `is_jcm_shapekey()`, `startswith('JCM')`, not a substring test).
  `core/erc_chain.py` turns each chain into a simple driver expression (a deltaAdd's factor is
  `deltaAddDelta`; a newer Poser's saved CR2 repeats it as `strength`, so it isn't applied twice); `core/joint_frames.py` maps
  a bone's local rotation to Poser's joint angles from frames the import stores on the armature
  (`arm["poser_joint_frames"]`, read before the rest-pose bake); `core/jcm_drivers.py` builds three
  driver layers on the shape-key datablock (joint quaternion, Euler angle, key value) and the
  dials as `poser_dial_…` properties (Joint Correctives sub-panel), recorded in
  `mesh["poser_jcm_drivers"]`. Pieces whose chains differ stay separate keys, named after the dial
  only they read (`JCMlKneeBend90`) or else `<morph>.<actor>`. A CR2 naming under half the JCMs, or
  whose joints mostly aren't bones, is ignored with a warning. Multi-key tables are linear (Poser
  may use a spline: `JCMlThighFwd80` is 0.013 low). Bake Morphs never bakes a driven JCM. Bone
  renames carry through (Blender renames driver bone targets); a generated rig doesn't, nothing
  retargets yet. **Joint Correctives** (`jcm_mode`, import dialog and panel) overrides it: `KEEP`
  sends JCMs and JSMs through the parent/child pass as plain keys (`keep_jcm`), `BAKE` bakes them
  even with a CR2.
- **JSM morphs (Millennium 4 joint correctives) are driven like JCMs** (`PREFIXES`; owner,
  2026-12-10), else baked into the Basis and deleted (`bake_and_remove_shapekeys()`). At rest the
  drivers give back the values Poser exports for the default pose (Hiro 4's feet 0.44), so no
  bake is needed. DAZ's left-thumb JCMs read the side factor twice (`lThumb1` and `lHand`); it's
  driven as written, as Poser runs it (checked: 0.03 left, 0.07 right in Poser's export).
- **Millennium 4 figures need their CR2, which decides head-morph pairing and label renames**
  (`millennium4_cr2_names()`, `apply_millennium4_cr2_names()`). Without one the pass waits
  (`obj["poser_m4_cr2_pending"]`) for the re-run button (`finish_millennium4_names()`); conforming
  meshes (`mesh["poser_conforming"]`) never get it. The **Figure CR2** and **Poser Pose OBJ** fields
  are scene strings with filtered browse buttons (`poser.browse_figure_file`), not `FILE_PATH`, and
  every reader resolves them with `bpy.path.abspath`.
- **Injected morph packs pair from a CR2 the user saves after injecting, not from a new input.**
  No `.pz3` field or lookup, and no name rule.
- **The CR2 parser (`core/cr2/`) came from `feature/poser-library`** and was fixed here; that
  branch picks the fixes up on its next merge of `main`.
- **Empty morph dials are deleted during consolidation** (`empty_removed`).
- **Mil4 hidden morphs are recovered by unhiding them in Poser before export, not by injection in
  Blender** (`poser_scripts/unhide_morphs_for_fbx.py`).
- **Blender 5.1.2 crashes multi-figure FBX imports, and the add-on doesn't work around it**: the
  minimum is 5.2. Keep `remove_loose_verts()` on plain BMesh; don't revive the workarounds.
- **UDIM conversion adds a UV map; it never edits the source one.** Everything that can fail runs
  before the .blend changes, and layouts that are already UDIM are refused.

## Out of scope (permanent)

Weight-mapped / TriAx rigging support. Ruled out after real evaluation — the Poser/DAZ ecosystem
already solved it and reimplementing it worse isn't worth the scope. Don't resurrect it here or in
`cr2_importer`.

Not covered by that ruling (owner, 2026-12-06): driving existing morphs (JCMs, control dials) from
bone rotations through the CR2's links, on any figure, weight-mapped ones included. That keeps the
FBX's skin weights as they are and rebuilds none of Poser's joint deformation, which is what the
ruling is about. Reconstructing zones, falloff, weight maps or TriAx bending stays out.

## Branching

`main` carries finished, releasable work only. A large feature that spans many PRs gets a long-lived
feature branch: its PRs target that branch (branch new work from it, not from `main`), and the
branch merges into `main` once the feature is done. Small fixes unrelated to a feature can still go
to `main` directly.

- `feature/poser-library` holds the CR2 parser, morph injection, the Poser asset library and MAT /
  material support (PRs #12 onward; its own CLAUDE.md and `docs/handoff-morph-injection.md`, on
  that branch, describe it). Those PRs had merged straight into `main`; on 2026-11-20 `main` was reset to before #12 (the
  merge of #11) plus PR #22's release-index commit, the one change from that range that stands on
  its own, and force-pushed (owner's call). Nothing was lost: the old `main` is that branch's history.
- `feature/m4-figures` holds Millennium 4 figure support (V4/M4/A4/H4): empty-dial removal, the
  Poser unhide script, Mil4 consolidation and CR2-backed naming, the posed-OBJ rest shape and the
  eye/jaw drivers (PRs #45-#50). Those were opened as a stack, each PR on the one before; on
  2026-12-05 the branch was cut from `main` and the stack merged into it in order (owner's call),
  so the work could be documented as a whole before it reaches `main`. Then, targeting the branch:
  the documentation pass (#51), Bake Morphs (#53), the `.cr2`/`.obj`-only file browsers (#54) and
  injected morph packs from a saved CR2 (#55), merged 2026-12-06. It merged into `main` as #52 the
  same day; follow-ups since (#57-#63) went to `main` directly as small fixes.
- `feature/jcm-drivers` holds the JCM/JSM drivers, cut from `main` on 2026-12-09 after the docs
  moved to Notion (#69). Two PRs targeted it. #70 drives JCMs on non-Mil4 figures (LaFemme, Aiko 3)
  and added, in review, the one-list Joint Correctives panel and the **Joint Correctives** option.
  #71 drives Millennium 4 JSMs and JCMs, fixes the saved-CR2 deltaAdd factor (applied twice) and
  adds the scrolling panel list. Both merged 2026-12-10, then the branch merged into `main`.

## Testing

`tests/` holds pytest tests for the pure-Python, no-`bpy` modules (`core/udim_math.py`,
`core/naming.py`, `core/morph_names.py`, `core/dial_transforms.py`, `core/erc_chain.py`,
`core/joint_frames.py`, the CR2 parser in `core/cr2/`, and the numpy skinning helpers and frame-0 extraction in `core/fbx_rest_pose.py`,
whose tree bake needs Blender and is checked headless against `Test_Poser_Assets/`):
`.venv/bin/python -m pytest tests/`. The Millennium 4 CR2 cases read the DAZ runtime on the owner's
external drive and skip when it isn't mounted. Everything that touches `bpy` gets the manual smoke test:

1. Install via Blender Preferences → Extensions → Install from Disk, pointing at `poser_tools/` (or
   drag-and-drop a built zip). The add-on should enable with no registration errors.
2. Import a Poser-exported FBX via the **Poser** N-panel tab → **Import** → **Import Poser FBX**
   (and once via **File → Import → Poser FBX (.fbx)**, which runs the same operator).
   **Legacy Daz3D Figure** defaults to **Auto-Detect** and doesn't need to be touched for a Mil3/Mil4
   figure — only override it (**Force On**/**Force Off**) if detection guessed wrong. The dialog has
   no **Import Animation** checkbox, and no action is created (Dope Sheet empty). Check: mesh +
   armature import, material-slot order restored, loose verts gone, bone rolls sane, neck centered,
   conforming figures split into their own armatures, each named after its mesh
   (`Aiko4_Clothes.fbx`: `Skirt_Armature`, `Shirt_Armature`, `Cardigan_Armature`,
   `SocksShoes_Armature`); on LaFemme, the Info log lists the four lower
   cheek/lip bones moved back to their own side. On `A3_DeadRun.fbx` (a twisted running pose) it
   lists none: `Left_Collar` stays on Poser's joint (head at x = −11 mm, not flipped to +11 mm) and
   `Head` stays off center (x = −26 mm). A prop attached to a body part sits where it does
   in Poser, bone-parented, and follows that bone when posed: `Aiko4_Clothes.fbx`'s
   `ClassicBobHair` on `Head`, with an Info line naming it. `AnimeDoll.fbx`: `AnimeEye1L` and
   `AnimeEye1R` sit over their own eyes (centers at x = ±53 mm, not both at the middle), and
   `LolitaShoes` and the feet of `ShortSocks` rise with her 43 mm hip lift (shoes from
   z = −37 mm, not −80 mm; socks unstretched), each shoe whole: straps and buckles in place, as
   with **Use Poser Pose as Rest** on **Force Off**. Auto-Detect bakes AnimeDoll's pose because of
   those props, and its Info line names them. Either way the Info log names `LolitaShoes (82)` as
   weighted to the neighbors' bone, and rotating `Left_Foot` carries the whole left shoe. The older `AnimeDoll_Clothes.fbx`, whose eye and
   hair props aren't on a bone, gets the same eyes. `NearMe.fbx`, on every **Use Poser Pose as Rest** setting: a warning that Poser's figure
   placement isn't imported, naming `near_me: yTran +39.3 mm`; `Syleth_Aiko3_Clothes.fbx`: the
   same for `Figure` and its four items, `Scale 96%` (`Syleth_Aiko3.fbx`: `Figure` alone). No such
   warning on the other test files. On a Mil4 figure (V4/M4/A4/H4 in
   `Test_Poser_Assets/`), the Info log reports Poser's pose applied, feet sit flat with the toe bones
   pointing forward, and on A4/H4 the eyes fill their sockets; **Use Poser Pose as Rest** on
   **Force Off** gives the zero pose (pointed feet, V4-size eyes). LaFemme, Jessi and Aiko 3 keep
   their zero pose on **Auto-Detect** (straight legs; an Info line says why, and LaFemme's
   `LaFemme.obj` is named as not used); **Force On** gives LaFemme her stance (knees bent about 8°). Shape keys: parent/child morphs collapsed
   into single sliders, no `.001`-suffixed or empty keys left (no `JCM…`/`JSM…` keys without a CR2), a **Poser Shapekey Report** text
   block written (including a `Legacy Daz3D naming: auto-detected yes/no` line),
   `mesh["poser_shapekey_merges"]` set.
   A Mil4 figure exported after `poser_scripts/unhide_morphs_for_fbx.py`, with **Figure CR2** in the
   **Import** panel set to its `.cr2` (its folder button lists only `.cr2` files, **Poser Pose
   OBJ**'s only `.obj`; the import dialog shows the CR2's name under Shape Keys) (Hiro 4: `Runtime/Libraries/Character/DAZ People/Hiro 4.cr2`): one full-body key
   (`FBMH4HiroBody` on Hiro 4) at its Poser value, the `JSM…`/`JCM…` keys driven (124 by 20 joints;
   `JSMlFtBUp` at 0.44 at rest with **Use Poser Pose as Rest** on Auto-Detect, 0 on Force Off: the 0.44 is Poser's default pose), no `PHMH4…`/`FHMH4…` piece beside
   its head key (`MouthLaugh`), `FHMH4Realistic` and `FHMH4HiroBase` instead of `Realistic` and
   `Hiro4`, `Stylized1` kept, `PBMH4…` names unrenamed, `auto-detected no (Millennium 4
   morph names)` in the report, no right-eye distortion from the eyebrow slice, and with **Use Poser
   Pose as Rest** on **Force Off** the mesh matches the figure's no-morphs export (0.149 mm on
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
   **Poser Pre-Bake** collection, still dialable. Undo and bake with Keep Undialed off: only the driven `JCM…`/`JSM…` keys left (Bake Morphs never bakes them). With **Preserve Volume** ticked on the Armature modifier, the bake refuses and says why. **Copy Shape Keys from Pre-Bake**: the list marks
   `FHMH4Realistic` "baked at 1.00, head dial"; tick `MouthLaugh` → it comes back at 0 and opens the
   mouth as it did before. **Bake Morphs** is greyed on a mesh with no shape keys and refuses one
   with nothing dialed; on a non-Mil4 figure (Aiko 3) it bakes the dialed keys with no bone changes.
   Victoria 4 with Morphs++ (`Victoria4_Morphs++.fbx`) and the CR2 saved from Poser's library after
   injecting (`Libraries/Character/Custom/Victoria 4 Morphs++.cr2` in the Mil4 runtime): no `WaistWidth`/`PBMWaistWidth`-style pairs left (361 keys in all, 19 driven JCMs; 342 with **Bake and Remove**), `Young` renamed
   `PHMHeadYoung`, `FBMYoung` kept. With the shipped `Victoria 4.2.cr2` instead, the 63 pairs stay
   and the report says to save a CR2 after injecting. The same for `Michael4_`, `Aiko4_` and
   `Hiro4_Morphs++.fbx` with `Custom/{Michael,Aiko,Hiro} 4 Morphs++.cr2` (saved after unhiding,
   so their pieces are visible): 476, 495 and 612 keys (128, 19 and 124 driven; 348, 476 and 488
   with **Bake and Remove**, the rest shape within 0.12 mm either way; key counts are the total on the mesh, Basis included, which the report's summary line ends with: the summary's other counts overlap on Mil4 figures and don't add up to it), `ChestSize` → `PBMChestSize` and `Jeremy` →
   `PHMHeadJeremy` on Michael and Hiro; Aiko and Hiro keep `BrowInnerUpL` beside
   `PHMBrowInnerUpL` (separate morphs).
   Mil3 eye drivers: Aiko 3 (`Aiko3.fbx`, `!Aiko 3.cr2`) and Hiro 3 (`Hiro3_AllMorphs_Textured.fbx`,
   `Hiro 3.cr2`). The report has `Eye/jaw drivers: 12 on Left_Eye, Right_Eye` (Aiko 3 also two
   `leftEye.zScale`/`rightEye.zScale` not-driven lines); at the export's values the eye bones are
   unmoved; `Realistic` up by 1 moves the eyes 7.86 mm toward the midline (`EyeWidth` 3.28 mm;
   Hiro 3's `HdRealistic` 9.17 mm). After **Add .L/.R Suffixes** the same. **Bake Morphs** with
   `Realistic` dialed: no visible change (0.0001 mm), no eye drivers left, `Eye.L`/`Eye.R` rest
   heads moved 7.86 mm. Hiro 4 keeps its `18 on lEye, lowerJaw, rEye, upperJaw`.
   JCM drivers: LaFemme (`LaFemme.fbx`, **Figure CR2** `LaFemme Pro tmp.cr2`) and Aiko 3
   (`Aiko3.fbx`, `!Aiko 3.cr2`). The report has a `JCM drivers: … key(s) driven by … joint(s)` line
   (LaFemme 39 keys, 8 joints; Aiko 3 10 keys, 12 joints), the keys show purple (driven), and
   LaFemme's knee JCM is two keys, `JCMlKneeBend90` and `JCMrKneeBend90`. Rotate `Left_Thigh` out to
   the side: `JCMlThighSide89` rises to 1 near 89° (0.51 at 45°, as Poser). **Shape Key
   Consolidation** → **Joint Correctives** is one scrolling, filterable list of the driven keys' live
   values, each with its own dial beside it and shared dials above (Aiko 3: no dials; Hiro 4: 124
   rows); `ON <- Use JCM -> OFF` at 1 sends them all to 0. Aiko 3's `Left_Collar` up 50° gives `JCMlCollarBend` 1. **Add .L/.R Suffixes** on the
   armature: the drivers still follow. **Bake Morphs** with a morph dialed keeps every JCM key and
   driver. Without **Figure CR2**: no `JCM…`/`JSM…` keys, and the report says they were baked.
   **Joint Correctives** → **Keep Without Drivers** on LaFemme, with or without the CR2: 34 plain
   `JCM…` keys, no drivers, `JCMKneeBend90` at 0 (0.09 with **Use Poser Pose as Rest** on **Force
   On**); **Bake and Remove** with the CR2: none, 0 baked (10 on Force On), and the report lists the
   10 set to 0 for the zero-pose rest.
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
   on the [UDIM Conversion][udim] page. Use `Test_Poser_Assets/Aiko3_Textured.fbx` (`Aiko3.fbx` has
   no textures); LaFemme exercises the already-UDIM refusal.

For a quick check without Blender: `python -m py_compile` the tree, or import `poser_tools` under a
stubbed `bpy` and call `register()`/`unregister()` — that catches class-tuple typos and bad import
paths, though not runtime behavior.
