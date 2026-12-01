@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
title Automatyczny Instalator GPU - ScanCy

echo ============================================================
echo   ScanCy - Bezobslugowa instalacja srodowiska (NVIDIA GPU)
echo ============================================================
echo.

:: 1. Automatyczne wykrycie srodowiska Python (najpierw lokalne .venv/venv, potem globalny)
set "PY_EXE=python"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY_EXE=%~dp0.venv\Scripts\python.exe"
    echo [1/5] Wykryto lokalne srodowisko wirtualne: .venv
) else if exist "%~dp0venv\Scripts\python.exe" (
    set "PY_EXE=%~dp0venv\Scripts\python.exe"
    echo [1/5] Wykryto lokalne srodowisko wirtualne: venv
) else (
    echo [1/5] Uzywam globalnego interpretera Python...
)

"%PY_EXE%" --version >nul 2>&1
if errorlevel 1 (
    echo [BLAD] Nie znaleziono Pythona w systemie! Zainstaluj Python 3.10 - 3.12 z opcja "Add to PATH".
    pause
    exit /b 1
)

:: 2. Automatyczne sprawdzenie karty NVIDIA i wersji CUDA przez nvidia-smi
set "CUDA_TAG=cu126"
set "HAS_GPU=0"
where nvidia-smi >nul 2>&1
if not errorlevel 1 (
    for /f "tokens=*" %%i in ('nvidia-smi ^| findstr /C:"CUDA Version"') do (
        set "SMI_LINE=%%i"
        set "HAS_GPU=1"
    )
)

if "!HAS_GPU!"=="1" (
    echo [2/5] Wykryto karte NVIDIA ^(!SMI_LINE!^)
    echo !SMI_LINE! | findstr /C:"CUDA Version: 11." >nul
    if not errorlevel 1 set "CUDA_TAG=cu118"
) else (
    echo [2/5] Nie wykryto sterownika NVIDIA - instalacja przejdzie w tryb awaryjny CPU.
)

:: 3. Aktualizacja pip i usuniecie wersji CPU (zapobiega konfliktom przy imporcie)
echo [3/5] Przygotowanie pip i czyszczenie starych paczek Paddle...
"%PY_EXE%" -m pip install --upgrade pip --disable-pip-version-check --no-input >nul
"%PY_EXE%" -m pip uninstall -y paddlepaddle paddlepaddle-gpu >nul 2>&1

:: 4. Instalacja PaddlePaddle GPU (z wbudowanymi bibliotekami CUDA/cuDNN)
if "!HAS_GPU!"=="1" (
    echo [4/5] Pobieranie i instalacja paddlepaddle-gpu ^(!CUDA_TAG!^)... Moze to potrwac kilka minut...
    "%PY_EXE%" -m pip install paddlepaddle-gpu -i https://www.paddlepaddle.org.cn/packages/stable/!CUDA_TAG!/ --disable-pip-version-check --no-input
    if errorlevel 1 (
        echo [OSTRZEZENIE] Nie udalo sie pobrac wersji GPU ^(!CUDA_TAG!^), instaluje wersje CPU...
        "%PY_EXE%" -m pip install paddlepaddle --disable-pip-version-check --no-input
    )
) else (
    echo [4/5] Instalacja paddlepaddle ^(CPU^)...
    "%PY_EXE%" -m pip install paddlepaddle --disable-pip-version-check --no-input
)

:: 5. Instalacja pozostalych bibliotek aplikacji ScanCy
echo [5/5] Instalacja PyQt6, OpenCV, PaddleOCR oraz obslugi lokalizacji Windows...
"%PY_EXE%" -m pip install PyQt6 opencv-python numpy paddleocr winrt-Windows.Devices.Geolocation --disable-pip-version-check --no-input

echo.
echo ============================================================
echo   WERYFIKACJA AKCELERACJI GPU:
echo ============================================================
"%PY_EXE%" -c "import paddle; cuda=paddle.is_compiled_with_cuda(); cnt=paddle.device.cuda.device_count() if cuda else 0; print('Obsluga CUDA:', cuda, '| Liczba wykrytych GPU:', cnt)"

if errorlevel 1 (
    echo.
    echo [BLAD] Weryfikacja nie powiodla sie. Sprawdz powyzsze komunikaty.
) else (
    echo.
    echo [GOTOWE] Instalacja zakonczona! Mozesz uruchomic ScanCy.py
)
echo.
pause