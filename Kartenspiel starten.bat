@echo off
rem Doppelklick startet das Kartenspiel (Server + Internet-Tunnel + Einladungslink).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
