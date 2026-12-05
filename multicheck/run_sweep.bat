@echo off
rem Weekly website sweep for the any-one-source Shariah rule. Run by the Windows task "Shariah website sweep".
cd /d "%~dp0"
python -u sweep.py > sweep.log 2>&1
