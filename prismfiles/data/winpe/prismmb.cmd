@echo off
rem Prism Files: Windows setup from a multiboot USB stick.
rem Finds the stick, attaches the ISO as a DVD drive and starts setup from it.
setlocal enableextensions enabledelayedexpansion
title Prism Files
color 1F
cls
echo.
echo   Prism Files - Windows setup
echo   ---------------------------
set "HERE=%SYSTEMROOT%\System32"
set "ISO="
set "AUP="
set "PE="
if exist "%HERE%\prismiso.txt" for /f "usebackq delims=" %%a in ("%HERE%\prismiso.txt") do if not defined ISO set "ISO=%%a"
echo   Looking for the USB stick...
set "STICK="
for /l %%i in (1,1,30) do (
  if not defined STICK (
    for %%d in (C D E F G H I J K L M N O P Q R S T U V W Y Z) do (
      if not defined STICK if exist "%%d:\prism-multiboot\menu.cfg" set "STICK=%%d:"
    )
    if not defined STICK ping -n 2 127.0.0.1 >nul
  )
)
if not defined STICK goto :nostick
echo   USB stick: %STICK%
rem UEFI: the boot menu saved the choice in \prism-multiboot\grubenv
if not defined ISO if exist "%STICK%\prism-multiboot\grubenv" (
  for /f "usebackq tokens=1,* delims==" %%a in ("%STICK%\prism-multiboot\grubenv") do (
    if "%%a"=="prism_iso" set "ISO=%%b"
    if "%%a"=="prism_au" set "AUP=%%b"
    if "%%a"=="prism_pe" set "PE=%%b"
  )
)
rem WinPE (Strelec): its Pecmd runs us hidden and waits, so never stop to ask or wait for a key
if not defined ISO if not "!PE!"=="1" call :choose
if not defined ISO goto :noiso
set "ISO=!ISO:/=\!"
if defined AUP set "AUP=!AUP:/=\!"
if not exist "%STICK%!ISO!" goto :noiso
echo   Image: !ISO!
set "B=32"
if /i "%PROCESSOR_ARCHITECTURE%"=="AMD64" set "B=64"
echo   Attaching the image...
"%HERE%\prismmount%B%.exe" "%STICK%!ISO!"
if errorlevel 1 (
  echo   Trying diskpart...
  > X:\prismdp.txt echo select vdisk file="%STICK%!ISO!"
  >> X:\prismdp.txt echo attach vdisk readonly
  diskpart /s X:\prismdp.txt >nul
)
if "!PE!"=="1" goto :pe
set "SRC="
for /l %%i in (1,1,20) do (
  if not defined SRC (
    for %%d in (C D E F G H I J K L M N O P Q R S T U V W Y Z) do (
      if not defined SRC if not "%%d:"=="%STICK%" if exist "%%d:\setup.exe" (
        if exist "%%d:\sources\install.wim" set "SRC=%%d:"
        if exist "%%d:\sources\install.esd" set "SRC=%%d:"
        if exist "%%d:\sources\install.swm" set "SRC=%%d:"
      )
    )
    if not defined SRC ping -n 2 127.0.0.1 >nul
  )
)
if not defined SRC goto :nomount
echo   Windows setup: %SRC%
set "AU="
if exist "%HERE%\prismau.xml" set "AU=/unattend:%HERE%\prismau.xml"
if not defined AU if defined AUP if exist "%STICK%!AUP!" set "AU=/unattend:%STICK%!AUP!"
"%SRC%\setup.exe" %AU%
goto :end

:choose
rem no saved choice: take the only Windows image, or ask which one
set /a N=0
for %%f in ("%STICK%\prism-multiboot\win\*.txt") do (
  set /a N+=1
  for /f "usebackq delims=" %%a in ("%%f") do set "IMG!N!=%%a"
)
if !N!==0 exit /b
if !N!==1 (set "ISO=!IMG1!" & exit /b)
echo.
for /l %%k in (1,1,!N!) do echo     %%k. !IMG%%k!
echo.
set /p "K=  Image number: "
if defined IMG%K% set "ISO=!IMG%K%!"
exit /b

:noiso
echo   Error: the Windows image was not found on the USB stick.
goto :fail

:pe
rem WinPE: wait until the attached ISO shows its SSTR folder, then hand over to the WinPE's own startup
for /l %%i in (1,1,20) do (
  set "SRC="
  for %%d in (C D E F G H I J K L M N O P Q R S T U V W Y Z) do (
    if not defined SRC if exist "%%d:\SSTR\MInst" set "SRC=%%d:"
  )
  if defined SRC goto :end
  ping -n 2 127.0.0.1 >nul
)
goto :end
:nostick
echo   Error: the USB stick with the image was not found.
goto :fail
:nomount
echo   Error: the image could not be attached.
goto :fail
:fail
if "!PE!"=="1" goto :end
echo.
echo   Press any key to open the command prompt, or turn off the computer.
pause >nul
cmd /k
:end
