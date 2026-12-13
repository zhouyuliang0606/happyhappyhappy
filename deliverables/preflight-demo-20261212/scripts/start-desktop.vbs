Option Explicit
Dim fso, shell, root, desktopDir, electron
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

root = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
desktopDir = root & "\packages\desktop"
electron = desktopDir & "\node_modules\electron\dist\electron.exe"

If Not fso.FileExists(electron) Then
  MsgBox "Electron is not installed. Please run scripts\start-desktop.bat first.", 48, "preflight"
  WScript.Quit 1
End If

If Not fso.FileExists(root & "\packages\api\dist\server.js") Then
  MsgBox "API is not built. Please run scripts\start-desktop.bat first.", 48, "preflight"
  WScript.Quit 1
End If

shell.CurrentDirectory = desktopDir
shell.Run Chr(34) & electron & Chr(34) & " .", 1, False
