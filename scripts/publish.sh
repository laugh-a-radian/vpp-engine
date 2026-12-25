#!/usr/bin/env bash
# 一键发布到 GitHub：初始化本地仓库 → 建仓 → 推送
# 用法：
#   export GITHUB_TOKEN=ghp_xxx       # 需 repo 权限的 Personal Access Token
#   bash scripts/publish.sh <repo-name> [public|private]
# 或先执行 gh auth login 后直接运行本脚本（无需 token 环境变量）

set -euo pipefail
cd "$(dirname "$0")/.."

REPO="${1:-vpp-engine}"
VISIBILITY="${2:-public}"

echo "==> [1/4] 运行黄金测试"
python -m unittest discover -s tests

echo "==> [2/4] 初始化本地仓库"
if [ ! -d .git ]; then
  git init -b main
  git add -A
  git commit -m "feat: vpp-engine 0.2.0 中国式需求响应合规算法与结算引擎"
else
  echo "已存在 .git，跳过初始化"
fi

echo "==> [3/4] 检测 GitHub 认证"
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  echo "使用 gh CLI 认证"
  if ! gh repo view "$REPO" >/dev/null 2>&1; then
    gh repo create "$REPO" --"$VISIBILITY" --source=. --remote=origin --push
  else
    git remote add origin "https://github.com/$(gh api user --jq .login)/$REPO.git" 2>/dev/null || true
    git push -u origin main
  fi
elif [ -n "${GITHUB_TOKEN:-}" ]; then
  echo "使用 GITHUB_TOKEN 认证"
  USER=$(curl -s -H "Authorization: Bearer $GITHUB_TOKEN" https://api.github.com/user | python -c "import sys,json;print(json.load(sys.stdin)['login'])")
  # 创建仓库（已存在则忽略）
  curl -s -o /dev/null -X POST https://api.github.com/user/repos \
    -H "Authorization: Bearer $GITHUB_TOKEN" \
    -H "Accept: application/vnd.github+json" \
    -d "{\"name\":\"$REPO\",\"private\":$([ "$VISIBILITY" = "private" ] && echo true || echo false)}" || true
  git remote remove origin 2>/dev/null || true
  git remote add origin "https://github.com/${USER}/${REPO}.git"
  # 用临时 header 推送，避免把 token 写入 .git/config
  AUTH=$(printf "x-access-token:%s" "$GITHUB_TOKEN" | base64 | tr -d '\n')
  git -c "http.extraheader=AUTHORIZATION: basic ${AUTH}" push -u origin main
else
  echo "!! 未检测到 gh 登录或 GITHUB_TOKEN，无法自动建仓推送。"
  echo "   方式 A: gh auth login 后重跑本脚本"
  echo "   方式 B: export GITHUB_TOKEN=ghp_xxx 后重跑本脚本"
  echo "   本地仓库已初始化完成，可手动 git remote add + git push。"
  exit 1
fi

echo "==> [4/4] 完成：https://github.com/$(git remote get-url origin | sed -E 's#.*github.com[:/]([^/]+/[^/]+).*#\1#')"
