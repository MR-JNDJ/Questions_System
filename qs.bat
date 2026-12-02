@echo off
chcp 65001 >nul
set "filePath=%QS_PATH%\main.py"

python "%filePath%"

pause