@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo   PDF AutoRotate - Start Build Process
echo ===================================================

:: Go to project root
cd /d "%~dp0"

:: Check virtual environment
if not exist "venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found. Please setup venv first.
    exit /b 1
)

echo [INFO] Activating virtual environment...
call venv\Scripts\activate.bat

:: Clean old builds
echo [INFO] Cleaning old build directories...
if exist "build" rd /s /q "build"
if exist "dist" rd /s /q "dist"

:: Run PyInstaller
echo [INFO] Running PyInstaller build...
pyinstaller --clean --noconfirm build.spec

if %ERRORLEVEL% neq 0 (
    echo [ERROR] Build failed with error code %ERRORLEVEL%.
    exit /b %ERRORLEVEL%
)

echo [INFO] Build succeeded. Verifying output...
if not exist "dist\PDFAutoRotate\PDFAutoRotate.exe" (
    echo [ERROR] PDFAutoRotate.exe was not created.
    exit /b 1
)

:: Copy README
echo [INFO] Copying README...
if exist "README.md" (
    copy "README.md" "dist\PDFAutoRotate\README.txt" > nul
)

:: Zip package
echo [INFO] Creating ZIP package...
set ZIP_NAME=PDFAutoRotate_portable.zip
if exist "!ZIP_NAME!" del /f /q "!ZIP_NAME!"

powershell -Command "Add-Type -AssemblyName System.IO.Compression.FileSystem; [System.IO.Compression.ZipFile]::CreateFromDirectory('dist/PDFAutoRotate', '!ZIP_NAME!')"

if %ERRORLEVEL% neq 0 (
    echo [WARNING] Failed to create ZIP package.
) else (
    echo [INFO] ZIP package created: !ZIP_NAME!
    
    :: Copy to deliverables if folder exists
    set "DELIVERABLES_DIR=G:\%~1マイドライブ\Google Antigravity\deliverables"
    :: Check standard path
    set "DELIVERABLES_DIR=G:\マイドライブ\Google Antigravity\deliverables"
    if exist "!DELIVERABLES_DIR!" (
        echo [INFO] Copying to G Drive Deliverables folder...
        copy "!ZIP_NAME!" "!DELIVERABLES_DIR!\!ZIP_NAME!"
        echo [INFO] Copied to: !DELIVERABLES_DIR!\!ZIP_NAME!
    ) else (
        echo [INFO] Deliverables folder not found, keeping ZIP in project root only.
    )
)

echo ===================================================
echo   Build Completed Successfully!
echo ===================================================
