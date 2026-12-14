---
title: Textures (UDIM)
nav_order: 7
---

# Textures: Convert UVs to UDIM

Older figures such as Victoria 3, Michael 3 and Aiko 3 give every texture map its own 0–1 UV square.
The head, body and limb maps all overlap in UV space, so in Texture Paint a brush stroke can't cross
from the face to the neck. **Convert UVs to UDIM** puts each map on its own UDIM tile, so one tiled
image covers the whole figure.

![Aiko 3's UVs after conversion, one texture map per UDIM tile: head on 1001, body on 1002, limbs on 1003 and 1004, eyes and the rest after](assets/udim-uv-editor.png)

## Converting

1. Save the `.blend` first. The textures are written to `textures_udim/` next to it.
2. Select the figure mesh, in Object Mode.
3. In the **Textures** panel, click **Convert UVs to UDIM**.
4. With **Dry Run** on (the default), nothing changes: a **Poser UDIM Report** text block shows the
   plan, which texture goes on which tile, and any problems. Read it in a Text Editor.
5. Click again with **Dry Run** off to convert.

![The Convert UVs to UDIM options dialog with Dry Run ticked, the UDIM UV map name, Start Tile 1001, Export Textures, the output folder and Texture Format PNG](assets/udim-dialog.png)

What you get:

- a **new** UV map called `UDIM`, with the head on tile 1001 and the other maps after it in material
  slot order. The original UV map, the vertices and the shape keys aren't touched;
- every texture (color, transparency, bump, …) exported as a UDIM image set, for example
  `aiko3_base_color.1001.png`, `aiko3_base_color.1002.png`;
- the materials pointed at the new tiled images. Materials aren't merged, so lashes and eyes keep
  their own settings.

Textures inside node groups count too, including a group shared by many materials. Only textures that
actually reach the material's output are used: a second Material Output that isn't active, or a group
output the material doesn't use, is ignored. Any UV map a converted texture reads, through a **UV Map**
node or an **Attribute** node, is switched to the `UDIM` map, and the report lists what each one read
before.

<kbd>Ctrl</kbd>+<kbd>Z</kbd> undoes the UV and material changes, but the exported files stay on disk.

## Options

| Option | Default | What it does |
|---|---|---|
| Dry Run | On | Only writes the plan to the report. |
| Source UV Map | active map | UV map to read from. |
| UDIM UV Map | `UDIM` | Name of the new UV map. |
| Overwrite Existing | Off | Reuse that UV map if it already exists. |
| Start Tile | 1001 | Tile for the head; the rest follow. |
| Ignore Out-of-Bounds UVs | Off | Convert even if some UVs fall outside 0–1 (they spill into the next tile). |
| Export Textures | On | Export the textures and rewire the materials. Off moves the UVs only. |
| Output Folder | `//textures_udim/` | Where the tiles are written (`//` is the `.blend`'s folder). |
| Texture Format | PNG | PNG is lossless and safe to paint on. JPEG loses detail on every save. TIFF is also available; **Same as Source** copies each file unchanged. |
| File Prefix | object name | Start of each texture file name. |
| Make Active for Render | On | Makes the `UDIM` map the one that renders. |

## Before and after

- **Convert soon after import,** before you build your own shaders, node groups or Ucupaint layers.
  A freshly imported figure's materials are simple, so the conversion knows exactly what to change,
  and anything you build afterwards uses the `UDIM` map and tiled images from the start. A figure
  you've already shaded can still be converted, but it may be refused until a few things are fixed
  (see [When it refuses](#when-it-refuses)).
- **Fix textures first if you can.** Poser's cornea transparency maps, for example, usually need
  inverting.
- **Editing a texture afterwards:** edit its tile file (e.g. `aiko3_alpha.1005.png`), then choose
  **Image → Reload** in Blender.
- **Painting:** in Texture Paint, a stroke can now cross from the head onto the body.

![A Texture Paint stroke on Aiko 3 running from the cheek down onto the neck, across the seam between the head and body texture maps](assets/udim-paint-across-seam.png)

## Painting a new layer

To paint on a layer of your own (makeup, a tattoo, dirt) rather than on the converted textures, you
need a new tiled image, and it has to have a tile for every part you'll paint. A new tiled image in
Blender starts with **one tile, 1001**, which on a converted figure is only the head. Anywhere else
the layer shows nothing, and a paint stroke stops at the edge of the head. On Aiko 3 the neck and
torso are on 1002, so a layer with only 1001 covers the face and stops at the neck seam.

The **Tiles** list in the **Poser UDIM Report** gives the tiles your figure uses (1001 to 1008 on
Aiko 3). To make a layer that covers them all:

1. In the Image Editor, **Image → New…**, tick **Tiled**, and give it a name. For a layer that goes
   over the skin, set the color's alpha to 0 so it starts transparent.
2. In the sidebar (**N**), **Image** tab → **UDIM Tiles** → **+** (**Add Tile**). Set **Number**
   to 1002 and **Count** to the rest of the figure's tiles (7 for 1002 to 1008 on Aiko 3), leave
   **Fill** on, and use the same transparent color. Tiles can have different sizes, so you can match
   each one to the texture on that tile.
3. Wire the image into each material you'll paint, with the `UDIM` UV map, for example mixed over
   the base color by the image's alpha.
4. Save it with **Image → Save As**, keeping `<UDIM>` in the file name so every tile is written.
   Until then it isn't on disk, and unless you pack it into the `.blend`, it's lost when you close
   the file.

To add tiles to an image you've already made, select it in the Image Editor and use **+** in the
same **UDIM Tiles** panel; **Fill Tile** fills the selected tile.

## When it refuses

The report says why. The common cases:

- **The figure already uses UDIM** (LaFemme, for example). Its UVs are already laid out on separate
  tiles, and converting again would scramble them. This version leaves such figures alone.
- **It's already been converted**, even partly. Running it twice would shift the tiles again.
- **UVs outside 0–1** that aren't a UDIM layout. Turn on **Ignore Out-of-Bounds UVs** if you're sure.
- **Two materials on one tile use different files** for the same kind of texture.
- **A material is painted with Ucupaint.** Ucupaint manages its own nodes, so this add-on doesn't
  change them. Bake those materials, switch them to a plain shader output, or use Ucupaint's own UDIM
  tools.
- **A node group is shared with a material that isn't being converted**, such as a tongue on its own
  object using the head's group. Converting would retexture the tongue with UVs that weren't moved. In
  that material, click the number next to the group's name to give it its own copy, then convert.

If anything fails during a real conversion, the `.blend` is left as it was. Files already exported
stay on disk, and the report lists them.
