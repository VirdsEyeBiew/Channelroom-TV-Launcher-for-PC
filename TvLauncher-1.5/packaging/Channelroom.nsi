Unicode True
RequestExecutionLevel user
Name "Channelroom"
OutFile "Channelroom-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\Channelroom"
InstallDirRegKey HKCU "Software\ChannelroomSetup" "Path"
SetCompressor zlib
!include MUI2.nsh
!include LogicLib.nsh
!include x64.nsh
!include WinVer.nsh
!define REGAPP "Software\Microsoft\Windows\CurrentVersion\Uninstall\Channelroom"
!define WV "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!define SUPPORT "https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC/issues/new"
!define MUI_WELCOMEPAGE_TEXT "Install Channelroom for your Windows account. Requires 64-bit Windows 10 version 2004 or later. Python, Qt and the media libraries are included. Setup needs internet access if Microsoft Edge WebView2 is missing. Close Channelroom before updating."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_DIRECTORYPAGE_TEXT_TOP "Browse or type the destination. Channelroom will use the path shown below. Choose a location your Windows account can write to."
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE CheckDestination
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Channelroom.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open Channelroom"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"


!macro CloseChannelroom
InitPluginsDir
SetOutPath "$PLUGINSDIR"
File "stop-channelroom.ps1"
nsExec::ExecToLog '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\stop-channelroom.ps1" "$INSTDIR"'
Pop $0
StrCmp $0 0 +2
Abort "Could not close Channelroom. Close it or restart Windows, then retry."
!macroend

Function .onInit
${IfNot} ${RunningX64}
  MessageBox MB_OK "Channelroom requires 64-bit Windows."
  Abort
${EndIf}
${IfNot} ${AtLeastWin10}
  MessageBox MB_OK "Channelroom requires Windows 10 build 19041 or later."
  Abort
${EndIf}
ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuildNumber"
IntCmp $0 19041 ok old ok
old:
 MessageBox MB_OK "Please update Windows to build 19041 or later."
 Abort
ok:
FunctionEnd

Function CheckDestination
; Allow unrelated files in the destination. Reserve only names setup will own.
ReadRegStr $0 HKCU "Software\ChannelroomSetup" "Path"
StrCmp "$INSTDIR" "$0" writable
IfFileExists "$INSTDIR\runtime\app\modules\room.py" 0 checkLegacy
IfFileExists "$INSTDIR\runtime\app\assets\icons\channelroom.ico" writable
checkLegacy:
StrCmp "$INSTDIR" "$LOCALAPPDATA\Programs\Channelroom" 0 checkNames
IfFileExists "$INSTDIR\runtime\python312.dll" writable
checkNames:
IfFileExists "$INSTDIR\runtime" conflict
IfFileExists "$INSTDIR\Channelroom.exe" conflict
IfFileExists "$INSTDIR\Uninstall.exe" conflict
IfFileExists "$INSTDIR\README.md" conflict writable
conflict:
MessageBox MB_OK|MB_ICONEXCLAMATION "This location already contains a file or folder that setup would replace. Choose a new subfolder here, such as $INSTDIR\Channelroom."
Abort
writable:
ClearErrors
CreateDirectory "$INSTDIR"
IfErrors denied
GetTempFileName $1 "$INSTDIR"
IfErrors denied
Delete "$1"
Return
denied:
MessageBox MB_OK|MB_ICONEXCLAMATION "Windows could not create a file in $INSTDIR. Choose a writable folder on this drive or another drive."
Abort
FunctionEnd

Function .onInstFailed
MessageBox MB_OK "Setup could not finish. Review the installation details and report the error at ${SUPPORT}"
FunctionEnd

