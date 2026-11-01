@echo off
rem Mythstead Setup: double-click to install or update Mythstead on this PC.
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0setup\setup.ps1"
