#!/usr/bin/env bash
# 一键安装依赖并跑数据源连通测试
set -euo pipefail

cd "$(dirname "$0")/.."

PY=${PY:-python3.12}
if ! command -v "$PY" >/dev/null 2>&1; then
  PY=python3
fi

echo "==> 使用 $($PY --version)"

if [ ! -d .venv ]; then
  echo "==> 创建虚拟环境 .venv"
  "$PY" -m venv .venv
fi

# shellcheck source=/dev/null
source .venv/bin/activate

echo "==> 升级 pip"
pip install -q --upgrade pip

echo "==> 安装项目依赖（首次安装 akshare/pandas 较慢）"
pip install -q -e .

echo "==> 测试 akshare 数据源"
python -m app.fetcher.akshare_source --test || echo "  akshare 失败，将依赖新浪备源"

echo "==> 测试新浪数据源"
python -m app.fetcher.sina_source --test

echo ""
echo "==> 全部就绪。下一步："
echo "  1. cp config.example.yaml config.yaml"
echo "  2. 编辑 config.yaml，填入企微 webhook_key"
echo "  3. .venv/bin/python -m app.notifier.wechat_work --test   # 验证推送"
echo "  4. .venv/bin/python -m app.main                          # 启动服务"
