"""Run the local Review server with the team's VWorld settings."""
import argparse
import base64
import getpass
import hashlib
import json
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = Path.home() / ".config" / "finformfarm" / "age-identity.txt"


def decrypt_settings(encrypted, identity):
    data = encrypted.read_bytes()
    if data.lstrip().startswith(b"{"):
        try:
            from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            obj = json.loads(data)
            if (obj.get("version"), obj.get("kdf"), obj.get("cipher")) != (1, "scrypt-n32768-r8-p1", "AES-256-GCM"):
                raise ValueError
            decode = lambda value: base64.b64decode(value, validate=True)
            import keyring
            backend = keyring.get_keyring()
            backend_type = (type(backend).__module__, type(backend).__name__)
            if backend_type not in {
                ("keyring.backends.Windows", "WinVaultKeyring"),
                ("keyring.backends.macOS", "Keyring"),
                ("keyring.backends.SecretService", "Keyring"),
            }:
                raise ValueError
            account = hashlib.sha256(data).hexdigest()
            password = keyring.get_password("finformfarm.team-env", account)
            if password is None:
                password = getpass.getpass("Notion에서 복사한 복호화 암호: ")
            key = Scrypt(salt=decode(obj["salt"]), length=32, n=32768, r=8, p=1).derive(password.encode("utf-8"))
            plaintext = AESGCM(key).decrypt(decode(obj["nonce"]), decode(obj["ciphertext"]), b"URF-env-v1")
            keyring.set_password("finformfarm.team-env", account, password)
            return plaintext
        except Exception:
            raise ValueError("암호화 설정을 열 수 없습니다. 암호와 파일을 확인하세요.") from None
    identity = identity.expanduser().resolve()
    if not identity.is_file():
        raise ValueError("age 개인키 파일을 찾을 수 없습니다. 초기 설정 안내를 확인하세요.")
    try:
        completed = subprocess.run(
            ["age", "--decrypt", "--identity", str(identity), str(encrypted)],
            stdin=subprocess.DEVNULL, capture_output=True, check=False,
        )
    except OSError:
        raise ValueError("age를 설치하고 실행 경로를 확인하세요.") from None
    if completed.returncode:
        raise ValueError(".env.enc 복호화에 실패했습니다. 관리자에게 수신자 등록을 확인하세요.")
    return completed.stdout


def load_vworld(identity, encrypted_settings=None):
    from dotenv import dotenv_values

    local = ROOT / ".env"
    encrypted = ROOT / ".env.enc"
    try:
        if encrypted_settings is not None:
            settings = decrypt_settings(encrypted_settings.expanduser().resolve(), identity)
        elif local.is_file():
            settings = local.read_bytes()
        elif encrypted.is_file():
            settings = decrypt_settings(encrypted, identity)
        else:
            raise ValueError("저장소 루트에 .env 또는 .env.enc가 필요합니다.")
        values = dotenv_values(stream=StringIO(settings.decode("utf-8-sig")), interpolate=False)
    except UnicodeDecodeError:
        raise ValueError("환경변수 파일을 UTF-8로 저장하세요.") from None
    except OSError:
        raise ValueError("환경변수 파일을 읽을 수 없습니다.") from None

    key = values.get("v_world_api")
    if not key or any(char.isspace() or char == "\x00" for char in key):
        raise ValueError("유효한 v_world_api가 필요합니다.")
    domain = values.get("VWORLD_DOMAIN") or "http://localhost"
    if any(char.isspace() or char == "\x00" for char in domain):
        raise ValueError("설정 파일의 VWORLD_DOMAIN을 확인하세요.")
    settings = {
        "v_world_api": key,
        "VWORLD_DOMAIN": domain,
        "ATLAS_ENABLE_REFERENCE_WMS": "1",
    }
    address_key = values.get("road_add_search_api")
    if address_key:
        settings["road_add_search_api"] = address_key
    dart_key = values.get("DART_API_KEY")
    if dart_key and not any(char.isspace() or char == "\x00" for char in dart_key):
        settings["DART_API_KEY"] = dart_key
    return settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=Path, default=IDENTITY)
    parser.add_argument("--settings-file", type=Path, help="별도로 갱신한 암호화 설정 파일을 선택합니다.")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--check-wfs", action="store_true", help="구로구 WFS 경계 한 건만 확인")
    args = parser.parse_args()
    try:
        settings = load_vworld(args.identity, args.settings_file)
    except ImportError:
        print("python -m pip install -r requirements.txt를 먼저 실행하세요.", file=sys.stderr)
        return 1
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
