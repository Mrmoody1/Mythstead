@echo off
rem Mythstead Setup: double-click to install or update Mythstead on this PC.
start "" conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\setup.ps1"
