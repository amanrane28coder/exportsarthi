import json

import httpx

from app.modules.vachan_amendments.extraction import (
    AIProviderResponseError,
    AIProviderTransientError,
    NvidiaConfig,
    NvidiaProvider,
)
from app.modules.vachan_amendments.schemas import (
    EvidenceSegment,
    FactProposal,
    ObligationProposal,
    StructuredExtraction,
)
from app.repository import InMemoryRepository
from tests.modules.vachan_amendments.helpers import (
    build_test_client,
    make_shipment,
)


def test_nvidia_lightning_retries_and_nemotron_parse_uses_multipart():
    calls = {"chat": 0, "parse": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/parse"):
            calls["parse"] += 1
            assert request.headers["content-type"].startswith("multipart/form-data")
            body = request.read()
            assert b"document" in body
            assert b"image/png" in body
            return httpx.Response(200, json={"data": [{"text": "OCR source text"}]})

        calls["chat"] += 1
        if calls["chat"] == 1:
            return httpx.Response(503, json={"error": {"message": "temporary overload"}})
        request_payload = json.loads(request.read())
        assert request_payload["model"] == "nvidia/nemotron-3.5-lightning-30b-a3b"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "facts": [
                                        {
                                            "field_name": "incoterm",
                                            "proposed_value": "FOB",
                                            "quoted_text": "Incoterm: FOB",
                                            "page_number": 1,
                                        }
                                    ],
                                    "obligations": [],
                                    "warnings": [],
                                }
                            )
                        }
                    }
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = NvidiaProvider(
        NvidiaConfig(
            api_key="local-test-placeholder",
            max_retries=1,
            backoff_seconds=0,
        ),
        client=client,
    )
    parsed = provider.parse_page_image(b"\x89PNG-test", page_number=1)
    extracted = provider.extract_document(
        filename="po.pdf",
        document_type="purchase_order",
        segments=[EvidenceSegment(text="Incoterm: FOB", page_number=1)],
    )

    assert parsed == "OCR source text"
    assert calls == {"chat": 2, "parse": 1}
    assert extracted.facts[0].field_name == "incoterm"


def test_nvidia_rejects_invalid_structured_output():
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(
                200,
                json={"choices": [{"message": {"content": "not valid json"}}]},
            )
        )
    )
    provider = NvidiaProvider(
        NvidiaConfig(api_key="local-test-placeholder", max_retries=0),
        client=client,
    )

    try:
        provider.extract_document(
            filename="po.txt",
            document_type="purchase_order",
            segments=[EvidenceSegment(text="Incoterm: FOB")],
        )
    except AIProviderResponseError:
        pass
    else:
        raise AssertionError("Invalid structured output must be rejected")


