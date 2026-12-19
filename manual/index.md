---
title: Home
layout: home
nav_order: 1
---

# Poser Tools

A Blender add-on for figures exported from Poser as FBX. It imports the figure with Poser's quirks
fixed, merges Poser's split morphs into usable shape keys, renames the rig to Blender's left/right
convention, and can move older figures' overlapping textures onto UDIM tiles so you can paint across
the seams.

![Aiko 3 in the 3D Viewport after Import Poser FBX, with her armature, and the sidebar open on the Poser tab: the Import, Shape Key Consolidation, Rig Naming and Textures panels](assets/sidebar-overview.png)

## What it does

- **[Import]({% link import.md %})** a Poser FBX with the armature, materials and mesh cleaned
  up: camera-target bone fixed, neck centered, bone rolls recalculated, seam vertices removed, Poser's
  material order restored, and conforming hair and clothing split into their own armatures.
  Millennium 4 figures come in the pose Poser shows, and with an OBJ exported from Poser beside the
  FBX, their shape matches Poser exactly.
- **[Shape keys]({% link shape-keys.md %})**: Poser's split morphs become one slider each. Given
  the figure's CR2, joint-corrective morphs (JCMs) follow the joints as in Poser; without it they're
  folded into the mesh. On Millennium 4 figures, the CR2 also puts head morphs back together, and
  turning one moves the eyes and jaw as in Poser; on Aiko 3 and Hiro 3, it moves the eyes. This runs during import.
- **[Rig naming]({% link rig-naming.md %})**: `Left_Shoulder` becomes `Shoulder.L`, so mirroring,
  Rigify and CloudRig work, with an optional prefix such as `DEF-`.
- **[Textures]({% link textures.md %})**: for figures like Victoria 3, Michael 3 and Aiko 3, each
  texture map goes on its own UDIM tile, and the textures are exported as UDIM image sets.

## Requirements

- Blender 5.2 or later. Version 1.0.1 still runs on older Blender, but has fewer features.
- A figure exported from Poser as FBX.

## Install

Add the PsyDreamer-3D extensions repository to Blender
(`https://psydreamer-3d.github.io/extensions/index.json`) and install **Poser Tools** from **Get
Extensions**; Blender then keeps it up to date. [Install & updates]({% link install.md %}) has the
step-by-step, and how to switch over from a `.zip` install.

## Where to find it

Everything is in the 3D Viewport sidebar (press <kbd>N</kbd>) under the **Poser** tab, in four
panels: **Import**, **Shape Key Consolidation**, **Rig Naming** and **Textures**. The importer is
also under **File → Import → Poser FBX (.fbx)**.

New to it? Start with the [quick start]({% link quick-start.md %}).

## Tested figures

Aiko 3, Hiro 3, Victoria 4, Michael 4, Aiko 4, Hiro 4, LaFemme (including the AnimeGirl and
AnimeBoy morphs), DawnSE, Dusk, NearMe, and the legacy Poser 4 figures The Dork and Posette. Other Poser figures should work too. If one doesn't, please
[open an issue](https://github.com/PsyDreamer-3D/poser_tools/issues); the
[troubleshooting page]({% link troubleshooting.md %}) says what to include.

## What's new

See the [changelog](https://github.com/PsyDreamer-3D/poser_tools/blob/main/CHANGELOG.md).
