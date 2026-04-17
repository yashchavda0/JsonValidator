from datetime import date, timedelta


# =============================================================================
# 1. FULL PIPELINE HAPPY PATH (Tests 81–86)
# =============================================================================


class TestProcessHappyPath:
    """Tests for the full pipeline when all fields are above threshold."""


    def test_81_auto_approve_when_all_pass(self, client, base_envelope_dict, mock_llm_success):
        """All fields above threshold → auto_approve."""
        response = client.post("/process", json=base_envelope_dict)
        assert response.status_code == 200
        data = response.json()
        assert data["decision"]["route"] == "auto_approve"


    def test_82_no_matching_when_confidence_high(self, client, base_envelope_dict, mock_llm_success):
        """matching_results is None when commodity_code confidence >= threshold."""
        response = client.post("/process", json=base_envelope_dict)
        data = response.json()
        assert data["matching_results"] is None


    def test_83_validation_results_populated(self, client, base_envelope_dict, mock_llm_success):
        """validation_results is always populated after /process."""
        response = client.post("/process", json=base_envelope_dict)
        data = response.json()
        assert data["validation_results"] is not None


    def test_84_one_audit_entry_validation_only(self, client, base_envelope_dict, mock_llm_success):
        """Only 1 audit entry when matching is not triggered."""
        response = client.post("/process", json=base_envelope_dict)
        data = response.json()
        assert len(data["audit"]) == 1
        assert data["audit"][0]["service"] == "validation-service"


    def test_85_original_fields_unchanged(self, client, base_envelope_dict, mock_llm_success):
        """Original envelope fields are never removed or overwritten."""
        response = client.post("/process", json=base_envelope_dict)
        data = response.json()
        assert data["envelope_id"] == base_envelope_dict["envelope_id"]
        assert data["tenant"] == base_envelope_dict["tenant"]
        assert data["document"] == base_envelope_dict["document"]
        assert data["extraction"]["shipment_id"]["value"] == "SHP-2026-001"


    def test_86_http_200_for_business_failures(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Business rule failures return HTTP 200, not error codes."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        assert response.status_code == 200


# =============================================================================
# 2. FULL PIPELINE WITH MATCHING (Tests 87–93)
# =============================================================================


class TestProcessWithMatching:
    """Tests for the pipeline when matching is triggered."""


    def test_87_matching_triggered_on_low_confidence(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Low commodity_code confidence triggers matching."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"] is not None
        assert data["matching_results"]["source"] == "llm_match"


    def test_88_two_audit_entries(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Validation + matching = 2 audit entries."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        data = response.json()
        assert len(data["audit"]) == 2


    def test_89_audit_entries_in_order(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Validation audit comes before matching audit."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["audit"][0]["service"] == "validation-service"
        assert data["audit"][1]["service"] == "matching-service"


    def test_90_validation_and_matching_results_both_populated(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Both validation_results and matching_results are populated."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["validation_results"] is not None
        assert data["matching_results"] is not None


    def test_91_matching_triggered_when_commodity_code_none(self, client, base_envelope_dict, mock_llm_success):
        """commodity_code = None triggers matching in pipeline."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["commodity_code"]
        response = client.post("/process", json=env)
        data = response.json()
        assert data["matching_results"] is not None


    def test_92_matching_triggered_when_desc_none_code_low(self, client, base_envelope_dict, mock_llm_success):
        """commodity_desc=None, commodity_code low confidence → matching triggered."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["commodity_code"] = {"value": "8471.30.0100", "confidence": 0.10}
        del env["extraction"]["commodity_desc"]
        response = client.post("/process", json=env)
        data = response.json()
        assert data["matching_results"] is not None


    def test_93_hitl_on_failure_false_with_matching(self, client, low_confidence_envelope_dict, mock_llm_success):
        """hitl_on_failure=false → rejected route even when matching runs."""
        env = low_confidence_envelope_dict.copy()
        env["processing_instructions"] = dict(env["processing_instructions"])
        env["processing_instructions"]["hitl_on_failure"] = False
        response = client.post("/process", json=env)
        data = response.json()
        assert data["decision"]["route"] == "rejected"


# =============================================================================
# 3. HTTP 422 — MALFORMED INPUT (Tests 94–99)
# =============================================================================


class TestProcessMalformedInput:
    """Tests for HTTP 422 on structurally invalid envelopes."""


    def test_94_missing_shipment_id_422(self, client, missing_shipment_id_dict):
        """Missing required shipment_id → 422."""
        response = client.post("/process", json=missing_shipment_id_dict)
        assert response.status_code == 422


    def test_95_422_has_error_key(self, client, missing_shipment_id_dict):
        """422 response body contains 'error' key."""
        response = client.post("/process", json=missing_shipment_id_dict)
        data = response.json()
        assert "error" in data


    def test_96_422_has_failed_fields(self, client, missing_shipment_id_dict):
        """422 response body contains 'failed_fields' list."""
        response = client.post("/process", json=missing_shipment_id_dict)
        data = response.json()
        assert "failed_fields" in data
        assert isinstance(data["failed_fields"], list)
        assert len(data["failed_fields"]) > 0


    def test_97_wrong_type_page_count_422(self, client, base_envelope_dict):
        """page_count as string instead of int → 422."""
        env = base_envelope_dict.copy()
        env["document"] = dict(env["document"])
        env["document"]["page_count"] = "three"
        response = client.post("/process", json=env)
        assert response.status_code == 422


    def test_98_missing_extraction_422(self, client, base_envelope_dict):
        """Missing extraction section entirely → 422."""
        env = base_envelope_dict.copy()
        del env["extraction"]
        response = client.post("/process", json=env)
        assert response.status_code == 422


    def test_99_missing_processing_instructions_422(self, client, base_envelope_dict):
        """Missing processing_instructions → 422."""
        env = base_envelope_dict.copy()
        del env["processing_instructions"]
        response = client.post("/process", json=env)
        assert response.status_code == 422


# =============================================================================
# 4. PIPELINE ERROR RECOVERY (Tests 100–104)
# =============================================================================


class TestProcessErrorRecovery:
    """Tests for pipeline behavior when LLM fails mid-pipeline."""


    def test_100_llm_timeout_pipeline_returns_200(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """LLM timeout during /process → HTTP 200."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        assert response.status_code == 200


    def test_101_llm_timeout_pipeline_routes_hitl(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """LLM timeout → route overridden to hitl_review."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["decision"]["route"] == "hitl_review"


    def test_102_llm_timeout_audit_has_error_entry(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """LLM timeout → audit contains an error entry."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        data = response.json()
        error_entries = [a for a in data["audit"] if a["result"] == "error"]
        assert len(error_entries) >= 1


    def test_103_llm_timeout_still_has_validation_audit(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """Validation audit entry is present even when matching fails."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        data = response.json()
        val_audit = [a for a in data["audit"] if a["service"] == "validation-service"]
        assert len(val_audit) >= 1


    def test_104_llm_bad_json_pipeline_returns_200(self, client, low_confidence_envelope_dict, mock_llm_bad_json):
        """LLM returns garbage JSON → pipeline still returns 200."""
        response = client.post("/process", json=low_confidence_envelope_dict)
        assert response.status_code == 200
        data = response.json()
        assert data["matching_results"]["source"] == "no_match"


# =============================================================================
# 5. HEALTH ENDPOINT (Tests 105–107)
# =============================================================================


class TestHealthEndpoint:
    """Tests for GET /health."""


    def test_105_health_returns_200(self, client):
        """GET /health returns HTTP 200."""
        response = client.get("/health")
        assert response.status_code == 200


    def test_106_health_response_structure(self, client):
        """Health response has status, service, version."""
        response = client.get("/health")
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "document-intelligence"
        assert data["version"] == "1.0.0"


    def test_107_health_no_envelope_needed(self, client):
        """Health endpoint works without any request body."""
        response = client.get("/health")
        assert response.status_code == 200


# =============================================================================
# 6. EDGE CASES (Tests 108–113)
# =============================================================================


class TestEdgeCases:
    """Tests for boundary conditions and unusual inputs."""


    def test_108_special_characters_in_fields(self, client, base_envelope_dict, mock_llm_success):
        """Unicode and special characters in fields are handled correctly."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"] = {
            "value": "Johansson & Bäckström AB — Über shipping™",
            "confidence": 0.95,
        }
        response = client.post("/validate", json=env)
        assert response.status_code == 200
        data = response.json()
        assert data["extraction"]["recipient_name"]["value"] == "Johansson & Bäckström AB — Über shipping™"


    def test_109_very_low_threshold(self, client, base_envelope_dict):
        """threshold = 0.01 → almost everything passes confidence check."""
        env = base_envelope_dict.copy()
        env["processing_instructions"] = dict(env["processing_instructions"])
        env["processing_instructions"]["confidence_threshold"] = 0.01
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["commodity_code"]["confidence"] = 0.02
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["validation_results"]["passed"] is True


    def test_110_very_high_threshold(self, client, base_envelope_dict):
        """threshold = 0.99 → most fields fail confidence check."""
        env = base_envelope_dict.copy()
        env["processing_instructions"] = dict(env["processing_instructions"])
        env["processing_instructions"]["confidence_threshold"] = 0.99
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["validation_results"]["passed"] is False
        assert len(data["validation_results"]["failed_fields"]) >= 3


    def test_111_extra_fields_in_envelope_ignored(self, client, base_envelope_dict):
        """Extra unknown fields in the JSON are ignored, not rejected."""
        env = base_envelope_dict.copy()
        env["extra_field"] = "should be ignored"
        response = client.post("/validate", json=env)
        assert response.status_code == 200


    def test_112_confidence_out_of_range_rejected(self, client, base_envelope_dict):
        """confidence > 1.0 → HTTP 422 (Pydantic validation)."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["shipment_id"]["confidence"] = 1.5
        response = client.post("/validate", json=env)
        assert response.status_code == 422


    def test_113_negative_confidence_rejected(self, client, base_envelope_dict):
        """confidence < 0.0 → HTTP 422 (Pydantic validation)."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["shipment_id"]["confidence"] = -0.1
        response = client.post("/validate", json=env)
        assert response.status_code == 422
