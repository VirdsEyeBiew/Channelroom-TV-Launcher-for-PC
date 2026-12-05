# Channelroom

Channelroom is a Windows launcher for your PC hooked up to a TV. Pin the sites and apps you use most, grab a controller, and open them from the couch. You can save a movie for Friday night or jump back to the episode you stopped halfway through.

![Channelroom home screen with the library and favorites](docs/images/image.png)

## Features

- **Built-in ad blocking.** Channelroom filters requests to known ad domains when you browse websites inside the launcher.
- **One searchable library.** Find streaming sites, desktop apps, favorites, and recent playback from the home screen.
- **Continue Watching.** Pick up where you left off on supported players, with room for up to 12 recent movies or episodes.
- **Other Providers.** Playback not working on a website? Use **Other ways to watch** and choose a different provider to stream that media from, and the app will automatically input your current video in your chosen provider's search bar.
- **My Lists.** Save movies and shows across providers, organize them into named lists, and search for a title later.
- **Couch controls.** Browse with a controller, keyboard, or mouse. Choose your own wallpaper and set when the screensaver starts.

## Getting started

Channelroom runs on 64-bit Windows 10 (version 2004 or later) and Windows 11. The 1.1.6 installer is about 353 MiB. The bundled app files take about 931 MiB before browser data, artwork, and any WebView2 installation. Python and Qt are included.

[Download the latest Windows installer](https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC/releases/latest/download/Channelroom-Setup-x64.exe)

Download **Channelroom-Setup-x64.exe** from the Windows release, run it, and choose an installation folder. Setup offers separate checkboxes for a desktop shortcut and starting Channelroom when you sign in to Windows. Automatic startup is off on a fresh install. Change it later under **Settings → Behavior → Start Channelroom on Windows Startup**. It includes the launcher runtime and downloads Microsoft Edge WebView2 if your PC needs it. To uninstall, open **Settings → Apps** in Windows and select **Channelroom**. Uninstalling also deletes your Channelroom lists, playback history, settings, and browser profile for this Windows account. Export or back up anything you want to keep first.

## Finding something to watch

- **Library** holds your streaming sites and desktop apps. Use **Add website** for a link of your own, or open **Settings → Add App** for an installed program. Start typing on the home screen to search the library, favorites, and Continue Watching.
- **Favorites** keeps your go-to providers together. Click the small star in the corner of a tile to pin it. Click again to unpin it. The stars beside a provider’s name come from FMHY.
- **My Lists** is for individual movies and shows. Open a title on a website, choose **Add to List**, and pick a list. Choose the same list again to remove the title. Search across lists, or search and sort titles inside one list. Lists autosave every 10 minutes. Use export and import to move a copy between PCs.
- **Continue Watching** keeps up to 12 recent playback entries on this PC. Pick one to return to the saved spot, or right-click to remove it. Some players share more information than others, so artwork, timestamps, and resume behavior can vary by site.

## If a provider goes offline

Choose **Other ways to watch** from the website toolbar, or right-click a title in My Lists or Continue Watching. Search the picker for a provider you already use. It uses the launcher’s provider catalog and FMHY star ranking. Turn on **Favorites first** to bring your pinned sites to the top.

Choose **Open website** and Channelroom tries to fill the new site's search box with the title you were watching. For example, if you switch providers while watching *Backrooms*, look for *Backrooms* in the destination’s search field. Pick the matching movie or episode there. If you already know its exact page, use **Paste a title link** to save it. Resume works when the replacement player reports a compatible duration.

![Filtering the provider picker for Backrooms](docs/images/provider-search-1.1.6.gif)

## Controls

**Home screen**  
Use the arrow keys or controller D-pad to move. Press **Space** or **A** on the controller to open the selected item.

**Controller layout**

| To do this | Default controller input |
| --- | --- |
| Move the highlight / move the pointer / scroll | D-pad / left stick / right stick. Hold D-pad Up or Down to move faster |
| Select / go back | Tap A / B |
| Open a tile’s context menu | X or hold A |
| Open a dropdown and choose an option | A to open, D-pad to move, A to confirm or B to cancel |
| Toggle Settings / switch to the website toolbar | Menu (Start) / View |
| Lower or raise the volume | LB / RB. Hold to keep adjusting |
| Page up or down while browsing | LT / RT |
| Seek in supported players | LT or RT for 10 seconds back or forward. Hold to keep seeking |
| Toggle fullscreen during playback | X |
| Toggle mute / captions in supported players | Click left stick / click right stick |
| Open the on-screen keyboard | Y |

