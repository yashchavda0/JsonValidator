from datetime import date, timedelta


# =============================================================================
# 1. SCHEMA COMPLETENESS CHECKS (Tests 1–7)
# =============================================================================


class TestSchemaCompleteness:
    """Tests for required field presence and non-emptiness (Section 6a)."""


    def test_01_missing_shipment_id_returns_422(self, client, missing_shipment_id_dict):
        """shipment_id is a required field — omitting it causes HTTP 422."""
        response = client.post("/validate", json=missing_shipment_id_dict)
        assert response.status_code == 422


    def test_02_empty_shipment_id_fails_validation(self, client, base_envelope_dict):
        """shipment_id.value = "" should fail the schema check."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["shipment_id"] = {"value": "", "confidence": 0.90}
        response = client.post("/validate", json=env)
        assert response.status_code == 200
        data = response.json()
        assert "shipment_id" in data["validation_results"]["failed_fields"]


    def test_03_empty_recipient_name_fails_validation(self, client, base_envelope_dict):
        """recipient_name.value = "" should fail the schema check."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"] = {"value": "", "confidence": 0.90}
        response = client.post("/validate", json=env)
        assert response.status_code == 200
        data = response.json()
        assert "recipient_name" in data["validation_results"]["failed_fields"]


    def test_04_missing_recipient_name_returns_422(self, client, base_envelope_dict):
        """recipient_name is required — omitting it causes HTTP 422."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["recipient_name"]
        response = client.post("/validate", json=env)
        assert response.status_code == 422


    def test_05_both_commodity_fields_missing_fails(self, client, base_envelope_dict):
        """At least one of commodity_code or commodity_desc must exist."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["commodity_code"]
        del env["extraction"]["commodity_desc"]
        response = client.post("/validate", json=env)
        assert response.status_code == 200
        data = response.json()
        assert "commodity" in data["validation_results"]["failed_fields"]


    def test_06_only_commodity_code_present_passes_schema(self, client, base_envelope_dict):
        """commodity_code present, commodity_desc missing → schema check passes."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["commodity_desc"]
        response = client.post("/validate", json=env)
        assert response.status_code == 200
        data = response.json()
        assert "commodity" not in data["validation_results"]["failed_fields"]


    def test_07_only_commodity_desc_present_passes_schema(self, client, base_envelope_dict):
        """commodity_desc present, commodity_code missing → schema check passes."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["commodity_code"]
        response = client.post("/validate", json=env)
        assert response.status_code == 200
        data = response.json()
        assert "commodity" not in data["validation_results"]["failed_fields"]


# =============================================================================
# 2. CONFIDENCE THRESHOLD CHECKS (Tests 8–20)
# =============================================================================


