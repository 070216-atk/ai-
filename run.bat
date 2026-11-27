@echo off
REM 苏格拉底追问式复习助手 —— 一键启动（Windows）
REM 用法：双击 run.bat 或在 PowerShell 里执行 .\run.bat

cd /d "%~dp0"

echo ============================================================
echo   苏格拉底追问式复习助手 —— 启动中
echo ============================================================

REM 检查 Ollama 是否在跑
curl -s http://localhost:11434/api/tags >nul 2>&1
if %errorlevel% neq 0 (
    echo [警告] Ollama 未运行！请先安装并启动 Ollama: https://ollama.com/download
    pause
    exit /b 1
) else (
    echo [OK] Ollama 已连接
)

REM 检查虚拟环境
if not exist venv\Scripts\python.exe (
    echo [错误] 虚拟环境不存在，请先在项目根目录执行：
    echo        python -m venv venv
    echo        .\venv\Scripts\pip.exe install -r requirements.txt
    pause
    exit /b 1
)

echo [OK] 虚拟环境就绪
echo.
echo 启动 FastAPI 服务...
echo 浏览器打开: http://localhost:8000
echo.

venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
