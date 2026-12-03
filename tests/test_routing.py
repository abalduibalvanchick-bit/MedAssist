"""Маршрутизация по таблицам решений (задача T1): покрытие таблиц сценариями и свойства модуля."""

from __future__ import annotations

import pytest

from src.solver import load_default_kb, run_dialog, solve
from tests.solver_cases import load_cases

KB = load_default_kb()
CASES = load_cases()
PATIENTS = {case["id"]: case["patient"] for case in CASES}
ROUTING_CARDS = KB.category("routing")


def _chosen_rows() -> set[tuple[str, object]]:
    rows = set()
    for case in CASES:
        solution = solve({"patient": case.get("patient") or {}}, kb=KB)
        for d in (solution.get("routing") or {}).get("decisions", []):
            rows.add((d["id"], "default" if d["row"] is None else d["row"]))
    return rows


def test_every_routing_row_and_default_is_covered_by_a_scenario():
    """Критерий готовности T1: каждая строка каждой таблицы и маршрут по умолчанию — в сценарии."""
    covered = _chosen_rows()
    missing = []
    for card in ROUTING_CARDS:
        rows = list(range(len(card.metadata["decisions"])))
        if "default" in card.metadata:
            rows.append("default")
        for row in rows:
            if (card.id, row) not in covered:
                missing.append(f"{card.id}:{row if row == 'default' else row + 1}")
    assert not missing, f"не покрыты сценариями: {missing}"


PNEUMONIA = {"patient": next(case["patient"] for case in CASES if case["id"] == "TYP-05")}


@pytest.mark.parametrize("card", ROUTING_CARDS, ids=lambda card: card.id)
@pytest.mark.parametrize("role", ["professional", "patient"])
def test_known_diagnosis_without_severity_does_not_select_outpatient(card, role):
    result = solve({"patient": {"age": 44, "diseases": card.metadata["for"]}}, kb=KB, role=role)
    assert result["routing"]["route"] is None
    assert result["routing"]["provisional"]
    if role == "professional":
        assert result["routing"]["decisions"] == []
        assert any(q["kind"] == "routing" and q["source"] == card.id and q["inputs"] for q in result["questions"])


@pytest.mark.parametrize("card", KB.category("emergency"), ids=lambda card: card.id)
def test_explicit_emergency_diagnosis_is_used_even_without_reentering_symptoms(card):
    result = solve({"patient": {"age": 44, "diseases": [card.id]}}, kb=KB)
    assert (result["routing"]["route"], result["routing"]["timeframe"]) == ("emergency", "немедленно")
    assert result["urgency"]["level"] == "emergency"
    assert any(item["id"] == card.id for item in result["emergencies"])


def test_reported_diagnosis_is_used_when_history_checkbox_disagrees():
    patient = {"age": 44, "diseases": ["DIAG-DISEASE-001", "DIAG-DISEASE-006"],
               "facts": {"known_diabetes": False, "smoker": False}, "params": {"sbp": 140, "dbp": 90}}
    result = solve({"patient": patient}, kb=KB)
    scale = next(item for item in result["scales"] if item["id"] == "PROT-SCALE-001")
    assert next(item["points"] for item in scale["items"] if item["code"] == "diabetes") == 1
    assert any(issue["code"] == "INCONSISTENT_FACT" for issue in result["input_issues"])


@pytest.mark.parametrize("case_id", ["TYP-02", "TYP-03", "TYP-07", "TYP-33", "TYP-37", "BND-12"])
def test_unconfirmed_working_diagnosis_never_selects_disease_specific_route(case_id):
    result = solve({"patient": PATIENTS[case_id]}, kb=KB)
    assert result["working_diagnoses"]
    assert result["routing"]["route"] is None
    assert result["routing"]["decisions"] == []


def test_migraine_frequency_alone_never_selects_a_route():
    result = solve({"patient": {"age": 35, "params": {"migraine_days_per_month": 18}}}, kb=KB)
    assert result["routing"]["route"] is None
    assert "RULE-PROT-005" not in result["fired_rules"]


