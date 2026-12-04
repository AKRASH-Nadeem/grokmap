@echo off
rem Apply a bundle of commits from Claude and push it: apply-bundle.bat 34
rem Keep this file, grokmap-repo\ and the grokmap-update-N.bundle files in the same folder.
setlocal
if "%~1"=="" (echo Usage: apply-bundle.bat N   ^(for grokmap-update-N.bundle^) & goto :fail)
set "HERE=%~dp0"
set "BUNDLE=%HERE%grokmap-update-%~1.bundle"
cd /d "%HERE%grokmap-repo" || goto :fail
git diff --quiet && git diff --cached --quiet || (echo Working tree not clean: commit or stash your changes first. & goto :fail)
git bundle verify "%BUNDLE%" || goto :fail
git fetch origin || goto :fail
git fetch "%BUNDLE%" main:refs/bundles/u%~1 || goto :fail
git merge-base --is-ancestor origin/main refs/bundles/u%~1 || (echo Bundle not built on origin/main. Ask Claude to rebuild it on the latest main. & goto :fail)
for /f %%b in ('git rev-parse --abbrev-ref HEAD') do set "BRANCH=%%b"
git switch main || goto :fail
git merge --ff-only origin/main || goto :fail
git merge --ff-only refs/bundles/u%~1 || goto :fail
python -m pytest --version >nul 2>&1 && (python -m pytest -q -x || goto :fail)
python -m ruff --version >nul 2>&1 && (python -m ruff check src tests scripts || goto :fail)
git push origin main || goto :fail
if not "%BRANCH%"=="main" git switch "%BRANCH%"
if not exist "%HERE%applied" mkdir "%HERE%applied"
move "%BUNDLE%" "%HERE%applied\" >nul
if exist "%HERE%grokmap-update-%~1.bat" move "%HERE%grokmap-update-%~1.bat" "%HERE%applied\" >nul
echo All done.
timeout /t 6
exit /b 0
:fail
echo Something failed above. Take a screenshot of this window for Claude.
pause
exit /b 1
