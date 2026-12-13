@echo off
rem Prepara Battlefield Stats e crea l'icona sul desktop. Si usa una volta sola,
rem oppure di nuovo se la cartella viene spostata o copiata su un altro PC.
cd /d "%~dp0"
title Battlefield Stats - installazione

where py >nul 2>nul
if errorlevel 1 (
    echo Python non trovato. Installalo con:  winget install Python.Python.3.13
    pause
    exit /b 1
)
echo Preparo il programma, ci vuole circa un minuto...
py -3 -m venv .venv || goto errore
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto errore
".venv\Scripts\python.exe" -m bfstats.shortcut || goto errore
start "" ".venv\Scripts\pythonw.exe" -m bfstats
exit /b 0

:errore
echo.
echo Qualcosa e' andato storto: leggi il messaggio qui sopra.
echo Se il programma e' aperto, chiudilo e riprova.
pause
exit /b 1
