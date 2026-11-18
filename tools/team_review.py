"""Run the local Review server with the project team's age-encrypted VWorld settings."""
import argparse
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = Path.home() / ".config" / "finformfarm" / "age-identity.txt"


def load_vworld(identity):
    encrypted = ROOT / ".env.enc"
    if not encrypted.is_file():
        raise ValueError("관리자가 암호화한 .env.enc가 필요합니다.")
    identity = identity.expanduser()
    if not identity.is_file():
        raise ValueError("age 개인키 파일을 찾을 수 없습니다. 초기 설정 안내를 확인하세요.")
    try:
        from dotenv import dotenv_values
    except ImportError:
        raise ValueError("python-dotenv가 필요합니다. 실행 안내의 초기 설정을 확인하세요.") from None
    try:
        completed = subprocess.run(
            ["age", "--decrypt", "--identity", str(identity), str(encrypted)],
            stdin=subprocess.DEVNULL, capture_output=True, check=False,
        )
    except OSError:
        raise ValueError("age를 설치하고 실행 경로를 확인하세요.") from None
    if completed.returncode:
        raise ValueError(".env.enc 복호화에 실패했습니다. 관리자에게 수신자 등록을 확인하세요.")
    try:
        values = dotenv_values(
            stream=StringIO(completed.stdout.decode("utf-8-sig")), interpolate=False,
        )
    except UnicodeDecodeError:
        raise ValueError("암호화할 환경변수 파일을 UTF-8로 저장하세요.") from None
    key = values.get("VWORLD_API_KEY")
    if not key or any(char.isspace() or char == "\x00" for char in key):
        raise ValueError(".env.enc에 유효한 VWORLD_API_KEY가 필요합니다.")
    domain = values.get("VWORLD_DOMAIN") or "http://localhost"
    if any(char.isspace() or char == "\x00" for char in domain):
        raise ValueError(".env.enc의 VWORLD_DOMAIN을 확인하세요.")
    return {
        "VWORLD_API_KEY": key,
        "VWORLD_DOMAIN": domain,
        "ATLAS_ENABLE_REFERENCE_WMS": "1",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=Path, default=IDENTITY)
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--check-wfs", action="store_true", help="구로구 WFS 경계 한 건만 확인")
    args = parser.parse_args()
    try:
        settings = load_vworld(args.identity)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    if args.check_wfs:
        from services.review_ui.reference_wfs import WfsUnavailable, get_district_reference

        os.environ.update(settings)
        try:
            get_district_reference()
        except WfsUnavailable as error:
            print(f"VWorld WFS 확인 실패 ({error})", file=sys.stderr)
            return 1
        print("VWorld WFS 확인 성공: 구로구 참고 경계(11530).")
        return 0
    return subprocess.call(
        [sys.executable, "-m", "services.review_ui.server", "--port", str(args.port)],
        cwd=ROOT, env={**os.environ, **settings},
    )


if __name__ == "__main__":
    raise SystemExit(main())
