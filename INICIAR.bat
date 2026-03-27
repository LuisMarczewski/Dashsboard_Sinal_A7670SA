@echo off
title Monitor MQTT - A7670SA
color 0A

echo.
echo  ================================================
echo   Monitor MQTT - A7670SA / ESP32
echo  ================================================
echo.

:: Verifica se Python está instalado
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERRO] Python nao encontrado!
    echo  Instale em: https://python.org/downloads
    echo  Marque a opcao "Add Python to PATH"
    pause
    exit /b
)

:: Instala dependências se necessário
echo  Verificando dependencias...
pip show flask >nul 2>&1
if errorlevel 1 (
    echo  Instalando Flask...
    pip install flask paho-mqtt --quiet
)
pip show paho-mqtt >nul 2>&1
if errorlevel 1 (
    echo  Instalando paho-mqtt...
    pip install paho-mqtt --quiet
)

echo  Dependencias OK!
echo.
echo  Iniciando servidor...
echo  Acesse: http://localhost:5000
echo.
echo  Para parar: feche esta janela ou pressione Ctrl+C
echo.

:: Abre o browser automaticamente após 2 segundos
start "" timeout /t 2 >nul && start http://localhost:5000

:: Roda o app
python app.py

pause
