"""P7M (PKCS#7 / CMS) extraction — parse signed envelopes and extract content + signer info."""

import base64
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from asn1crypto import cms, x509


MAX_UNWRAP_DEPTH = 10


@dataclass
class SignerDetails:
    common_name: str = ""
    organization: str = ""
    country: str = ""
    serial_number: str = ""  # fiscal code
    signing_time: str = ""

    def summary(self) -> str:
        parts = []
        if self.common_name:
            parts.append(f"Firmatario: {self.common_name}")
        if self.organization:
            parts.append(f"Organizzazione: {self.organization}")
        if self.country:
            parts.append(f"Paese: {self.country}")
        if self.serial_number:
            parts.append(f"Codice Fiscale: {self.serial_number}")
        if self.signing_time:
            parts.append(f"Data firma: {self.signing_time}")
        return "\n".join(parts) if parts else "Nessuna informazione firmatario"


@dataclass
class ExtractionResult:
    success: bool
    content: Optional[bytes] = None
    original_filename: str = ""
    signers: list[SignerDetails] = field(default_factory=list)
    error: str = ""


def _strip_pem(data: bytes) -> bytes:
    """Remove PEM headers/footers if present."""
    text = data.decode("ascii", errors="ignore")
    text = re.sub(r"-----BEGIN\s+(PKCS7|CMS)-----", "", text)
    text = re.sub(r"-----END\s+(PKCS7|CMS)-----", "", text)
    return text.strip().encode("ascii")


def _is_base64(data: bytes) -> bool:
    """Check if data looks like base64-encoded content."""
    # Skip if it starts with DER tag bytes (SEQUENCE)
    if data and data[0:1] == b"\x30":
        return False
    try:
        stripped = data.strip()
        # Check if it's valid base64 characters
        if re.match(rb"^[A-Za-z0-9+/\s]+=*\s*$", stripped):
            decoded = base64.b64decode(stripped, validate=True)
            return len(decoded) > 0
    except Exception:
        pass
    return False


def _decode_input(data: bytes) -> bytes:
    """Detect encoding (DER or base64) and return DER bytes."""
    # Check for PEM headers
    if b"BEGIN PKCS7" in data or b"BEGIN CMS" in data:
        stripped = _strip_pem(data)
        return base64.b64decode(stripped)
    # Check for base64
    if _is_base64(data):
        try:
            return base64.b64decode(data.strip())
        except Exception:
            pass
    # Assume DER
    return data


def _extract_signer_info(signer_info: cms.SignerInfo, certificates: list) -> SignerDetails:
    """Extract signer details from a SignerInfo + matching certificate."""
    details = SignerDetails()

    # Extract signing time from signed attributes
    if signer_info["signed_attrs"]:
        for attr in signer_info["signed_attrs"]:
            if attr["type"].dotted == "1.2.840.113549.1.9.5":  # signingTime
                try:
                    val = attr["values"][0].parsed
                    details.signing_time = str(val)
                except Exception:
                    pass

    # Match certificate by issuer + serial number
    sid = signer_info["sid"]
    if sid.name == "issuer_and_serial_number":
        target_serial = sid.chosen["serial_number"].native
        target_issuer = sid.chosen["issuer"].human_friendly
        for cert in certificates:
            if (cert.serial_number == target_serial
                    and cert.issuer.human_friendly == target_issuer):
                _fill_from_cert(details, cert)
                break
    return details


def _fill_from_cert(details: SignerDetails, cert: x509.Certificate) -> None:
    """Fill signer details from an X.509 certificate."""
    subject = cert.subject
    for attr_name, attr_value in subject.native.items():
        name_lower = attr_name.lower()
        if name_lower == "common_name":
            details.common_name = str(attr_value)
        elif name_lower == "organization_name":
            details.organization = str(attr_value)
        elif name_lower == "country_name":
            details.country = str(attr_value)
        elif name_lower == "serial_number":
            details.serial_number = str(attr_value)


def _unwrap_cms(data: bytes, signers: list[SignerDetails], depth: int = 0) -> Optional[bytes]:
    """Recursively unwrap CMS layers, collecting signer info at each level."""
    if depth > MAX_UNWRAP_DEPTH:
        return data

    try:
        content_info = cms.ContentInfo.load(data)
    except Exception:
        return data

    content_type = content_info["content_type"].native

    if content_type == "signed_data":
        raw_content = content_info["content"]
        signed_data = raw_content.parsed if hasattr(raw_content, "parsed") else raw_content
        # Extract certificates
        certs = []
        if signed_data["certificates"]:
            for cert_choice in signed_data["certificates"]:
                if cert_choice.name == "certificate":
                    certs.append(cert_choice.chosen)

        # Extract signer info
        for si in signed_data["signer_infos"]:
            signers.append(_extract_signer_info(si, certs))

        # Get encapsulated content
        encap = signed_data["encap_content_info"]
        if encap["content"] is None:
            return None  # Detached signature

        inner_bytes = encap["content"].native
        # Try to unwrap further (nested signatures)
        return _unwrap_cms(inner_bytes, signers, depth + 1)

    elif content_type == "data":
        return content_info["content"].native

    return data


def _guess_inner_filename(p7m_path: str) -> str:
    """Guess the inner filename by stripping .p7m extension."""
    name = Path(p7m_path).name
    if name.lower().endswith(".p7m"):
        return name[:-4]
    return name


def extract_p7m(file_path: str) -> ExtractionResult:
    """Extract content and signer info from a .p7m file."""
    try:
        raw = Path(file_path).read_bytes()
    except OSError as e:
        return ExtractionResult(success=False, error=f"Impossibile leggere il file: {e}")

    if not raw:
        return ExtractionResult(success=False, error="Il file è vuoto")

    try:
        der_data = _decode_input(raw)
    except Exception as e:
        return ExtractionResult(success=False, error=f"Errore decodifica: {e}")

    signers: list[SignerDetails] = []
    try:
        content = _unwrap_cms(der_data, signers)
    except Exception as e:
        return ExtractionResult(success=False, error=f"Errore parsing CMS/PKCS#7: {e}")

    if content is None:
        return ExtractionResult(
            success=False,
            signers=signers,
            error="Firma detached: il contenuto non è incluso nel file .p7m",
        )

    return ExtractionResult(
        success=True,
        content=content,
        original_filename=_guess_inner_filename(file_path),
        signers=signers,
    )
