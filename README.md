# Poser Tools Blender Add-on

A Blender add-on for rigged figures exported from Poser as FBX. It imports the figure with Poser's
quirks fixed, merges Poser's split morphs into usable shape keys, renames the rig to Blender's
`.L`/`.R` convention for mirroring, Rigify and CloudRig, and can move older figures' overlapping
textures onto UDIM tiles so you can paint across the seams.

**User manual: <https://psydreamer-3d.github.io/poser_tools/>**

---

## Requirements

- Blender 5.2.0 or later (stay on 1.0.1 for older Blender versions)
- Licensed under [GPL-3.0-or-later](https://spdx.org/licenses/GPL-3.0-or-later.html)

---

## Installation

Add `https://psydreamer-3d.github.io/extensions/index.json` as a remote repository in Blender
(**Preferences → Get Extensions → Repositories → + → Add Remote Repository**), turn on **Check for
Updates on Startup**, then install **Poser Tools** from **Get Extensions**. That's the
[PsyDreamer-3D extensions repository](https://github.com/PsyDreamer-3D/extensions): it lists the
other PsyDreamer-3D add-ons too, and each new Poser Tools release shows up as an update within a
day. If you added the older `https://github.com/PsyDreamer-3D/poser_tools/releases/latest/download/index.json`,
remove it, or Poser Tools is listed twice.

Or download the `.zip` from the [latest release](https://github.com/PsyDreamer-3D/poser_tools/releases/latest)
and drag it onto the Blender window. The manual's [Install & updates](https://psydreamer-3d.github.io/poser_tools/install.html)
page walks through setting up automatic updates step by step.

---

## Quick start

Everything is in the 3D Viewport sidebar (`N`) under the **Poser** tab.

1. **Import → Import Poser FBX** (or **File → Import → Poser FBX (.fbx)**) and pick your `.fbx`.
   Shape keys are consolidated during import.
2. Select the armature: **Rig Naming → Bones → Add .L/.R Suffixes**.
3. Optional: **Add Prefix** (e.g. `DEF-`) in the same panel.
4. Optional, for Victoria 3 / Michael 3 / Aiko 3 style textures: select the mesh and use
   **Textures → Convert UVs to UDIM** (a dry run first).

The [manual](https://psydreamer-3d.github.io/poser_tools/) covers every option.

Exporting a Victoria 4, Michael 4, Aiko 4 or Hiro 4 figure? If you don't need its morphs in Blender,
tick **Bake all morphs** in Poser's FBX export options. If you do need them, run
[`poser_scripts/unhide_morphs_for_fbx.py`](poser_scripts/unhide_morphs_for_fbx.py) in Poser first, otherwise
most of the figure's morphs will be left out of the FBX. Then, in Blender set **Figure CR2** in the **Import** panel to the
figure's `.cr2` before importing. For any figure with joint-corrective morphs (LaFemme, Aiko 3, …),
setting **Figure CR2** makes those JCMs follow the joints as in Poser, and on Aiko 3 and Hiro 3 it
makes the head morphs move the eyes. For a figure imported in Poser's pose (Millennium 4 figures,
by default), an OBJ exported from Poser beside the FBX, under the same name, makes the rest shape
match Poser exactly. The manual's
[Import](https://psydreamer-3d.github.io/poser_tools/import.html) page has the steps. Before rigging
a figure imported with its CR2, **Shape Key Consolidation → Bake Morphs** locks its dialed morphs
into the mesh and the eye and jaw bones, since a new rig drops the drivers that move them
([Shape keys](https://psydreamer-3d.github.io/poser_tools/shape-keys.html#baking-morphs-into-the-mesh)).

---

## Tested figures

Aiko 3, Hiro 3, Victoria 4, Michael 4, Aiko 4, Hiro 4, LaFemme (including the AnimeGirl and
AnimeBoy morphs), DawnSE, Dusk, NearMe, and the legacy Poser 4 figures The Dork and Posette. Other Poser figures should work too; if one doesn't, please
[open an issue](https://github.com/PsyDreamer-3D/poser_tools/issues) with the figure, your Poser and Blender versions, and the add-on's report text block if there is one.

---

## Development

The user manual's source is in `manual/` (Jekyll, deployed by `.github/workflows/docs.yml` when a
release is tagged, so the site matches the latest release).
`CLAUDE.md` holds the design rules and the manual test checklist (the reasoning behind them is in
the maintainer's developer docs); `tests/` runs with
`python -m pytest tests/`. Changes are listed in [CHANGELOG.md](CHANGELOG.md).
