@echo off
setlocal EnableExtensions
cd /d "%~dp0"

:: 检查是否已以管理员运行，否则自动提权重开（安装驱动需要管理员权限）
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo 正在请求管理员权限以安装 ODBC 驱动...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

:: 静默安装 ODBC 驱动（已安装过会直接成功/跳过）
if exist "%~dp0msodbcsql18.msi" (
    msiexec /i "%~dp0msodbcsql18.msi" /qn /norestart IACCEPTMSODBCSQLLICENSETERMS=YES
)
if exist "%~dp0msodbcsql17.msi" (
    msiexec /i "%~dp0msodbcsql17.msi" /qn /norestart IACCEPTMSODBCSQLLICENSETERMS=YES
)

:: 启动查询程序
if exist "%~dp0DataQueryApp.exe" (
    start "" "%~dp0DataQueryApp.exe"
) else (
    echo 未找到 DataQueryApp.exe，请确认 exe 与本脚本在同一文件夹。
    pause
)
