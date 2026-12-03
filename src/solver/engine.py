"""Машина прямого вывода решателя MedAssist.

Алгоритм — прямой (от фактов к заключениям) вывод до неподвижной точки:

    повторять, пока рабочая память меняется (не более MAX_ITERATIONS раз):
        1. профили пациента        ← условия criteria карточек profile
        2. шкалы                   ← параметры карточек scale (интервально)
        3. красные флаги           ← условия triggers карточек redflag
        4. неотложные состояния    ← условия criteria карточек emergency
        5. продукционные правила   ← kb/rules, по убыванию приоритета;
                                     каждое правило срабатывает не более
                                     одного раза (рефрактерность)
    правило refuse прекращает вывод (граница применимости).

Все знания берутся из базы знаний; в коде нет ни одного медицинского порога.
Каждое срабатывание записывается в трассу вместе с фактами-основаниями.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..conditions import PatientFacts, Truth, evaluate
from .explain import justify, justify_false
from .inference_graph import InferenceGraph
from .knowledge import KnowledgeBase, Rule
from .scales import ScaleResult, compute_scale

# Значения по умолчанию на случай, если в схеме нет раздела solver. Рабочие
# значения задаются в kb/_schema/schema.yaml (solver.working_diagnosis_score —
# суммарный вес гипотезы-заболевания, начиная с которого она становится рабочим
# диагнозом и доступна условиям {disease: ...}; solver.max_iterations).
MAX_ITERATIONS = 20
WORKING_DIAGNOSIS_SCORE = 3
URGENCY_ORDER = ["elective", "routine", "urgent", "emergency"]
URGENCY_LABELS = {"elective": "отложенная", "routine": "плановая", "urgent": "срочная", "emergency": "экстренная"}


@dataclass
class TraceStep:
    step: int
    iteration: int
    kind: str            # profile | scale | redflag | emergency | rule | diagnosis
    source_id: str
    title: str
    because: list[str] = field(default_factory=list)
    effects: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"step": self.step, "iteration": self.iteration, "kind": self.kind, "source": self.source_id,
                "title": self.title, "because": self.because, "effects": self.effects}


@dataclass
class Hypothesis:
    target: str
    score: int = 0
    sources: list[str] = field(default_factory=list)


@dataclass
class Conclusions:
    """Рабочая память и результаты вывода."""

    facts: PatientFacts
    urgency: str = "routine"
    urgency_sources: list[dict[str, str]] = field(default_factory=list)
    hypotheses: dict[str, Hypothesis] = field(default_factory=dict)
    working_diagnoses: list[str] = field(default_factory=list)
    scales: dict[str, ScaleResult] = field(default_factory=dict)
    exams: dict[str, dict[str, Any]] = field(default_factory=dict)
    routes: list[dict[str, str]] = field(default_factory=list)
    protocols: list[dict[str, str]] = field(default_factory=list)
    # Карточки маршрутизации, к которым передал управление красный флаг или
    # неотложное состояние (поле action). Их таблицы решений исполняет модуль
    # маршрутизации; в список протоколов они не попадают.
    routing_refs: list[dict[str, str]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    clarifications: list[dict[str, str]] = field(default_factory=list)
    refusal: dict[str, str] | None = None
    fired_rules: list[str] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)
    iterations: int = 0


def record_step(memory: Conclusions, kind: str, source: str, title: str, because: list[str],
                effects: list[str], iteration: int) -> None:
    """Добавляет шаг в трассу вывода (используется ядром и модулями этапа 2)."""
    memory.trace.append(TraceStep(len(memory.trace) + 1, iteration, kind, source, title, because, effects))


def raise_urgency(memory: Conclusions, level: str, source: str, reason: str, effects: list[str]) -> None:
    """Повышает срочность (никогда не понижает) и запоминает основание."""
    if level not in URGENCY_ORDER:
        return
    memory.urgency_sources.append({"level": level, "source": source, "reason": reason})
    if URGENCY_ORDER.index(level) > URGENCY_ORDER.index(memory.urgency):
        memory.urgency = level
        effects.append(f"срочность повышена: {URGENCY_LABELS[level]}")


class InferenceEngine:
    def __init__(self, kb: KnowledgeBase, *, working_diagnosis_score: int | None = None,
                 max_iterations: int | None = None, graph: InferenceGraph | None = None) -> None:
        self.kb = kb
        self.schema = kb.schema
        self.graph = graph
        self.working_diagnosis_score = int(working_diagnosis_score if working_diagnosis_score is not None
                                           else self.schema.solver_setting("working_diagnosis_score", WORKING_DIAGNOSIS_SCORE))
        self.max_iterations = int(max_iterations if max_iterations is not None
                                  else self.schema.solver_setting("max_iterations", MAX_ITERATIONS))

    # ------------------------------------------------------------------ запуск
    def run(self, facts: PatientFacts) -> Conclusions:
        memory = Conclusions(facts=facts)
        if self.graph is not None:
            self.graph.seed(facts)
        self._iteration = 0
        for item in facts.derived:
            if item["kind"] == "disease":
                self._record(memory, "input", item["code"], self.kb.title(item["code"]), item["because"],
                             [f"установленный диагноз: {self.kb.title(item['code'])}"])
            else:
                label = self.kb.label("fact", item["code"])
                self._record(memory, "input", item["code"], label, item["because"],
                             [f"{label}: {'да' if item['value'] else 'нет'}"])
        memory.working_diagnoses = sorted(facts.diseases | facts.working_diseases)
        changed = False
        for iteration in range(1, self.max_iterations + 1):
            self._iteration = iteration
            memory.iterations = iteration
            changed = False
            changed |= self._derive_profiles(memory)
            changed |= self._derive_scales(memory)
            changed |= self._derive_cards(memory, "redflag", "triggers", memory.facts.red_flags)
            changed |= self._derive_cards(memory, "emergency", "criteria", memory.facts.emergencies)
            changed |= self._fire_rules(memory)
            if memory.refusal is not None or not changed:
                break
        if memory.refusal is None:
            self._mark_excluded(memory)
        if self.graph is not None:
            if memory.refusal is not None:
                self.graph.stop = "Вывод остановлен правилом о границе применимости."
            elif changed:
                self.graph.stop = "Достигнут предел итераций прямого вывода."
            else:
                self.graph.stop = "Рабочая память больше не меняется. Маршрут и протоколы рассчитываются после прямого вывода."
        return memory

    def _mark_excluded(self, memory: Conclusions) -> None:
        """После неподвижной точки: сущность, чьё условие ложно, исключена (а не «неизвестна»).

        До неподвижной точки этого делать нельзя — условие может стать истинным на следующей
        итерации. После неё новых выводов нет, поэтому ложное условие окончательно ложно.
        Исключения используют модули этапа 2 (маршрутизация, протоколы) и вопросы.
        """
        facts = memory.facts
        for category, field_name, derived in (("redflag", "triggers", facts.red_flags),
                                              ("emergency", "criteria", facts.emergencies),
                                              ("profile", "criteria", facts.profiles)):
            for card in self.kb.category(category):
                condition = card.metadata.get(field_name)
                if card.id not in derived and condition and evaluate(condition, facts, self.schema) is Truth.FALSE:
                    facts.excluded.add(card.id)
                    if self.graph is not None:
                        reads = []
                        evidence = justify_false(condition, facts, self.kb, reads=reads)
                        self.graph.record("Исключение после завершения вывода", card.id, self._iteration,
                                          reads, {(category, card.id): False}, evidence=evidence)

    # ------------------------------------------------------------------ шаги
    def _record(self, memory: Conclusions, kind: str, source: str, title: str,
                because: list[str], effects: list[str]) -> None:
        record_step(memory, kind, source, title, because, effects, self._iteration)

    def _derive_profiles(self, memory: Conclusions) -> bool:
        changed = False
        for card in self.kb.category("profile"):
            if card.id in memory.facts.profiles:
                continue
            condition = card.metadata.get("criteria")
            if condition and evaluate(condition, memory.facts, self.schema) is Truth.TRUE:
                reads = [] if self.graph is not None else None
                because = justify(condition, memory.facts, self.kb, reads=reads)
                memory.facts.profiles.add(card.id)
                effects = [f"профиль пациента: {card.title}"]
                self._record(memory, "profile", card.id, card.title, because, effects)
                if self.graph is not None:
                    self.graph.record(card.title, card.id, self._iteration, reads,
                                      {("profile", card.id): True}, evidence=because, effects=effects)
                changed = True
        return changed

    def _derive_scales(self, memory: Conclusions) -> bool:
        changed = False
        for card in self.kb.category("scale"):
            reads = [] if self.graph is not None else None
            result = compute_scale(card, memory.facts, self.schema, reads=reads)
            updated = {}
            memory.scales[card.id] = result
            bounds = (result.low, result.high)
            if card.metadata.get("missing_policy") != "fail" and memory.facts.scale_bounds.get(card.id) != bounds:
                memory.facts.scale_bounds[card.id] = bounds
                updated["scale", card.id] = result.value if result.complete else bounds
                changed = True
            effects = []
            if result.complete and memory.facts.scales.get(card.id) != result.value:
                memory.facts.scales[card.id] = result.value
                updated["scale", card.id] = result.value
                effects.append(f"{card.title}: {result.value:g} балл(ов)")
            if result.category and memory.facts.scale_categories.get(card.id) != result.category:
                memory.facts.scale_categories[card.id] = result.category
                updated["scale_category", card.id] = result.category
                effects.append(f"категория: {result.category_label}"
                               + ("" if result.complete else f" (сумма {result.low:g}–{result.high:g}, часть данных отсутствует)"))
            known = [f"{item.label}: {item.points:g}" + (f" ({item.detail})" if item.detail else "")
                     for item in result.items if item.points is not None] if effects or (self.graph is not None and updated) else []
            if effects:
                self._record(memory, "scale", card.id, card.title, known, effects)
                changed = True
            if self.graph is not None and updated:
                self.graph.record(card.title, card.id, self._iteration, reads, updated, evidence=known, effects=effects)
        return changed

    def _derive_cards(self, memory: Conclusions, category: str, field_name: str, target: set[str]) -> bool:
        changed = False
        for card in self.kb.category(category):
            if card.id in target:
                continue
            condition = card.metadata.get(field_name)
            if category == "emergency" and card.id in memory.facts.diseases:
                condition = {"established_disease": card.id}
            if not condition or evaluate(condition, memory.facts, self.schema) is not Truth.TRUE:
                continue
            reads = [] if self.graph is not None else None
            before = self._graph_state(memory) if self.graph is not None else None
            because = justify(condition, memory.facts, self.kb, reads=reads)
            target.add(card.id)
            kind_label = "красный флаг" if category == "redflag" else "неотложное состояние"
            effects = [f"{kind_label}: {card.title}"]
            self._raise_urgency(memory, card.urgency, card.id, f"{kind_label} «{card.title}»", effects)
            follow = card.metadata.get("action") or card.metadata.get("emergency_protocol")
            if follow:
                self._add_protocol(memory, follow, card.id, effects)
            self._record(memory, category, card.id, card.title, because, effects)
            self._record_graph_changes(memory, before, card.id, card.title, reads, because, effects)
            changed = True
        return changed

    def _fire_rules(self, memory: Conclusions) -> bool:
        changed = False
        for rule in self.kb.rules:
            if rule.id in memory.fired_rules:
                continue
            if evaluate(rule.condition, memory.facts, self.schema) is not Truth.TRUE:
                continue
            reads = [] if self.graph is not None else None
            before = self._graph_state(memory) if self.graph is not None else None
            evidence = justify(rule.condition, memory.facts, self.kb, reads=reads) if self.graph is not None else None
            memory.fired_rules.append(rule.id)
            effects = self._apply_actions(memory, rule)
            because = justify(rule.condition, memory.facts, self.kb)
            self._record(memory, "rule", rule.id, rule.title, because, effects)
            self._record_graph_changes(memory, before, rule.id, rule.title, reads, evidence, effects)
            changed = True
            if memory.refusal is not None:
                break
        return changed

    def _graph_state(self, memory: Conclusions) -> dict:
        state = self.graph.fact_values(memory.facts)
        state.update((("hypothesis", target), hyp.score) for target, hyp in memory.hypotheses.items())
        state["urgency", "urgency"] = URGENCY_LABELS[memory.urgency]
        state.update((("exam", code), ", ".join(value["roles"])) for code, value in memory.exams.items())
        for kind, items in (("protocol", memory.protocols), ("routing_ref", memory.routing_refs)):
            state.update(((kind, item["id"]), "активирован") for item in items)
        for kind, items in (("warning", memory.warnings), ("clarification", memory.clarifications)):
            state.update(((kind, item["source"] + "#" + str(index + 1)), item["text"]) for index, item in enumerate(items))
        state.update((("route", item["source"] + "#" + str(index + 1)), (item["route"], item["timeframe"])) for index, item in enumerate(memory.routes))
        if memory.refusal is not None:
            state["refusal", memory.refusal["source"]] = memory.refusal["text"]
        return state

    def _record_graph_changes(self, memory, before, source, title, reads, evidence, effects):
        if self.graph is None:
            return
        changes = {key: value for key, value in self._graph_state(memory).items() if before.get(key) != value}
        self.graph.record(title, source, self._iteration, reads, changes, evidence=evidence, effects=effects)

    # ------------------------------------------------------------------ действия
    def _apply_actions(self, memory: Conclusions, rule: Rule) -> list[str]:
        effects: list[str] = []
        for action in rule.actions:
            name, value = next(iter(action.items()))
            if name == "assert_hypothesis":
                target, weight = value["target"], int(value.get("weight", 1))
                hyp = memory.hypotheses.setdefault(target, Hypothesis(target))
                hyp.score += weight
                hyp.sources.append(rule.id)
                effects.append(f"гипотеза «{self.kb.title(target)}» +{weight} (итого {hyp.score})")
                card = self.kb.get(target)
                if (card is not None and card.category == "disease" and hyp.score >= self.working_diagnosis_score
                        and target not in memory.facts.diseases and target not in memory.facts.working_diseases):
                    memory.facts.working_diseases.add(target)
                    memory.working_diagnoses.append(target)
                    effects.append(f"рабочий диагноз: {card.title}")
            elif name == "trigger_red_flag":
                if value not in memory.facts.red_flags:
                    memory.facts.red_flags.add(value)
                    effects.append(f"красный флаг: {self.kb.title(value)}")
                    self._raise_urgency(memory, self.kb.card_urgency(value), rule.id, rule.title, effects)
            elif name == "set_urgency":
                self._raise_urgency(memory, str(value), rule.id, rule.title, effects)
            elif name == "recommend_exam":
                target, role = (value["target"], value.get("role", "supports")) if isinstance(value, dict) else (value, "supports")
                entry = memory.exams.setdefault(target, {"roles": [], "sources": []})
                if role not in entry["roles"]:
                    entry["roles"].append(role)
                entry["sources"].append(rule.id)
                effects.append(f"обследование: {self.kb.title(target)} ({role})")
            elif name == "route":
                route, timeframe = (value["value"], value.get("timeframe", "")) if isinstance(value, dict) else (value, "")
                memory.routes.append({"route": route, "timeframe": timeframe, "source": rule.id})
                effects.append(f"маршрут: {route}" + (f", {timeframe}" if timeframe else ""))
            elif name == "apply_protocol":
                self._add_protocol(memory, str(value), rule.id, effects)
            elif name == "warn":
                memory.warnings.append({"text": str(value), "source": rule.id})
                effects.append("предупреждение о безопасности")
            elif name == "request_clarification":
                memory.clarifications.append({"text": str(value), "source": rule.id})
                effects.append("запрос уточнения")
            elif name == "refuse":
                memory.refusal = {"text": str(value), "source": rule.id}
                effects.append("отказ: вне области применимости")
        return effects

    def _raise_urgency(self, memory: Conclusions, level: str, source: str, reason: str, effects: list[str]) -> None:
        raise_urgency(memory, level, source, reason, effects)

    def _add_protocol(self, memory: Conclusions, card_id: str, source: str, effects: list[str]) -> None:
        card = self.kb.get(card_id)
        if card is not None and card.category == "routing":
            if not any(r["id"] == card_id for r in memory.routing_refs):
                memory.routing_refs.append({"id": card_id, "source": source})
                effects.append(f"маршрутизация: {card.title}")
            return
        if any(p["id"] == card_id for p in memory.protocols):
            return
        memory.protocols.append({"id": card_id, "source": source})
        effects.append(f"переход: {self.kb.title(card_id)}")
