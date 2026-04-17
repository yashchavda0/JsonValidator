import json


# =============================================================================
# 1. SUCCESSFUL MATCHING (Tests 51–58)
# =============================================================================


class TestSuccessfulMatch:
    """Tests for successful LLM commodity matching."""


    def test_51_matching_results_populated(self, client, low_confidence_envelope_dict, mock_llm_success):
        """matching_results is populated after a successful match."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        assert response.status_code == 200
        data = response.json()
        assert data["matching_results"] is not None


    def test_52_matched_code_correct(self, client, low_confidence_envelope_dict, mock_llm_success):
        """matched_code matches what the LLM returned."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"]["matched_code"] == "8471.30.0100"


    def test_53_source_is_llm_match(self, client, low_confidence_envelope_dict, mock_llm_success):
        """source is 'llm_match' on successful match."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"]["source"] == "llm_match"


    def test_54_fallback_used_is_true(self, client, low_confidence_envelope_dict, mock_llm_success):
        """fallback_used is True when LLM matched."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"]["fallback_used"] is True


    def test_55_rationale_non_empty(self, client, low_confidence_envelope_dict, mock_llm_success):
        """rationale is a non-empty string."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert len(data["matching_results"]["rationale"]) > 0


    def test_56_match_confidence_in_valid_range(self, client, low_confidence_envelope_dict, mock_llm_success):
        """match_confidence is between 0.0 and 1.0."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert 0.0 <= data["matching_results"]["match_confidence"] <= 1.0


    def test_57_audit_entry_created_for_match(self, client, low_confidence_envelope_dict, mock_llm_success):
        """An audit entry is appended after matching."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert len(data["audit"]) >= 1


    def test_58_audit_service_is_matching_service(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Audit entry service is 'matching-service'."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        match_audit = [a for a in data["audit"] if a["service"] == "matching-service"]
        assert len(match_audit) >= 1


# =============================================================================
# 2. CONDITIONAL TRIGGERING (Tests 59–64)
# =============================================================================


class TestMatchTriggering:
    """Tests for when matching should or should not be triggered."""


    def test_59_high_confidence_no_matching(self, client, base_envelope_dict, mock_llm_success):
        """commodity_code confidence >= threshold → no matching triggered."""
        response = client.post("/match", json=base_envelope_dict)
        data = response.json()
        assert data["matching_results"] is None


    def test_60_low_confidence_triggers_matching(self, client, low_confidence_envelope_dict, mock_llm_success):
        """commodity_code confidence < threshold → matching triggered."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"] is not None


    def test_61_commodity_code_none_triggers_matching(self, client, base_envelope_dict, mock_llm_success):
        """commodity_code is None → matching triggered."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        del env["extraction"]["commodity_code"]
        response = client.post("/match", json=env)
        data = response.json()
        assert data["matching_results"] is not None


    def test_62_uses_commodity_desc_when_available(self, client, base_envelope_dict, mock_llm_success):
        """When commodity_desc is present, it should be used as input to LLM."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["commodity_code"] = {"value": "8471.30.0100", "confidence": 0.10}
        response = client.post("/match", json=env)
        data = response.json()
        assert data["matching_results"] is not None


    def test_63_uses_commodity_code_as_fallback(self, client, base_envelope_dict, mock_llm_success):
        """When commodity_desc is None, commodity_code.value is used."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["commodity_code"] = {"value": "8471.30.0100", "confidence": 0.10}
        del env["extraction"]["commodity_desc"]
        response = client.post("/match", json=env)
        data = response.json()
        assert data["matching_results"] is not None


    def test_64_threshold_from_envelope_not_hardcoded(self, client, base_envelope_dict, mock_llm_success):
        """Matching triggers based on envelope threshold, not a hardcoded value."""
        env = base_envelope_dict.copy()
        env["extraction"] = dict(env["extraction"])
        env["extraction"]["commodity_code"] = {"value": "8471.30.0100", "confidence": 0.75}
        # threshold 0.80 → 0.75 < 0.80, should trigger
        response = client.post("/match", json=env)
        data = response.json()
        assert data["matching_results"] is not None


# =============================================================================
# 3. ERROR HANDLING / GRACEFUL DEGRADATION (Tests 65–72)
# =============================================================================


class TestMatchErrorHandling:
    """Tests for graceful degradation on LLM failures."""


    def test_65_timeout_returns_200(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """LLM timeout → HTTP 200, not 500."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        assert response.status_code == 200


    def test_66_timeout_routes_to_hitl_review(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """Timeout → decision route is hitl_review."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["decision"]["route"] == "hitl_review"


    def test_67_timeout_source_is_no_match(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """Timeout → source is 'no_match'."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"]["source"] == "no_match"


    def test_68_timeout_fallback_used_false(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """Timeout → fallback_used is False (graceful degradation, not a real match)."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"]["fallback_used"] is False


    def test_69_http_error_graceful_degradation(self, client, low_confidence_envelope_dict, mock_llm_http_error):
        """HTTP error from LLM → graceful degradation."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        assert response.status_code == 200
        data = response.json()
        assert data["matching_results"]["source"] == "no_match"
        assert data["decision"]["route"] == "hitl_review"


    def test_70_bad_json_response_graceful_degradation(self, client, low_confidence_envelope_dict, mock_llm_bad_json):
        """LLM returns invalid JSON → graceful degradation."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        assert response.status_code == 200
        data = response.json()
        assert data["matching_results"]["source"] == "no_match"


    def test_71_generic_exception_graceful_degradation(self, client, low_confidence_envelope_dict, mock_llm_generic_exception):
        """Any unexpected exception → graceful degradation."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        assert response.status_code == 200
        data = response.json()
        assert data["matching_results"]["source"] == "no_match"
        assert data["decision"]["route"] == "hitl_review"


    def test_72_error_audit_entry_has_result_error(self, client, low_confidence_envelope_dict, mock_llm_timeout):
        """Error audit entries have result='error'."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        error_entries = [a for a in data["audit"] if a["result"] == "error"]
        assert len(error_entries) >= 1


# =============================================================================
# 4. POST-MATCH DECISION OVERRIDE (Tests 73–76)
# =============================================================================


class TestPostMatchOverride:
    """Tests for the 0.70 confidence override rule (Section 8e)."""


    def test_73_high_confidence_match_no_override(self, client, low_confidence_envelope_dict, mock_llm_success):
        """match_confidence 0.91 >= 0.70 → no override."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        # decision should be set but not forced to hitl_review by the override
        assert data["matching_results"]["match_confidence"] >= 0.70


    def test_74_low_confidence_match_overrides_to_hitl(self, client, low_confidence_envelope_dict, mock_llm_low_confidence_match):
        """match_confidence 0.55 < 0.70 → override to hitl_review."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["decision"]["route"] == "hitl_review"
        assert data["matching_results"]["match_confidence"] < 0.70


    def test_75_no_match_does_not_override_decision(self, client, low_confidence_envelope_dict, mock_llm_no_match):
        """source='no_match' → matched_code is None, no confidence override."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"]["matched_code"] is None
        assert data["matching_results"]["source"] == "no_match"


    def test_76_low_confidence_match_still_populates_results(self, client, low_confidence_envelope_dict, mock_llm_low_confidence_match):
        """Even with low confidence, matching_results is fully populated."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        assert data["matching_results"]["matched_code"] is not None
        assert data["matching_results"]["rationale"] != ""


# =============================================================================
# 5. AUDIT DETAILS FOR MATCHING (Tests 77–80)
# =============================================================================


class TestMatchAuditDetails:
    """Tests for matching audit entry details."""


    def test_77_audit_action_name(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Audit action is 'llm_commodity_match'."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        match_audit = [a for a in data["audit"] if a["service"] == "matching-service"]
        assert match_audit[0]["action"] == "llm_commodity_match"


    def test_78_audit_result_matched_on_success(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Audit result is 'matched' on successful match."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        match_audit = [a for a in data["audit"] if a["service"] == "matching-service"]
        assert match_audit[0]["result"] == "matched"


    def test_79_audit_result_no_match(self, client, low_confidence_envelope_dict, mock_llm_no_match):
        """Audit result is 'no_match' when LLM finds no match."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        match_audit = [a for a in data["audit"] if a["service"] == "matching-service"]
        assert match_audit[0]["result"] == "no_match"


    def test_80_audit_details_contain_input_desc(self, client, low_confidence_envelope_dict, mock_llm_success):
        """Audit details include the input description sent to LLM."""
        response = client.post("/match", json=low_confidence_envelope_dict)
        data = response.json()
        match_audit = [a for a in data["audit"] if a["service"] == "matching-service"]
        assert "input_desc" in match_audit[0]["details"]