def test_pregnancy_and_suspected_diabetes_do_not_trigger_chronic_diabetes_routes():
    patient = PATIENTS["TYP-07"] | {"sex": "female", "facts": {"pregnant": True},
                                   "params": PATIENTS["TYP-07"]["params"] | {"egfr": 25}}
    result = solve({"patient": patient}, kb=KB)
    assert any(d["id"] == "DIAG-DISEASE-006" for d in result["working_diagnoses"])
    assert result["routing"]["route"] is None
    assert not {"RULE-PHARM-001", "RULE-PHARM-011"} & set(result["fired_rules"])


@pytest.mark.parametrize("glucose", [None, 25, 28, 30])
def test_acute_confusion_has_same_emergency_route_without_claiming_hyperglycemic_crisis(glucose):
    patient = PATIENTS["BND-15"] | {"params": {"glucose": glucose} if glucose is not None else {}}
    result = solve({"patient": patient}, kb=KB)
    assert (result["routing"]["route"], result["routing"]["timeframe"]) == ("emergency", "немедленно")
    assert result["routing"]["decisions"][0]["row"] == 1
    assert not any(p["id"] == "PROT-EMERGENCY_P-002" for p in result["protocols"])


def test_asthma_pef_boundary_is_same_for_route_and_emergency_protocol():
    patient = PATIENTS["TYP-48"] | {"params": PATIENTS["TYP-48"]["params"] | {"pef_percent": 50},
                                   "exam_results": {}, "denied_symptoms": []}
    result = solve({"patient": patient}, kb=KB)
    assert result["routing"]["route"] == "emergency"
    assert any(d["id"] == "PROT-ROUTING-005" and d["row"] == 0 for d in result["routing"]["decisions"])
    assert any(p["id"] == "PROT-EMERGENCY_P-005" and p["status"] == "applicable" for p in result["protocols"])


def test_unknown_earlier_referral_leaves_longer_deadline_provisional():
    patient = PATIENTS["TYP-48"] | {
        "facts": {"confusion": False, "frequent_exacerbations": True},
        "params": {k: v for k, v in PATIENTS["TYP-48"]["params"].items() if k != "pef_percent"},
    }
    routing = solve({"patient": patient}, kb=KB)["routing"]
    assert (routing["route"], routing["timeframe"]) == ("urgent_referral", "2–4 недели")
    assert routing["provisional"]
    assert any(pending["row"] == 1 and pending["route"] == "urgent_referral"
               for pending in routing["decisions"][0]["unresolved"])


def test_pending_pneumonia_assessment_blocks_outpatient_route_of_other_disease():
    base = PATIENTS["TYP-45"]
    patient = base | {"age": 70, "features": ["cough.productive", "fever.chills"],
                      "params": base["params"] | {"temperature": 38.7, "rr": 24, "urea": 8, "spo2": 95},
                      "facts": base["facts"] | {"confusion": False}}
    result = solve({"patient": patient}, kb=KB)
    assert result["routing"]["route"] is None
    assert result["routing"]["provisional"]
    assert any(q["kind"] == "routing" and q["source"] == "PROT-ROUTING-004" for q in result["questions"])


def test_competing_referrals_report_shortest_deadline_and_its_source():
    patient = PATIENTS["BND-03"] | {"sex": "female", "facts": {
        "pregnant": True, "known_hypertension": True, "known_diabetes": True, "smoker": True,
    }, "params": {"sbp": 165, "dbp": 96}}
    routing = solve({"patient": patient}, kb=KB)["routing"]
    assert (routing["route"], routing["timeframe"]) == ("urgent_referral", "в течение суток")
    assert routing["sources"][0] == "RULE-GLB-002"
    assert {"RULE-PHARM-011", "PROT-ROUTING-001"} <= set(routing["sources"])


