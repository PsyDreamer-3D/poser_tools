# Conforming hair and clothing — scope

**Status: scoped 2026-12-06; first fixes merged 2026-12-07.** Merged: the eye/jaw-driver wipe
(#59), gap 3's tag and skip (#61), conformed clothing posed by the rest-pose bake (#62). Gap 1 is
decided (document, no build). Open: gap 2 needs an owner decision and a test export, gap 3's
per-mesh CR2 waits on the JCM-driver spike, and bone-parented props need a detection rule. Read `../CLAUDE.md` first; `handoff-m4-drivers.md` covers the
eye/jaw drivers and the joint-corrective spike this touches.

## Why this exists

The importer has always brought in figures with conforming hair and clothing: `separate_armatures()`
splits each conforming figure's bones into its own hidden armature, `rename_conforming_vertex_groups()`
strips the `.NNN` suffixes, and `reparent_conforming_meshes()` binds every conforming mesh's
Armature modifier to the figure's main armature. The Millennium 4 work (rest-pose bake, posed OBJ,
CR2 pass, eye/jaw drivers, Bake Morphs) was built and measured on figures exported alone. This
records what that work does with clothes on, the gaps, and the options.

## What already works

- **Use Poser Pose as Rest (PR #62).** The bake deforms every mesh with its own skin clusters,
  but Poser writes each conformed item's skeleton at zero in the take, so on its own it left
  clothing in the zero pose (Aiko 4's socks and shoes behind her legs, toes under the floor). #62
  gives an all-zero skeleton the figure's pose by bone name; on `Aiko4_Clothes.fbx` the socks'
  median distance to the body went from 17.1 to 6.0 mm. This scope first listed the bake as
  working with clothing, from reading the code, before a clothed export showed otherwise.
- **Eye/jaw drivers.** They sit on the main armature's pose bones, and conforming meshes are bound
  to that armature, so a conformed beard or hair follows through its weights.
- **Bake Morphs.** `_bound_meshes()` finds every mesh bound to the figure's armature. Clothing is
  copied into **Poser Pre-Bake** and moved with the eyes and jaw, keeping its own shape keys.
- **Consolidation of clothing morphs.** M4 clothing morphs are visible, split per body part and
  linked to the clothing's own BODY dial of the same name (`H4 Urbane Pants.cr2`: 12 morphs over 28
  part slices, none hidden; Steam Cowboy `Pants.cr2`: 9 over 45). The FBX gives them `.NNN` slices,
  and the generic parent/child pass merges them. No CR2 is needed, and no unhide script.

**Fixed (PR #59): clothing wiped the eye/jaw drivers.** M4 clothing carries `FBM…` names, so it got
the M4 pass. `add_dial_drivers()` cleared the eye and jaw drivers before finding that the mesh has
no head-dial keys. Reproduced headless: 18 → 0 on Hiro 4 with a stand-in pants mesh. It now leaves
them alone. Still open: a conforming item that does carry head-dial keys (hair with `FHM…` fitting
morphs) would rebuild the drivers from its own keys. None of the installed M4 clothing or hair has
any.

## Test data on hand

What there is:

| File | Conforming items | Shared shape-key names with the body |
|---|---|---|
| `Futapen_Sera.blend` | `BodySuit_v3` (bound), `ShortHair` (bone-parented to `Head`) | 3 (`bust_small`, `hip_small`, `waist_size`), all at 0 |
| `AnimeDoll_Clothed.blend` | `Main3` (bound); `Base1`, `Front_ask`, eyes unparented | none with the body |
| `Aiko4_Clothes.fbx` (owner, 2026-12-06) | `Skirt`, `Shirt`, `Cardigan`, `SocksShoes` (conformed), `ClassicBobHair` (prop parented to `Head`) | not yet checked; with #62 the socks fit (gap 1) |
| DAZ runtime (wine) | `H4 Urbane` Pants/Top/Shoes, Steam Cowboy for M4 (6 pieces), `AustinHair` | CR2s only, no exports |

These .blends may have been edited after import, so they show the shapes the data can take, not
what a fresh import gives.

**Needed from the owner, in Poser:** Hiro 4 in the H4 Urbane outfit, default pose, unhide script run,
with `FBMH4HiroBody` at its default and once more at 1. For each: the FBX, an OBJ of the figure
alone, and an OBJ of the figure with clothes. These serve all three gaps.

## Gap 1: the posed OBJ fixes the body only

The posed OBJ replaces the skinned estimate on the one mesh whose vertex count it matches
(`plan_pose_bake()`). Clothing keeps the estimate, which on Hiro 4 was up to 22 mm off at the groin
and 21 mm at the ankles. So the body moves to Poser's shape where the clothes don't, which is
exactly where pants and boots sit. An OBJ exported with the clothes is refused outright ("no skinned
mesh has its N vertices"). The manual already says to export the figure alone and that clothing
keeps the estimate.

Options:

- **A. Split a clothed OBJ across the meshes.** If Poser writes each figure's vertices as a
  contiguous block in FBX order minus loose seam vertices (as it does for the body), the existing
  mapping applies per block. Unknown until the clothed export: the block order, and whether a
  group option (Poser's export dialog may have one naming figures in polygon groups; unverified)
  marks the blocks. Exact where it works, like the body.
- **B. Carry the body's correction onto the clothing.** Bind each clothing mesh to the body with
  Blender's **Surface Deform** at the skinned shape, move the body to the OBJ shape, apply. Native
  prior art and needs no clothed OBJ, but it's an approximation: loose clothing and items far from
  the skin follow the nearest surface.
- **C. Keep documenting it** (today's state).

**Decided (owner, 2026-12-06): C.** Tested on `Aiko4_Clothes.fbx` with #62: the socks and shoes
sit on the feet, with some deformation left in the feet and some skin poking through. The owner
fixes the first in Sculpt Mode and the second with a vertex group of the poking vertices on the
body and a Mask modifier; poke-through is expected with clothing bound to the body's bones, and
masking is the usual Blender answer. Neither justifies an OBJ split (A) or a Surface Deform
transfer (B). The manual's troubleshooting page gives both fixes. Revisit only if a figure's
clothing is off by more than a sculpt pass can fix.

## Gap 2: clothing morphs don't follow the body's dials

The pants have their own `FBMH4HiroBody`, `FBMH4HiroBuilt`, … keys. Nothing links them to the
body's keys, so dialing the body in Blender leaves the clothes where the export put them, and a
Bake Morphs on the body bakes only the body. Two pieces:

- **Follow.** A driver on each conforming mesh's key that reads the body's key of the same name.
  This is the "auto-follow" pattern; Daz Studio has it built in. Unverified: how Poser itself keeps
  a conformed item's dials in step with the figure's (the clothing CR2s link only to their own
  BODY). The `FBMH4HiroBody` = 1 export answers what the FBX carries: if the pants' key comes out at
  1 too, Poser syncs them and Blender should match.
- **Bake together.** Bake Morphs on the figure could also bake the same-named keys on its
  conforming meshes at the same values, so the outfit keeps fitting. It already copies those meshes
  into the pre-bake collection.

Open for the owner: on by default, or opt-in? Followers make dialing the body behave as in Poser.
They also stop the user from dialing a clothing key on its own unless the driver is removed.

## Gap 3: one CR2 per import

**Figure CR2** is one path, applied to every mesh with M4 names. For clothing that's the wrong file:
the M4 pass does nothing useful there (its pieces merge without a CR2, above), and without a CR2 the
clothing gets the "needs the figure's CR2" pending flag and warning too.

- **Done (PR #61):** tag conforming meshes at import (`mesh["poser_conforming"]`, from the meshes
  `reparent_conforming_meshes()` rebinds) and skip the M4 pass and the pending flag for them. The
  same tag is what gaps 1 and 2 need to tell the figure from its clothing.
- **Later, with the JCM-driver spike:** the clothing's own correctives (`H4 Urbane Pants`: 6 JCMs
  and 2 MCMs, driven by `rThigh`/`lThigh` `xrot` and `× FBMH4HiroBody`) need the clothing's CR2.
  Options:
  - a CR2 per mesh, set from the **Shape Key Consolidation** panel on the selected mesh (each mesh
    already keeps `poser_cr2_path`);
  - a `.pz3`, which holds every figure's channels in one file. That was ruled out on 2026-12-06 for
    injected morph packs, where a saved CR2 was enough because there was one figure. Several
    figures is a different case, so it may be worth reopening.

  Decide this when that spike reaches clothing, not before.

## Bone-parented props (hair props, held items)

Poser exports a prop parented to a body part (`ClassicBobHair` on `Head` in `Aiko4_Clothes.fbx`) as
a mesh Model under that limb, offset back to the world origin (`Lcl Translation` 0, −171.4, 4.2
cm). Blender's own FBX importer places it right; this import leaves it bone-parented and it lands
67 m below the floor (z −67.8 m), probably from the 0.01 `transform_apply`, unconfirmed. The
owner's manual fix: clear the bone parent, parent to the armature as Object, then follow the bone.

**Owner's decision (2026-12-06): how it follows depends on the prop.**
- **Hair props:** a vertex group named after the bone, all vertices at 1.0, plus an Armature
  modifier, the same as conformed clothing. It then renames with the bone (Rig Naming), counts as
  a bound mesh for Bake Morphs, and follows a generated rig's `DEF-` bones the same way.
- **Props meant to be held or moved** (a sword in a hand): an Armature or Child Of constraint on
  the bone, so the prop stays a rigid object the animator can re-target or let go of.

Open: how the import tells the two apart. The FBX only says "mesh under a limb". Candidates: the
parent bone (`Head`/`Neck` → hair-like, a hand → held), the prop's name, or always the constraint
with a button that converts to the vertex-group binding. Decide before building.

## Order

1. ~~Gap 3's tag and skip~~ (PR #61, merged 2026-12-07). The rest-pose fix for conformed
   skeletons is PR #62, merged the same day.
2. A clothed export with a body dial turned up, to answer gap 2's sync question (gap 1 is decided:
   document it).
3. Gap 2 (follow + bake together).
4. Gap 3's clothing CR2, with the JCM-driver spike.
