#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# 가상환경 없으면 자동 설치
if [ ! -d ".venv" ]; then
    echo "⚙️  첫 실행입니다. 환경을 설치합니다..."
    bash "$DIR/setup.sh"
fi

# venv Python 실행파일 찾기
VENV_PY=""
for candidate in .venv/bin/python3 .venv/bin/python; do
    if [ -f "$candidate" ]; then
        VENV_PY="$candidate"
        break
    fi
done

if [ -z "$VENV_PY" ]; then
    echo "❌ 가상환경 Python을 찾을 수 없습니다. setup.sh 를 다시 실행해주세요."
    exit 1
fi

"$VENV_PY" app.py
