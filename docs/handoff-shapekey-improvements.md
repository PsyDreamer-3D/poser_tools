# Shape-Key Handling Improvements — record

Phases 1–7 are resolved (six shipped, Phase 5 ruled out except for Millennium 4, which Phase 7
built on). This is a record of what was
done and why — the per-phase sections and the decisions log are the reference for anyone touching
`core/functionsShapeKeys.py`. Read `../CLAUDE.md` first for layout and design notes.

## Why this exists

`poser_tools`' FBX importer consolidates Poser's split parent/child morphs (a full-body morph plus per-body-part deltas that FBX export leaves as separate shape keys) into single usable shapekeys — see `poser_tools/core/functionsShapeKeys.py`, driven by `poser_tools/operators/fixPoserShapekeys.py`.

A sibling private repo, `cr2_importer` (a.k.a. "Poser Bridge", `PsyDreamer-3D/cr2_importer`), solves a related problem from a stronger position: it parses Poser's `.cr2` files directly, so it has access to the actual authored channel relationships (ERC / `valueOpDeltaAdd` links) that FBX export discards. Comparing the two surfaced five concrete improvements for `poser_tools`. Original priority was
JCM-first, but the work order was changed to put diagnostics first — Phases 1, 3 and 4 all report
through the same channel, and diagnostics is the only phase not blocked on real Poser test data:

1. **Diagnostics** via `self.report()` + a `bpy.data.texts` block, replacing `print()` — **done** (`feature/shapekey-diagnostics`)
2. **JCM detection/exclusion** — **done** (`feature/jcm-exclusion`) — JCM keys are *deleted*
3. **Overlap-safe delta accumulation** — **done** (`feature/overlap-detection`) — detection-only tripwire; real Poser splits are disjoint
4. **Round-trip merge metadata** — **done** (`feature/merge-metadata`) — `obj.data['poser_shapekey_merges']` JSON
5. Optional CR2 cross-reference for ground-truth canonical naming — **ruled out** (spiked; the CR2 rarely has the morphs)

All five phases are resolved. See the per-phase sections for what shipped and why Phase 5 didn't.

Each phase is independently shippable. Follow this repo's phased-work discipline: plan → confirm with the project owner → implement → manual test in Blender → move to the next phase. Don't bundle phases into one PR/commit unless asked. **Section headings below keep the original numbering** (Phase 1 = JCM, Phase 2 = diagnostics, …).

## Current code map

- `poser_tools/operators/fixPoserShapekeys.py` — `OT_FixPoserShapekeys_Operator`. Guards against re-running via `obj["morphs_consolidated"]` and against a mesh with no shape keys, calls `consolidate_poser_shapekeys()`, emits a `self.report({'INFO'}, …)` summary and writes the full log to the `"Poser Shapekey Report"` text block via `core.utils._write_report`.
- `poser_tools/core/functionsShapeKeys.py` — all the actual logic:
  - `_TRAILING_DIGITS_RE = re.compile(r'\.[0-9]{3}')`, `_PBM_RE = re.compile(r'^PBM')`
  - `is_child_shapekey(sh_name, _is_daz)` — trailing-digit or (if `_is_daz`) `p`/`PBM`-prefix detection
  - `get_parent_name(sh_name, _is_daz)` — strips the child marker; **can return `None` silently** if neither condition matches
  - `build_parent_shapekey_list()` / `build_child_shapekey_list()` / `build_fbm_shapekey_list()` — group children under parents; promotes orphaned numbered children with no parent present
  - `accumulate_fbm_shapekey()` — sums each child's delta (`child_co - basis_co`) onto the FBM, unconditionally, no overlap check
  - `consolidate_poser_shapekeys()` — orchestrates: mute all, read basis, pre-read all child coords, accumulate per FBM, delete merged children, unmute processed, rename promoted orphans. Returns a summary dict (`consolidated` / `working_kept` / `empty_removed` / `promoted` / `renamed` / `children_deleted` / `log`); `build_fbm_shapekey_list()` and `build_parent_shapekey_list()` take an optional `log` list
