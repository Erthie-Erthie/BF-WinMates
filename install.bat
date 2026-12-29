@echo off
rem Prepara BF WinMates e crea l'icona sul desktop. Si usa una volta sola,
rem oppure di nuovo se la cartella viene spostata o copiata su un altro PC.
cd /d "%~dp0"
title BF WinMates - setup

rem Aperto dentro lo zip, che Windows mostra come una cartella: Windows estrae in una cartella temporanea solo questo
rem file, quindi mancano gli altri. In una cartella temporanea il programma verrebbe comunque cancellato
if not exist "requirements.txt" goto nello_zip
if not exist "bfstats\__main__.py" goto nello_zip

call :trova_python
if defined PYTHON goto prepara
echo Python is missing: the program needs it to run. Installing it now, it's free...
winget install --id Python.Python.3.13 --exact --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
call :trova_python
if not defined PYTHON goto senza_python

:prepara
echo Setting up the program, this takes about a minute...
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

:nello_zip
echo.
echo The program files are missing: install.bat was probably opened from inside the zip file.
echo.
echo   1. Close this window and the zip file.
echo   2. Right-click BF-WinMates.zip, choose "Extract All..." and extract it to a folder you want to keep.
echo   3. Open the extracted folder and double-click install.bat there.
echo.
pause
exit /b 1

:senza_python
echo.
echo Python could not be installed automatically. The download page will now open:
echo install it, then double-click install.bat again.
start "" https://www.python.org/downloads/windows/
pause
exit /b 1

:errore
echo.
echo Something went wrong: read the message above.
echo If the program is open, close it and try again.
pause
exit /b 1
