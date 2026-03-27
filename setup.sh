#!/bin/bash
# 건축물대장 앱 초기 설치 스크립트

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo "=== 건축물대장 앱 설치 ==="

# Python 3 확인
if ! command -v python3 &>/dev/null; then
    echo "❌ Python 3이 설치되어 있지 않습니다."
    echo "   https://www.python.org/downloads/ 에서 설치해주세요."
    exit 1
fi

PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "✅ Python $PY_VER 감지됨"

# 가상환경 생성
if [ ! -d ".venv" ]; then
    echo "📦 가상환경 생성 중..."
    python3 -m venv .venv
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
    echo "❌ 가상환경 Python을 찾을 수 없습니다."
    exit 1
fi

# pip 부트스트랩 (없을 경우 대비)
echo "📦 pip 확인 중..."
"$VENV_PY" -m ensurepip --upgrade -q 2>/dev/null || true

# 패키지 설치
echo "📦 패키지 설치 중 (httpx, pydantic)..."
"$VENV_PY" -m pip install -r requirements.txt -q

echo ""
echo "✅ 설치 완료! run.sh 를 실행하여 앱을 시작하세요."
