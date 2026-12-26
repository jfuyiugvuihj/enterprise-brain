"""Select locally provisioned client identities without returning private material."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import ssl

from cryptography import x509
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.x509.oid import ExtendedKeyUsageOID
from fastapi import HTTPException


def local_file(name, extension):
    master = os.getenv("EB_CONNECTION_KEY")
    if master and re.fullmatch(r"[a-zA-Z0-9_-]{1,60}[.]" + extension, name or ""):
        root = Path(master).parent
        path = root / name
        try:
            if (path.is_file() and not path.is_symlink()
                    and path.resolve().parent == root.resolve()
                    and not path.samefile(master)):
                return path
        except OSError:
            pass
    raise HTTPException(403, "文件不在企业证书清单中，请联系管理员核对。")


def client_identity(cert, key=""):
    certificate = local_file(cert, "crt")
    private = local_file(key or certificate.stem + ".key", "key")
    try:
        identity = x509.load_pem_x509_certificate(certificate.read_bytes())
        now = datetime.now(timezone.utc)
        if not identity.not_valid_before_utc <= now < identity.not_valid_after_utc:
            raise ValueError()
        usage = identity.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
        if ExtendedKeyUsageOID.CLIENT_AUTH not in usage.value:
            raise ValueError()
        try:
            if identity.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
                raise ValueError()
        except x509.ExtensionNotFound:
            pass
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_cert_chain(
            certificate, private, password=lambda: b""
        )
    except (x509.ExtensionNotFound, ValueError, OSError, TypeError):
        raise HTTPException(403, "客户端证书不可用，请检查有效期、证书用途和配套密钥。") from None
    return dict(cert=certificate.name, key_file=private.name,
                certificate_id=identity.fingerprint(SHA256()).hex(),
                valid_until=identity.not_valid_after_utc.isoformat())


def choices():
    trust, clients = [], []
    master = os.getenv("EB_CONNECTION_KEY")
    if master:
        for f in sorted(Path(master).parent.glob("*.crt")):
            try:
                path = local_file(f.name, "crt")
                cert = x509.load_pem_x509_certificate(path.read_bytes())
                if cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
                    trust.append(f.name)
                    continue
            except x509.ExtensionNotFound:
                pass
            except (HTTPException, OSError, ValueError):
                continue
            try:
                info = client_identity(f.name)
                clients.append(dict(name=f.name, valid_until=info["valid_until"]))
            except HTTPException:
                continue
    return trust, clients


def verify_identity(config):
    # Existing approved connections predate identity pinning.
    if config.get("certificate_id"):
        current = client_identity(config["cert"], config["key_file"])
        if current["certificate_id"] != config["certificate_id"]:
            raise HTTPException(403, "客户端证书已更换，请重新申请授权和预演。")
