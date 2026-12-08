#!/usr/bin/env python3
"""App Store Connect's API, with the key in ~/.appstoreconnect/ (reps.env says its IDs).

    tools/asc.py certificates            list the signing certificates
    tools/asc.py revoke SERIAL           revoke the one with this serial number
    tools/asc.py register ID NAME        register an app ID (bundle identifier)
    tools/asc.py capability ID TYPE      turn a capability on for it (HEALTHKIT, ...)
    tools/asc.py distribution CSR OUT    an Apple Distribution certificate for a request
    tools/asc.py profile ID SERIAL NAME OUT   an App Store profile: that app, that certificate

Nothing here prints the key; each call signs a token that lasts 10 minutes.
"""

import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

KEPT = Path.home() / ".appstoreconnect"
API = "https://api.appstoreconnect.apple.com"


def settings() -> dict[str, str]:
    pairs = (line.split("=", 1) for line in (KEPT / "reps.env").read_text().splitlines()
             if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs}


def _part(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token() -> str:
    """Return a token for the API: ES256, signed with the key, good for 10 minutes."""
    ids = settings()
    key = serialization.load_pem_private_key(
        (KEPT / f"AuthKey_{ids['KEY_ID']}.p8").read_bytes(), password=None)
    head = {"alg": "ES256", "kid": ids["KEY_ID"], "typ": "JWT"}
    now = int(time.time())
    body = {"iss": ids["ISSUER_ID"], "iat": now, "exp": now + 600,
            "aud": "appstoreconnect-v1"}
    signed = f"{_part(json.dumps(head).encode())}.{_part(json.dumps(body).encode())}"
    r, s = decode_dss_signature(key.sign(signed.encode(), ec.ECDSA(hashes.SHA256())))
    return f"{signed}.{_part(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def call(method: str, path: str, sent: dict | None = None) -> dict:
    asked = urllib.request.Request(
        f"{API}{path}", method=method, data=json.dumps(sent).encode() if sent else None,
        headers={"Authorization": f"Bearer {token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(asked, timeout=30) as answer:
        text = answer.read()
    return json.loads(text) if text else {}


def certificates() -> list[dict]:
    return call("GET", "/v1/certificates?limit=200")["data"]


def main(args: list[str]) -> None:
    match args:
        case ["certificates"]:
            for each in certificates():
                kept = each["attributes"]
                print(kept["certificateType"], kept["serialNumber"], kept["expirationDate"],
                      kept["name"])
        case ["revoke", serial]:
            found = [each for each in certificates()
                     if each["attributes"]["serialNumber"].upper() == serial.upper()]
            if len(found) != 1:
                sys.exit(f"no certificate with serial {serial}")
            call("DELETE", f"/v1/certificates/{found[0]['id']}")
            print("revoked", serial)
        case ["register", identifier, name]:
            call("POST", "/v1/bundleIds", {"data": {"type": "bundleIds", "attributes": {
                "identifier": identifier, "name": name, "platform": "IOS"}}})
            print("registered", identifier)
        case ["capability", identifier, kind]:
            found = call("GET", f"/v1/bundleIds?filter[identifier]={identifier}")["data"]
            exact = [each for each in found if each["attributes"]["identifier"] == identifier]
            if len(exact) != 1:
                sys.exit(f"no app ID {identifier}")
            call("POST", "/v1/bundleIdCapabilities", {"data": {
                "type": "bundleIdCapabilities", "attributes": {"capabilityType": kind},
                "relationships": {"bundleId": {"data": {"type": "bundleIds",
                                                        "id": exact[0]["id"]}}}}})
            print(kind, "on for", identifier)
        case ["distribution", request, out]:
            made = call("POST", "/v1/certificates", {"data": {"type": "certificates",
                        "attributes": {"certificateType": "DISTRIBUTION",
                                       "csrContent": Path(request).read_text()}}})["data"]
            Path(out).write_bytes(base64.b64decode(made["attributes"]["certificateContent"]))
            print("certificate", made["attributes"]["serialNumber"], "->", out)
        case ["profile", identifier, serial, name, out]:
            app = [each for each in call("GET", f"/v1/bundleIds?filter[identifier]={identifier}")[
                "data"] if each["attributes"]["identifier"] == identifier][0]
            cert = [each for each in certificates()
                    if each["attributes"]["serialNumber"].upper() == serial.upper()][0]
            made = call("POST", "/v1/profiles", {"data": {"type": "profiles",
                        "attributes": {"name": name, "profileType": "IOS_APP_STORE"},
                        "relationships": {
                            "bundleId": {"data": {"type": "bundleIds", "id": app["id"]}},
                            "certificates": {"data": [{"type": "certificates",
                                                       "id": cert["id"]}]}}}})["data"]
            Path(out).write_bytes(base64.b64decode(made["attributes"]["profileContent"]))
            print("profile", made["attributes"]["uuid"], "->", out)
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
