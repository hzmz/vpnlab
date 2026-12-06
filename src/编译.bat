@echo off
chcp 936 >nul 2>&1
title 编译 VPN-Lab
set CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe
set SRC=%~dp0VpnLab.cs
set MAN=%~dp0app.manifest
set OUT=%~dp0build\VPN-Lab.exe

echo 编译中...
if not exist "%~dp0build" mkdir "%~dp0build"
rem /win32manifest 必须带上：DPI 感知由 manifest 声明，否则 150% 缩放下窗口会被压小
"%CSC%" /target:winexe /out:"%OUT%" /win32icon:"%~dp0..\app.ico" /win32manifest:"%MAN%" /reference:System.dll,System.Drawing.dll,System.Windows.Forms.dll,System.Core.dll /optimize+ /nologo "%SRC%"

if errorlevel 1 (
    echo.
    echo 编译失败
    pause
    exit /b 1
)
echo.
echo 编译成功: %OUT%
copy /y "%OUT%" "%~dp0..\VPN-Lab.exe" >nul
echo 已复制到 vpn-lab\VPN-Lab.exe
echo.
pause
