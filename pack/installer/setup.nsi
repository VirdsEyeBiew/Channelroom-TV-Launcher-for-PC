Unicode True
RequestExecutionLevel user
Name "Channelroom"
!ifndef OUTPUT
!define OUTPUT "Channelroom-Setup-x64.exe"
!endif
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\Channelroom"
InstallDirRegKey HKCU "Software\ChannelroomSetup" "Path"
SetCompressor zlib
!include MUI2.nsh
!include LogicLib.nsh
!include WordFunc.nsh
!include FileFunc.nsh
Var Handoff
Var AppUpdate
Var ExistingPath
Var FailureMessage
!ifndef VERSION
!define VERSION "1.1.21"
!endif
!include Sections.nsh
!define STARTUPKEY "Software\Microsoft\Windows\CurrentVersion\Run"
!include x64.nsh
!include WinVer.nsh
!define REGAPP "Software\Microsoft\Windows\CurrentVersion\Uninstall\Channelroom"
!define WV "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!define SUPPORT "https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC/issues/new"
!define MUI_WELCOMEPAGE_TEXT "Install Channelroom for your Windows account. Requires 64-bit Windows 10 version 2004 or later. Python, Qt and the media libraries are included. Setup needs internet access if Microsoft Edge WebView2 is missing. Close Channelroom before updating."
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipAppUpdate
!insertmacro MUI_PAGE_WELCOME
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipExisting
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_DIRECTORYPAGE_TEXT_TOP "Browse or type the destination. Channelroom will use the path shown below. Choose a location your Windows account can write to."
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE CheckDestination
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipExisting
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Channelroom.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open Channelroom"
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipAppUpdate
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



Function SkipAppUpdate
StrCmp $AppUpdate 1 0 done
Abort
done:
FunctionEnd

Function SkipExisting
  StrCmp $ExistingPath "" +2
  Abort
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

Function .onInstSuccess
StrCmp $AppUpdate 1 0 done
SetOutPath "$INSTDIR"
StrCmp $Handoff "" 0 relaunch
SetRegView 64
WriteRegStr HKCU "Software\Channelroom\ReleaseCheck" "installed_notice" "v${VERSION}"
SetRegView 32
relaunch:
Exec '"$INSTDIR\Channelroom.exe"'
IfErrors 0 done
MessageBox MB_OK|MB_ICONEXCLAMATION "Channelroom was updated but could not reopen. Launch it from the Start menu."
done:
FunctionEnd

