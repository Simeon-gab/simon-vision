@echo off
rem SIMON Vision - scheduled rollup runner (Windows Task Scheduler).
rem Idempotent: safe to run any time; upserts the same keys.
rem Production replacement: cloud cron/Inngest job (Phase 4).
cd /d "%~dp0.."
if not exist logs mkdir logs
echo [%date% %time%] rollup start >> logs\rollup.log
"C:\Users\HP\AppData\Local\Python\pythoncore-3.14-64\python.exe" scripts\rollup_supabase.py >> logs\rollup.log 2>&1
echo [%date% %time%] rollup done (exit %errorlevel%) >> logs\rollup.log
