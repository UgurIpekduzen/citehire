"""The certificate authority and server certificate of the test machine."""

import datetime as dt
import ipaddress
import stat
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.x509.oid import ExtendedKeyUsageOID

from src import jitsi_cert

NOW = dt.datetime(2026, 11, 16, 12, 0, tzinfo=dt.UTC)


def load(path: Path) -> x509.Certificate:
    return x509.load_pem_x509_certificate(path.read_bytes())


def test_the_authority_and_the_certificate_are_made(tmp_path: Path) -> None:
    outcome = jitsi_cert.ensure(tmp_path, now=NOW)
    assert (outcome.authority, outcome.server) == ("created", "created")
    ca, server = load(tmp_path / "ca.crt"), load(tmp_path / "server.crt")
    assert server.issuer == ca.subject
    ca.public_key().verify(
        server.signature,
        server.tbs_certificate_bytes,
        padding.PKCS1v15(),
        server.signature_hash_algorithm,
    )


def test_the_authority_may_sign_only_the_local_names(tmp_path: Path) -> None:
    jitsi_cert.ensure(tmp_path, now=NOW)
    ca = load(tmp_path / "ca.crt")
    basic = ca.extensions.get_extension_for_class(x509.BasicConstraints)
    assert basic.critical and basic.value.ca and basic.value.path_length == 0
    limits = ca.extensions.get_extension_for_class(x509.NameConstraints)
    assert limits.critical
    permitted = limits.value.permitted_subtrees
    assert x509.DNSName("localhost") in permitted
    assert x509.IPAddress(ipaddress.ip_network("127.0.0.1/32")) in permitted


def test_the_server_certificate_names_the_host(tmp_path: Path) -> None:
    jitsi_cert.ensure(tmp_path, now=NOW)
    server = load(tmp_path / "server.crt")
    names = server.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value
    assert names.get_values_for_type(x509.IPAddress) == [
        ipaddress.ip_address("127.0.0.1")
    ]
    assert names.get_values_for_type(x509.DNSName) == ["localhost"]
    usage = server.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
    assert ExtendedKeyUsageOID.SERVER_AUTH in usage.value
    basic = server.extensions.get_extension_for_class(x509.BasicConstraints)
    assert not basic.value.ca
    assert server.not_valid_after_utc - NOW < dt.timedelta(days=366)


def test_the_private_keys_are_for_the_owner_only(tmp_path: Path) -> None:
    jitsi_cert.ensure(tmp_path, now=NOW)
    for name in ("ca.key", "server.key"):
        assert stat.S_IMODE((tmp_path / name).stat().st_mode) == 0o600, name


def test_what_exists_is_kept(tmp_path: Path) -> None:
    jitsi_cert.ensure(tmp_path, now=NOW)
    before = {n: (tmp_path / n).read_bytes() for n in ("ca.crt", "server.crt")}
    outcome = jitsi_cert.ensure(tmp_path, now=NOW + dt.timedelta(days=10))
    assert (outcome.authority, outcome.server) == ("kept", "kept")
    for name, data in before.items():
        assert (tmp_path / name).read_bytes() == data


def test_a_certificate_near_its_end_is_renewed_under_the_same_ca(
    tmp_path: Path,
) -> None:
    jitsi_cert.ensure(tmp_path, now=NOW)
    ca_before = (tmp_path / "ca.crt").read_bytes()
    old = (tmp_path / "server.crt").read_bytes()
    later = NOW + dt.timedelta(days=jitsi_cert.SERVER_DAYS - 10)
    outcome = jitsi_cert.ensure(tmp_path, now=later)
    assert (outcome.authority, outcome.server) == ("kept", "renewed")
    assert (tmp_path / "ca.crt").read_bytes() == ca_before
    assert (tmp_path / "server.crt").read_bytes() != old
    assert outcome.server_ends > later + dt.timedelta(days=300)


def test_another_host_makes_a_new_certificate(tmp_path: Path) -> None:
    jitsi_cert.ensure(tmp_path, now=NOW)
    outcome = jitsi_cert.ensure(tmp_path, host="127.0.0.2", now=NOW)
    assert outcome.server == "renewed"
    assert jitsi_cert.covers(load(tmp_path / "server.crt"), "127.0.0.2")


def test_half_an_authority_is_refused(tmp_path: Path) -> None:
    jitsi_cert.ensure(tmp_path, now=NOW)
    (tmp_path / "ca.key").unlink()
    with pytest.raises(ValueError, match="both exist"):
        jitsi_cert.ensure(tmp_path, now=NOW)


def test_the_report_holds_no_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert jitsi_cert.main(["--dir", str(tmp_path)]) == 0
    shown = capsys.readouterr().out
    assert "PRIVATE" not in shown and "BEGIN" not in shown
    assert "ca.crt" in shown and "valid until" in shown
