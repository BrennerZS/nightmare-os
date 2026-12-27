#!/usr/bin/env python3
"""Owner's tool. Run it on a device of YOURS (a computer, or Termux on the phone), never inside CI.

  access_codes.py keygen ~/nightmare-chave        private key + access.pub (put only access.pub in the repo)
  access_codes.py issue ~/nightmare-chave NM-XXXX-XXXX-XXXX 2027-12-31
"""

import base64
import datetime as dt
import subprocess
import sys
import tempfile
from pathlib import Path


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "keygen":
        d = Path(argv[1])
        d.mkdir(parents=True, exist_ok=True)
        key = d / "access.key"
        if key.exists():
            print("a chave ja existe; nada foi alterado", file=sys.stderr)
            return 1
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(key)], check=True)
        key.chmod(0o600)
        subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(d / "access.pub")], check=True)
        print(f"privada (guarde e nao envie a ninguem): {key}\npublica (vai para store/airootfs/etc/nightmare/access.pub): {d / 'access.pub'}")
        return 0
    if len(argv) == 4 and argv[0] == "issue":
        key, nid, until = Path(argv[1]) / "access.key", argv[2].upper(), argv[3]
        dt.date.fromisoformat(until)
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "p"
            p.write_bytes(f"{nid}|{until}".encode("ascii"))
            subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", str(key), "-rawin", "-in", str(p), "-out", str(p) + ".sig"], check=True)
            print(b64(p.read_bytes()) + "." + b64(Path(str(p) + ".sig").read_bytes()))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
