Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = scriptDir

' 优先使用 setup.ps1 创建的虚拟环境，避免“已安装依赖但 pythonw 不在 PATH”的坑
venvPy = scriptDir & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(venvPy) Then
    py = venvPy
Else
    py = "pythonw.exe"
End If

On Error Resume Next
WshShell.Run """" & py & """ """ & scriptDir & "\main.py""", 0, False
If Err.Number <> 0 Then
    ' WSH 按系统代码页读取脚本，使用 Unicode 转义显示“阿缘桌宠”和安装提示。
    appName = Unescape("%u963F%u7F18%u684C%u5BA0")
    MsgBox Unescape("%u672A%u627E%u5230 Python%u3002%u8BF7%u5728%u9879%u76EE%u76EE%u5F55%u8FD0%u884C") & vbCrLf & vbCrLf & _
           "    powershell -ExecutionPolicy Bypass -File setup.ps1" & vbCrLf & vbCrLf & _
           Unescape("%u6216%u67E5%u770B%u5DF2%u53D1%u5E03%u7684%u5B89%u88C5%u5305") & vbCrLf & _
           "    https://github.com/waiter2020/goga-pet/releases", _
           vbExclamation, appName
End If
On Error GoTo 0