The table uses Xbox button names. The launcher shows shortcut icons for the active input device. If you switch from D-pad navigation to the pointer, the cursor starts at the highlighted control. Optional cursor snapping is under **Settings → Behavior**.

![Controller layout editor with the gamepad diagram and button assignments](docs/images/controller-layout.png)

Open **Settings → Controller layout** to change buttons or adjust cursor speed. Apply starts a 15-second trial. Choose **Keep layout** to save it, or wait to get your previous layout back. To recover at any time while using Channelroom, hold the physical **View + Menu** buttons (Back + Start) for three seconds. That restores the default controller bindings and cursor speed. Keyboard shortcuts have their own **Keyboard layout** page.

**Typing from the couch**

Select a search field with the gamepad to bring up the keyboard. Use the D-pad to highlight a key and A to type it. X deletes a character, Start presses Enter, and LB/RB move the caret. LT shifts, RT inserts a space, and L3 toggles Caps. Use **Clear** to empty the field, **Move** to reposition the keyboard, or **Size** to cycle through three sizes. B or Y closes it.

![Moving the highlight between keys on the on-screen keyboard](docs/images/keyboard-navigation.gif)

**Browsing a website**  
Select the Home icon to return to the launcher. My Lists opens a dropdown over the current page. Choose **Go to My Lists** to manage everything, then **Back** to return to the page you were watching.

**Video playback**  
These shortcuts work in supported players.

| Key | Action |
| --- | --- |
| Space | Play or pause |
| F | Enter fullscreen |
| Esc | Leave fullscreen |
| M | Mute or unmute |
| C | Toggle captions when available |

Move the pointer to the top edge during fullscreen playback to reach the launcher toolbar. Settings opens along the side. Under Behavior, **Sound Effects** controls the launcher’s navigation and selection sounds. From there you can change the wallpaper, adjust the screensaver, or turn off automatic cover downloads.

## Settings and backups

Press **Win + R**, enter `%APPDATA%\Channelroom`, and press **Enter** to open your profile. Close Channelroom before copying this folder to back up your settings and library. Open **Settings → Configuration file** to edit `channelroom.ini`. It includes cursor snapping, D-pad acceleration, favorites sizing, and backdrop timing. Restart Channelroom to apply all changes.

## Updates

With automatic checks enabled, Channelroom checks GitHub at launch and every 24 hours while it stays open. Use **Settings → Check for updates** for a manual check. An in-place upgrade keeps your profile. Setup asks before closing Channelroom and its background processes, so finish watching before you confirm.

If you already downloaded a newer installer, drop the EXE onto the home screen (requires Channelroom 1.1.5 or later). Channelroom verifies it against the official GitHub release checksum before offering to install it. On older versions, run the installer directly.

**Find installers in Downloads** checks the top level of your Windows Downloads folder for Channelroom setup filenames. File matching and checksum verification happen on your PC. You can turn discovery off under **Settings → Behavior**.

## If something goes wrong

For a playback issue, include the provider, whether you were windowed or fullscreen, and what you pressed just before it happened. For a startup problem, the launcher log is at `%LOCALAPPDATA%\Channelroom\launcher.log`. For an installation problem, include the setup error and your Windows version. Check logs for private URLs or account details before posting. [Open a Channelroom issue](https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC/issues/new)

Channelroom builds on [TVLauncher](https://github.com/Darkvinx88/TvLauncher). Provider listings draw on [FMHY](https://fmhy.net/).

## Bringing your desktop apps into the library

Open **Settings → Scan Programs** to look for installed apps, or use **Add App** to pick one yourself. **Manage Categories** lets you group them and choose a name, color, and icon for each group. For cover art, enter your own SteamGridDB API key in Settings. You can download covers manually or turn on automatic downloads.

## Wallpapers

Choose a still image under **Set Background**. For moving scenery, open **Video Wallpaper** and choose a quality and rotation interval. The Projectivy Overflight catalog streams over the internet, so a local wallpaper is a good choice for an offline setup.

The original TVLauncher code is distributed under the MIT license. The upstream copyright and license are included in the installation.

The Azure Aura pointer is adapted from the cursor set by Cursors-4U.com and distributed under CC BY-NC 4.0. The installer includes the original attribution and license. [Cursor license](https://creativecommons.org/licenses/by-nc/4.0/)