def test_duplicate_upload_and_extraction_are_idempotent_and_obligation_review_is_human():
    repository = InMemoryRepository()
    shipment = make_shipment(repository)
    client, _service = build_test_client(repository)
    payload = b"Buyer requires Certificate of Origin before loading."
    upload_url = f"/api/v1/shipments/{shipment.id}/vachan/documents"
    form = {"document_type": "purchase_order"}
    first = client.post(
        upload_url,
        data=form,
        files={"file": ("purchase-order.txt", payload, "text/plain")},
    )
    duplicate = client.post(
        upload_url,
        data=form,
        files={"file": ("duplicate.txt", payload, "text/plain")},
    )

    assert first.status_code == 201
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["document"]["id"] == first.json()["document"]["id"]

    document_id = first.json()["document"]["id"]
    extract_url = (
        f"/api/v1/shipments/{shipment.id}/vachan/documents/{document_id}/extract"
    )
    result = client.post(extract_url)
    repeated = client.post(extract_url)
    assert result.status_code == 200
    assert result.json()["status"] == "needs_review"
    assert result.json()["candidate_obligations"][0]["confirmation_status"] == "proposed"
    assert repeated.json() == result.json()
    assert client.get(
        f"/api/v1/shipments/{shipment.id}/vachan/documents/{document_id}/processing"
    ).json()["attempt_count"] == 1

    obligation_id = result.json()["candidate_obligations"][0]["id"]
    rejected = client.patch(
        f"/api/v1/shipments/{shipment.id}/vachan/obligations/{obligation_id}/decision",
        json={"decision": "reject", "reviewer_note": "Not a binding buyer requirement"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["confirmation_status"] == "rejected"


def test_mime_errors_and_oversize_uploads_have_explicit_http_responses():
    repository = InMemoryRepository()
    shipment = make_shipment(repository)
    client, _service = build_test_client(repository, max_upload_bytes=16)
    url = f"/api/v1/shipments/{shipment.id}/vachan/documents"

    unsupported = client.post(
        url,
        data={"document_type": "purchase_order"},
        files={"file": ("order.xls", b"legacy", "application/vnd.ms-excel")},
    )
    wrong_mime = client.post(
        url,
        data={"document_type": "purchase_order"},
        files={"file": ("order.txt", b"plain text", "application/pdf")},
    )
    too_large = client.post(
        url,
        data={"document_type": "purchase_order"},
        files={"file": ("order.txt", b"x" * 17, "text/plain")},
    )

    assert unsupported.status_code == 415
    assert wrong_mime.status_code == 422
    assert too_large.status_code == 422


def test_eml_upload_retains_attachment_names_in_amendment_history():
    repository = InMemoryRepository()
    shipment = make_shipment(repository)
    client, _service = build_test_client(repository)
    email_content = (
        b"Subject: PO revision\r\n"
        b"From: Buyer <buyer@example.invalid>\r\n"
        b"MIME-Version: 1.0\r\n"
        b'Content-Type: multipart/mixed; boundary="boundary-1"\r\n\r\n'
        b"--boundary-1\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Please review the attached revision.\r\n"
        b"--boundary-1\r\n"
        b"Content-Type: application/octet-stream\r\n"
        b'Content-Disposition: attachment; filename="po-revised.xlsx"\r\n'
        b"Content-Transfer-Encoding: base64\r\n\r\n"
        b"UEsDBA==\r\n"
        b"--boundary-1--\r\n"
    )
    uploaded = client.post(
        f"/api/v1/shipments/{shipment.id}/vachan/documents",
        data={"document_type": "buyer_email"},
        files={"file": ("revision.eml", email_content, "message/rfc822")},
    )
    document_id = uploaded.json()["document"]["id"]
    extracted = client.post(
        f"/api/v1/shipments/{shipment.id}/vachan/documents/{document_id}/extract"
    )
    history = client.get(
        f"/api/v1/shipments/{shipment.id}/vachan/amendments/history"
    ).json()

    assert extracted.status_code == 200
    assert history["versions"][0]["sender"] == "buyer@example.invalid"
    assert history["versions"][0]["attachment_names"] == ["po-revised.xlsx"]


def test_nvidia_failure_falls_back_to_deterministic_extraction():
    class RetryProvider:
        calls = 0

        def parse_page_image(self, image_bytes, mime_type="image/png", *, page_number=1):
            raise AssertionError("Text upload must not use OCR")

        def extract_document(self, *, filename, document_type, segments):
            self.calls += 1
            if self.calls == 1:
                raise AIProviderTransientError("temporary inference failure")
            return StructuredExtraction(
                obligations=[
                    ObligationProposal(
                        obligation_type="timing",
                        requirement="Ship by 2026-09-10.",
                        quoted_text="Ship by 2026-09-10.",
                    )
                ]
            )

    repository = InMemoryRepository()
    shipment = make_shipment(repository)
    provider = RetryProvider()
    client, _service = build_test_client(repository, provider=provider)
    uploaded = client.post(
        f"/api/v1/shipments/{shipment.id}/vachan/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("order.txt", b"Ship by 2026-09-10.", "text/plain")},
    )
    document_id = uploaded.json()["document"]["id"]
    extract_url = (
        f"/api/v1/shipments/{shipment.id}/vachan/documents/{document_id}/extract"
    )

    failed = client.post(extract_url)
    status_after_failure = client.get(
        f"/api/v1/shipments/{shipment.id}/vachan/documents/{document_id}/processing"
    )
    retried = client.post(extract_url)

    # AI failure must not leave the user buffering: deterministic fallback.
    assert failed.status_code == 200
    assert any(
        "deterministic clause" in warning for warning in failed.json()["warnings"]
    )
    assert status_after_failure.json()["status"] in {"extracted", "needs_review"}
    assert retried.status_code == 200
    assert provider.calls == 1


def test_explicit_amendment_supersession_requires_human_approval_and_records_history():
    class FactsProvider:
        def parse_page_image(self, image_bytes, mime_type="image/png", *, page_number=1):
            raise AssertionError("Text upload must not use OCR")

        def extract_document(self, *, filename, document_type, segments):
            text = "\n".join(segment.text for segment in segments)
            quantity = "600 cartons" if "600 cartons" in text else "500 cartons"
            quote = f"Quantity: {quantity}"
            return StructuredExtraction(
                facts=[
                    FactProposal(
                        field_name="quantity",
                        proposed_value=quantity,
                        normalized_value=quantity,
                        quoted_text=quote,
                    )
                ],
                obligations=[
                    ObligationProposal(
                        obligation_type="quantitative",
                        requirement=quote,
                        quoted_text=quote,
                    )
                ],
            )

    repository = InMemoryRepository()
    shipment = make_shipment(repository)
    client, _service = build_test_client(repository, provider=FactsProvider())
    upload_url = f"/api/v1/shipments/{shipment.id}/vachan/documents"
    first = client.post(
        upload_url,
        data={"document_type": "purchase_order"},
        files={
            "file": (
                "po-v1.txt",
                b"Quantity: 500 cartons",
                "text/plain",
            )
        },
    )
    first_doc_id = first.json()["document"]["id"]
    assert client.post(
        f"/api/v1/shipments/{shipment.id}/vachan/documents/{first_doc_id}/extract"
    ).status_code == 200

    second = client.post(
        upload_url,
        data={
            "document_type": "purchase_order",
            "predecessor_document_id": first_doc_id,
        },
        files={
            "file": (
                "po-v2.txt",
                b"Quantity: 600 cartons",
                "text/plain",
            )
        },
    )
    second_doc_id = second.json()["document"]["id"]
    extracted = client.post(
        f"/api/v1/shipments/{shipment.id}/vachan/documents/{second_doc_id}/extract"
    )
    amendment = extracted.json()["amendment"]
    assert amendment["changed_fields"][0]["old_value"] == "500 cartons"
    assert amendment["changed_fields"][0]["new_value"] == "600 cartons"
    assert amendment["resolution_status"] == "proposed"
    assert amendment["confirmed_supersession"] is None

    resolved = client.post(
        f"/api/v1/shipments/{shipment.id}/vachan/amendments/{amendment['id']}/resolve",
        json={
            "decision": "confirm_supersession",
            "reviewer_note": "Approved after reviewing both PO versions.",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["reevaluation_required"] is True
    assert resolved.json()["amendment"]["resolution_status"] == "confirmed"
    assert resolved.json()["affected_obligation_ids"]
    history = client.get(
        f"/api/v1/shipments/{shipment.id}/vachan/amendments/history"
    ).json()
    assert len(history["versions"]) == 2
    assert history["decisions"][0]["decision"] == "confirm_supersession"
