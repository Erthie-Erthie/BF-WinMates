@echo off
rem Prepara BF WinMates e crea l'icona sul desktop. Si usa una volta sola,
rem oppure di nuovo se la cartella viene spostata o copiata su un altro PC.
cd /d "%~dp0"
title BF WinMates - installazione

call :trova_python
if defined PYTHON goto prepara
echo Manca Python, il linguaggio con cui funziona il programma. Lo installo, e' gratuito...
winget install --id Python.Python.3.13 --exact --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
call :trova_python
if not defined PYTHON goto senza_python

:prepara
echo Preparo il programma, ci vuole circa un minuto...
%PYTHON% -m venv .venv || goto errore
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto errore
".venv\Scripts\python.exe" -m bfstats.shortcut || goto errore
start "" ".venv\Scripts\pythonw.exe" -m bfstats
exit /b 0

rem "python" serve per i Python senza il comando "py" (Microsoft Store, Anaconda, cartelle scelte a mano).
rem Subito dopo l'installazione nessuno dei due comandi c'e' ancora: si guarda anche nelle cartelle
:trova_python
set "PYTHON="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PYTHON=py -3"
if defined PYTHON exit /b 0
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PYTHON=python"
if defined PYTHON exit /b 0
for /d %%D in ("%ProgramFiles%\Python31?" "%LocalAppData%\Programs\Python\Python31?") do if exist "%%~D\python.exe" set PYTHON="%%~D\python.exe"
exit /b 0

:senza_python
echo.
echo Non sono riuscito a installare Python da solo. Si apre la pagina per scaricarlo:
echo installalo, poi fai di nuovo doppio clic su installa.bat.
start "" https://www.python.org/downloads/windows/
pause
exit /b 1

:errore
echo.
echo Qualcosa e' andato storto: leggi il messaggio qui sopra.
echo Se il programma e' aperto, chiudilo e riprova.
pause
exit /b 1
