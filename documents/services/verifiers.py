"""Verifier registry: automated source checks where a programmatic
pattern exists.

Verified live contracts (2026-11):

- UV (seu.uv.es): ``GET webges.uv.es/uvEntreuWeb/visualizadorHuella.jsp
  ?identificador=<Id>&huella=<Cod.Verificació>`` returns the signed
  electronic document as ``%PDF`` on success, or the SEU login HTML on
  failure. No captcha, no session.
- GVA (tramita.gva.es): JSF POST + ptt-captcha — GET returns the form
  shell; the check honestly reports ``no_success_marker``.
- telc (results.telc.net): two-step JSON API —
  ``GET /api/results/loopkup/{attendeeId}/pruefung/{examDate}/birthdate/{dob}?type={digital|paper}``
  then ``GET /api/results/certificate/{iid}/pruefungen/{examId}/teilnehmer/{aid}``;
  dates are DD.MM.YYYY. Digital tried first, paper as fallback.
- Cambridge RVS and Oxford resultsverification.oup.com require
  registered accounts / JS apps — not in the registry (manual confirm).

Unknown domains are never fetched (SSRF allowlist).
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from django.utils import timezone
from pypdf import PdfReader

from documents.models import Certificate
from documents.services.verification import verification_url_host

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 512_000

# Markers that indicate the source positively confirmed the document.
_SUCCESS_MARKERS = (
    "s'ha verificat",
    "documento válido",
    "documento valido",
    "certificat vàlid",
    "certificado válido",
    "verification successful",
    "certificate verified",
    "es válido",
    "es valid",
)

UV_VERIFY_URL = (
    "https://webges.uv.es/uvEntreuWeb/visualizadorHuella.jsp"
    "?identificador={document_id}&huella={code}&enviarHuella=Cercar"
    "&idiomaActual=ca_ES"
)

# Public alias for seed/configuration use.
SUCCESS_MARKERS = _SUCCESS_MARKERS


@dataclass
class VerificationOutcome:
    ok: bool
    detail: str
    evidence: dict[str, Any] = field(default_factory=dict)


# Outcome classes beyond ok/fail, recorded in evidence for reviewers.
OUTCOME_NOT_SHARED = "not_shared"
OUTCOME_AUTH_FAILED = "auth_failed"
OUTCOME_AUTH_NOT_CONFIGURED = "auth_not_configured"
OUTCOME_MISSING_INPUT = "missing_input"


def _resolve_auth(auth_spec: dict[str, Any] | None) -> tuple[dict[str, str], str | None]:
    """Resolve credential env-var names to values. Returns (headers, error).

    Never returns or logs secret values; callers must only record the
    env-var names in evidence.
    """
    spec = auth_spec or {}
    auth_type = str(spec.get("type") or "")
    if not auth_type:
        return {}, None
    if auth_type == "api_key":
        key_env = str(spec.get("key_env") or "")
        value = os.environ.get(key_env, "")
        if not value:
            return {}, OUTCOME_AUTH_NOT_CONFIGURED
        header = str(spec.get("header") or "Authorization")
        prefix = str(spec.get("prefix") or "Bearer ")
        return {header: f"{prefix}{value}"}, None
    if auth_type == "env":
        username_env = str(spec.get("username_env") or "")
        password_env = str(spec.get("password_env") or "")
        username = os.environ.get(username_env, "")
        password = os.environ.get(password_env, "")
        if not username or not password:
            return {}, OUTCOME_AUTH_NOT_CONFIGURED
        import base64

        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        return {"Authorization": f"Basic {token}"}, None
    return {}, OUTCOME_AUTH_NOT_CONFIGURED


def _render_template_fields(template: str, certificate: Certificate) -> dict[str, str]:
    """Render a 'k=v&k2=v2' style template into a params dict."""
    rendered = _render_url_template(template, certificate)
    if not rendered:
        return {}
    from urllib.parse import parse_qsl

    return dict(parse_qsl(rendered, keep_blank_values=True))


def _request(
    method: str,
    url: str,
    *,
    params: dict[str, str] | None = None,
    json_body: Any = None,
    form_body: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> tuple[httpx.Response | None, dict[str, Any], str | None]:
    evidence: dict[str, Any] = {"method": method, "url": url}
    if params:
        evidence["params"] = sorted(params.keys())
    try:
        kwargs: dict[str, Any] = {}
        if params:
            kwargs["params"] = params
        if headers:
            kwargs["headers"] = headers
        with httpx.Client(
            timeout=timeout,
            headers={
                "User-Agent": "paperless-certs-verifier/1.0",
                **(headers or {}),
            },
            follow_redirects=True,
        ) as client:
            if method == "GET":
                response = client.get(url, **kwargs)
            else:
                response = client.request(method, url, json=json_body, data=form_body, **kwargs)
    except httpx.HTTPError as exc:
        evidence["error"] = str(exc)[:200]
        return None, evidence, "unreachable"
    evidence["http_status"] = response.status_code
    evidence["content_type"] = response.headers.get("content-type", "")
    return response, evidence, None


def _get(
    url: str, timeout: float = REQUEST_TIMEOUT_SECONDS
) -> tuple[httpx.Response | None, dict[str, Any], str | None]:
    evidence: dict[str, Any] = {"method": "GET", "url": url}
    try:
        with httpx.Client(
            timeout=timeout,
            headers={"User-Agent": "paperless-certs-verifier/1.0"},
            follow_redirects=True,
        ) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        evidence["error"] = str(exc)[:200]
        return None, evidence, "unreachable"
    evidence["http_status"] = response.status_code
    evidence["content_type"] = response.headers.get("content-type", "")
    return response, evidence, None


def _csv_get_verify(certificate: Certificate) -> VerificationOutcome:
    """GET the verification URL and look for a success marker."""
    url = certificate.verification_url
    response, evidence, error = _get(url)
    if response is None:
        return VerificationOutcome(False, error or "unreachable", evidence)

    body = response.content[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace").lower()
    evidence["body_snippet"] = body[:400]
    for marker in _SUCCESS_MARKERS:
        if marker in body:
            return VerificationOutcome(True, f"success_marker:{marker}", evidence)
    return VerificationOutcome(False, "no_success_marker", evidence)


def _uv_verify(certificate: Certificate) -> VerificationOutcome:
    """UV: visualizadorHuella.jsp returns the signed PDF on success."""
    document_id = (certificate.verification_evidence or {}).get("document_id")
    code = certificate.verification_code
    if not document_id or not code:
        return VerificationOutcome(
            False,
            "missing_document_id",
            {"method": "GET", "reason": "Id: or Cod. Verificació not captured"},
        )
    url = UV_VERIFY_URL.format(document_id=document_id, code=code)
    response, evidence, error = _get(url)
    if response is None:
        return VerificationOutcome(False, error or "unreachable", evidence)

    is_pdf = response.content[:5] == b"%PDF-"
    evidence["is_pdf"] = is_pdf
    if not is_pdf:
        return VerificationOutcome(False, "no_pdf_returned", evidence)

    summary = _pdf_summary(response.content, code)
    evidence["pdf"] = summary
    return VerificationOutcome(True, "signed_pdf_returned", evidence)


def _pdf_summary(content: bytes, code: str) -> dict[str, Any]:
    """Extract displayable facts from the verified source document."""
    summary: dict[str, Any] = {
        "sha256": hashlib.sha256(content).hexdigest()[:16],
        "bytes": len(content),
    }
    try:
        reader = PdfReader(io.BytesIO(content))
        summary["pages"] = len(reader.pages)
        info = reader.metadata or {}
        for key in ("Title", "Author", "Creator", "Producer"):
            value = info.get(f"/{key}") or info.get(key)
            if value:
                summary[key.lower()] = str(value)[:200]
        # Confirm the returned document actually carries the queried code.
        if code:
            text = ""
            for page in reader.pages[:3]:
                text += (page.extract_text() or "") + "\n"
            summary["code_found_in_document"] = code in text
    except Exception as exc:
        summary["parse_error"] = str(exc)[:200]
    return summary


Verifier = Callable[[Certificate], VerificationOutcome]

GOETHE_VERIFY_BASE = "https://verify.goethe.de/sap/opu/odata/sap/ZOSKA_CERT_VERIFY_SRV"


def _ev_value(certificate: Certificate, key: str) -> str:
    return str((certificate.verification_evidence or {}).get(key) or "")


def _iso_date_param(value: str) -> str:
    """Normalize a date-ish value to datetime'YYYY-MM-DDT00:00:00'."""
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", value or "")
    if match:
        return f"datetime'{match.group(1)}-{match.group(2)}-{match.group(3)}T00:00:00'"
    match = re.search(r"(\d{2})[/.-](\d{2})[/.-](\d{4})", value or "")
    if match:
        return f"datetime'{match.group(3)}-{match.group(2)}-{match.group(1)}T00:00:00'"
    return ""


def _goethe_verify(certificate: Certificate) -> VerificationOutcome:
    """Goethe-Institut OData certificate verification.

    GetCertificateFuncImport(CertNr, StBirthday, CertDate) returns the
    stored certificate fields; VerifyResult codes: valid/invalid/error.
    Requires the certificate number, holder birthday and issue date —
    birthday comes from verification_evidence when extraction captured it.
    """
    cert_nr = certificate.verification_code or ""
    birthday = _ev_value(certificate, "date_of_birth")
    cert_date = certificate.issue_date.isoformat() if certificate.issue_date else ""
    missing = [
        name
        for name, value in (
            ("verification_code", cert_nr),
            ("date_of_birth", birthday),
            ("issue_date", cert_date),
        )
        if not value
    ]
    if missing:
        return VerificationOutcome(
            False,
            OUTCOME_MISSING_INPUT,
            {"method": "POST", "missing": missing},
        )
    bday = _iso_date_param(birthday)
    cdate = _iso_date_param(cert_date)
    if not bday or not cdate:
        return VerificationOutcome(
            False,
            OUTCOME_MISSING_INPUT,
            {"method": "POST", "missing": ["date_of_birth", "issue_date"]},
        )
    url = (
        f"{GOETHE_VERIFY_BASE}/GetCertificateFuncImport"
        f"?StBirthday={bday}&CertDate={cdate}&CertNr='{cert_nr}'"
    )
    headers = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
    response, evidence, error = _request("POST", url, headers=headers)
    evidence["channel"] = "goethe_odata"
    if response is None:
        return VerificationOutcome(False, error or "unreachable", evidence)
    try:
        payload = response.json().get("d", response.json())
    except ValueError:
        return VerificationOutcome(False, "invalid_json", evidence)
    verify_result = str(payload.get("VerifyResult") or "")
    evidence["verify_result"] = verify_result
    evidence["returned_fields"] = sorted(payload.keys())
    if verify_result.upper() in {"E", "ERROR"}:
        return VerificationOutcome(False, "source_error", evidence)
    if verify_result.upper() not in {"V", "VALID", "OK"}:
        return VerificationOutcome(False, f"verify_result:{verify_result or 'empty'}", evidence)

    comparison = _compare_json_fields(
        certificate,
        payload,
        {
            "student_name": "StName",
            "certificate_code": "CertNr",
            "issue_date": "CertDate",
        },
    )
    evidence["source_comparison"] = comparison
    return VerificationOutcome(True, "odata_verify_result_valid", evidence)


def _cervantes_csv_verify(certificate: Certificate) -> VerificationOutcome:
    """Instituto Cervantes CSV check on csv.cervantes.es.

    ASP.NET WebForms: GET the form for __VIEWSTATE, then POST txtCsv.
    A valid CSV renders the original signed certificate page.
    """
    code = certificate.verification_code or ""
    if not code:
        return VerificationOutcome(
            False, OUTCOME_MISSING_INPUT, {"method": "POST", "missing": ["verification_code"]}
        )
    base = "https://csv.cervantes.es/"
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) paperless-certs-verifier/1.0",
        "Referer": base,
    }
    response, evidence, error = _request("GET", base, headers=headers)
    evidence["channel"] = "cervantes_csv"
    if response is None:
        return VerificationOutcome(False, error or "unreachable", evidence)
    viewstate = re.search(r'name="__VIEWSTATE"[^>]*value="([^"]+)"', response.text)
    event_validation = re.search(r'name="__EVENTVALIDATION"[^>]*value="([^"]+)"', response.text)
    if not viewstate:
        return VerificationOutcome(False, "no_viewstate", evidence)
    form = {
        "__VIEWSTATE": viewstate.group(1),
        "__VIEWSTATEGENERATOR": (
            re.search(r'name="__VIEWSTATEGENERATOR"[^>]*value="([^"]+)"', response.text)
            or [None, ""]
        )[1]
        if re.search(r'name="__VIEWSTATEGENERATOR"[^>]*value="([^"]+)"', response.text)
        else "",
        "__EVENTVALIDATION": event_validation.group(1) if event_validation else "",
        "ctl00$ContentPlaceHolder1$txtCsv": code,
        "ctl00$ContentPlaceHolder1$btEnviar": "Consultar",
    }
    response2, evidence2, error2 = _request("POST", base, form_body=form, headers=headers)
    evidence.update(evidence2)
    if response2 is None:
        return VerificationOutcome(False, error2 or "unreachable", evidence)
    text = response2.text
    evidence["body_snippet"] = text[:400]
    lowered = text.lower()
    if "no se ha encontrado" in lowered or "no válido" in lowered or "not found" in lowered:
        return VerificationOutcome(False, "code_not_found", evidence)
    if "certificado" in lowered or "calificaciones" in lowered or code.lower() in lowered:
        comparison = _compare_html_fields(
            certificate,
            text,
            {
                "student_name": r"(?:Nombre|Name|Alumno)[^<]{0,40}<[^>]*>\s*([^<]{3,80})",
                "certificate_code": rf"({re.escape(code)})",
            },
        )
        evidence["source_comparison"] = comparison
        return VerificationOutcome(True, "csv_confirmed", evidence)
    return VerificationOutcome(False, "no_success_marker", evidence)


def _siele_verify(certificate: Certificate) -> VerificationOutcome:
    """SIELE code check: siele.org/comprobar-certificado (Liferay/JSF).

    A valid code triggers a PDF download of the certificate. The portlet
    requires a session; we GET the page for cookies+view state then POST
    the search form.
    """
    code = certificate.verification_code or ""
    if not code:
        return VerificationOutcome(
            False, OUTCOME_MISSING_INPUT, {"method": "POST", "missing": ["verification_code"]}
        )
    url = "https://siele.org/comprobar-certificado"
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) paperless-certs-verifier/1.0"}
    with httpx.Client(
        timeout=REQUEST_TIMEOUT_SECONDS, headers=headers, follow_redirects=True
    ) as client:
        try:
            page = client.get(url)
        except httpx.HTTPError as exc:
            return VerificationOutcome(False, "unreachable", {"error": str(exc)[:200]})
        evidence: dict[str, Any] = {"method": "POST", "channel": "siele_portal"}
        form_id = "_diplomaportlet_WAR_sielemanagerportlet_searchForm"
        action_match = re.search(
            rf'<form[^>]*id="{re.escape(form_id)}"[^>]*action="([^"]+)"', page.text
        )
        action = action_match.group(1).replace("&amp;", "&") if action_match else url
        fields = {
            "codeDiploma": code,
            "_diplomaportlet_WAR_sielemanagerportlet_formDate": "",
        }
        try:
            response = client.post(action, data=fields)
        except httpx.HTTPError as exc:
            evidence["error"] = str(exc)[:200]
            return VerificationOutcome(False, "unreachable", evidence)
    evidence["http_status"] = response.status_code
    evidence["content_type"] = response.headers.get("content-type", "")
    is_pdf = response.content[:5] == b"%PDF-"
    evidence["is_pdf"] = is_pdf
    if is_pdf:
        evidence["pdf"] = _pdf_summary(response.content, code)
        return VerificationOutcome(True, "certificate_pdf_returned", evidence)
    body = response.content[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace").lower()
    evidence["body_snippet"] = body[:400]
    return VerificationOutcome(False, "no_pdf_returned", evidence)


def _celu_verify(certificate: Certificate) -> VerificationOutcome:
    """CELU public consultation: sistemacelu.cin.edu.ar/consulta.php.

    Requires documento (ID number), apellido and código de verificación.
    """
    doc_number = _ev_value(certificate, "document_number") or certificate.student_name
    code = certificate.verification_code or ""
    missing = [
        name
        for name, value in (
            ("document_number", doc_number),
            ("verification_code", code),
        )
        if not value
    ]
    if missing:
        return VerificationOutcome(
            False, OUTCOME_MISSING_INPUT, {"method": "POST", "missing": missing}
        )
    url = "https://sistemacelu.cin.edu.ar/consulta.php"
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) paperless-certs-verifier/1.0"}
    response, evidence, error = _request(
        "POST",
        url,
        form_body={
            "documento": doc_number,
            "apellido": certificate.student_name or "",
            "codigo": code,
        },
        headers=headers,
    )
    evidence["channel"] = "celu_portal"
    if response is None:
        return VerificationOutcome(False, error or "unreachable", evidence)
    body = response.content[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace").lower()
    evidence["body_snippet"] = body[:400]
    if "no se encontr" in body or "inválid" in body or "no existe" in body:
        return VerificationOutcome(False, "not_found", evidence)
    if "certific" in body or "nivel" in body or "aprob" in body:
        comparison = _compare_html_fields(
            certificate,
            body,
            {
                "student_name": r"(?:Apellido|Nombre)[^<]{0,30}<[^>]*>\s*([^<]{3,80})",
                "certificate_code": rf"({re.escape(code)})",
            },
        )
        evidence["source_comparison"] = comparison
        return VerificationOutcome(True, "consulta_confirmed", evidence)
    return VerificationOutcome(False, "no_success_marker", evidence)


def _cils_verify(certificate: Certificate) -> VerificationOutcome:
    """CILS (Università per Stranieri di Siena) result lookup.

    online.unistrasi.it/riscils.asp accepts matricola + data di nascita
    and returns the riepilogo (provisional certificate) document.
    """
    matricola = _ev_value(certificate, "matricola") or certificate.verification_code or ""
    dob = _ev_value(certificate, "date_of_birth")
    missing = [
        name for name, value in (("matricola", matricola), ("date_of_birth", dob)) if not value
    ]
    if missing:
        return VerificationOutcome(
            False, OUTCOME_MISSING_INPUT, {"method": "POST", "missing": missing}
        )
    dob_iso = _iso_date_param(dob)
    dob_day = dob_iso[9:11] if dob_iso else ""
    dob_month = dob_iso[6:8] if dob_iso else ""
    dob_year = dob_iso[0:4] if dob_iso else ""
    url = "https://online.unistrasi.it/riscils.asp"
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) paperless-certs-verifier/1.0"}
    response, evidence, error = _request(
        "POST",
        url,
        form_body={
            "matricola": matricola,
            "giorno": dob_day,
            "mese": dob_month,
            "anno": dob_year,
        },
        headers=headers,
    )
    evidence["channel"] = "cils_portal"
    if response is None:
        return VerificationOutcome(False, error or "unreachable", evidence)
    body = response.content[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace").lower()
    evidence["body_snippet"] = body[:400]
    if "non trov" in body or "non esist" in body or "errore" in body[:200]:
        return VerificationOutcome(False, "not_found", evidence)
    if "riepilogo" in body or "certific" in body or "cils" in body:
        return VerificationOutcome(True, "result_confirmed", evidence)
    return VerificationOutcome(False, "no_success_marker", evidence)


TELC_VERIFY_BASE = "https://results.telc.net/api/results"


def _de_date_param(value) -> str:
    """Normalize a date-ish value to the telc portal format DD.MM.YYYY."""
    if hasattr(value, "strftime"):
        return value.strftime("%d.%m.%Y")
    text = str(value or "")
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return f"{match.group(3)}.{match.group(2)}.{match.group(1)}"
    match = re.search(r"(\d{2})[/.](\d{2})[/.](\d{4})", text)
    if match:
        return f"{match.group(1)}.{match.group(2)}.{match.group(3)}"
    return ""


def _telc_verify(certificate: Certificate) -> VerificationOutcome:
    """telc results portal (results.telc.net).

    Two-step JSON API used by the Vue frontend:
    GET /api/results/loopkup/{attendeeId}/pruefung/{examDate}/birthdate/{dob}?type={paper|digital}
    then GET /api/results/certificate/{iid}/pruefungen/{examId}/teilnehmer/{attendeeId}.
    Dates are DD.MM.YYYY; ``type`` distinguishes digital vs paper certificates —
    digital is tried first (standard since 2026), paper as fallback.
    """
    attendee_id = (
        certificate.verification_code
        or _ev_value(certificate, "matricola")
        or _ev_value(certificate, "document_number")
    )
    dob = _de_date_param(_ev_value(certificate, "date_of_birth"))
    exam_date = _de_date_param(certificate.issue_date)
    missing = [
        name
        for name, value in (
            ("attendee_id", attendee_id),
            ("date_of_birth", dob),
            ("issue_date", exam_date),
        )
        if not value
    ]
    if missing:
        return VerificationOutcome(
            False, OUTCOME_MISSING_INPUT, {"method": "GET", "missing": missing}
        )
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) paperless-certs-verifier/1.0"}
    evidence: dict[str, Any] = {"method": "GET", "channel": "telc_results"}
    lookup_payload: dict[str, Any] | None = None
    cert_type = ""
    last_status = 0
    for candidate_type in ("digital", "paper"):
        url = (
            f"{TELC_VERIFY_BASE}/loopkup/{attendee_id}"
            f"/pruefung/{exam_date}/birthdate/{dob}?type={candidate_type}"
        )
        response, ev, error = _request("GET", url, headers=headers)
        evidence.update(ev)
        evidence["lookup_url"] = url
        if response is None:
            return VerificationOutcome(False, error or "unreachable", evidence)
        last_status = response.status_code
        try:
            payload = response.json()
        except ValueError:
            return VerificationOutcome(False, "invalid_json", evidence)
        evidence["lookup_status"] = last_status
        evidence["lookup_body"] = payload if isinstance(payload, dict) else str(payload)[:200]
        if last_status == 404:
            continue
        if last_status != 200:
            return VerificationOutcome(False, f"lookup_http_{last_status}", evidence)
        lookup_payload = payload if isinstance(payload, dict) else {}
        cert_type = candidate_type
        break
    if lookup_payload is None:
        evidence["attempted_types"] = ["digital", "paper"]
        return VerificationOutcome(False, "not_found", evidence)
    evidence["cert_type"] = cert_type

    iid = lookup_payload.get("examinationInstituteId") or lookup_payload.get(
        "examination_institute_id"
    )
    exam_id = lookup_payload.get("examId") or lookup_payload.get("exam_id")
    aid = lookup_payload.get("attendeeId") or lookup_payload.get("attendee_id") or attendee_id
    if not (iid and exam_id):
        # Lookup succeeded but did not expose the ids needed for step 2.
        evidence["lookup_keys"] = sorted(lookup_payload.keys())
        return VerificationOutcome(True, "lookup_confirmed", evidence)
    cert_url = f"{TELC_VERIFY_BASE}/certificate/{iid}/pruefungen/{exam_id}/teilnehmer/{aid}"
    response2, ev2, error2 = _request("GET", cert_url, headers=headers)
    evidence.update(ev2)
    if response2 is None:
        return VerificationOutcome(False, error2 or "unreachable", evidence)
    evidence["cert_http_status"] = response2.status_code
    if response2.status_code != 200:
        return VerificationOutcome(True, "lookup_confirmed", evidence)
    try:
        cert_payload = response2.json()
    except ValueError:
        cert_payload = {}
    evidence["cert_keys"] = sorted(cert_payload.keys()) if isinstance(cert_payload, dict) else []
    comparison = _compare_json_fields(
        certificate,
        cert_payload,
        {
            "student_name": "name",
            "certificate_code": "attendeeId",
        },
    )
    if comparison["status"] == "unavailable":
        # Field names differ per cert type; record keys only.
        comparison = {"status": "unavailable", "fields": {}}
    evidence["source_comparison"] = comparison
    return VerificationOutcome(True, "certificate_confirmed", evidence)


# Registry keyed by hostname (exact match or parent domain suffix).
_VERIFIERS: dict[str, Verifier] = {
    "tramita.gva.es": _csv_get_verify,
    "seu.uv.es": _uv_verify,
    "uv.es": _uv_verify,
    "verify.goethe.de": _goethe_verify,
    "goethe.de": _goethe_verify,
    "csv.cervantes.es": _cervantes_csv_verify,
    "cervantes.es": _cervantes_csv_verify,
    "siele.org": _siele_verify,
    "sistemacelu.cin.edu.ar": _celu_verify,
    "celu.edu.ar": _celu_verify,
    "online.unistrasi.it": _cils_verify,
    "unistrasi.it": _cils_verify,
    "results.telc.net": _telc_verify,
    "telc.net": _telc_verify,
}


def _host_matches(config_host: str, host: str) -> bool:
    config_host = (config_host or "").lower()
    host = (host or "").lower()
    return host == config_host or host.endswith("." + config_host)


def _config_for_host(host: str, certificate: Certificate | None = None):
    """Best active VerifierConfig for a host: entity-scoped first, then global."""
    from documents.models import VerifierConfig

    configs = [
        config
        for config in VerifierConfig.objects.filter(is_active=True).select_related("entity")
        if _host_matches(config.host, host)
    ]
    if not configs:
        return None
    entity_id = certificate.entity_id if certificate is not None else None
    for config in configs:
        if config.entity_id is not None and config.entity_id == entity_id:
            return config
    for config in configs:
        if config.entity_id is None:
            return config
    return configs[0]


def _render_url_template(template: str, certificate: Certificate) -> str:
    try:
        return template.format(
            code=certificate.verification_code or "",
            document_id=(certificate.verification_evidence or {}).get("document_id") or "",
            url=certificate.verification_url or "",
        )
    except (KeyError, IndexError, ValueError):
        return ""


def _pdf_text(content: bytes, max_pages: int = 5) -> str:
    try:
        reader = PdfReader(io.BytesIO(content))
        return "\n".join(
            (reader.pages[i].extract_text() or "") for i in range(min(len(reader.pages), max_pages))
        )
    except Exception:  # noqa: BLE001 - comparison is best-effort
        return ""


# Comparison field -> certificate attribute used as the expected value.
_COMPARISON_FIELDS = {
    "student_name": "student_name",
    "entity": "entity_literal",
    "exam": "exam_literal",
    "level": "level_literal",
    "score": "score_literal",
    "certificate_code": "certificate_code",
    "issue_date": "issue_date",
    "exam_date": "exam_date",
    "result_date": "result_date",
}

_DATE_COMPARISON_FIELDS = {"issue_date", "exam_date", "result_date"}


def _normalize_for_compare(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


def _compare_source_document(
    certificate: Certificate, content: bytes, patterns: dict[str, str]
) -> dict[str, Any]:
    """Compare fields extracted from a verifier-returned source document.

    Returns a comparison record stored as verification evidence; a mismatch
    never marks anything verified by itself.
    """
    comparison: dict[str, Any] = {
        "status": "unavailable",
        "fields": {},
        "checked_at": timezone.now().isoformat(),
    }
    if not patterns or not content:
        return comparison
    text = _pdf_text(content)
    if not text:
        return comparison

    matched = False
    all_match = True
    for field_name, pattern in patterns.items():
        attr = _COMPARISON_FIELDS.get(field_name)
        if attr is None:
            continue
        try:
            match = re.search(pattern, text, re.IGNORECASE)
        except re.error:
            continue
        if not match:
            continue
        matched = True
        extracted = (
            next((g for g in match.groups() if g is not None), None)
            if match.groups()
            else match.group(0)
        )
        actual = (extracted or match.group(0)).strip()
        expected = getattr(certificate, attr, None)
        if field_name == "issue_date" and expected is None:
            expected = getattr(certificate, "detected_date", None)
        if field_name in _DATE_COMPARISON_FIELDS:
            from documents.services.classification import parse_date_text

            parsed_actual, _ = parse_date_text(actual)
            field_match = (
                parsed_actual is not None
                and hasattr(expected, "isoformat")
                and parsed_actual == expected
            )
        else:
            field_match = _normalize_for_compare(actual) == _normalize_for_compare(expected)
        comparison["fields"][field_name] = {
            "expected": str(expected or ""),
            "actual": actual[:200],
            "match": bool(field_match),
        }
        if not field_match:
            all_match = False
    if not matched:
        return comparison
    comparison["status"] = "match" if all_match else "mismatch"
    return comparison


def _compare_values(field_name: str, certificate: Certificate, actual: Any) -> bool | None:
    """Compare one source value with the certificate's expected value.

    Returns True/False, or None when the field cannot be compared.
    """
    attr = _COMPARISON_FIELDS.get(field_name)
    if attr is None:
        return None
    expected = getattr(certificate, attr, None)
    if field_name == "issue_date" and expected is None:
        expected = getattr(certificate, "detected_date", None)
    if field_name in _DATE_COMPARISON_FIELDS:
        from documents.services.classification import parse_date_text

        parsed_actual, _ = parse_date_text(str(actual or ""))
        return (
            parsed_actual is not None
            and hasattr(expected, "isoformat")
            and parsed_actual == expected
        )
    return _normalize_for_compare(actual) == _normalize_for_compare(expected)


def _comparison_record(certificate: Certificate, patterns, values) -> dict[str, Any]:
    """Shared comparison bookkeeping for json/html field sources."""
    comparison: dict[str, Any] = {
        "status": "unavailable",
        "fields": {},
        "checked_at": timezone.now().isoformat(),
    }
    matched = False
    all_match = True
    for field_name, _locator in patterns.items():
        attr = _COMPARISON_FIELDS.get(field_name)
        if attr is None:
            continue
        actual = values.get(field_name)
        if actual is None or actual == "":
            continue
        matched = True
        field_match = _compare_values(field_name, certificate, actual)
        comparison["fields"][field_name] = {
            "expected": str(getattr(certificate, attr, None) or ""),
            "actual": str(actual)[:200],
            "match": bool(field_match),
        }
        if not field_match:
            all_match = False
    if not matched:
        return comparison
    comparison["status"] = "match" if all_match else "mismatch"
    return comparison


def _dig_json(payload: Any, path: str) -> Any:
    """Resolve 'a.b.0.c' style path into a JSON payload."""
    current = payload
    for part in str(path).split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
        if current is None:
            return None
    return current


def _compare_json_fields(
    certificate: Certificate, payload: Any, patterns: dict[str, str]
) -> dict[str, Any]:
    """Compare certificate fields against a JSON API response.

    patterns maps comparison-field name -> JSON path (dot-separated).
    """
    values = {field_name: _dig_json(payload, path) for field_name, path in patterns.items()}
    return _comparison_record(certificate, patterns, values)


def _compare_html_fields(
    certificate: Certificate, html: str, patterns: dict[str, str]
) -> dict[str, Any]:
    """Compare certificate fields against HTML/text via regex patterns.

    patterns maps comparison-field name -> regex with one capture group.
    """
    values: dict[str, Any] = {}
    for field_name, pattern in patterns.items():
        try:
            match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        except re.error:
            continue
        if match:
            extracted = (
                next((g for g in match.groups() if g is not None), None)
                if match.groups()
                else match.group(0)
            )
            values[field_name] = (extracted or match.group(0)).strip()
    return _comparison_record(certificate, patterns, values)


def _json_body_template(template: str, certificate: Certificate) -> Any:
    """Render a JSON body template. Placeholders are substituted first;
    the result must parse as JSON."""
    import json as _json

    rendered = _render_url_template(template, certificate)
    if not rendered:
        return None
    try:
        return _json.loads(rendered)
    except ValueError:
        return None


def _config_verify(config) -> Verifier:
    """Build a verifier from a data-driven VerifierConfig row."""

    def verifier(certificate: Certificate) -> VerificationOutcome:
        method = (config.http_method or "GET").upper()
        url = _render_url_template(config.url_template or "", certificate)
        if not url:
            return VerificationOutcome(
                False, "missing_url_template", {"method": method, "config_id": config.pk}
            )
        auth_headers: dict[str, str] = {}
        auth_spec = dict(config.auth or {})
        if auth_spec:
            auth_headers, auth_error = _resolve_auth(auth_spec)
            if auth_error:
                # Record env-var names only, never values.
                return VerificationOutcome(
                    False,
                    auth_error,
                    {
                        "method": method,
                        "config_id": config.pk,
                        "auth_env": sorted(v for k, v in auth_spec.items() if k.endswith("_env")),
                    },
                )
        params = _render_template_fields(config.params_template or "", certificate)
        json_body = (
            _json_body_template(config.body_template or "", certificate)
            if method == "POST" and (config.body_template or "").strip().startswith("{")
            else None
        )
        form_body = params if method == "POST" and json_body is None and params else None
        timeout = float(config.timeout_seconds or REQUEST_TIMEOUT_SECONDS)
        response, evidence, error = _request(
            method,
            url,
            params=params if method == "GET" or form_body is None else None,
            json_body=json_body,
            form_body=form_body,
            headers=auth_headers or None,
            timeout=timeout,
        )
        evidence["config_id"] = config.pk
        if auth_spec:
            evidence["auth_type"] = auth_spec.get("type")
            evidence["auth_env"] = sorted(v for k, v in auth_spec.items() if k.endswith("_env"))
        if response is None:
            return VerificationOutcome(False, error or "unreachable", evidence)

        criteria = config.success_criteria or {}
        outcome_map = config.outcome_map or {}
        markers = [str(m).lower() for m in criteria.get("markers", [])]
        body = response.content[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace").lower()
        evidence["body_snippet"] = body[:400]
        is_pdf = response.content[:5] == b"%PDF-"
        evidence["is_pdf"] = is_pdf

        # JSON response handling: explicit json_success_path or markers on
        # the raw body; outcome_map can reclassify a matched marker/detail.
        ok = False
        detail = "no_success_marker"
        if criteria.get("require_pdf") and is_pdf:
            ok, detail = True, "pdf_returned"
        else:
            json_path = criteria.get("json_success_path")
            if json_path:
                try:
                    payload = response.json()
                    current = payload
                    for part in str(json_path).split("."):
                        current = current[part] if isinstance(current, dict) else current[int(part)]
                    expected = criteria.get("json_success_value")
                    ok = (
                        str(current).lower() == str(expected).lower()
                        if expected is not None
                        else bool(current)
                    )
                    detail = f"json:{json_path}={current}"
                except Exception:  # noqa: BLE001 - bad shape is just no match
                    ok, detail = False, "json_path_unmatched"
            if not ok:
                for marker in markers:
                    if marker in body:
                        ok, detail = True, f"success_marker:{marker}"
                        break
        # Outcome reclassification (e.g. a marker meaning "not shared").
        mapped = outcome_map.get(detail) or outcome_map.get(str(response.status_code))
        if mapped:
            detail = str(mapped)
            if detail == OUTCOME_NOT_SHARED:
                return VerificationOutcome(False, detail, evidence)

        if not ok:
            return VerificationOutcome(False, detail, evidence)

        parser = config.source_document_parser
        if parser == config.Parser.JSON_FIELDS:
            try:
                payload = response.json()
            except ValueError:
                payload = None
            if payload is not None:
                comparison = _compare_json_fields(
                    certificate, payload, config.source_field_patterns or {}
                )
                evidence["source_comparison"] = comparison
        elif parser == config.Parser.PDF_TEXT:
            if is_pdf:
                comparison = _compare_source_document(
                    certificate, response.content, config.source_field_patterns or {}
                )
                evidence["source_comparison"] = comparison
                if config.source_field_patterns:
                    evidence["pdf"] = _pdf_summary(response.content, certificate.verification_code)
            else:
                evidence["source_comparison"] = {
                    "status": "unavailable",
                    "reason": "no_source_document",
                    "checked_at": timezone.now().isoformat(),
                }
        elif parser == config.Parser.HTML_FIELDS:
            comparison = _compare_html_fields(certificate, body, config.source_field_patterns or {})
            evidence["source_comparison"] = comparison
        return VerificationOutcome(True, detail, evidence)

    return verifier


def _resolve_verifier(host: str, certificate: Certificate | None = None) -> Verifier | None:
    host = host.lower()
    config = _config_for_host(host, certificate)
    if config is not None:
        return _config_verify(config)
    if host in _VERIFIERS:
        return _VERIFIERS[host]
    for domain, verifier in _VERIFIERS.items():
        if host == domain or host.endswith("." + domain):
            return verifier
    return None


def verify_at_source(certificate: Certificate) -> Certificate:
    """Attempt automated verification for known verifier domains.

    Never marks verified without a positive source response; failures
    are recorded in ``verification_evidence`` and the status stays
    ``self_reported``.
    """
    if certificate.verification_status == (Certificate.VerificationStatus.MANUALLY_CONFIRMED):
        return certificate
    if not certificate.verification_url:
        return certificate

    host = verification_url_host(certificate.verification_url)
    verifier = _resolve_verifier(host, certificate)
    if verifier is None:
        return certificate

    outcome = verifier(certificate)
    evidence = dict(certificate.verification_evidence or {})
    evidence["auto_check"] = {
        "host": host,
        "ok": outcome.ok,
        "detail": outcome.detail,
        "evidence": outcome.evidence,
        "checked_at": timezone.now().isoformat(),
    }
    comparison = outcome.evidence.get("source_comparison")
    update_fields = [
        "verification_status",
        "verified_by",
        "verified_at",
        "verification_evidence",
        "updated_at",
    ]
    # Non-verdict outcomes a reviewer must act on: consent-gated results,
    # missing inputs, or credentials that are not configured.
    review_reason_map = {
        OUTCOME_NOT_SHARED: "source_not_shared",
        OUTCOME_AUTH_NOT_CONFIGURED: "auth_not_configured",
        OUTCOME_MISSING_INPUT: "verification_missing_input",
    }
    special_reason = review_reason_map.get(outcome.detail)
    if special_reason and not outcome.ok:
        reasons = list(certificate.review_reasons or [])
        if special_reason not in reasons:
            reasons.append(special_reason)
        certificate.review_reasons = reasons
        update_fields.append("review_reasons")
    if outcome.ok:
        certificate.verification_status = Certificate.VerificationStatus.VERIFIED_AT_SOURCE
        certificate.verified_at = timezone.now()
        certificate.verified_by = None
    certificate.verification_evidence = evidence
    if comparison:
        certificate.source_comparison = comparison
        update_fields.append("source_comparison")
        reasons = list(certificate.review_reasons or [])
        if comparison.get("status") == "mismatch":
            if "source_mismatch" not in reasons:
                reasons.append("source_mismatch")
            certificate.review_reasons = reasons
            update_fields.append("review_reasons")
        elif comparison.get("status") == "match" and "source_mismatch" in reasons:
            # A later check that fully matches clears the stale flag.
            reasons.remove("source_mismatch")
            certificate.review_reasons = reasons
            update_fields.append("review_reasons")
    certificate.save(update_fields=update_fields)
    from documents.services.veracity import maybe_compute_veracity

    maybe_compute_veracity(certificate)
    return certificate
