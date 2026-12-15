@echo off
rem A.X playground (test only). Starts llama-server in a new window, waits until ready, then opens the page.
rem Usage: run_playground.bat [model file in data\AX4Light\demo\model]   default: ax-run8a-Q4_K_M.gguf (demo model, 12.07)  (e.g. run_playground.bat ax-run4-Q4_K_M.gguf)
set "MODEL=%~1"
if "%MODEL%"=="" set "MODEL=ax-run8a-Q4_K_M.gguf"
rem run4 / run7b were trained on the old IDs
set "OLD="
echo %MODEL% | findstr /i "run4 run7" > nul && set "OLD=--old_ids"
set "ROOT=%~dp0..\..\..\.."
set "DEMO=%ROOT%\data\AX4Light\demo"
if not exist "%DEMO%\llama\llama-server.exe" (echo [ERROR] llama-server.exe not found: %DEMO%\llama & pause & exit /b 1)
if not exist "%DEMO%\model\%MODEL%" (echo [ERROR] model not found: %DEMO%\model\%MODEL% & pause & exit /b 1)
start "AX llama-server (close = stop model)" cmd /k ""%DEMO%\llama\llama-server.exe" -m "%DEMO%\model\%MODEL%" -ngl 99 -c 2048 --port 8080"
echo Loading model...
set /a N=0
:wait
set /a N+=1
curl -s http://127.0.0.1:8080/health | find "ok" > nul && goto ready
if %N% GEQ 60 (echo [ERROR] llama-server did not start in 60s. Check the "AX llama-server" window. & pause & exit /b 1)
timeout /t 1 > nul
goto wait
:ready
echo Model ready. Opening playground...
python "%~dp0app.py" --open --label "%MODEL%" %OLD%
pause
