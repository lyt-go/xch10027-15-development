#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
# 有的环境使用 --without-pip 预置依赖的 venv，没有 pip 时跳过安装直接启动。
if [ -x .venv/bin/pip ]; then
  .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
