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

![Aiko 3 in the 3D Viewport after Import Poser FBX, with the sidebar open on the Poser tab: the Import, Shape Key Consolidation, Rig Naming and Textures panels](assets/sidebar-overview.png)

## What it does

- **[Import]({% link import.md %})** a Poser FBX with the armature, materials and mesh cleaned up:
  camera-target bone fixed, neck centered, bone rolls recalculated, seam vertices removed, Poser's
  material order restored, and conforming hair and clothing split into their own armatures.
- **[Shape keys]({% link shape-keys.md %})**: Poser's split morphs become one slider each, and
  joint-corrective morphs that can't work in Blender are removed. This runs during import.
- **[Rig naming]({% link rig-naming.md %})**: `Left_Shoulder` becomes `Shoulder.L`, so mirroring,
  Rigify and CloudRig work, with an optional prefix such as `DEF-`.
- **[Textures]({% link textures.md %})**: for figures like Victoria 3, Michael 3 and Aiko 3, each
  texture map goes on its own UDIM tile, and the textures are exported as UDIM image sets.

## Requirements

- Blender 5.2 or later. Version 1.0.1 still runs on older Blender, but has fewer features.
- A figure exported from Poser as FBX.

## Install

The easiest way is the PsyDreamer-3D extensions repository, which also keeps the add-on updated:

1. In Blender, open **Edit → Preferences → Get Extensions**.
2. Open **Repositories** (the dropdown at the top right), click **+** and choose **Add Remote
   Repository**.
3. Enter `https://psydreamer-3d.github.io/extensions/index.json` and turn on **Check for Updates on
   Startup**.
4. Search for **Poser Tools** under **Get Extensions** and click **Install**.

To install by hand instead, download the `.zip` from the
[latest release](https://github.com/PsyDreamer-3D/poser_tools/releases/latest), then drag it onto
the Blender window, or use **Edit → Preferences → Get Extensions → Install from Disk…**.

If you added the older `https://github.com/PsyDreamer-3D/poser_tools/releases/latest/download/index.json`
repository, remove it, or Poser Tools is listed twice.

When you install it, Blender says the add-on needs file access: it reads the FBX and its textures, and
the UDIM conversion writes texture files.

## Where to find it

Everything is in the 3D Viewport sidebar (press <kbd>N</kbd>) under the **Poser** tab, in four
panels: **Import**, **Shape Key Consolidation**, **Rig Naming** and **Textures**. The importer is
also under **File → Import → Poser FBX (.fbx)**.

New to it? Start with the [quick start]({% link quick-start.md %}).

## Tested figures

Aiko 3, Hiro 3 and LaFemme (including the AnimeGirl and AnimeBoy morphs). Other Poser figures should
work too. If one doesn't, please
[open an issue](https://github.com/PsyDreamer-3D/poser_tools/issues); the
[troubleshooting page]({% link troubleshooting.md %}) says what to include.

## What's new

See the [changelog](https://github.com/PsyDreamer-3D/poser_tools/blob/main/CHANGELOG.md).
