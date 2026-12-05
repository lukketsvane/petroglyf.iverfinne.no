@echo off
setlocal EnableExtensions
set PYTHONDONTWRITEBYTECODE=1
set PYTHONUTF8=1
set "HER=%~dp0"
set "LOGG=%HER%styrke_logg.txt"
set "FEIL=%HER%styrke_feil.txt"
set "REPO=C:\Users\Shadow\Documents\GitHub\stolar-db"
set "FORSOK=%REPO%\analyse\forsok"
> "%LOGG%" echo start %date% %time%
>> "%LOGG%" echo %PROCESSOR_IDENTIFIER%
>> "%LOGG%" echo logiske kjerner %NUMBER_OF_PROCESSORS%
cd /d "%FORSOK%" || (>> "%LOGG%" echo fann ikkje %FORSOK% & exit /b 1)
set "PY="
for %%P in ("%REPO%\.venv\Scripts\python.exe" "py -3" "python" "%USERPROFILE%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "%LOCALAPPDATA%\anaconda3\python.exe") do (
  if not defined PY (
    %%~P -c "import numpy, pandas, scipy" >nul 2>nul && set "PY=%%~P"
  )
)
if not defined PY (
  where uv >nul 2>nul && set "PY=uv run --no-project --python 3.13 --with numpy --with pandas --with scipy python"
)
if defined PY (
  >> "%LOGG%" echo python: %PY%
  %PY% -c "import numpy, pandas, scipy" >> "%LOGG%" 2>&1 || set "PY="
)
if not defined PY (
  >> "%LOGG%" echo fann ingen python med numpy, pandas og scipy
  py -0p >> "%LOGG%" 2>&1
  where python >> "%LOGG%" 2>&1
  where uv >> "%LOGG%" 2>&1
  where conda >> "%LOGG%" 2>&1
  exit /b 1
)
%PY% -c "import sys, os, numpy, pandas, scipy; print(sys.version); print(numpy.__version__, pandas.__version__, scipy.__version__, os.cpu_count())" >> "%LOGG%" 2>&1
set REPS=20000
if %NUMBER_OF_PROCESSORS% GEQ 8 set REPS=20000
if %NUMBER_OF_PROCESSORS% GEQ 16 set REPS=60000
if %NUMBER_OF_PROCESSORS% GEQ 32 set REPS=100000
%PY% -B styrke.py --reps %REPS% --logg "%LOGG%" 2> "%FEIL%"
>> "%LOGG%" echo slutt %date% %time% kode %errorlevel%
