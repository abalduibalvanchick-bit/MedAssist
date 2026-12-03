"""Маршрутизация пациента по таблицам решений карточек routing (задача T1).

Модуль работает после неподвижной точки прямого вывода: ему нужны основания
диагноза, шкалы, профили и распознанные опасные состояния.

1. Активация. Карточка routing рассматривается, если её поле for пересекается
   с установленными диагнозами, распознанными неотложными состояниями или сообщёнными
   симптомами, либо на неё передал управление красный флаг или неотложное
   состояние (поле action, см. Conclusions.routing_refs). Явное условие entry
   задаёт основание для применения таблицы. Рабочий диагноз используется
   для выбора уточнений при неизвестном entry.

2. Выбор строки. Строки decisions упорядочены от тяжёлого маршрута к лёгкому
   (это проверяет валидатор) и оцениваются по порядку в трёхзначной логике:

       нерешённые := []
       для каждой строки:
           истинно    → выбрать строку, закончить
           неизвестно → нерешённые += строка
       запасная строка требует истинного условия и исключённых более тяжёлых строк
       предварительно := есть нерешённая строка тяжелее выбранной

   Предварительный маршрут не скрывает более тяжёлый вариант: решатель задаёт
   вопрос с полями ввода, ответ на который подтверждает или исключает его.

3. Итог. Итоговый маршрут — самый тяжёлый из маршрутов карточек и действий
   route правил. При одинаковом виде маршрута берётся ближайший срок.
   Амбулаторный маршрут требует исключения более тяжёлых вариантов.
   Маршрут повышает срочность по solver.route_urgency; экстренная
   срочность без экстренного маршрута даёт экстренный маршрут (solver.urgency_route).
   Следующие шаги выбранной строки (next: протокол, алгоритм неотложной помощи)
   добавляются в дальнейшие действия.

Все соответствия и подписи берутся из схемы (раздел solver), пороги — из карточек.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..conditions import ConditionRefs, Truth, evaluate
from .engine import raise_urgency, record_step
from .explain import justify, justify_false
from .inputs import describe_input, inputs_from_refs, is_known, label_of, missing_inputs_deep

if TYPE_CHECKING:  # pragma: no cover
    from .engine import Conclusions
    from .knowledge import KnowledgeBase

_DEFAULT_SEVERITY = ["outpatient", "urgent_referral", "hospitalization", "emergency"]
_NEXT_AS_ACTIONS = ("protocol", "emergency_p")


@dataclass
class RouteDecision:
    """Решение по одной карточке маршрутизации."""

    card_id: str
    title: str
    route: str | None
    timeframe: str
    actions: list[str]
    explanation: str
    row: int | None                      # номер строки decisions; None — маршрут по умолчанию
    next: list[str] = field(default_factory=list)
    because: list[str] = field(default_factory=list)
    activated_by: list[str] = field(default_factory=list)
    unresolved: list[dict[str, Any]] = field(default_factory=list)  # более тяжёлые строки с неизвестным условием

    @property
    def provisional(self) -> bool:
        return bool(self.unresolved)


@dataclass
class RoutingResult:
    route: str | None = None
    timeframe: str = ""
    sources: list[str] = field(default_factory=list)
    decisions: list[RouteDecision] = field(default_factory=list)
    questions: list[dict[str, Any]] = field(default_factory=list)
    unresolved: list[dict[str, Any]] = field(default_factory=list)

    severity: list[str] = field(default_factory=lambda: list(_DEFAULT_SEVERITY), repr=False)
    timeframe_order: list[str] = field(default_factory=list, repr=False)

    @property
    def provisional(self) -> bool:
        """Итог предварительный, пока возможен более тяжёлый маршрут или более ранний срок."""
        return any(
            _priority(self.severity, self.timeframe_order, u["route"], u["timeframe"])
            > _priority(self.severity, self.timeframe_order, self.route, self.timeframe)
            for u in self.unresolved
        )


def _sev_index(order: list[str], route: str | None) -> int:
    return order.index(route) if route in order else -1


def _priority(severity, timeframe_order, route, timeframe):
    duration_rank = timeframe_order.index(timeframe) if timeframe in timeframe_order else len(timeframe_order)
    return _sev_index(severity, route), -duration_rank


def _timeframe(schema, route, timeframe=""):
    return schema.solver_setting("emergency_timeframe", "немедленно") if route == "emergency" else timeframe


def _activation(card, memory: "Conclusions") -> list[str]:
    """Источники активации таблицы или запроса её входных условий."""
    facts = memory.facts
    present = facts.diseases | facts.emergencies | facts.symptoms
    if card.metadata.get("entry"):
        present |= facts.working_diseases
    reasons = [target for target in (card.metadata.get("for") or []) if target in present]
    reasons += [ref["source"] for ref in memory.routing_refs if ref["id"] == card.id]
    return list(dict.fromkeys(reasons))


def _decide(card, memory: "Conclusions", kb: "KnowledgeBase", result: RoutingResult,
            entry_evidence: list[str]) -> RouteDecision:
    schema = kb.schema
    unresolved: list[dict[str, Any]] = []
    chosen: dict[str, Any] | None = None
    row: int | None = None
    rows = list(enumerate(card.metadata["decisions"]))
    fallback = card.metadata.get("default")
    if fallback and fallback.get("when"):
        rows.append((None, fallback))
    for index, decision in rows:
        condition = decision["when"]
        route = decision["route"]
        timeframe = _timeframe(schema, route, decision.get("timeframe", ""))
        truth = evaluate(condition, memory.facts, schema)
        if truth is Truth.TRUE:
            if not (unresolved and (index is None or route == "outpatient")):
                chosen, row = decision, index
            break
        if truth is Truth.UNKNOWN:
            unresolved.append({"row": index, "route": route, "timeframe": timeframe, "when": condition})
    if chosen is not None:
        because = justify(chosen["when"], memory.facts, kb)
    else:
        chosen = {}
        because = ["Для выбора строки недостаточно подтверждённых условий."]
    route = chosen.get("route")
    timeframe = _timeframe(schema, route, chosen.get("timeframe", ""))
    priority = _priority(result.severity, result.timeframe_order, route, timeframe)
    heavier = [u for u in unresolved
               if _priority(result.severity, result.timeframe_order, u["route"], u["timeframe"]) > priority]
    return RouteDecision(
        card_id=card.id, title=card.title, route=route, timeframe=timeframe,
        actions=list(chosen.get("actions") or []), explanation=str(chosen.get("explanation", "")), row=row,
        next=list(chosen.get("next") or []), because=[*entry_evidence, *because], unresolved=heavier,
    )


def _routing_inputs(conditions, memory: "Conclusions", kb: "KnowledgeBase") -> list[dict[str, Any]]:
    refs = ConditionRefs()
    for condition in conditions:
        missing = missing_inputs_deep(condition, memory.facts, kb)
        refs.params |= missing.params
        refs.facts |= missing.facts
        refs.features |= missing.features
        refs.card_ids |= missing.card_ids
    inputs = inputs_from_refs(refs, kb)
    for scale_id in sorted(refs.card_ids & memory.scales.keys()):
        for code in sorted(memory.scales[scale_id].missing):
            field = describe_input(code, kb)
            if field and not is_known(field, memory.facts) and field not in inputs:
                inputs.append(field)
    return inputs


def select_routes(memory: "Conclusions", kb: "KnowledgeBase") -> RoutingResult:
    """Выбирает маршрут по таблицам решений; дописывает трассу, срочность и дальнейшие действия."""
    schema = kb.schema
    severity = list(schema.solver_setting("route_severity", _DEFAULT_SEVERITY))
    route_urgency = dict(schema.solver_setting("route_urgency", {}))
    timeframe_urgency = schema.solver_setting("route_timeframe_urgency", {})
    timeframe_order = schema.solver_setting("route_timeframe_order", [])
    emergency_timeframe = schema.solver_setting("emergency_timeframe", "немедленно")
    labels = dict(schema.solver_setting("route_labels", {}))
    result = RoutingResult(severity=severity, timeframe_order=timeframe_order)
    if memory.refusal is not None:
        return result
    iteration = memory.iterations + 1

    for card in kb.category("routing"):
        reasons = _activation(card, memory)
        entry = card.metadata.get("entry")
        entry_state = evaluate(entry, memory.facts, schema) if entry else None
        if not reasons and entry_state is not Truth.TRUE:
            continue
        if entry_state is Truth.UNKNOWN:
            possible = _decide(card, memory, kb, result, [])
            result.unresolved.extend(possible.unresolved)
            if possible.route:
                result.unresolved.append({"route": possible.route, "timeframe": possible.timeframe})
            inputs = _routing_inputs([entry], memory, kb)
            if inputs:
                result.questions.append({
                    "kind": "routing", "source": card.id, "inputs": inputs, "ask": [label_of(i) for i in inputs],
                    "text": "Для применения таблицы маршрутизации уточните основание диагноза.",
                })
            record_step(memory, "routing", card.id, card.title,
                        [f"нет данных: {label_of(i)}" for i in inputs] or ["Основание маршрута требует уточнения."],
                        ["Маршрут по этой таблице пока не определён."], iteration)
            continue
        if entry_state is Truth.FALSE:
            record_step(memory, "routing", card.id, card.title, justify_false(entry, memory.facts, kb),
                        ["Условие применения таблицы не выполнено."], iteration)
            continue
        evidence = justify(entry, memory.facts, kb) if entry else []
        decision = _decide(card, memory, kb, result, evidence)
        decision.activated_by = reasons
        effects = ["Маршрут по этой таблице пока не определён."]
        if decision.route is not None:
            result.decisions.append(decision)
            effects = [f"строка таблицы: {labels.get(decision.route, decision.route)}"
                       + (f", {decision.timeframe}" if decision.timeframe else "")]
        result.unresolved.extend(decision.unresolved)
        if decision.provisional:
            effects.append("предварительно: не исключены " + ", ".join(
                labels.get(u["route"], u["route"]) for u in decision.unresolved))
        for target in decision.next:
            next_card = kb.get(target)
            if next_card is not None and next_card.category in _NEXT_AS_ACTIONS \
                    and not any(p["id"] == target for p in memory.protocols):
                memory.protocols.append({"id": target, "source": card.id})
                effects.append(f"переход: {next_card.title}")
        record_step(memory, "routing", card.id, card.title, decision.because, effects, iteration)
        if decision.provisional:
            inputs = _routing_inputs((item["when"] for item in decision.unresolved), memory, kb)
            if inputs:
                worst = max(decision.unresolved, key=lambda u: _priority(severity, timeframe_order, u["route"], u["timeframe"]))
                text = (f"Для проверки более срочного варианта «{labels.get(worst['route'], worst['route'])}» "
                        f"({card.title.split(': ', 1)[-1]}), уточните данные."
                        if decision.route else "Уточните данные для выбора маршрута.")
                result.questions.append({
                    "kind": "routing", "source": card.id, "inputs": inputs, "ask": [label_of(i) for i in inputs],
                    "text": text,
                })

    # Итоговый маршрут: самый тяжёлый из карточек и действий route правил.
    candidates = [(d.route, d.timeframe, d.card_id) for d in result.decisions]
    candidates += [(r["route"], emergency_timeframe if r["route"] == "emergency" else r.get("timeframe", ""),
                    r["source"]) for r in memory.routes]
    urgency_route = dict(schema.solver_setting("urgency_route", {})).get(memory.urgency)
    if urgency_route:
        reasons = [s["source"] for s in memory.urgency_sources if s["level"] == memory.urgency]
        candidates += [(urgency_route, emergency_timeframe, reasons[0] if reasons else "urgency")]
    if candidates:
        top = max(_sev_index(severity, c[0]) for c in candidates)
        best = [c for c in candidates if _sev_index(severity, c[0]) == top]
        route = best[0][0]
        if route == "outpatient" and any(_sev_index(severity, pending["route"]) > top for pending in result.unresolved):
            result.decisions = [d for d in result.decisions if d.route != "outpatient"]
            record_step(memory, "routing", best[0][2], "Итоговый маршрут",
                        ["Остаются неизвестные условия более срочного маршрута."],
                        ["Итоговый маршрут пока не определён."], iteration)
            return result
        best.sort(key=lambda c: _priority(severity, timeframe_order, c[0], c[1]), reverse=True)
        result.route = route
        result.timeframe = next((c[1] for c in best if c[1]), "")
        result.sources = list(dict.fromkeys(c[2] for c in best))
        level = route_urgency.get(result.route) or timeframe_urgency.get(result.timeframe)
        if level:
            effects: list[str] = []
            raise_urgency(memory, level, result.sources[0],
                          f"маршрут «{labels.get(result.route, result.route)}»", effects)
            if effects:
                record_step(memory, "routing", result.sources[0], "Итоговый маршрут",
                            [f"маршрут: {labels.get(result.route, result.route)}"], effects, iteration)
    return result


def routing_to_dict(result: RoutingResult, kb: "KnowledgeBase") -> dict[str, Any]:
    labels = dict(kb.schema.solver_setting("route_labels", {}))
    return {
        "route": result.route,
        "label": labels.get(result.route, result.route) if result.route else None,
        "timeframe": result.timeframe,
        "provisional": result.provisional,
        "sources": result.sources,
        "decisions": [{
            "id": d.card_id, "title": d.title, "route": d.route, "label": labels.get(d.route, d.route),
            "timeframe": d.timeframe, "row": d.row, "actions": d.actions, "explanation": d.explanation, "because": d.because,
            "next": d.next, "activated_by": d.activated_by, "provisional": d.provisional,
            "unresolved": [{"row": u["row"], "route": u["route"], "label": labels.get(u["route"], u["route"])}
                           for u in d.unresolved],
        } for d in result.decisions],
    }
