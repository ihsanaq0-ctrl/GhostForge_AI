"""Tests for the MITRE ATT&CK module."""

import pytest
from app.services.mitre_attack import (
    get_technique,
    get_technique_name,
    search_techniques,
    TACTIC_LABELS,
    MITRE_ATTACK_DATA,
)


class TestMitreAttack:
    """Test MITRE ATT&CK database lookups."""

    def test_get_technique_found(self):
        result = get_technique("T1059.001")
        assert result is not None
        assert result["name"] == "PowerShell"
        assert result["mapped_tactic"] == "Execution"

    def test_get_technique_not_found(self):
        result = get_technique("T9999.999")
        assert result is None

    def test_get_technique_parent_fallback(self):
        """Sub-technique should fall back to parent technique."""
        result = get_technique("T1059.999")
        assert result is not None

    def test_get_technique_name_found(self):
        name = get_technique_name("T1566.001")
        assert "Spearphishing Attachment" in name

    def test_get_technique_name_not_found(self):
        name = get_technique_name("T0000")
        assert "MITRE T0000" in name

    def test_search_by_id(self):
        results = search_techniques("T1059")
        assert len(results) > 0
        assert any("PowerShell" in r["name"] for r in results)

    def test_search_by_name(self):
        results = search_techniques("phishing")
        assert len(results) > 0
        assert any("Phishing" in r["name"] for r in results)

    def test_search_empty(self):
        results = search_techniques("zzzznotexist")
        assert len(results) == 0

    def test_tactic_labels_coverage(self):
        """All techniques reference valid tactic labels."""
        for tid, data in MITRE_ATTACK_DATA.items():
            assert data["tactic"] in TACTIC_LABELS, f"{tid} has unknown tactic {data['tactic']}"

    def test_all_techniques_have_name(self):
        for tid, data in MITRE_ATTACK_DATA.items():
            assert data["name"], f"{tid} missing name"
