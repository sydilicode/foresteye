@echo off
title LinLuZhiJian - stop
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-forestry.ps1"
pause
