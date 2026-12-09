"""A certificate for the Jitsi server of our own, for a test machine.

The server's page is https, and a browser warns about the certificate it
makes for itself. This makes a small certificate authority of our own and a
certificate for 127.0.0.1 signed by it (`task jitsi-cert`), so a browser that
trusts the authority opens the page without a warning. The authority is
trusted by hand, once, on the machine where the browser runs; the commands
are printed.

The authority is limited to the names `localhost` and `127.0.0.1` (a name
constraint): a certificate it signs for any other name is refused by a
browser that honours the constraint, so its key, if it leaked, could not be
used to impersonate a real site. Keep `.jitsi-cert/` on this machine; it is
git-ignored.

What it does not do: put the authority into Windows, a browser or any other
store (a person does that), make a certificate for a public address (that is
Let's Encrypt, when the hosting is decided), or protect the keys beyond file
permissions (owner only). An authority that exists is never replaced, so a
trust set up once keeps working; the server certificate is made again when it
is missing, near its end or for another host.

The two files `server.crt` and `server.key` can instead come from `mkcert`
(which also puts its own authority into the machine's trust store with one
command): copy them over these, and `task jitsi-cert-install` gives them to
the server. They are kept while they name the host and are not near their end.
"""

import argparse
import datetime as dt
import ipaddress
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from src import private_file

ROOT = Path(__file__).resolve().parent.parent
DIRECTORY = ROOT / ".jitsi-cert"
# Five years for the authority (trusted once), one for the server
# certificate: a browser may refuse a certificate valid much longer.
CA_DAYS = 5 * 365
SERVER_DAYS = 365
# A server certificate this close to its end is made again.
RENEW_BEFORE_DAYS = 30
CA_NAME = "CiteHire local CA (test machine)"
# The only names the authority may sign for.
PERMITTED_DNS = "localhost"
PERMITTED_IP = "127.0.0.1/32"
KEY_BITS = 2048


@dataclass(frozen=True)
class Outcome:
    """What was done: "created", "renewed" or "kept", and when it ends."""

    authority: str
    server: str
    server_ends: dt.datetime


def now_utc() -> dt.datetime:
    """Return the current time in UTC."""
    return dt.datetime.now(dt.UTC)


def new_key() -> rsa.RSAPrivateKey:
    """Make a private key."""
    return rsa.generate_private_key(public_exponent=65537, key_size=KEY_BITS)


def write_private(path: Path, key: rsa.RSAPrivateKey) -> None:
    """Write a private key for the owner only; never to a readable file."""
    data = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "wb") as stream:
        # Closed to others before the key goes in.
        private_file.restrict(path)
        stream.write(data)


def write_certificate(path: Path, certificate: x509.Certificate) -> None:
    """Write a certificate (public, readable by anyone)."""
    path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    os.chmod(path, 0o644)


def make_authority(
    now: dt.datetime,
) -> tuple[rsa.RSAPrivateKey, x509.Certificate]:
    """Make the authority: a key and a self-signed certificate."""
    key = new_key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CA_NAME)])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=CA_DAYS))
        .add_extension(
            x509.BasicConstraints(ca=True, path_length=0), critical=True
        )
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.NameConstraints(
                permitted_subtrees=[
                    x509.DNSName(PERMITTED_DNS),
                    x509.IPAddress(ipaddress.ip_network(PERMITTED_IP)),
                ],
                excluded_subtrees=None,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return key, certificate


def make_server(
    host: str,
    authority_key: rsa.RSAPrivateKey,
    authority: x509.Certificate,
    now: dt.datetime,
) -> tuple[rsa.RSAPrivateKey, x509.Certificate]:
    """Make the server's key and a certificate for `host` signed by the CA."""
    key = new_key()
    names: list[x509.GeneralName] = [x509.DNSName(PERMITTED_DNS)]
    names.insert(0, x509.IPAddress(ipaddress.ip_address(host)))
    certificate = (
        x509.CertificateBuilder()
        .subject_name(
            x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
        )
        .issuer_name(authority.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=SERVER_DAYS))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(
            x509.BasicConstraints(ca=False, path_length=None), critical=True
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(
                authority_key.public_key()
            ),
            critical=False,
        )
        .sign(authority_key, hashes.SHA256())
    )
    return key, certificate


def load_certificate(path: Path) -> x509.Certificate:
    """Read a certificate from a PEM file."""
    return x509.load_pem_x509_certificate(path.read_bytes())


def covers(certificate: x509.Certificate, host: str) -> bool:
    """Return whether the certificate names the host (as an IP address)."""
    names = certificate.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value
    return ipaddress.ip_address(host) in names.get_values_for_type(
        x509.IPAddress
    )


def ensure(
    directory: Path = DIRECTORY,
    host: str = "127.0.0.1",
    now: dt.datetime | None = None,
) -> Outcome:
    """Make the authority and the server certificate when they are missing.

    An authority that exists is kept as it is. The server certificate is made
    again when it is missing, within `RENEW_BEFORE_DAYS` of its end, or not
    for `host`.

    Raises:
        ValueError: If the authority's key or certificate is there without
            the other (a half set is not repaired by guessing).
    """
    moment = now or now_utc()
    directory.mkdir(mode=0o700, exist_ok=True)
    ca_key_path, ca_path = directory / "ca.key", directory / "ca.crt"
    key_path, crt_path = directory / "server.key", directory / "server.crt"
    if ca_key_path.exists() != ca_path.exists():
        raise ValueError("ca.key and ca.crt must both exist or both not")
    if ca_path.exists():
        authority_state = "kept"
        authority = load_certificate(ca_path)
        authority_key = serialization.load_pem_private_key(
            ca_key_path.read_bytes(), password=None
        )
    else:
        authority_state = "created"
        authority_key, authority = make_authority(moment)
        write_private(ca_key_path, authority_key)
        write_certificate(ca_path, authority)
    server_state = "kept"
    if not (key_path.exists() and crt_path.exists()):
        server_state = "created"
    else:
        current = load_certificate(crt_path)
        ends = current.not_valid_after_utc
        soon = moment + dt.timedelta(days=RENEW_BEFORE_DAYS)
        if ends <= soon or not covers(current, host):
            server_state = "renewed"
    if server_state != "kept":
        server_key, server = make_server(
            host, authority_key, authority, moment
        )
        write_private(key_path, server_key)
        write_certificate(crt_path, server)
    ends = load_certificate(crt_path).not_valid_after_utc
    return Outcome(authority_state, server_state, ends)


def describe(outcome: Outcome, directory: Path) -> list[str]:
    """Say what happened and what to do next, without any key."""
    return [
        f"authority {outcome.authority} ({directory / 'ca.crt'})",
        f"server certificate {outcome.server}, valid until "
        f"{outcome.server_ends:%Y-%m-%d}",
        "Trust the authority once on the machine of the browser: import "
        "ca.crt into the trusted root certificates (see CLAUDE.md).",
    ]


def main(argv: list[str] | None = None) -> int:
    """Make the certificates in `.jitsi-cert/` and say what happened."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dir", type=Path, default=DIRECTORY)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)
    outcome = ensure(args.dir, args.host)
    print("\n".join(describe(outcome, args.dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