@pytest.mark.parametrize("potassium, expected", [
    (5.9, (None, "")),
    (6.0, ("urgent_referral", "в течение суток")),
    (6.4, ("urgent_referral", "в течение суток")),
    (6.5, ("emergency", "немедленно")),
])
def test_potassium_changes_urgency_independently_of_disease(potassium, expected):
    result = solve({"patient": {"age": 44, "params": {"potassium": potassium}}}, kb=KB)
    assert (result["routing"]["route"], result["routing"]["timeframe"]) == expected


def test_unconfirmed_diabetes_does_not_count_as_comorbidity_in_routing_scales():
    patient = {"age": 62, "diseases": ["DIAG-DISEASE-001", "DIAG-DISEASE-002"],
               "params": {"sbp": 140, "dbp": 90, "glucose": 12.5, "ccs_class": 1, "lvef": 55, "troponin_positive": False},
               "facts": {"known_diabetes": False, "smoker": False, "prior_mi": False,
                         "heart_failure": False, "refractory_angina": False},
               "symptoms": ["DIAG-SYMPTOM-006", "DIAG-SYMPTOM-007"]}
    result = solve({"patient": patient}, kb=KB)
    assert any(d["id"] == "DIAG-DISEASE-006" for d in result["working_diagnoses"])
    for scale_id in ("PROT-SCALE-001", "PROT-SCALE-003"):
        scale = next(item for item in result["scales"] if item["id"] == scale_id)
        assert next(item["points"] for item in scale["items"] if item["code"] == "diabetes") == 0


def test_pneumonia_curb2_elderly_is_hospitalized():
    routing = solve(PNEUMONIA, kb=KB)["routing"]
    assert (routing["route"], routing["timeframe"]) == ("hospitalization", "срок определяет врач")
    assert routing["decisions"][0]["row"] == 1


@pytest.mark.parametrize("radiograph", [None, "normal", "pleural_effusion"])
def test_working_diagnosis_is_not_enough_to_apply_routing_table(radiograph):
    patient = PNEUMONIA["patient"] | {"exam_results": {"DIAG-EXAM-004": radiograph} if radiograph else {}}
    result = solve({"patient": patient}, kb=KB)
    assert result["working_diagnoses"][0]["id"] == "DIAG-DISEASE-003"
    assert result["routing"]["route"] is None
    assert result["routing"]["decisions"] == []
    asked_for_radiograph = any(q["kind"] == "routing" and any(i["code"] == "DIAG-EXAM-004" for i in q["inputs"])
                               for q in result["questions"])
    assert asked_for_radiograph == (radiograph is None)


def test_infiltrate_alone_does_not_apply_routing_table():
    patient = PNEUMONIA["patient"] | {"features": [], "denied_symptoms": ["DIAG-SYMPTOM-008"],
                                      "exam_results": {"DIAG-EXAM-004": "infiltrate", "DIAG-EXAM-003": "normal"}}
    assert solve({"patient": patient}, kb=KB)["routing"]["route"] is None


def test_suspected_diabetes_does_not_activate_table_without_entry_criteria():
    patient = next(case["patient"] for case in CASES if case["id"] == "TYP-36")
    result = solve({"patient": patient}, kb=KB)
    assert any(d["id"] == "DIAG-DISEASE-006" for d in result["working_diagnoses"])
    assert result["routing"]["route"] is None


def test_emergency_uses_severity_before_confirmation():
    patient = PNEUMONIA["patient"] | {"exam_results": {"DIAG-EXAM-004": "normal"}}
    patient["params"] = patient["params"] | {"spo2": 87}
    result = solve({"patient": patient}, kb=KB)
    assert result["urgency"]["level"] == "emergency"
    assert result["routing"]["route"] == "emergency"
    assert result["routing"]["decisions"] == []


