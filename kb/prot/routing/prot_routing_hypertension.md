---
id: PROT-ROUTING-001
schema_version: 2
title: 'Маршрутизация пациента: Артериальная гипертензия'
domain: prot
category: routing
body_system:
- cardiovascular
tags:
- routing
- hypertension
urgency: routine
access_level: professional
target_specialist:
- therapist
- cardiologist
age_group:
- adult
relations:
- target: DIAG-DISEASE-001
  type: routing_for
  description: Маршрутизация применяется к пациентам с артериальной гипертензией.
- target: DIAG-REDFLAG-001
  type: has_red_flag
  description: Красные флаги определяют экстренный маршрут.
- target: PROT-PROTOCOL-001
  type: routing_for
  description: Маршрутизация является частью общего протокола.
- target: PROT-EMERGENCY_P-001
  type: has_emergency_protocol
  description: При экстренных признаках выполняется переход к emergency-алгоритму.
- target: PROT-SCALE-001
  type: assessed_by
  description: Оценка риска влияет на выбор маршрута.
for:
- DIAG-DISEASE-001
decisions:
- when:
    redflag: DIAG-REDFLAG-001
  route: emergency
  timeframe: немедленно
  actions:
  - вызов скорой медицинской помощи
  - переход к алгоритму неотложной помощи при гипертоническом кризе
  next:
  - PROT-EMERGENCY_P-001
  explanation: Выраженное повышение АД с признаками острого поражения органов-мишеней — осложнённый гипертонический криз.
- when:
    any:
    - param: sbp
      op: '>='
      value: 180
    - param: dbp
      op: '>='
      value: 110
    - scale_category: PROT-SCALE-001
      value: high
  route: urgent_referral
  timeframe: 24–72 часа
  actions:
  - консультация врача в ближайшие 24–72 часа
  - дообследование для оценки поражения органов-мишеней
  - пересмотр антигипертензивной терапии
  next:
  - PROT-PROTOCOL-001
  explanation: АГ 3 степени без признаков острого поражения органов-мишеней или высокий сердечно-сосудистый риск требуют ускоренной оценки.
- when:
    any:
    - scale_category: PROT-SCALE-001
      value: low
    - scale_category: PROT-SCALE-001
      value: moderate
  route: outpatient
  actions:
  - наблюдение у терапевта
  - модификация образа жизни
  - плановое назначение или коррекция терапии по клиническому протоколу
  explanation: Низкая или умеренная категория риска по шкале. Критерии более срочных строк исключены.
sources:
- Клинические рекомендации «Артериальная гипертензия у взрослых». Минздрав РФ, 2024.
- Mancia G. et al. 2023 ESH Guidelines for the management of arterial hypertension. J Hypertens. 2023;41:1874–2071.
clinical_guidelines:
- КР «Артериальная гипертензия у взрослых», Минздрав РФ, 2024
- 2023 ESH Guidelines for the management of arterial hypertension
last_medical_review: '2026-04-09'
medical_reviewer: модельная верификация (учебный проект)
author: Инженер знаний №3
version: '2.1'
date_created: '2026-04-09'
date_updated: '2026-09-16'
status: approved
disclaimer: true
---

# Маршрутизация пациента: Артериальная гипертензия

> ⚕️ Документ определяет дальнейшие действия и направление пациента.

## Входные условия
- [[DIAG-DISEASE-001]]
- Повышенное артериальное давление
- [[DIAG-REDFLAG-001]]

## Общий принцип маршрутизации
Маршрут пациента определяется уровнем артериального давления, наличием симптомов и признаков поражения органов-мишеней.

## Категории маршрута

### 🟢 Амбулаторное ведение
**Условия:**
- стабильное повышение АД;
- отсутствие симптомов поражения органов-мишеней.

**Действия:**
- наблюдение у терапевта;
- коррекция образа жизни;
- плановое назначение терапии.

### 🟡 Срочное направление
**Условия:**
- выраженное повышение АД;
- наличие симптомов, таких как головная боль и головокружение.

**Действия:**
- консультация врача в ближайшие 24–72 часа;
- дообследование;
- пересмотр тактики лечения.

### 🔴 Экстренная помощь
**Условия:**
- [[DIAG-REDFLAG-001]]

**Действия:**
- немедленный вызов скорой помощи;
- переход к [[PROT-EMERGENCY_P-001]].

### 🏥 Госпитализация
**Показания:**
- неэффективность терапии;
- осложнения;
- тяжёлое течение.

**Тип:**
- экстренная или плановая.

## Направление к специалистам
- терапевт → первичное ведение;
- кардиолог → осложнённые случаи.

## Связь с клиническим протоколом
- [[PROT-PROTOCOL-001]]

## Связь с неотложными алгоритмами
- [[PROT-EMERGENCY_P-001]]

## Комментарии и ограничения
- решение принимается индивидуально;
- учитываются сопутствующие заболевания.

## Источники
1. Клинические рекомендации «Артериальная гипертензия у взрослых». Минздрав РФ, 2024.
2. Mancia G. et al. 2023 ESH Guidelines for the management of arterial hypertension. J Hypertens. 2023;41:1874–2071.