- `poser_tools/properties/poserToolsAddonSettings.py` — `PoserShapeKeysAddon_Settings(bpy.types.PropertyGroup)`, currently has `is_daz`, `weight_group_prefix`, `bone_prefix`.
- `poser_tools/ui/fixPoserShapekeys.py` — `FixPoserShapekeys_Panel`, draws the `is_daz` checkbox and the operator button.
- `poser_tools/core/utils.py` — `_write_report(context, text_name, lines)` (the scaffold's text-block diagnostics helper) and the shared `_TAB` panel-category constant. Already present; Phase 2 wires it in.

## Reference material from `cr2_importer` (private repo — patterns only, not code to copy verbatim; the data model is different: CR2 channels vs. baked FBX shape keys)

**JCM skip** (`core/shape_key_importer.py`):
```python
if self.skip_jcm and ch.internal_name.startswith('JCM'):
    continue
```
Documented in that repo's `AGENTS.md`: *"Joint-corrective morphs (JCM\*) are skipped by default"* — treated as a distinct category from FBM/PBM dial morphs, not something to merge or expose as a slider. Default `skip_jcm=True`, user-toggleable.

**Round-trip metadata** (same file):
```python
bl_obj.data['poser_internal_names'] = _json.dumps(_internal_names)
non_zero = {k: v for k, v in _morph_values.items() if v != 0.0}
if non_zero:
    bl_obj.data['poser_morph_defaults'] = _json.dumps(non_zero)
```
Stored on the *mesh* data-block (not the shape key — `bpy.types.ShapeKey` doesn't support ID properties). A downstream operator (`APPLY_OT_poser_pz2_pose`) reads this back, and degrades gracefully with a `self.report({'WARNING'}, ...)` when the property is missing rather than failing.

**Diagnostics convention**, from that repo's `AGENTS.md` (hard constraint, not a style choice): *"On Linux, Blender's system console is not accessible from the UI. Any output a person needs to read should use `self.report(...)` (inside operators) or a `bpy.data.texts` block for longer reports. Do not rely on `print()` alone."*

**`_write_report()` helper** (from the `blender-addon-scaffold` template — use this pattern, not a bespoke one):
```python
def _write_report(context, text_name: str, lines: list[str]) -> None:
    """Write *lines* to a bpy.data.texts block and focus any open Text Editor on it."""
    if text_name in bpy.data.texts:
        tb = bpy.data.texts[text_name]
        tb.clear()
    else:
        tb = bpy.data.texts.new(text_name)
    tb.write("\n".join(lines))
    for area in context.screen.areas:
        if area.type == 'TEXT_EDITOR':
            area.spaces.active.text = tb
            break
```

---

## Phase 1 — JCM detection/exclusion — **DONE**

Branch `feature/jcm-exclusion`.

**Naming — investigated, resolved.** Parsed the `Shape` geometry names out of three real binary-FBX
exports (`~/Desktop/LaFemme.fbx`, `Aiko3.fbx`, `Kira.fbx`) the same way
`vendor/io_scene_fbx/import_fbx.py:blen_read_shapes()` derives shape-key names, then applied
Blender's `.NNN` dedup. `name.startswith('JCM')` is the right matcher:

| | LaFemme | Aiko3 | Kira |
|---|--:|--:|--:|
| shape keys | 300 | 638 | 169 |
| `startswith('JCM')` | 156 | 18 | 6 |
| spaced `"JCM Left Knee Bend 90"` | 33 | 0 | 0 |
| camelCase `"JCMrElbowBend130"` | 123 | 18 | 6 |
| JCM keys with a `.NNN` dedup suffix | 89 | 8 | 2 |

- Both naming forms, and the `.NNN`-suffixed duplicates, are caught by `startswith`.
- Must be `startswith`, **not** `'JCM' in name` — LaFemme ships a real control morph
  `"ON <- Use JCM -> OFF"` that a substring test would wrongly exclude.

**JCM keys are deleted, not preserved.** First cut left them in place ("exclude from
consolidation"); the owner reviewed real output and wanted them gone. FBX export bakes the JCM
*shape* but discards the ERC/driver relationship that fires it, so a JCM key on the imported mesh
can never function — it's dead weight (156 of LaFemme's 196 keys). `cr2_importer`, working from the
`.cr2`, never creates them; deleting matches that end state.

**Implemented:**
- `core/functionsShapeKeys.py`: `is_jcm_shapekey(sh_name)` (= `sh_name.startswith('JCM')`).
- `consolidate_poser_shapekeys()`: deletes every JCM key up front (`obj.shape_key_remove`), before
  `build_fbm_shapekey_list()` / `mute_all_shapekeys()` — so no interaction with the rest of the
  flow. Records names in `"jcm_removed"` and the log.
- `operators/fixPoserShapekeys.py`: `", removed N JCM"` appended to the `self.report` summary.
- Always delete — no UI toggle.

**Verified end-to-end in headless Blender** (fresh `import_scene.fbx` → `poser.fix_poser_shapekeys`):
- LaFemme: 301 → 40 keys, all 156 JCM removed, 0 `.NNN` leftovers, `"ON <- Use JCM -> OFF"` kept.
- Aiko3 (`is_daz=True`): 639 → 202 keys, all 18 JCM removed, 0 `.NNN` leftovers — consolidation
  counts (84 / 116 / 1) match the owner's earlier manual run.

---

## Phase 2 — Diagnostics via `self.report()` + text block — **DONE**

Branch `feature/shapekey-diagnostics`. Implemented:
- `consolidate_poser_shapekeys()` returns a summary dict with a `log` list; every `print()` is gone
  from `core/functionsShapeKeys.py` and `operators/fixPoserShapekeys.py`. `build_fbm_shapekey_list()`
  / `build_parent_shapekey_list()` take an optional `log`.
- `OT_FixPoserShapekeys_Operator.execute()` emits a one-line `self.report({'INFO'}, …)` summary and
  writes the full itemized log to the `"Poser Shapekey Report"` text block via
  `core.utils._write_report()`.
- Added guards: `self.report({'ERROR'}, …)` when the active mesh has no shape keys (was an
  `AttributeError`); `self.report({'INFO'}, …)` on the already-consolidated no-op.
- No behavior change to the consolidation math or grouping. The summary-dict keys
  (`consolidated` / `working_kept` / `empty_skipped`, since renamed `empty_removed` / `promoted` / `renamed` / `children_deleted` /
  `jcm_removed` / `overlaps` / `merge_record` / `log`) — add keys, don't change the signature.

---

## Phase 3 — Overlap-safe delta accumulation — **DONE**

Branch `feature/overlap-detection`.

**The premise doesn't fire in practice.** `accumulate_fbm_shapekey()` sums every child's delta onto
the FBM. If two children of the same FBM both moved a vertex, the sum would double-count. Probed all
three figures in Blender (LaFemme / Aiko3 / Kira, 69 multi-child FBM groups): **zero overlapping
vertices, even at epsilon 1e-7.** Poser splits a full-body morph into per-actor children with
exactly-disjoint vertex sets and FBX export keeps that partition.

**So this ships as a tripwire, not a fix:**
- `_detect_child_overlap(child_coords, basis_co)` in `core/functionsShapeKeys.py` — per-child
  displacement mask (`> _OVERLAP_EPS = 1e-5` world units), returns `{vert_count, pairs}` or `None`.
- `accumulate_fbm_shapekey()` returns that; the math is **unchanged** (still an unconditional sum).
- `consolidate_poser_shapekeys()` collects hits into `result["overlaps"]` (`{fbm: {vert_count,
  pairs}}`) and writes `WARNING:` lines into the report log naming the FBM, the shared vert count,
  and the conflicting child pairs.
- `OT_FixPoserShapekeys_Operator` escalates its `self.report` to `{'WARNING'}` and adds a banner
  line to the report header when `overlaps` is non-empty.

**Verified in headless Blender:** LaFemme / Aiko3 run clean (no warning, consolidation counts
unchanged). Injecting a synthetic overlap into two of `MouthOpen`'s children → operator emits the
`{'WARNING'}` and the report lists `MouthOpen.001 & MouthOpen.002: 1 shared vert(s)`.

---

## Phase 4 — Round-trip merge metadata — **DONE**

Branch `feature/merge-metadata`.

`consolidate_poser_shapekeys()` serialises a record to `obj.data['poser_shapekey_merges']` (JSON
string — `bpy.types.Mesh` takes ID properties, `bpy.types.ShapeKey` does not) right before it
returns, and also returns it as `result["merge_record"]`:
```json
{
  "version": 1,
  "merges": {
    "<final shape-key name>": {"children": ["BreastSize.001", "BreastSize.002"], "promoted_orphan": false}
  },
  "renamed": {"pPregnant": "Pregnant"}
}
```
- Keyed by the **final** shape-key name (post promoted-orphan rename). `renamed` maps original → final.
- `merges` holds only the FBMs that actually absorbed children (`result["consolidated"]`); childless
  `working_kept` morphs aren't listed, nor are deleted `empty_removed` ones. JCM removals and overlap hits stay in the
  report text block, not this record — bump `version` if a consumer needs them.
- `obj["morphs_consolidated"] = True` stays as the fast re-run guard.

Lets a later pass (e.g. resolving a PZ2 pose that dials `BreastSize.002`) map a pre-merge child
name back to the surviving morph.

**Verified in headless Blender:** LaFemme (21 merges / 105 children), Aiko3 `is_daz` (84 / 419),
Kira (0 merges, empty record still written). Every merge key is a surviving shape key; every listed
child is gone; every rename source absent / target present.

---

## Phase 5 — CR2 cross-reference — **RULED OUT** (spiked, not built)

**Goal was:** use the source `.cr2`/`.crz` to get a ground-truth `internal_name → canonical_name`
map instead of guessing from FBX shape-key name patterns.

**Spike** (`CR2Parser` from `cr2_importer` + vendored `parse_fbx`, on `LaFemme Pro.cr2` ↔
`~/Desktop/LaFemme.fbx` and `Legacy-Aiko3.cr2` ↔ `~/Desktop/Aiko3.fbx`) — three independent
blockers, any one fatal:

1. **The CR2 usually doesn't contain the morphs.** A user's `.cr2` is normally the base figure;
   the morph channels come from external `.pmd` binaries + `.pz2` injection poses.
   `~/Desktop/Aiko3.fbx` has 638 shape keys; `Legacy-Aiko3.cr2` has **18 targetGeom channels** (just
   the JCMs) — `Spandex`, `BreastSize1`, `pStylized` etc. appear zero times. And legacy DAZ figures
   like Aiko3 are exactly where the `p`-prefix heuristic is weakest, i.e. where this would help most.
   Self-contained LaFemme fares better (271/300) but still misses 29.
2. **Naming isn't a clean rule.** Where a channel *is* present, the FBX blendshape name matches its
   `internal_name` (~78% on LaFemme) **or** its `display_name` (~11%) with no predictable pattern —
   `JCMlKneeBend90` vs `JCM Left Knee Bend 90` are the same channel. Needs a fuzzy 2-tier matcher and
   still guesses.
3. **The parser we'd vendor is incomplete.** `cr2_importer`'s `CR2Parser` silently drops channels
   whose internal name contains a space (`Toes Grasp`, `Eyes Blink` — present as raw text in
   `LaFemme Pro.cr2`, missed by the parser), and has **no `.pmd` reader** (inline `d idx dx dy dz`
   deltas only), so it can't recover external morphs either.

Cost (vendor + fix a CR2 parser, add a PMD binary reader, add a PZ2 injection parser, build a fuzzy
matcher, thread a file picker through the operator) far outweighs a partial, figure-dependent gain.
The `_TRAILING_DIGITS_RE` / `p`-prefix heuristic is about as good as FBX-derived data allows, and
Phases 1–4 made the flow robust and inspectable. Revisit only if a concrete need appears (e.g. a
future "apply Poser pose" operator that genuinely needs canonical names).

Spike scripts: `scratchpad/spike_cr2_names.py` (not committed).

**Exception: Millennium 4 (Phase 7).** Blocker 1 doesn't hold for DAZ's Millennium 4 figures
(Victoria 4, Michael 4, Aiko 4, Hiro 4): their CR2 is mostly `readScript` lines that pull in every
morph channel, label, ERC link and delta from `!DAZ/…` files in the same Runtime. Blocker 3 was
fixed for that case (the parser follows `readScript` and reads M4's ERC syntax). Blocker 2 doesn't
arise: the pass only needs labels and internal names, both of which the M4 FBX uses verbatim. For
every other figure the ruling stands.

---

## Phase 6 — Auto-detect legacy Daz3D naming — **DONE**

The "Legacy Daz3D Figure" checkbox required the user to already know which Poser figure an FBX
came from — the FBX itself carries no figure identity, so this was pure user knowledge, not
anything the add-on could check. Owner wanted it automatic.

**Real signal found, no figure lookup needed.** `is_child_shapekey()`'s existing `is_daz` branch
already knows the tell: M3/M4-era Daz morphs are named with a `p`/`PBM` prefix
(`pStylized`, `PBMFullFigure`) instead of Blender's `.NNN` dedup suffix. That prefix is present in
the *raw*, pre-consolidation shape-key list — sniffing it directly turns out to need nothing more
than the FBX Blender already imported. Verified against real FBX exports in `Test_Poser_Assets/`:

| | LaFemme (modern) | Aiko3 (legacy Daz M3/M4) |
|---|--:|--:|
| shape keys | 300 | 637 |
| `p[A-Z]…` / `PBM…`-prefixed | 0 | 410 |

No gray zone in the data tested — a tighter regex than the existing per-morph check
(`^p[A-Z]`, not just `sh_name[0] == 'p'`) avoids a coincidental modern-figure morph name (e.g. an
English word starting with lowercase "p") tripping detection; `_LEGACY_DAZ_MIN_MATCHES = 3` is a
floor against one stray name, not a tuned cutoff — real figures land at 0 or in the hundreds.

**Implemented:**
- `core/functionsShapeKeys.py`: `detect_legacy_daz(shapekeys)` counts `p[A-Z]`/`PBM`-prefixed raw
  names; `resolve_legacy_daz(mode, shapekeys, log)` turns an `'AUTO'`/`'ON'`/`'OFF'` mode into the
  bool the rest of the module expects, logging which path was taken.
  `consolidate_poser_shapekeys()`'s third parameter changed from a bare `_is_daz` bool to
  `legacy_daz_mode`, resolved once at the top of the function.
- Both call sites — the import dialog (`operators/importPoserFBX.py`) and the manual re-run panel
  (`operators/fixPoserShapekeys.py` / `properties/poserToolsAddonSettings.py`) — swapped their
  `BoolProperty` for an `EnumProperty` (`AUTO` / `ON` / `OFF`, default `AUTO`). Kept as a genuine
  override rather than removing it outright: Poser content spans 20 years of community assets, and
  a heuristic with no escape hatch is a worse failure mode than one extra rarely-touched dropdown.
- The resolution decision is always logged (`"Legacy Daz3D naming: auto-detected yes/no"` or
  `"forced on/off"`) to the existing report text block — same transparency pattern as the
  overlap tripwire (Phase 3), not a silent guess.

**Verified in headless Blender** (real FBX import → `consolidate_poser_shapekeys`, `AUTO` mode):
LaFemme detected `no` — 21 merges / 105 children, identical to the pre-change manual-checkbox
result. Aiko3 detected `yes` — 84 merges / 419 children, identical to the pre-change result.
Forcing `OFF` on Aiko3 as a sanity check undercounts as expected (64 merges / 344 children,
17 fewer empty-morph skips) — confirms detection is actually doing the work, not a no-op.

---

## Phase 7 — Millennium 4 names from the CR2 — **DONE**

Replaces PR #47's prefix-stripping slice merge (`slice_target()`). Branch `feat/m4-cr2-naming`.

**Problem.** Two things the FBX can't show:

1. **Label collisions.** The owner saw the `Realistic` shape key on Hiro 4 change the face, where
   Poser's body Realistic dial doesn't. Tracing the CR2 chain (2026-12-05, `Mil4_Figures/Runtime`)
   showed DAZ gave a body dial and a head channel the same label on the character add-ons:

   | Figure | Shared label | Body dial | Head channel |
   |---|---|---|---|
   | Hiro 4 | `Hiro4` | `FBMH4HiroBody` | `FHMH4HiroBase` |
   | Hiro 4 | `Realistic` | `FBMH4HiroRealistic` | `FHMH4Realistic` |
   | Aiko 4 | `Aiko4` | `FBMA4AikoBody` | `FHMA4AikoBase` |
   | Aiko 4 | `Realistic` | `FBMA4Realistic` | `FHMA4Realistic` |
   | Aiko 4 | `Stylized` | `FBMA4Stylized` | `FHMA4Stylized` |

   Michael 4 and Victoria 4.2 have none. In `H4_Morphs_Unhidden_H4Only-v2.fbx` the key `Realistic`
   is the head channel (11,891 head deltas); the body dial's stub is empty, and its hidden pieces
   arrive as `FBMH4HiroRealistic`. The data was right; the name pointed at the wrong dial.
2. **Which keys are pieces of which.** A head morph is a visible head channel under its label plus
   hidden channels on other parts under its internal name. #47 paired them by stripping
   `PHM`/`FHM` and a figure code. That missed `FHMH4HiroBase` (its head part is labelled `Hiro4`)
   and **wrongly merged six unrelated pairs**: `PHMBrowInnerUpL` is a base-M4 hidden brow morph on
   the head, driven by the `BrowInnerUp-DownL` dial, while the `BrowInnerUpL` key is Hiro 4's own
   `PHMH4BrowInnerUpL`. Same for the other five `PHMBrow…` keys.

**Owner's decisions (2026-12-05).**
- **Millennium 4 figures require the CR2.** A user who exported the figure to FBX has it.
- **Without one,** the import still runs the generic pass, skips the M4 pass, warns, and sets
  `obj["poser_m4_cr2_pending"]`. The re-run button finishes the job once a CR2 is set.
- **Only real collisions are renamed**, to the internal name of the dial with geometry
  (`Realistic` → `FHMH4Realistic`, `Hiro4` → `FHMH4HiroBase`). `Stylized1`, `American1` and the
  PHM dials keep their Poser labels. The earlier proposal (rename every FHM key, add a `Base` rule)
  was dropped: it guessed from names what the CR2 states.
- **The CR2 decides the pairing.** `slice_target()` and its prefix rule are gone.
- **No merge-record version bump.** Its shape is unchanged; renames go in `renamed` as before.
- **Unchanged:** the JSM bake, JCM deletion and the M4 legacy-detection veto stay name-based until
  the driver spike (`handoff-m4-drivers.md`).
- **The CR2 parser moved over from `feature/poser-library`** (verbatim first, then fixed), since
  it'll need the same fixes there.

**What shipped.**
- `core/cr2/` (from `feature/poser-library` 1e5941e), then fixed for M4 chains:
  `parse_file(follow_scripts=True)` splices `readScript` targets in, resolved case-insensitively
  against the CR2's Runtime, with missing ones in `figure.unresolved_scripts`; repeated channels
  merge (slot, then ERC, then delta injection); `valueOpTimes`/`Minus`/… are parsed; a bare
  `Figure` target (no number) is handled; `hidden` and `delta_count` (from `indexes`, not
  `numbDeltas`, which is the actor's vertex count) are stored; `skip_deltas` skips `d` lines.
  Checked against the scratch tracer on all four figures: same labels, hidden flags, delta
  presence and links; 0 unresolved scripts; ~1 s and ~45 MB per figure.
- `core/morph_names.py`: `millennium4_cr2_names(figure)` returns `slice_targets` (N → L where a
  visible targetGeom N with deltas is labelled L ≠ N and hidden N channels with deltas sit on other
  actors), `collision_renames` (a label on more than one visible dial where exactly one has
  geometry), `ambiguous_labels` (several with geometry: reported, left alone), `known_names`, and
  `unresolved_scripts`. `read_millennium4_cr2(path)` wraps the parse and raises `CR2ReadError`.
- `core/functionsShapeKeys.py`: `apply_millennium4_cr2_names()` merges pieces, renames
  collisions, logs keys the CR2 doesn't name and unresolved scripts, and updates the merge record
  (a merged piece's own entry folds into the head key's; renamed keys are re-keyed and composed
  into `renamed`). `consolidate_poser_shapekeys(..., m4_names=None)` runs it after the generic
  pass; `finish_millennium4_names()` is the re-run path on an already-consolidated mesh.
- A **Figure CR2** field (`scene.poser_shapekeys_addon.cr2_path`), drawn in the sidebar's Import
  and Shape Key Consolidation panels; the import dialog only shows the file name. It was first an
  operator property in the dialog, but that dialog is Blender's file browser and a `FILE_PATH`
  field there can't open a second one (owner's GUI test, 2026-12-05: "Cannot activate a file
  selector dialog, one already open"). Ruled out: a plain paste-only string (no browsing), a second
  file browser after import (the pending re-run already covers that), finding the CR2 from the FBX
  (it carries no figure identity). The scene-wide field persists between imports, so a second M4
  figure needs it changed; the manual says so. The import reads it once, only if a mesh
  has M4 names, and stores it on the mesh as `poser_cr2_path`. A CR2 that can't be read is a
  warning plus a report line; the import carries on as if none was given.

**Results** (`H4_Morphs_Unhidden_H4Only-v2.fbx`, pose bake off):
- With the CR2: 215 keys (#47: 210). 20 pieces merged (6 FHM, 14 PHM), `FHMH4HiroBase` and
  `FHMH4Realistic` renamed, no `Hiro4`/`Realistic` keys; the six `PHMBrow…` keys #47 wrongly
  merged are their own keys again. Against NoMorphs: 0.149 mm worst vertex, 0 over 1 mm, same as
  #47 and as the raw import.
- Without: 235 keys, pending flag set, same 0.149 mm. The re-run with the CR2 then gives the same
  keys, values and merge record as the import with it, and a third press reports "already
  consolidated".
- Aiko 3, Aiko 3 SP and LaFemme: keys, values, merge record and report byte-identical to #47.
  They have no M4 names, so the CR2 is never read.
- Naming map on the runtime: collisions exactly as the table above, none ambiguous; 66 PHM + 6 FHM
  piece pairs on Hiro 4, 64 + 8 on Aiko 4, 11 PHM on Michael 4, 9 + 3 on Victoria 4.2.

**Dropped from the plan.** Removing the body dial's empty stub (`Realistic.002`) from the merge
record's children. The re-run path works from the stored record after those keys are gone, so it
can't tell a stub from a real child; doing it only at import would make the two paths write
different records. The stub stays listed: a resolver mapping it to the head key gets a key that
moves nothing for that name, which is what Poser's export gave it.

**Not verified.**
- Aiko 4: no unhidden export exists yet, so only the naming map is checked (its three
  collisions come out as the table says). Needs an owner export.
- A conforming item (clothing, hair) whose morphs carry M4 names gets the figure's CR2 applied
  too. Only keys the CR2 pairs or renames are touched, but no such export has been tested.
- In the import dialog, the CR2 field's browse button opens a file browser from inside one;
  whether Blender allows that hasn't been checked in the GUI. Typing or pasting the path works
  either way, and the re-run panel's field is outside the file browser.
- The GUI smoke test (owner).

### Follow-up: injected morph packs (Victoria 4 Morphs++, 2026-12-06)

**The bug.** The owner's `Victoria4_Morphs++.fbx` import (Figure CR2 = the shipped
`Victoria 4.2.cr2`) left 63 dials as two keys each: `WaistWidth` moved the abdomen,
`PBMWaistWidth` the hip, chest and thighs; `HipsCrest`/`PBMHipsCrest` likewise; 47 `PBM` and 16
`PHM` pairs in all. The report listed 238 keys as not in the CR2.

**Cause.** Morphs++ body morphs are built like M4 head morphs: a visible channel on one actor
under the dial label, hidden pieces on other actors under the internal name. The pass already
handles that shape, but Morphs++ is injected in Poser (`.pz2` injection), so its channels aren't
in the shipped CR2's `readScript` chain and the pass had nothing to pair them from.

**Fix: no code path change; the user gives a CR2 that has the channels** (owner, 2026-12-06:
"Have the user save a new CR2 in Poser containing the morphs. This way, we don't have to add a
new field."). Saving the figure to Poser's library after injecting writes every channel inline.
Options considered and not taken: the Figure CR2 field also accepting the scene's `.pz3`; finding
a same-name `.pz3` beside the FBX, like the posed OBJ; a separate Poser Scene field. All three add
an input or a lookup the saved CR2 makes unnecessary. A name rule was ruled out again: it would
merge `FBMYoung` (body) into `Young`, which is `PHMHeadYoung` (head) on this figure.

**Evidence.**
- The owner's save, `Mil4_Figures/Runtime/Libraries/Character/Custom/Victoria 4.cr2` (since
  renamed `Victoria 4 Morphs++.cr2`; Poser 13,
  Morphs++ injected; 44 MB, no `readScript`, every channel inline). Parsed with `skip_deltas`:
  ~10 s, ~190 MB. `millennium4_cr2_names()` on it gives 129 slice pairs, covering all 63
  leftovers, and one collision, `Young` → `PHMHeadYoung` (the `Realistic` case again).
  `FBMYoung` stays its own key.
- Import of `Victoria4_Morphs++.fbx` with it: 342 keys (was 412), no `PBMx`/`x` or `PHMx`/`x`
  pair left, no key reported as not in the CR2, 78 pieces merged. Each merged key equals the sum
  of the old pair to float precision (`WaistWidth`: 4,265 verts).
- `Victoria4_Morphs++.pz3`, the scene the FBX came from, gives the same 129 pairs and the same
  imported key list: Poser writes the same figure block to both.
- Owner's GUI smoke test (2026-12-06): a fresh import of `Victoria4_Morphs++.fbx` with the saved
  CR2 consolidated as expected; `Test_Poser_Assets/Victoria4_Morphs++.blend` now holds that
  import (342 keys, `poser_cr2_path` = the saved CR2, same key list as the headless run).
- DAZ's `V4 Dev Example.cr2` in the runtime has Morphs++ body morphs in Poser's library-save
  layout (controlProp blocks, no `readScript`); it pairs `PBMWaistWidth` and `PBMHipsCrest` too.
- Hiro 4 (`Hiro4_2026-12-05@1249.fbx`, `H4_Morphs_Unhidden_H4Only-v2.fbx`), Aiko 3, LaFemme and
  V4 with the shipped CR2: same keys as before the change.

**What changed.** The report line for keys not in the CR2 now says to save the figure to Poser's
library after injecting and set that CR2; the summary says "morph piece(s)", not "head-morph
piece(s)", since body pieces merge too; the Figure CR2 tooltip mentions injected packs; tests cover
the body-morph layout, the Dev Example CR2, and all 63 pairs from both the owner's saved CR2
and the pz3 (each skipped when its file is absent).

**Limits.** A mesh already imported with the shipped CR2 needs a re-import; the re-run button
only finishes a mesh whose M4 pass never ran. Other injected packs (character packs) aren't
tested. Michael 4's, Aiko 4's and Hiro 4's Morphs++ turned out not to be built the same way; see
the next follow-up.

### Follow-up: Morphs++ for Michael 4, Aiko 4 and Hiro 4 (2026-12-07)

**The bug.** With the owner's saved CR2s (`Custom/{Michael,Aiko,Hiro} 4 Morphs++.cr2`, each
saved after injecting, like Victoria's), `{Michael,Aiko,Hiro}4_Morphs++.fbx` still left 62, 66
and 68 dials as two keys (`WaistWidth`/`PBMWaistWidth`, `HipsCrest`/`PBMHipsCrest`, …).
`millennium4_cr2_names()` gave no `PBM` pairs at all for them, against 47 for Victoria.

**Cause.** Those three CR2s were saved after running `unhide_morphs_for_fbx.py`; Victoria's was
saved before. A CR2 records each channel's `hidden` flag as it stood at the save, so in the three
the pieces are `hidden 0` (`hip:PBMWaistWidth`, labelled with its internal name, carrying
`valueOpDeltaAdd` from `abdomen:PBMWaistWidth`, the carrier labelled `WaistWidth`), and the pass
counted only hidden channels as pieces. Counting real morph channels (deltas, not an empty
`-`/`EMPTY-…` slot): Michael's saved CR2 has 90 hidden, all on `eyeBrow`, the switched-off part
the script skips; Aiko 169 and Hiro 172, also all `eyeBrow`. Victoria's has 715 hidden across the
body, like DAZ's shipped `Michael 4.cr2` (401). It isn't the pack, and not the export either:
`Victoria4_Morphs++.fbx` carries the `PBMWaistWidth` pieces, which Poser only exports unhidden.
An earlier reading here took the 7,156 hidden targetGeoms in Michael's CR2 as proof the save
didn't matter; nearly all of those are empty slots, which the script skips. Base M4 head morphs
had the same exposure in an unhidden save and paired only because `eyeBrow`'s pieces stay hidden.

**Fix.** A visible targetGeom N with deltas on another actor counts as a piece when one of its
`deltaAdd` links reads channel N on the carrier's actor. The link is required so a visible dial
that only shares the carrier's internal name isn't merged (`test_cr2_names_pair_visible_linked_pieces`
has that decoy). Hidden pieces need no link, as before. So a CR2 saved before or after unhiding
gives the same pairs.

**Evidence.**
- Pairs: Michael 136 (was 72), Aiko 191 (was 121), Hiro 197 (was 125); 49 `PBM` each. Victoria's
  saved CR2 and the shipped `Victoria 4.2`, `Michael 4`, `Aiko 4`, `Hiro 4` and `V4 Dev Example`
  CR2s give the same pairs, collisions and ambiguous labels as before the change.
- `PBMLineaAlbaCrease`/`Gone` pair to `PHMLineaAlbaCrease`/`Gone`: DAZ's own labels, with a `PHM`
  prefix, so the FBX key is that.
- New collisions on Michael and Hiro, by the existing rule: `ChestSize` → `PBMChestSize` (the
  scaling dial `SCLChestSize` shares the label but has no deltas) and `Jeremy` → `PHMHeadJeremy`
  (body morph `FBMJeremy`, no visible geometry). Both apply after the pieces merge.
- Headless imports with the saved CR2s: Michael 348 keys (was 412), Aiko 476 (was 546), Hiro 488
  (was 560), Victoria 342 (unchanged); 82, 95 and 97 pieces merged; no key reported as not in the
  CR2. Aiko 3 and LaFemme don't reach this code (no M4 names).
- Aiko 4 keeps six `BrowInnerUpL`/`PHMBrowInnerUpL`-style pairs by name. They're separate morphs:
  base M4's `PHMBrowInnerUpL` is a head dial of its own (driven by `PHMBrowInnerUp-DownL`), not a
  piece of Aiko's `PHMA4BrowInnerUpL`, which carries the `BrowInnerUpL` label. Same as the six
  `PHMBrow…` keys on Hiro 4 noted under the prefix-rule replacement above.

---

## Decisions log

- ~~Phase 2 (diagnostics): `core/` package now, or keep flat?~~ Done — shipped on `feature/shapekey-diagnostics`.
- ~~Phase 1: user-facing JCM toggle or always-skip?~~ Done — always skip, no toggle; `feature/jcm-exclusion`.
- ~~Phase 1: JCM keys — leave in place or delete?~~ Delete — FBX drops the driver so a baked JCM shape can't fire.
- ~~Phase 1: does `startswith('JCM')` survive FBX export?~~ Yes — verified against LaFemme / Aiko3 / Kira.
- ~~Phase 3: overlap-safe accumulation — fix or detect?~~ Detect only — real Poser splits are disjoint (probed).
- ~~Phase 5: vendor a trimmed CR2 parser, or shared library?~~ Moot — Phase 5 ruled out; the CR2 rarely has the morphs.
- ~~Phase 7: rename every FHM key, or only collisions?~~ Only collisions, from the CR2 (owner, 2026-12-05).
- ~~Phase 7: name rules or the CR2 for M4?~~ The CR2, required for M4; without it the M4 pass waits for the re-run button.
- ~~Phase 7: bump the merge-record version for renames?~~ No — the record's shape didn't change.
- ~~Phase 7: where does the parser live?~~ Moved from `feature/poser-library` to `core/cr2/`; that branch picks up the fixes on its next merge of `main`.
- ~~Phase 7: how do injected morph packs (Morphs++) get paired?~~ From a CR2 the user saves to Poser's library after injecting, set as Figure CR2; no `.pz3` input or new field (owner, 2026-12-06).

Test data: `~/Desktop/{LaFemme,Aiko3,Kira}.fbx` (binary FBX 7500, real morphs). `../FBX_Weightmap_Tests/`
has `.cr2` sources + weight-map FBX exports (no morphs). Blender is runnable headless (`/snap/bin/blender`).
