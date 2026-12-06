# Millennium 4 morph drivers — spike plan

**Status: step 5 (eye/jaw transforms) spiked, go, and built** (2026-12-05; results under "Eye/jaw
spike result" below, the build in `core/m4_dial_drivers.py`, design note in `../CLAUDE.md`). Steps 2-4 (joint correctives) not started. A spike decides go/no-go before any UI or
operator work. Read `../CLAUDE.md` first; `handoff-shapekey-improvements.md` covers consolidation.

## Why this exists

Poser's FBX export bakes each morph's shape but drops the ERC links (`valueOpDeltaAdd`,
`valueOpTimes`, `valueOpMinus`) that drive it. Consolidation therefore deletes JCMs, bakes JSMs into
the Basis at their default-pose value and deletes them, and removes control dials that carry no
shape. Some of those morph groups only make sense driven: a joint corrective that never fires is
dead weight, and a viseme dial with no links does nothing. This spike checks whether the links can
be rebuilt as Blender drivers, and how accurately, starting with the simplest group.

## What the CR2 chain holds (traced 2026-12-05)

Each M4-family CR2 (`Mil4_Figures/Runtime/Libraries/Character/DAZ People/`) builds its channels
through `readScript`. Per body part, it reads `!DAZ/<figure>/<actor>/NN-ps_<product>_` files
(`Chnnls` for channels, `ERC` for links, `Grps` for dial groups, `LnkPrms`). Then
`Deltas/InjDeltas.<figure>All_ON.pz2` injects the deltas. The base CR2 reaches every DAZ link this
way, so for M4 the "the CR2 doesn't have the morphs" objection that ruled out Phase 5 of the
shape-key record doesn't apply, provided the user has the runtime installed. It still applies to
third-party morph packs.

Prefix meanings: FBM/PBM/FHM/PHM/JCM/MCM/CTRL are named in DAZ forum posts
([PBM/FBM/JCM](https://www.daz3d.com/forums/discussion/585116/what-is-pbm-fbm-pjcm-ejcm),
[naming conventions](https://www.daz3d.com/forums/discussion/comment/7654916/)); JSM, VSM, SCL, SCM
are described from CR2 behavior only. Counts are Hiro 4's.

| Prefix | Structure | Driven by | Drives | Driver needed? |
|---|---|---|---|---|
| FBM full body | BODY dial + hidden same-name slices on ~51 parts | its BODY dial | 1 MCM; on Aiko 4, `FBMMale` also scales 12 body parts | No for the shape (slices merge on import). Yes for part scales, same as FHM |
| PBM partial body | as FBM, one region (hands, neck…) | its BODY dial | 1 MCM | No |
| FHM full head | visible head key + slices on chest/neck/eyeBrow/eyes | its head channel | eye scale and moves, jaw moves (70), MCMs | No for the shape. **Yes for the eye/jaw transforms**: the pose bake captures them only at the export's dial values (below) |
| PHM partial head | 145 visible, 34 hidden-only | expression dials (`PHMHappy`…), visemes, eye `xrot` | other PHMs, MCMs, CTRL | Yes for the eyelid-follows-eye and expression links |
| JCM joint-controlled | hidden; M4 thumbs/hands (103), V4 limbs (26) | joint rotation, or JCM × JCM | other JCMs | **Yes: first** |
| JSM (no source for the name) | hidden; M4 torso/limbs (219) | joint rotation, JSM × JSM, JSM − JSM | other JSMs | **Yes: first** |
| MCM morph-controlled | hidden (88) | morph × morph (`PHMEyeSquintR` × `FHMH4Stylized2`) | — | Yes, second |
| CTRL control | head dials, mostly no deltas | expressions, visemes | jaw/tongue/eye bone rotations | Yes, third: needs custom properties |
| VSM visemes | 16 head dials, no deltas | — | PHM mouth shapes, CTRL | Yes, third |
| SCL / SCM | empty slots in the base figures | — | — | No |

The CR2 math reproduces what the FBX carries. `JSMlFtBUp` = −0.0222222 × `lFoot` `xrot`, and the
default pose's foot −20° gives 0.44, the value the Hiro 4 unhidden export had. `JSMrThghBFw` =
−0.01 × `rThigh` `xrot`, and −2.25° gives 0.0225 (the export: thighs 0.02–0.06).

Scratch tracer that expands the chain and dumps every channel's type, label, hidden flag, delta
count, links and dial group: `cr2trace.py` / `summarize.py`, kept in the session notes folder, not
committed.

## Prior art: Diffeomorphic DAZ Importer

[import_daz](https://bitbucket.org/Diffeomorphic/import_daz), GPL-2.0-or-later (compatible with
this repo's GPL-3.0-or-later; credit if code is borrowed), active as of April 2026. Read, not run.

- **Not an import route for M4.** It reads Daz Studio `.duf`/`.dsf` only. A Poser figure saved
  from Daz Studio keeps a `legacy_skin` binding that it doesn't bind: it warns that vertex groups
  are missing (`main.py` ~303, `modifier.py` `LegacySkinBinding`).
- **Driver shape to copy.** One `SCRIPTED` driver per shape key: sum of factor × variable, wrapped
  in `clamp(expr, min, max)`. Variables are `TRANSFORMS`, `LOCAL_SPACE`, `ROT_X/Y/Z` with an explicit
  `rotation_mode` (`driver.py` `addTransformVar`, `load_morph.py` `makeBoneDriver`). Poser's links map
  onto it directly: DeltaAdd → `+ delta*var`, Times → `*`, Minus → `-`, `forceLimits`/`min`/`max`
  → clamp.
- **Axis mapping is the real work.** It stores per bone the source rotation order, an axis
  permutation and per-axis signs (`DazRotMode`, `DazAxes`, `DazFlips`), set from the bone's rest
  orientation (`bone.py` `flipAxes`/`setFlip`, `load_morph.py` `d2bBone`/`getBoneVector`). We'd need
  the same table for bones built by the vendored FBX importer: Poser `xrot` on `lFoot` → which Blender
  local axis, which sign.
- **Hidden sliders.** Dials with no shape become custom properties that drive keys. That's the
  pattern for CTRL/VSM/expression dials.
- **ERC that moves joints** needs workarounds there (`ercMethod`, ERC bones) because Blender can't
  morph an armature's rest pose. Our FHM joint moves are baked into the rest pose only at the
  export's dial values; changing a head dial in Blender needs pose-bone drivers on top of that rest
  (see Constraints).

## Constraints found so far

- **Clash with Use Poser Pose as Rest.** That pass bakes the default pose (foot −20°) into the rest
  pose, so a Blender bone at rest is already at Poser's −20°. A driver must add the baked frame-0
  angle back (`fbx_rest_pose.py` already extracts it), and any driven JSM must come out of the JSM
  bake, or the corrective applies twice.
- **Owner's hypothesis (2026-12-05): the rest-pose problem may come from correctives set at load.**
  The idea is that part of what Use Poser Pose as Rest corrects is JSMs dialed in when the figure
  loads, not only the default pose. What the CR2 says so far:
  - No JSM or JCM in Hiro 4's chain has a keyed value of its own; all are 0.
  - The non-zero values at load come only from the default pose's joint angles through ERC
    (feet `xrot` −20 → `JSMl/rFtBUp` 0.44; thighs `xrot` −2.25 → `JSMr/lThghBFw` 0.0225).
  - Measured on the unhidden export, those JSMs move 130 verts by up to 2.9 mm. The pointed-feet
    problem the pose bake fixes is toes 7 cm under the floor.
  - So the correctives look like a consequence of the default pose, and too small to cause the
    feet. They may still explain residual error left after the bake, which nobody has measured.

  Step 3 below tests this. The foot `xrot` = 0 export has the foot JSMs at 0, so comparing it to
  the default-pose export separates the rotation's effect from the correctives'.
- **Head dials move the eyes and jaw through bone channels, not shape** (owner, 2026-12-05: in Poser
  the FHM head dials resize and move the eyes; in Blender they don't). Every FHM dial `deltaAdd`s
  into `lEye`/`rEye` `scale` and `xtran`/`ytran`/`ztran`, and `upperJaw`/`lowerJaw` translations.
  Hiro 4, in Poser units:

  | Dial | Eye scale | Eye ztran | Jaw ztran |
  |---|---|---|---|
  | `FHMH4HiroBase` (Hiro4, default 1) | +0.75 | +0.0016 | +0.0045 |
  | `FHMH4Realistic` | +0.05 | +0.0026 | −0.0008 |
  | `FHMH4American1` | +0.85 | +0.0013 | +0.0048 |
  | `FHMH4American2` | +0.62 | +0.0028 | +0.0035 |
  | `FHMH4Stylized1` | +0.80 | +0.0009 | +0.0037 |
  | `FHMH4Stylized2` | +0.10 | −0.0024 | −0.0029 |

  The eyes also move in x (mirrored left/right) and y. Aiko 4 is the same shape of data, and
  `FHMA4Stylized` also turns both jaws `xrot` +6°. A shape key can't carry any of it. Use Poser
  Pose as Rest bakes the result at the export's dial values (`HiroBase` 1 → eyes 1 + 0.75 = 1.75×,
  the A4/H4 eye fix in `CLAUDE.md`), so a head dial changed afterwards in Blender leaves the eyes
  and jaw where the export put them. Rebuilding it means pose-bone drivers relative to the baked
  rest: scale `(1 + Σ δᵢ·vᵢ) / (1 + Σ δᵢ·vᵢ,export)`, location `Σ δᵢ·(vᵢ − vᵢ,export)` converted to
  Blender units and mapped onto the bone's local axes (same axis-map problem as the rotations).
  The export's dial values are the FBX's shape-key values. Checked against Poser's own OBJ exports
  (`Test_Poser_Assets/Hiro4.obj`, `Hiro4_Realistic.obj`; same vertex order as the FBX): at the
  default pose the baked eyes, lower jaw and head match Poser to 0.07 mm, and with `Realistic` at 1
  and `Hiro4` at 0 Poser's eyes are 1.05× and 7.4 mm forward (6.9 mm `ztran` plus scaling about the
  eye origin, which sits 9.7 mm behind the eye's centre), its jaw 2.15 mm back. So scale deltas add
  to 1 and apply about the actor origin, and the formulas above hold. Two traps: the 62 mm eyes are
  right (`7_EyeSurface` is a transparent shell in Poser that Blender renders milky), and in Poser
  setting `Hiro4` to 0 zeroed the BODY dial `FBMH4HiroBody` too (shared label). Generator for the
  numbers: `fhmjoints.py` and `objcmp.py` in the session scratchpad, not committed.
- **The pose bake moves the upper jaw and bends the legs differently from Poser.** Same OBJ check:
  1,196 of `upperJaw`'s 4,869 verts trail by up to 11.8 mm (the teeth/gum stretch; Poser moves the
  actor rigidly, linear-blend skinning with the FBX weights only partly moves verts weighted toward
  `head`), and the thigh/foot/hip are off by up to 22/21/15 mm (the groin pinch). Not a driver
  problem. Fixed for the rest pose by the optional posed OBJ (`CLAUDE.md`, "Poser's posed OBJ");
  a jaw driver on top would still move those head-weighted gum vertices only partly.
- **The runtime has to be on disk.** No CR2 chain, no links. The FBX path keeps working without it.
- **Euler order.** Each actor lists its rotation channels in order (`rThigh`: yrot, zrot, xrot).
  That's presumably the Euler order the driver variable needs. Unverified.
- **Parser gap.** `feature/poser-library`'s `core/cr2/cr2_parser.py` parses `valueOpDeltaAdd` but
  not `valueOpTimes`/`valueOpMinus`, and doesn't follow `readScript` itself. `injection_package.py`
  and `poser_paths.py` do resolve `readScript` targets case-insensitively.

## Spike steps

1. **Ground truth.** The owner exports Hiro 4 from Poser, with the unhide script, three ways:
   default pose; `lFoot` `xrot` = −40 (twice the default); `lFoot` `xrot` = 0. For the eye/jaw
   step, a fourth: default pose with the head dial `Realistic` at 1 and `Hiro4` at 0. Ground truth
   comes from Poser, not from our own math.
2. **One pair, pose bake off.** In headless Blender:
   - import with Use Poser Pose as Rest off, and keep `JSMlFtBUp` (scratch-skip the bake);
   - add a driver from the `lFoot` bone, through a hand-built axis map, scaled by −0.0222222 and
     clamped 0–1;
   - rotate the bone to each angle and compare the evaluated mesh against the matching export
     (max/mean error, verts > 1 mm, the same metrics as the unhide comparison).
3. **Pose bake on.** Repeat with the default import, using the frame-0 angle offset. The default-pose
   import should match today's baked result, and the −40 pose should match its export. Also measure
   the baked import against the default-pose export with and without the foot JSMs' contribution:
   if the residual only drops to ~0 with them, the correctives were part of the rest-pose error
   (owner's hypothesis above).
4. **Generalize the axis map** from bone rest matrices for every JSM/JCM driver bone on Hiro 4, and
   check one combined corrective (a JSM × JSM `Times` pair) the same way.
5. **Eye/jaw transforms.** On the default-pose import, drive `lEye`/`rEye` scale and location and
   the jaw locations from the FHM keys with the formulas above, set `FHMH4HiroBase` 0 and
   `FHMH4Realistic` 1, and compare the eye and jaw vertices against the `Realistic` export. This
   also tests the additive-scale inference.
   **Done; go.** See "Eye/jaw spike result".
6. **Write up go/no-go**, with numbers. Only on a go, scope MCM and then the control dials
   (custom properties, CTRL bone drivers) as their own phases.

## Eye/jaw spike result (step 5, 2026-12-05)

Owner's report: moving a head dial in Blender leaves the eyes and jaw where the export put them.
Spike: `eyejaw_spike.py` in the session notes folder (headless, not committed).

**Setup.** `Hiro4_2026-12-05@1249.fbx` (unhidden, Hiro4 at 1) imported with its CR2 and `Hiro4.obj`
as the rest shape, so the rest is exact. Drivers on `lEye`/`rEye` scale and location and
`upperJaw`/`lowerJaw` location, built from every FHM `deltaAdd` into those channels (Hiro 4: six
dials into eye scale/x/y/z, five or six into each jaw's y/z; none into rotations). Each driver is
`SCRIPTED`, its variables `SINGLE_PROP` on the mesh's `Key` datablock
(`key_blocks["FHMH4Realistic"].value`):

- scale: `(1 + Σ δ·v) / (1 + Σ δ·v_export)`, the same on all three axes;
- location: `Σ c·(v − v_export)`, where `c` is the dial's Poser translation delta mapped to Blender
  axes (x, −z, y), times 2.62128 m per Poser unit, then into the bone's rest frame with
  `(armature.matrix_world.to_3x3() @ bone.matrix_local.to_3x3()).inverted()`.

Then `FHMH4HiroBase` 0 and `FHMH4Realistic` 1, against Poser's `Hiro4_Realistic.obj` (Realistic 1,
Hiro4 0), same vertex indices:

| Part | Shape keys only (max / mean) | With drivers | Drivers + rigid upperJaw weights |
|---|---|---|---|
| lEye / rEye (2,099 each) | 23.13 / 14.4 mm | 0.02 / 0.02 mm | 0.02 / 0.02 mm |
| upperJaw (4,869) | 13.96 / 14.0 mm | 13.96 / 1.2 mm (1,223 > 1 mm) | 0.01 / 0.01 mm |
| lowerJaw (5,478) | 13.96 / 14.0 mm | 0.01 / 0.004 mm | 0.01 / 0.004 mm |
| tongue01 (220) | 13.96 / 14.0 mm | 0.01 / 0.004 mm | 0.01 / 0.004 mm |
| head (15,078) | 0.52 / 0.005 mm | unchanged | unchanged |

At the export's own values the drivers are identity: 0.0006 mm from `Hiro4.obj`. That confirms the
additive scale (deltas add to 1) and scaling about the bone head. The bone head is Poser's *current*
actor origin, not the CR2's zero-pose one: the eye heads sit 10 mm from the CR2 origins because
`FHMH4HiroBase` moves them, and that's the point Poser scales about.

Findings for the implementation:

- **Upper jaw needs rigid weights.** 1,372 of the `upperJaw` part's vertices carry some `Head` weight
  in Poser's FBX (e.g. 0.97/0.03), so a translated jaw bone leaves the gums behind (the same weights
  the posed OBJ already works around for the rest shape). Poser moves the actor rigidly; giving
  those vertices full `upperJaw` weight matches it to 0.01 mm and changes nothing at rest. Exact
  membership comes from the posed OBJ's `g` groups; without an OBJ, the largest weight (misses 260
  of 4,869 on Hiro 4, with no false positives). Owner chose to reweight (2026-12-05); the runtime
  base-mesh match (~97 %) was passed over as more machinery for the same gap.
- **Key names aren't the FHM names.** `FHMH4American1`/`2` and `Stylized1`/`2` arrive under their
  labels (`American1`…), so the driver builder needs consolidation's internal-name → final-key map
  (the merge record, or `millennium4_cr2_names()`), not a name lookup.
- **Rest-frame assumption.** Poser's translation is in the parent's frame. Every head-chain rotation
  is 0 in Hiro 4's default pose, so the spike treated that frame as world. A figure exported with
  the head turned would need the parent's export rotation in the conversion.
- **Aiko 4 and Victoria 4, checked by eye** (owner, 2026-12-05, in Blender against Poser): Aiko 4
  with `FHMA4Realistic` and with `FHMA4Stylized` dialed in looked the same as in Poser, and
  Victoria 4 imported without problems. No OBJ comparison, so no numbers. `FHMA4Stylized`'s +6°
  jaw `xrot` isn't driven and didn't show, so the rotation work stays with steps 2-4.
- **Not an eye/jaw problem:** neck, chest, hip and thighs differ from the `Realistic` export by up
  to 16-18 mm even with `FBMH4HiroBody` at 0 (35 mm at 1). Setting `Hiro4` to 0 in Poser changes
  more body dials than the one the FBX names; left for a separate look.

## Head-dial bake (2026-12-05)

Owner's point: a rig rebuilt from this armature (customized, Rigify, CloudRig) loses the drivers.
So the look is locked in before rigging. Spike: `head_dial_bake_spike.py` and
`head-dial-bake-findings.md` in the session notes folder (headless, not committed), on the Hiro 4
import with `FHMH4HiroBase` 0 / `FHMH4Realistic` 1, checked with drivers gone and the pose cleared.

| Method | Look kept | vs Hiro4_Realistic.obj (eyes / jaws) | Other keys |
|---|---|---|---|
| A: Apply All shape keys | no: drivers go invalid; pose cleared, eyes 23.1 mm, jaws 14.0 mm off | 23.1 / 14.0 mm | gone |
| B: delete drivers, Save Armature as Shape Key, set it to 1, Apply to Basis, delete head keys, Apply Pose as Rest | 0.000 mm | 0.020 / 0.010 mm | an expression's eye deltas unscaled (EyeCorneaBulge 0.35 mm off) |
| C: data API (fold keys, move vertices by the driven pose with the skin weights, pose → rest) | 0.001 mm | 0.020 / 0.010 mm | respond exactly |

Traps: with the head keys deleted the drivers go invalid (headless they evaluated at 0, the GUI
kept the last value); **Save as Shape Key** makes its key at 0 and **Apply to Basis** applies the
current value, so B silently did nothing until the key was set to 1.

**Built: C, as `core/head_dial_bake.py`** (owner, 2026-12-05), with two choices the owner made:
every key is flattened into the mesh, not only the head dials, and the figure (mesh and armature)
is copied into a hidden `Poser Pre-Bake` collection first, with a button to copy chosen keys back.
Measured on the same file (`head_dial_bake_verify.py` in the session notes folder), with the user's own jaw and head
rotations set to check they're left alone:

- look after vs before: 0.000 mm on every vertex, posed and unposed; eyes/jaws vs
  `Hiro4_Realistic.obj` unchanged at 0.020 / 0.010 mm;
- rest heads and tails of lEye, rEye, upperJaw, lowerJaw and the tongue chain within 0.0001 mm of
  their driven positions; 0 drivers and 0 shape keys left; the user's rotations kept;
- the pre-bake copy evaluates 0.000 mm from the original and its keys respond identically;
- `EyeCorneaBulge` (dialed 0.5 at the bake) and `MouthLaugh` copied back: +0.5 on either moves the
  mesh exactly as before the bake (0.0000 mm).

One bug found on the way: writing edit bones one at a time double-moved the tongue chain by 14 mm,
because setting a connected bone's head also moves its parent's tail. Every new head and tail is
computed before any is written.

**Widened to Bake Morphs** (owner, 2026-12-06; now `core/morph_bake.py`): any dialed keys on any
mesh, eye/jaw handling only when drivers exist, and a **Keep Undialed Shape Keys** option (default
on) that keeps keys at 0 live, their deltas moved with the eyes and jaw. Head-dial keys are always
baked. Rechecked (`morph_bake_verify.py` in the notes folder): Hiro 4 with drivers, keep on and
off, look kept to 0.0004 mm (float noise), kept `MouthLaugh` and copied-back `EyeCorneaBulge`
respond exactly; Hiro 4 with the drivers deleted first, 0.0000 mm and `FHMH4HiroBase` kept as a
plain key; a plain cube with no armature, including a kept key relative to a baked one, exact.

Bare Victoria 4.2 and Michael 4 (owner saw the bake greyed, 2026-12-06): their CR2 chains carry
every A4/H4 eye/jaw link, but the head channels for those morphs are `EMPTY-Aiko4`,
`EMPTY-Realistic`, … (hidden, 0 deltas; 5 on V4.2, 6 on M4). The unhide script skips `EMPTY-`
slots, so no keys exist, no drivers are built, and there's nothing to move. Injecting the A4/H4
morphs in Poser before export would bring the drivers.

## Open questions for the owner

- Answered by step 5 (2026-12-05): drivers aren't a separate option. They're built whenever the
  M4 pass runs with a CR2, at import or from the re-run button, since the CR2 that pass already
  needs is all they read. They live on `feature/m4-figures`, not `feature/poser-library`: the CR2
  parser was brought over (`CLAUDE.md`, "The CR2 parser").
- Still open, for steps 2-4: keep JCMs/JSMs as driven keys instead of deleting/baking them? That
  reverses two documented decisions for M4 figures only.