class TestConfidenceThreshold:
    """Tests for confidence score validation against threshold (Section 6b)."""


    def test_08_all_fields_above_threshold_passes(self, client, base_envelope_dict):
        """All fields above 0.80 threshold → passed=True."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["validation_results"]["passed"] is True
        assert data["validation_results"]["failed_fields"] == []


    def test_09_single_field_below_threshold(self, client, base_envelope_dict):
        """Only recipient_name below threshold → that field flagged."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"] = {"value": "Test", "confidence": 0.60}
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["validation_results"]["passed"] is False
        assert "recipient_name" in data["validation_results"]["failed_fields"]
        assert len(data["validation_results"]["failed_fields"]) == 1


    def test_10_multiple_fields_below_threshold(self, client, low_confidence_envelope_dict):
        """recipient_name (0.71) and commodity_code (0.58) both below 0.80."""
        response = client.post("/validate", json=low_confidence_envelope_dict)
        data = response.json()
        assert "recipient_name" in data["validation_results"]["failed_fields"]
        assert "commodity_code" in data["validation_results"]["failed_fields"]


    def test_11_all_fields_below_threshold(self, client, base_envelope_dict):
        """Every extraction field below threshold → all 5 flagged."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["shipment_id"]["confidence"] = 0.10
        env["extraction"]["ship_date"]["confidence"] = 0.10
        env["extraction"]["recipient_name"]["confidence"] = 0.10
        env["extraction"]["commodity_code"]["confidence"] = 0.10
        env["extraction"]["commodity_desc"]["confidence"] = 0.10
        response = client.post("/validate", json=env)
        data = response.json()
        assert len(data["validation_results"]["failed_fields"]) == 5


    def test_12_confidence_exactly_at_threshold_passes(self, client, base_envelope_dict):
        """confidence == threshold (0.80) should NOT fail (check is strictly <)."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"]["confidence"] = 0.80
        response = client.post("/validate", json=env)
        data = response.json()
        assert "recipient_name" not in data["validation_results"]["failed_fields"]


    def test_13_confidence_just_above_threshold_passes(self, client, base_envelope_dict):
        """confidence = 0.81 with threshold 0.80 → passes."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"]["confidence"] = 0.81
        response = client.post("/validate", json=env)
        data = response.json()
        assert "recipient_name" not in data["validation_results"]["failed_fields"]


    def test_14_confidence_just_below_threshold_fails(self, client, base_envelope_dict):
        """confidence = 0.79 with threshold 0.80 → fails."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"]["confidence"] = 0.79
        response = client.post("/validate", json=env)
        data = response.json()
        assert "recipient_name" in data["validation_results"]["failed_fields"]


    def test_15_confidence_zero_fails(self, client, base_envelope_dict):
        """confidence = 0.0 → always fails any threshold > 0."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"]["confidence"] = 0.0
        response = client.post("/validate", json=env)
        data = response.json()
        assert "recipient_name" in data["validation_results"]["failed_fields"]


    def test_16_confidence_one_passes(self, client, base_envelope_dict):
        """confidence = 1.0 → always passes."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"]["confidence"] = 1.0
        response = client.post("/validate", json=env)
        data = response.json()
        assert "recipient_name" not in data["validation_results"]["failed_fields"]


    def test_17_threshold_zero_all_pass(self, client, base_envelope_dict):
        """threshold = 0.0 → no field can fail confidence check."""
        env = base_envelope_dict.copy()
        env["processing_instructions"] = dict(env["processing_instructions"])
        env["processing_instructions"]["confidence_threshold"] = 0.0
        response = client.post("/validate", json=env)
        data = response.json()
        confidence_fails = [
            f for f in data["validation_results"]["failed_fields"]
            if f in ("shipment_id", "ship_date", "recipient_name", "commodity_code", "commodity_desc")
        ]
        assert confidence_fails == []


    def test_18_threshold_one_nonzero_fails(self, client, base_envelope_dict):
        """threshold = 1.0 → any field with confidence < 1.0 fails."""
        env = base_envelope_dict.copy()
        env["processing_instructions"] = dict(env["processing_instructions"])
        env["processing_instructions"]["confidence_threshold"] = 1.0
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["validation_results"]["passed"] is False


    def test_19_optional_commodity_code_none_skipped(self, client, base_envelope_dict):
        """commodity_code = None → not checked for confidence."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["commodity_code"]
        response = client.post("/validate", json=env)
        data = response.json()
        assert "commodity_code" not in data["validation_results"]["failed_fields"]


    def test_20_optional_commodity_desc_none_skipped(self, client, base_envelope_dict):
        """commodity_desc = None → not checked for confidence."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["commodity_desc"]
        response = client.post("/validate", json=env)
        data = response.json()
        assert "commodity_desc" not in data["validation_results"]["failed_fields"]


    def test_20b_reason_string_format(self, client, base_envelope_dict):
        """Reason string should contain both confidence and threshold values."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"]["confidence"] = 0.50
        response = client.post("/validate", json=env)
        data = response.json()
        reason = data["validation_results"]["reasons"]["recipient_name"]
        assert "0.5" in reason
        assert "0.8" in reason


# =============================================================================
# 3. DATE VALIDATION (Tests 21–32)
# =============================================================================


class TestDateValidation:
    """Tests for ship_date validation rules (Section 6c)."""


    def test_21_valid_date_not_future_not_old(self, client, base_envelope_dict):
        """A valid date within range passes."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert "ship_date" not in data["validation_results"]["failed_fields"]


    def test_22_future_date_fails(self, client, base_envelope_dict):
        """ship_date in the future → fails."""
        future = (date.today() + timedelta(days=30)).isoformat()
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": future, "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" in data["validation_results"]["failed_fields"]
        assert "future" in data["validation_results"]["reasons"]["ship_date"].lower()


    def test_23_date_exactly_365_days_ago_passes(self, client, base_envelope_dict):
        """ship_date = exactly 365 days ago → still valid."""
        d = (date.today() - timedelta(days=365)).isoformat()
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": d, "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" not in data["validation_results"]["failed_fields"]


    def test_24_date_older_than_365_days_fails(self, client, base_envelope_dict):
        """ship_date = 400 days ago → fails."""
        d = (date.today() - timedelta(days=400)).isoformat()
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": d, "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" in data["validation_results"]["failed_fields"]
        assert "older than 365" in data["validation_results"]["reasons"]["ship_date"]


    def test_25_invalid_date_format_mmddyyyy(self, client, base_envelope_dict):
        """ship_date = '03/20/2026' → invalid format."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": "03/20/2026", "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" in data["validation_results"]["failed_fields"]
        assert "Invalid date format" in data["validation_results"]["reasons"]["ship_date"]


    def test_26_invalid_date_empty_string(self, client, base_envelope_dict):
        """ship_date = '' → invalid format."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": "", "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" in data["validation_results"]["failed_fields"]


    def test_27_invalid_date_random_text(self, client, base_envelope_dict):
        """ship_date = 'not-a-date' → invalid format."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": "not-a-date", "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" in data["validation_results"]["failed_fields"]


    def test_28_date_is_today_passes(self, client, base_envelope_dict):
        """ship_date = today → valid."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": date.today().isoformat(), "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" not in data["validation_results"]["failed_fields"]


    def test_29_date_is_yesterday_passes(self, client, base_envelope_dict):
        """ship_date = yesterday → valid."""
        d = (date.today() - timedelta(days=1)).isoformat()
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": d, "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" not in data["validation_results"]["failed_fields"]


    def test_30_date_is_tomorrow_fails(self, client, base_envelope_dict):
        """ship_date = tomorrow → future date fails."""
        d = (date.today() + timedelta(days=1)).isoformat()
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": d, "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" in data["validation_results"]["failed_fields"]


    def test_31_date_366_days_ago_fails(self, client, base_envelope_dict):
        """ship_date = 366 days ago → older than 365 days."""
        d = (date.today() - timedelta(days=366)).isoformat()
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": d, "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" in data["validation_results"]["failed_fields"]


    def test_32_date_364_days_ago_passes(self, client, base_envelope_dict):
        """ship_date = 364 days ago → still within 365 days."""
        d = (date.today() - timedelta(days=364)).isoformat()
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["ship_date"] = {"value": d, "confidence": 0.95}
        response = client.post("/validate", json=env)
        data = response.json()
        assert "ship_date" not in data["validation_results"]["failed_fields"]


