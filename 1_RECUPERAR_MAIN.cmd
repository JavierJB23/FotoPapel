@echo off
setlocal
set "REVELO_MAIN_TARGET=%~dp0main.py"
set "REVELO_MAIN_SOURCE=https://raw.githubusercontent.com/JavierJB23/FotoPapel/d7b3395d93500e9ae39104bc717ae754af45f7a1/main.py"
echo.
echo REVELO - Recuperacion de main.py de la compilacion estable
 echo Se descargara SOLO main.py, sin instalar nada ni modificar GitHub.
echo.
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $p=$env:REVELO_MAIN_TARGET; try { Invoke-WebRequest -UseBasicParsing -Uri $env:REVELO_MAIN_SOURCE -OutFile $p; [byte[]]$bytes=[IO.File]::ReadAllBytes($p); [byte[]]$prefix=[Text.Encoding]::ASCII.GetBytes('blob ' + $bytes.Length + [char]0); [byte[]]$payload=$prefix+$bytes; $sha=([BitConverter]::ToString(([Security.Cryptography.SHA1]::Create()).ComputeHash($payload))).Replace('-','').ToLowerInvariant(); if($sha -ne 'c3c66fa761eb3e2ae8cfcf1517ede53351beefbc'){Remove-Item $p -Force -ErrorAction SilentlyContinue;throw 'Descarga no coincide con el codigo fuente estable'}; Write-Host ('Archivo recuperado y verificado: ' + $p); exit 0 } catch { Write-Host ('ERROR: ' + $_.Exception.Message); exit 1 }"
if errorlevel 1 (
  echo.
  echo NO se pudo descargar main.py. Revisa la conexion a Internet.
  echo Utiliza la descarga manual indicada en LEEME_RECUPERACION.txt.
  pause
  exit /b 1
)
echo.
echo LISTO. Ya puedes subir estos 4 archivos a la RAIZ de GitHub:
echo  1. main.py
 echo  2. requirements.txt
 echo  3. icono.ico
 echo  4. compilar_en_windows.bat
 echo.
echo NO subas este archivo .cmd ni el LEEME.
pause
