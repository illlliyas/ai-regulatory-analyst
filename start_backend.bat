@echo off
REM 1. Переходим в папку проекта
cd /d "C:\Users\Admin\Desktop\AI Regulatory Analyst\ai-reg-analyst"

echo ================================
echo Запускаю backend на http://127.0.0.1:8000
echo Нажми CTRL+C чтобы остановить сервер
echo ================================
echo.

REM 2. Запускаем uvicorn через python
python -m uvicorn main:app --reload

REM 3. Чтобы увидеть сообщение об ошибке, если что-то пойдёт не так
echo.
echo Сервер остановлен. Нажми любую клавишу, чтобы закрыть окно...
pause >nul