Section "Channelroom (required)"
SectionIn RO
ReadRegStr $0 HKLM "${WV}" "pv"
StrCmp $0 "0.0.0.0" +2
StrCmp $0 "" 0 installed
ReadRegStr $0 HKCU "${WV}" "pv"
StrCmp $0 "0.0.0.0" +2
StrCmp $0 "" 0 installed
InitPluginsDir
SetOutPath "$PLUGINSDIR"
File "webview.exe"
DetailPrint "Installing Microsoft Edge WebView2 Runtime..."
ClearErrors
ExecWait '"$PLUGINSDIR\webview.exe" /silent /install' $0
IfErrors failed
StrCmp $0 "0" installed
failed:
DetailPrint "WebView2 setup failed. Exit code: $0"
Abort "WebView2 installation failed. Check your connection. ${SUPPORT}"
installed:
InitPluginsDir
SetOutPath "$PLUGINSDIR"
File "stop-channelroom.ps1"
nsExec::ExecToLog '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\stop-channelroom.ps1" "$INSTDIR" -CheckOnly'
Pop $0
StrCmp $0 10 askClose
StrCmp $0 0 0 checkFailed
IfFileExists "$INSTDIR\Channelroom.exe" askClose updateReady
askClose:
MessageBox MB_OKCANCEL|MB_DEFBUTTON2|MB_ICONQUESTION "Setup needs exclusive access to Channelroom. Stop Channelroom and all of its background processes, including playback and browser helpers, and continue the update?" IDOK stopAndVerify
Abort "Update cancelled."
checkFailed:
Abort "Could not verify whether Channelroom is running. Close Channelroom and retry setup."
stopAndVerify:
nsExec::ExecToLog '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\stop-channelroom.ps1" "$INSTDIR"'
Pop $0
StrCmp $0 0 updateReady
MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Setup could not release the Channelroom files. Close any remaining Channelroom windows and retry. Cancel stops this update." IDRETRY stopAndVerify
Abort "Channelroom is still in use."
updateReady:
SetOutPath "$INSTDIR"
ClearErrors
FindFirst $3 $4 "$INSTDIR\*"
inspectEntry:
StrCmp "$4" "" emptyDestination
StrCmp "$4" "." nextEntry
StrCmp "$4" ".." nextEntry directoryChecked
nextEntry:
FindNext $3 $4
IfErrors emptyDestination inspectEntry
emptyDestination:
WriteRegStr HKCU "Software\ChannelroomSetup" "DedicatedPath" "$INSTDIR"
directoryChecked:
FindClose $3
ClearErrors
File /r "${PAYLOAD}\*"
IfErrors 0 +2
Abort "Could not write application files. Close Channelroom and check free disk space."
WriteUninstaller "$INSTDIR\Uninstall.exe"
WriteRegStr HKCU "Software\ChannelroomSetup" "Path" "$INSTDIR"
WriteRegStr HKCU "${REGAPP}" "DisplayName" "Channelroom"
WriteRegStr HKCU "${REGAPP}" "DisplayVersion" "1.0.0"
WriteRegStr HKCU "${REGAPP}" "DisplayIcon" "$INSTDIR\runtime\app\assets\icons\channelroom.ico"
WriteRegStr HKCU "${REGAPP}" "HelpLink" "${SUPPORT}"
WriteRegStr HKCU "${REGAPP}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
CreateShortcut "$SMPROGRAMS\Channelroom.lnk" "$INSTDIR\Channelroom.exe" "" "$INSTDIR\runtime\app\assets\icons\channelroom.ico"
SectionEnd
Section /o "Desktop shortcut"
CreateShortcut "$DESKTOP\Channelroom.lnk" "$INSTDIR\Channelroom.exe" "" "$INSTDIR\runtime\app\assets\icons\channelroom.ico"
SectionEnd
Section "Uninstall"
ReadRegStr $1 HKCU "Software\ChannelroomSetup" "Path"
StrCmp "$INSTDIR" "$1" confirmedRoot
StrCmp "$INSTDIR" "$LOCALAPPDATA\Programs\Channelroom" confirmedRoot
IfFileExists "$INSTDIR\runtime\app\assets\adguard\manifest.json" 0 unknownRoot
IfFileExists "$INSTDIR\runtime\app\assets\icons\channelroom.ico" confirmedRoot
unknownRoot:
MessageBox MB_OK "Could not identify this folder as a Channelroom installation."
Abort
confirmedRoot:
MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "Delete Channelroom, its dedicated installation folder and all contents, plus saved lists, history and settings for this account?" IDOK +2
Abort
!insertmacro CloseChannelroom

InitPluginsDir
SetOutPath "$PLUGINSDIR"
File "remove-shortcuts.ps1"
retryShortcuts:
nsExec::ExecToLog '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\remove-shortcuts.ps1" "$INSTDIR"'
Pop $0
StrCmp $0 0 shortcutsDone
MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Windows could not remove a desktop shortcut. Check permissions on the desktop and retry." IDRETRY retryShortcuts
Abort
shortcutsDone:
File "clean-runtime.exe"
retryRuntime:
nsExec::ExecToLog '"$PLUGINSDIR\clean-runtime.exe" "$INSTDIR" runtime'
Pop $0
StrCmp $0 0 runtimeGone
MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Windows could not remove $INSTDIR\runtime. Close any programs using it and retry. See Details for the path." IDRETRY retryRuntime
Abort
runtimeGone:
Delete /REBOOTOK "$INSTDIR\README.md"
Delete /REBOOTOK "$INSTDIR\Channelroom.exe"

retryProfiles:
RMDir /r "$APPDATA\Channelroom"
RMDir /r "$LOCALAPPDATA\Channelroom"
IfFileExists "$APPDATA\Channelroom\." lockedProfile
IfFileExists "$LOCALAPPDATA\Channelroom\." lockedProfile profilesGone
lockedProfile:
MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Windows could not remove the Channelroom profile. Close programs using it and retry." IDRETRY retryProfiles
Abort
profilesGone:
DeleteRegKey HKCU "Software\Channelroom\ReleaseCheck"
DeleteRegKey /ifempty HKCU "Software\Channelroom"

Delete "$SMPROGRAMS\Channelroom.lnk"
; Desktop links were removed by verified target.
ReadRegStr $2 HKCU "Software\ChannelroomSetup" "DedicatedPath"
StrCmp "$INSTDIR" "$LOCALAPPDATA\Programs\Channelroom" deleteDedicated
StrCmp "$INSTDIR" "$2" deleteDedicated
; Older custom installations could share a destination with unrelated files.
Delete "$INSTDIR\Uninstall.exe"
RMDir "$INSTDIR"
Goto folderDone
deleteDedicated:
nsExec::ExecToLog '"$PLUGINSDIR\clean-runtime.exe" "$INSTDIR" install-folder'
Pop $0
StrCmp $0 0 folderDone
MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Windows still has $INSTDIR open. Close the program using it, then retry. Cleanup is incomplete." IDRETRY deleteDedicated
Abort
folderDone:
DeleteRegKey HKCU "${REGAPP}"
DeleteRegKey HKCU "Software\ChannelroomSetup"
System::Call 'shell32::SHChangeNotify(i 0x1000, i 0x1005, w "$DESKTOP", p 0)'
SectionEnd
