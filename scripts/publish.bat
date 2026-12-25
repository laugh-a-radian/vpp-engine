@echo off
chcp 65001 >nul
REM Windows 一键发布到 GitHub
REM 用法: scripts\publish.bat [repo-name] [public|private]
REM 需先设置环境变量 GITHUB_TOKEN 或已安装并登录 gh CLI

set REPO=%1
if "%REPO%"=="" set REPO=vpp-engine
set VISIBILITY=%2
if "%VISIBILITY%"=="" set VISIBILITY=public

cd /d "%~dp0.."

echo ==^> [1/4] 运行黄金测试
python -m unittest discover -s tests
if errorlevel 1 goto :err

echo ==^> [2/4] 初始化本地仓库
if not exist .git (
  git init -b main
  git add -A
  git commit -m "feat: vpp-engine 0.2.0 中国式需求响应合规算法与结算引擎"
)

echo ==^> [3/4] 检测认证
where gh >nul 2>nul
if %errorlevel%==0 (
  gh auth status >nul 2>nul
  if %errorlevel%==0 (
    echo 使用 gh CLI 认证
    gh repo create %REPO% --%VISIBILITY% --source=. --remote=origin --push
    goto :done
  )
)

if "%GITHUB_TOKEN%"=="" (
  echo !! 未检测到 gh 登录或 GITHUB_TOKEN，无法自动建仓推送。
  echo    方式 A: gh auth login 后重跑
  echo    方式 B: set GITHUB_TOKEN=ghp_xxx 后重跑
  echo    本地仓库已初始化完成。
  exit /b 1
)

echo 使用 GITHUB_TOKEN 认证
for /f "delims=" %%u in ('curl -s -H "Authorization: Bearer %GITHUB_TOKEN%" https://api.github.com/user ^| python -c "import sys,json;print(json.load(sys.stdin)['login'])"') do set USER=%%u
curl -s -o nul -X POST https://api.github.com/user/repos -H "Authorization: Bearer %GITHUB_TOKEN%" -H "Accept: application/vnd.github+json" -d "{\"name\":\"%REPO%\",\"private\":false}"
git remote remove origin 2>nul
git remote add origin https://x-access-token:%GITHUB_TOKEN%@github.com/%USER%/%REPO%.git
git push -u origin main
goto :done

:err
echo 测试未通过，已中止发布
exit /b 1

:done
echo ==^> [4/4] 完成
