# Channelroom-TV-Launcher-for-PC
Channelroom is a TV-friendly Windows launcher that brings streaming websites and desktop apps into one searchable library, specifically for a PC hooked up to a TV. Browse with a mouse, keyboard, or controller, organize movies and shows into custom lists, and pick up where you left off with Continue Watching.


# Getting started

Channelroom targets 64-bit Windows 10 (version 2004 or later) and Windows 11. Look under **Assets** on the release you want for the Windows download. For a portable build, extract the whole archive into one folder, then run `Channelroom.exe`. Keep the `runtime` folder beside it. The portable package includes Python and Qt. The built-in browser uses Microsoft Edge WebView2. [GitHub Releases](https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC/releases) · [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)

## Features

- **Built-in ad blocking.** Channelroom filters requests to known ad domains when you browse websites inside the launcher.
- **One searchable library.** Find streaming sites, desktop apps, favorites, and recent playback from the home screen.
- **Continue Watching.** Pick up where you left off on supported players, with room for up to 12 recent movies or episodes.
- **My Lists.** Save movies and shows across providers, organize them into named lists, and search for a title later.
- **Couch controls.** Browse with a controller, keyboard, or mouse. Choose your own wallpaper and set when the screensaver starts.

## Finding something to watch

- **Library** holds your streaming sites and desktop apps. Use **Add website** for a link of your own, or open **Settings → Add App** for an installed program. Start typing on the home screen to search the library, favorites, and Continue Watching.
- **Favorites** keeps your go-to providers together. Click the small star in the corner of a tile to pin it. Click again to unpin it. The stars beside a provider’s name come from FMHY.
- **My Lists** is for individual movies and shows. Open a title on a website, choose **Add to List**, and pick a list. Choose the same list again to remove the title. You can search your lists and export a copy for backup.
- **Continue Watching** keeps up to 12 recent playback entries on this PC. Pick one to return to the saved spot, or right-click to remove it. Some players share more information than others, so artwork, timestamps, and resume behavior can vary by site.

# **Video playback**  
These shortcuts work in supported players.

| Key | Action |
| --- | --- |
| Space | Play or pause |
| F | Enter fullscreen |
| Esc | Leave fullscreen |
| M | Mute or unmute |
| C | Toggle captions when available |

Move the pointer to the top edge during fullscreen playback to reach the launcher toolbar. Settings opens along the side. From there you can change the wallpaper, adjust the screensaver, or turn off automatic cover downloads.

## Settings and backups

Press **Win + R**, enter `%APPDATA%\Channelroom`, and press **Enter** to open your profile. Close Channelroom before copying this folder to back up your settings and library. In builds with `channelroom.ini`, you can edit the Favorites heading size, Continue Watching limit, and automatic release checks there. Changes take effect the next time you open the app.

With update checks enabled, Channelroom checks GitHub once every 24 hours while the app is running. When a newer stable release is available, you can open its release page and choose when to update.

## If something goes wrong

For a playback issue, include the provider, whether you were windowed or fullscreen, and what you pressed just before it happened. For a startup problem, the launcher log is at `%LOCALAPPDATA%\Channelroom\launcher.log`. For an installation problem, include the setup error and your Windows version. Check logs for private URLs or account details before posting. [Open a Channelroom issue](https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC/issues/new)

Channelroom builds on [TVLauncher](https://github.com/Darkvinx88/TvLauncher). Provider listings draw on [FMHY](https://fmhy.net/).

## Bringing your desktop apps into the library

Open **Settings → Scan Programs** to look for installed apps, or use **Add App** to pick one yourself. **Manage Categories** lets you group them and choose a name, color, and icon for each group. For cover art, enter your own SteamGridDB API key in Settings. You can download covers manually or turn on automatic downloads.

## Wallpapers

Choose a still image under **Set Background**. For moving scenery, open **Video Wallpaper** and choose a quality and rotation interval. The Projectivy Overflight catalog streams over the internet, so a local wallpaper is a good choice for an offline setup.

## Installing on a new PC

Download **Channelroom-Setup-x64.exe** from the Windows release, run it, and choose an installation folder. The installer shows the space needed and offers an optional desktop shortcut. It includes the launcher runtime and downloads Microsoft Edge WebView2 if your PC needs it. To uninstall, open **Settings → Apps** in Windows and select **Channelroom**. Your personal library is stored separately in your Windows profile.

The original TVLauncher code is distributed under the MIT license. The upstream copyright and license are included in the installation.