# =============================================================================
# 4. DECISION ROUTING (Tests 33–38)
# =============================================================================


class TestDecisionRouting:
    """Tests for route assignment based on failures and hitl flag (Section 6d)."""


    def test_33_no_failures_auto_approve(self, client, base_envelope_dict):
        """No failures → auto_approve."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["decision"]["route"] == "auto_approve"


    def test_34_no_failures_auto_approve_even_if_hitl_false(self, client, base_envelope_dict):
        """No failures + hitl_on_failure=false → still auto_approve."""
        env = base_envelope_dict.copy()
        env["processing_instructions"] = dict(env["processing_instructions"])
        env["processing_instructions"]["hitl_on_failure"] = False
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["decision"]["route"] == "auto_approve"


    def test_35_failures_hitl_true_routes_to_review(self, client, low_confidence_envelope_dict):
        """Failures + hitl_on_failure=true → hitl_review."""
        response = client.post("/validate", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["decision"]["route"] == "hitl_review"


    def test_36_failures_hitl_false_routes_to_rejected(self, client, low_confidence_envelope_dict):
        """Failures + hitl_on_failure=false → rejected."""
        env = low_confidence_envelope_dict.copy()
        env["processing_instructions"] = dict(env["processing_instructions"])
        env["processing_instructions"]["hitl_on_failure"] = False
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["decision"]["route"] == "rejected"


    def test_37_schema_failure_only_routes_to_review(self, client, base_envelope_dict):
        """Only schema failures (empty value), no confidence failures → hitl_review."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"] = {"value": "", "confidence": 0.99}
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["decision"]["route"] == "hitl_review"


    def test_38_all_failure_types_combined(self, client, base_envelope_dict):
        """Schema + confidence + date failures all present → hitl_review."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["recipient_name"] = {"value": "", "confidence": 0.99}
        env["extraction"]["shipment_id"]["confidence"] = 0.10
        future = (date.today() + timedelta(days=10)).isoformat()
        env["extraction"]["ship_date"] = {"value": future, "confidence": 0.10}
        response = client.post("/validate", json=env)
        data = response.json()
        assert data["decision"]["route"] == "hitl_review"
        assert data["validation_results"]["passed"] is False
        assert len(data["validation_results"]["failed_fields"]) >= 3


# =============================================================================
# 5. AUDIT TRAIL (Tests 39–46)
# =============================================================================


class TestAuditTrail:
    """Tests for audit entry correctness and append-only behavior (Section 6e)."""


    def test_39_audit_has_one_entry(self, client, base_envelope_dict):
        """Single /validate call produces exactly 1 audit entry."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert len(data["audit"]) == 1


    def test_40_audit_service_name(self, client, base_envelope_dict):
        """Audit service is 'validation-service'."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["audit"][0]["service"] == "validation-service"


    def test_41_audit_action_name(self, client, base_envelope_dict):
        """Audit action is 'validate_envelope'."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["audit"][0]["action"] == "validate_envelope"


    def test_42_audit_envelope_id_matches(self, client, base_envelope_dict):
        """Audit envelope_id matches the input."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["audit"][0]["envelope_id"] == "env_test_001"


    def test_43_audit_result_passed_on_success(self, client, base_envelope_dict):
        """Audit result is 'passed' when no failures."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["audit"][0]["result"] == "passed"


    def test_44_audit_result_failed_on_failure(self, client, low_confidence_envelope_dict):
        """Audit result is 'failed' when fields fail."""
        response = client.post("/validate", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["audit"][0]["result"] == "failed"


    def test_45_audit_details_contain_failed_fields(self, client, low_confidence_envelope_dict):
        """Audit details.failed_fields is a non-empty list."""
        response = client.post("/validate", json=low_confidence_envelope_dict)
        data = response.json()
        assert "failed_fields" in data["audit"][0]["details"]
        assert len(data["audit"][0]["details"]["failed_fields"]) > 0


    def test_46_audit_timestamp_is_utc(self, client, base_envelope_dict):
        """Audit timestamp ends with Z (UTC)."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["audit"][0]["timestamp"].endswith("Z") or "+" in data["audit"][0]["timestamp"]


# =============================================================================
# 6. RESPONSE STRUCTURE (Tests 47–50)
# =============================================================================


class TestValidateResponseStructure:
    """Tests that /validate returns the full enriched envelope correctly."""


    def test_47_original_fields_preserved(self, client, base_envelope_dict):
        """Original envelope_id, tenant, document are unchanged."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["envelope_id"] == "env_test_001"
        assert data["tenant"]["id"] == "test_tenant"
        assert data["document"]["filename"] == "test.pdf"


    def test_48_validation_results_populated(self, client, base_envelope_dict):
        """validation_results is not None after /validate."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["validation_results"] is not None
        assert "passed" in data["validation_results"]
        assert "failed_fields" in data["validation_results"]
        assert "reasons" in data["validation_results"]


    def test_49_decision_populated(self, client, base_envelope_dict):
        """decision is not None after /validate."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["decision"] is not None
        assert "route" in data["decision"]


    def test_50_matching_results_stays_null(self, client, base_envelope_dict):
        """matching_results remains null after /validate (no matching done)."""
        response = client.post("/validate", json=base_envelope_dict)
        data = response.json()
        assert data["matching_results"] is None
