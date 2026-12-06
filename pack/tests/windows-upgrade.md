# Windows installer acceptance test

Use a disposable Windows account. A full uninstall deletes that account’s Channelroom data.

1. Install 1.0.0 in a custom folder. Enable the desktop shortcut and Windows startup. Add a title to a named list, favorite a tile, change a controller binding and record a playback position. Close Channelroom.
2. Start the new installer. Verify the update prompt names the old and new versions and the custom folder. Cancel once and launch the old version. Repeat and finish setup.
3. Open Channelroom from the existing desktop shortcut. Verify the list, favorite, binding, startup preference and resume position. Run the same installer again and verify it offers repair and preserves those values.
4. On a future stable release, attach Channelroom-Setup-x64.exe directly to the GitHub release. Check from Settings. Test Later, a failed download and Retry. Start playback during download. Confirm the restart prompt waits until home. Restart and verify the launcher returns with the same library.
5. Run the older (version-aware) installer over a newer installation. Confirm it refuses the downgrade before changing any files. Installers shipped before 1.1.0 do not contain the downgrade check.
6. Uninstall. Verify the dedicated install folder, Channelroom profile folders, desktop and Start Menu shortcuts and startup registration are gone. Repeat upgrade with both optional preferences disabled.