def test_incomplete_severity_does_not_select_outpatient_route():
    patient = PNEUMONIA["patient"] | {"denied_symptoms": ["DIAG-SYMPTOM-003"],
                                      "facts": {"confusion": False, "immunocompromised": False,
                                                "known_diabetes": False, "heart_failure": False, "known_asthma": False},
                                      "params": {k: v for k, v in PNEUMONIA["patient"]["params"].items() if k != "urea"}}
    result = solve({"patient": patient}, kb=KB)
    assert result["routing"]["route"] is None
    assert result["routing"]["provisional"] is True
    assert any(q["kind"] == "routing" and any(i["code"] == "urea" for i in q["inputs"])
               for q in result["questions"])


def test_provisional_route_resolved_by_dialog_both_ways():
    no_dyspnea = run_dialog(PNEUMONIA, lambda item: "нет" if item["code"] == "DIAG-SYMPTOM-003" else None, kb=KB)
    assert no_dyspnea.solution["routing"]["route"] == "hospitalization"
    assert no_dyspnea.solution["routing"]["provisional"] is False
    cyanosis = run_dialog(PNEUMONIA, lambda item: "да" if item["code"] == "dyspnea.cyanosis" else None, kb=KB)
    assert cyanosis.solution["routing"]["route"] == "emergency"
    assert cyanosis.solution["urgency"]["level"] == "emergency"


def test_routing_question_asks_signs_of_unresolved_red_flag():
    questions = [q for q in solve(PNEUMONIA, kb=KB)["questions"] if q["kind"] == "routing"]
    codes = {i["code"] for q in questions for i in q["inputs"]}
    assert {"DIAG-SYMPTOM-003", "dyspnea.cyanosis"} <= codes


def test_excluded_red_flag_does_not_make_route_provisional():
    # САД 165 и ДАД 95 исключают осложнённый криз: строка 1 таблицы АГ ложна, маршрут окончательный.
    solution = solve({"patient": {"age": 62, "params": {"sbp": 165, "dbp": 95},
                                  "facts": {"smoker": True, "known_diabetes": False, "known_hypertension": True}}}, kb=KB)
    assert solution["routing"]["route"] == "urgent_referral" and solution["routing"]["provisional"] is False


def test_emergency_urgency_without_table_gives_emergency_route():
    solution = solve({"patient": {"age": 40, "symptoms": ["DIAG-SYMPTOM-004"], "params": {"gcs": 12}}}, kb=KB)
    assert solution["urgency"]["level"] == "emergency"
    assert solution["routing"]["route"] == "emergency" and solution["routing"]["decisions"] == []


def test_route_never_lowers_urgency_and_next_protocol_added():
    solution = solve({"patient": {"age": 64, "symptoms": ["DIAG-SYMPTOM-002"], "params": {"sbp": 200, "dbp": 115},
                                  "facts": {"known_hypertension": True}}}, kb=KB)
    assert solution["urgency"]["level"] == "emergency"
    assert any(p["id"] == "PROT-EMERGENCY_P-001" for p in solution["protocols"])


def test_refused_patient_has_no_route():
    solution = solve({"patient": {"age": 7, "symptoms": ["DIAG-SYMPTOM-004"]}}, kb=KB)
    assert solution["status"] == "refused" and solution["routing"]["route"] is None


def test_patient_role_sees_route_without_decision_tables():
    routing = solve(PNEUMONIA, role="patient", kb=KB)["routing"]
    assert set(routing) == {"route", "label", "timeframe", "provisional"}
    assert routing["label"] == "госпитализация"


def test_every_routing_step_is_traced():
    solution = solve(PNEUMONIA, kb=KB)
    traced = {t["source"] for t in solution["trace"] if t["kind"] == "routing"}
    assert {d["id"] for d in solution["routing"]["decisions"]} <= traced


@pytest.mark.parametrize("severity_key", ["route_severity", "route_urgency", "urgency_route", "route_labels"])
def test_routing_settings_come_from_schema(severity_key):
    assert KB.schema.solver_setting(severity_key, None), f"solver.{severity_key} должен быть задан в схеме"
