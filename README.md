# Poser Tools Blender Add-on

A collection of tools to make working with rigged figures exported from Poser as FBX files easier in Blender.

---

## Requirements

- Blender 5.2.0 or later
- Licensed under [GPL-3.0-or-later](https://spdx.org/licenses/GPL-3.0-or-later.html)

---

## Installation

To install and get updates inside Blender, add `https://psydreamer-3d.github.io/extensions/index.json` as a remote repository (**Preferences → Get Extensions → Repositories → + → Add Remote Repository**) and turn on **Check for Updates on Startup**. That's the [PsyDreamer-3D extensions repository](https://github.com/PsyDreamer-3D/extensions): it lists the other PsyDreamer-3D add-ons too, and each new Poser Tools release shows up as an update within a day. If you added the older `https://github.com/PsyDreamer-3D/poser_tools/releases/latest/download/index.json`, remove it, or Poser Tools is listed twice.

1. Download the latest release `.zip` from the Releases page.
2. In Blender, go to **Edit → Preferences → Add-ons**.
3. Click **Install from Disk…** and select the downloaded `.zip`.
4. Enable the **Poser Tools** add-on from the list.

Alternatively, drag-and-drop the `.zip` directly into the Blender window.

---

## How to Use

All tools are found in the **3D Viewport sidebar** (press `N` to open it) under the **Poser** tab, in four panels: **Import**, **Shape Keys**, **Rig Naming** and **Textures**. A button that needs an armature or a mesh selected is greyed out until you select one, and the panel says which.

The recommended workflow, in order:

### 1. Import Poser FBX

Click **Import Poser FBX** (or use **File → Import → Poser FBX (.fbx)**) and select your `.fbx` file. The importer is based on Blender's legacy FBX import implementation and applies a series of Poser-specific corrections automatically:

- Fixes the `Face_Camera` camera-target bone that Poser generates
- Centers the neck bone on the X axis
- Aligns terminal bones (fingertips, toe tips, thumbs) to their parent chain
- Recalculates bone rolls toward Global +Z
- Removes loose (seam) vertices left over from Poser's geometry
- Removes unused material slots and restores Poser's original body-part material order
- Detects conforming figures (hair, clothing) and separates them into their own armatures, with their meshes re-parented to the main armature
- **Consolidates shape keys** — merges Poser's parent/child morph pairs into single usable sliders and removes joint-corrective (JCM) morphs. What it merged is recorded on the mesh, and a full log is written to a **Poser Shapekey Report** text block.

Two shape-key options in the import dialog:

- **Consolidate Shape Keys** *(on by default)* — untick to import the raw shape keys and run the consolidation later by hand.
- **Legacy Daz3D Figure** *(Auto-Detect)* — Millennium 3 / 4 figures (Michael 4, Victoria 4, Aiko 3, …) name their morphs with a `p`/`PBM` prefix instead of Blender's numeric suffix. The importer works that out from the imported shape-key names, so you normally leave this alone. Choose **Force On** or **Force Off** only if detection guesses wrong; the decision is logged in the **Poser Shapekey Report**.

### 2. Shape Keys *(only if needed)*

Consolidation already ran on import. Open the **Shape Keys** panel (closed by default) and click **Consolidate Shape Keys** to **re-run** it, or to consolidate a mesh imported some other way. The same **Legacy Daz3D Figure** dropdown applies (Auto-Detect by default).

### 3. Rig Naming → Bones

With the armature selected as the active object, click **Add .L/.R Suffixes**.

This converts Poser's `Left_`/`Right_` prefixes (`Left_Upper_Lip` → `Upper_Lip.L`) and its internal `lBone`/`rBone` names (`lShldr` → `Shldr.L`, `leftEye` → `Eye.L`) to Blender's `.L`/`.R` suffix convention, which is required for mirroring and compatibility with Rigify and CloudRig. Renaming the bones also renames the matching vertex groups on meshes the armature deforms.

To batch-add a prefix to every bone in the active armature *(optional)*, enter it in the text field (default: `DEF-`) and click **Add Prefix**. Root bones and names that already start with the prefix are skipped.

### 4. Rig Naming → Vertex Groups

With a mesh selected as the active object, click **Add .L/.R Suffixes**.

Applies exactly the same renaming to the active mesh's vertex groups. You only need it for a mesh the armature doesn't deform; for one it does, renaming the bones already did this.

To batch-add a prefix to every vertex group on the active mesh *(optional)*, enter it and click **Add Prefix**.

### 5. Textures → Convert UVs to UDIM *(optional, for texture painting)*

Older figures such as Victoria 3, Michael 3 and Aiko 3 give every texture map its own 0–1 UV square, so the head, body and limb maps overlap and you can't paint across the seams between them. With the figure mesh selected, click **Convert UVs to UDIM** in the **Textures** panel:

- Each texture map gets its own UDIM tile, starting with the head on 1001 and the rest in material slot order, on a **new** UV map called `UDIM`. The original UV map, vertices and shape keys aren't touched.
- Every texture (color, transparency, bump, …) is copied out as a UDIM image set, e.g. `aiko3_base_color.1001.png`, `aiko3_base_color.1002.png`, into `textures_udim/` next to your `.blend` (save the file first, or pick an absolute folder). **Texture Format** defaults to **PNG**, which is lossless and safe to paint on (a JPEG loses detail every time it's saved); **JPEG** and **TIFF** are there too, and **Same as Source** copies each file unchanged.
- The materials are pointed at the new tiled images. They aren't merged, so lashes and eyes keep their own settings.

Figures whose UVs already use a UDIM layout with separate textures (LaFemme, for example) are detected and left alone; this version doesn't convert their textures yet.

**Dry Run** is on by default: the first click only writes the plan to a **Poser UDIM Report** text block. Check it, then run again with **Dry Run** unticked. Ctrl+Z undoes the UV and material changes, but not the exported image files.

Fix textures before converting if you can (Poser's cornea transparency maps, for example, usually need inverting). Afterwards, change a texture by editing its exported tile file (e.g. `aiko3_alpha.1005.png`) and choosing **Image → Reload** in Blender. Running the conversion again on a figure that's already converted, even partly, is refused.

---

## Features

- **Custom FBX importer** with Poser-specific post-import corrections baked in
- **Conforming figure separation** — hair and clothing figures are split into their own armatures automatically, with meshes re-parented to the main figure's armature
- **Shapekey consolidation** — merges Poser's split parent/child morphs into single shapekeys; supports both standard Poser figures and legacy Daz3D Millennium 3/4 figures, detected automatically
- **Bone renaming** — converts Poser naming conventions to Blender's `.L`/`.R` symmetry standard
- **Weight group renaming** — keeps vertex groups in sync with renamed bones
- **Batch prefixing** — add a prefix (e.g. `DEF-`) to all bones or vertex groups in one click
- **UDIM conversion** — moves each texture map of an older figure onto its own UDIM tile and exports the textures as UDIM sets, so you can paint across the seams

---

## Notes

This add-on is still in active development — use at your own risk.
