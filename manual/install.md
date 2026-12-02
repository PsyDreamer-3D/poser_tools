---
title: Install & updates
nav_order: 2
---

# Install & updates

Poser Tools is published through the PsyDreamer-3D extensions repository. Add that repository to
Blender once, and Blender installs the add-on and keeps it up to date for you. The same repository
also lists the other PsyDreamer-3D add-ons.

You need Blender 5.2 or later.

## Set up automatic updates

1. **Allow Blender online.** Open **Edit → Preferences → System → Network** and turn on **Allow
   Online Access**. Blender doesn't contact any extension repository without it.
2. **Add the repository.** Go to **Edit → Preferences → Get Extensions**, open the **Repositories**
   menu at the top right, click **+** and choose **Add Remote Repository**.
3. **Enter the address** and turn on **Check for Updates on Startup**:

   ```
   https://psydreamer-3d.github.io/extensions/index.json
   ```

4. **Install Poser Tools.** Back in **Get Extensions**, search for **Poser Tools** and click
   **Install**. Blender shows that the add-on needs file access: it reads the FBX and its textures,
   and the UDIM conversion writes texture files.

That's it. Each time Blender starts, it checks the repository, and when a new version is out, a
notification appears in the status bar.

## Installing an update

When the status bar says updates are available, open **Edit → Preferences → Get Extensions**.
Poser Tools has an **Update** button. **Update All** installs every waiting update at once.

New releases reach the repository within a day of being published.

To check right away instead of waiting for the next start, use **Refresh Remote** in the menu at the
top right of **Get Extensions**. Do the same if you've left **Check for Updates on Startup** off.

## Already installed from a .zip?

A copy installed with **Install from Disk** (or by dragging a `.zip` onto Blender) never gets
updates: Blender puts it in a local repository with nothing to check against. To switch, remove that
copy in **Get Extensions**, then follow the steps above. Your settings for the add-on's panels are
stored in your `.blend` files, so they aren't lost.

If you added the older repository address
`https://github.com/PsyDreamer-3D/poser_tools/releases/latest/download/index.json`, remove it from the
**Repositories** menu (**−**), or Poser Tools is listed twice.

## Installing without a repository

Download the `.zip` from the
[latest release](https://github.com/PsyDreamer-3D/poser_tools/releases/latest) and drag it onto the
Blender window, or use **Install from Disk…** in the menu at the top right of **Get Extensions**.
This works offline, but you'll have to repeat it for every new version.
