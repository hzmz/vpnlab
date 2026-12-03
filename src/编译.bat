@echo off
chcp 936 >nul 2>&1
title ±àÒë VPN-Lab
set CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe
set SRC=%~dp0VpnLab.cs
set OUT=%~dp0build\VPN-Lab.exe

echo ±àÒëÖÐ...
if not exist "%~dp0build" mkdir "%~dp0build"
"%CSC%" /target:winexe /out:"%OUT%" /reference:System.dll,System.Drawing.dll,System.Windows.Forms.dll,System.Core.dll /optimize+ /nologo "%SRC%"

if errorlevel 1 (
    echo.
    echo ±àÒëÊ§°Ü
    pause
    exit /b 1
)
echo.
echo ±àÒë³É¹¦: %OUT%
copy /y "%OUT%" "%~dp0..\VPN-Lab.exe" >nul
echo ÒÑ¸´ÖÆµ½ vpn-lab\VPN-Lab.exe
echo.
pause