Function .onInstFailed
StrCmp $FailureMessage "" 0 showFailure
StrCpy $FailureMessage "Setup could not finish."
showFailure:
MessageBox MB_OK|MB_ICONEXCLAMATION "$FailureMessage$\r$\n$\r$\n${SUPPORT}"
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
File /oname=webview.exe "webview.exe"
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
StrCmp $AppUpdate 1 0 checkProcesses
ReadEnvStr $Handoff CHANNELROOM_HANDOFF
StrCmp $Handoff "" checkProcesses
SetOutPath "$PLUGINSDIR\stage"
Goto extractPayload
stageReady:
FileOpen $1 "$Handoff\ready" w
IfErrors handshakeFailed
FileClose $1
StrCpy $2 0
waitForApp:
IfFileExists "$Handoff\continue" confirmed
Sleep 200
IntOp $2 $2 + 1
IntCmp $2 300 handshakeFailed waitForApp handshakeFailed
handshakeFailed:
StrCpy $FailureMessage "The running app did not finish the update handoff."
Abort "$FailureMessage"
confirmed:
FileOpen $1 "$Handoff\closing" w
FileClose $1
Sleep 700
checkProcesses:
nsExec::ExecToLog '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\stop-channelroom.ps1" "$INSTDIR" -CheckOnly'
Pop $0
StrCmp $0 10 askClose
StrCmp $0 0 0 checkFailed
IfFileExists "$INSTDIR\Channelroom.exe" askClose updateReady
askClose:
StrCmp $AppUpdate 1 stopAndVerify
MessageBox MB_OKCANCEL|MB_DEFBUTTON2|MB_ICONQUESTION "Setup needs exclusive access to Channelroom. Stop Channelroom and all of its background processes, including playback and browser helpers, and continue the update?" IDOK stopAndVerify
Abort "Update cancelled."
checkFailed:
StrCpy $FailureMessage "Could not verify whether Channelroom is running (exit $0). Close Channelroom and retry setup."
Abort "$FailureMessage"
stopAndVerify:
nsExec::ExecToStack '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\stop-channelroom.ps1" "$INSTDIR"'
Pop $0
Pop $1
StrCmp $0 0 updateReady
StrCmp $AppUpdate 1 stopFailed
MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Setup could not release the Channelroom files. Close any remaining Channelroom windows and retry. Cancel stops this update." IDRETRY stopAndVerify
stopFailed:
StrCpy $FailureMessage "Channelroom is still in use (exit $0). Close it and retry setup.$\r$\n$1"
Abort "$FailureMessage"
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
StrCmp $Handoff "" extractPayload
ClearErrors
StrCpy $0 "launch failed"
ExecWait '"$WINDIR\Sysnative\robocopy.exe" "$PLUGINSDIR\stage" "$INSTDIR" /E /R:2 /W:1 /NFL /NDL' $0
IfErrors copyFailed
IntCmp $0 8 copyFailed payloadComplete copyFailed
extractPayload:
ClearErrors
File /r "payload\*"
IfErrors copyFailed
StrCmp $Handoff "" payloadComplete stageReady
copyFailed:
StrCpy $FailureMessage "Could not write application files (copy result $0). Close Channelroom and check free disk space."
Abort "$FailureMessage"
payloadComplete:
WriteUninstaller "$INSTDIR\Uninstall.exe"
WriteRegStr HKCU "Software\ChannelroomSetup" "Path" "$INSTDIR"
WriteRegStr HKCU "${REGAPP}" "DisplayName" "Channelroom"
WriteRegStr HKCU "${REGAPP}" "DisplayVersion" "${VERSION}"
WriteRegStr HKCU "${REGAPP}" "DisplayIcon" "$INSTDIR\runtime\app\assets\icons\channelroom.ico"
WriteRegStr HKCU "${REGAPP}" "HelpLink" "${SUPPORT}"
WriteRegStr HKCU "${REGAPP}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
CreateShortcut "$SMPROGRAMS\Channelroom.lnk" "$INSTDIR\Channelroom.exe" "" "$INSTDIR\runtime\app\assets\icons\channelroom.ico"
SectionEnd
Section /o "Desktop shortcut"
CreateShortcut "$DESKTOP\Channelroom.lnk" "$INSTDIR\Channelroom.exe" "" "$INSTDIR\runtime\app\assets\icons\channelroom.ico"
SectionEnd
Section /o "Start Channelroom on Windows Startup" SEC_STARTUP
SetRegView 64
ClearErrors
WriteRegStr HKCU "${STARTUPKEY}" "Channelroom" '"$INSTDIR\Channelroom.exe"'
IfErrors 0 +2
Abort "Could not enable Channelroom at Windows sign-in."
SetRegView 32
SectionEnd

Section -StartupPreference
${IfNot} ${SectionIsSelected} ${SEC_STARTUP}
  SetRegView 64
  DeleteRegValue HKCU "${STARTUPKEY}" "Channelroom"
  SetRegView 32
${EndIf}
SectionEnd

Function .onInit
StrCpy $AppUpdate 0
${GetParameters} $0
ClearErrors
${GetOptions} $0 "/CHANNELROOMUPDATE" $1
IfErrors normalSetup
StrCpy $AppUpdate 1
ReadEnvStr $Handoff CHANNELROOM_HANDOFF
StrCmp $Handoff "" legacyProgress
SetSilent silent
Goto normalSetup
legacyProgress:
SetSilent normal
SetAutoClose true
normalSetup:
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
ReadRegStr $ExistingPath HKCU "Software\ChannelroomSetup" "Path"
IfFileExists "$ExistingPath\Channelroom.exe" existingInstall
StrCmp $AppUpdate 1 0 +2
Abort "Channelroom installation not found."
StrCpy $ExistingPath ""
Goto prefs
existingInstall:
StrCpy $INSTDIR "$ExistingPath"
ReadRegStr $1 HKCU "${REGAPP}" "DisplayVersion"
${VersionCompare} "$1" "${VERSION}" $2
StrCmp $2 1 newer
StrCmp $2 0 repair
StrCpy $3 "Update Channelroom from $1 to ${VERSION}"
Goto ask
repair:
StrCpy $3 "Repair Channelroom ${VERSION}"
ask:
StrCmp $AppUpdate 1 prefs
MessageBox MB_OKCANCEL "$3 in $INSTDIR? Your settings, lists, watch history and shortcuts will be kept." IDOK prefs
Abort
newer:
MessageBox MB_OK "Channelroom $1 is already installed. This installer contains the older version ${VERSION}."
Abort
prefs:
SetRegView 64
ReadRegStr $0 HKCU "${STARTUPKEY}" "Channelroom"
SetRegView 32
${If} $0 != ""
  !insertmacro SelectSection ${SEC_STARTUP}
${EndIf}
FunctionEnd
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
SetRegView 64
DeleteRegValue HKCU "${STARTUPKEY}" "Channelroom"
SetRegView 32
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
