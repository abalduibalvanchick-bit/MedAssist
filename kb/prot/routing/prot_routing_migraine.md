---
id: PROT-ROUTING-006
schema_version: 2
title: 'Маршрутизация пациента: Мигрень'
domain: prot
category: routing
body_system:
- nervous
tags:
- routing
- migraine
- severity
urgency: urgent
access_level: professional
target_specialist:
- neurologist
- therapist
age_group:
- adult
relations:
- target: DIAG-DISEASE-005
  type: routing_for
  description: Маршрут для пациентов с мигренью.
- target: DIAG-REDFLAG-002
  type: has_red_flag
  description: Красные флаги требуют исключения вторичных причин.
- target: PROT-PROTOCOL-006
  type: routing_for
  description: Маршрутизация – часть протокола.
- target: PROT-EMERGENCY_P-006
  type: has_emergency_protocol
  description: Мигренозный статус – экстренная госпитализация.
- target: PROT-SCALE-006
  type: assessed_by
  description: Высокие баллы MIDAS направляют к неврологу.
for:
- DIAG-DISEASE-005
decisions:
- when:
    any:
    - redflag: DIAG-REDFLAG-002
    - symptom: DIAG-SYMPTOM-010
    - fact: confusion
  route: emergency
  timeframe: немедленно
  actions:
  - вызов скорой медицинской помощи
  - экстренная нейровизуализация для исключения субарахноидального кровоизлияния и инсульта
  explanation: Громоподобная головная боль, очаговый дефицит или нарушение сознания — признаки вторичной головной боли.
- when:
    emergency: DIAG-EMERGENCY-006
  route: emergency
  timeframe: немедленно
  actions:
  - обращение за неотложной помощью
  - переход к алгоритму при мигренозном статусе
  next:
  - PROT-EMERGENCY_P-006
  explanation: Приступ мигрени длительностью более 72 часов.
- when:
    any:
    - scale: PROT-SCALE-006
      op: '>='
      value: 11
    - param: migraine_days_per_month
      op: '>='
      value: 4
  route: urgent_referral
  timeframe: 2–4 недели
  actions:
  - направление к неврологу
  - решение о профилактической терапии
  - дневник головной боли
  next:
  - PROT-PROTOCOL-006
  explanation: Умеренная или тяжёлая дезадаптация по MIDAS или 4 и более дней мигрени в месяц.
- when:
    all:
    - scale: PROT-SCALE-006
      op: <=
      value: 5
    - param: migraine_days_per_month
      op: <
      value: 4
  route: outpatient
  actions:
  - купирующая терапия приступов
  - обучение пациента, контроль триггеров
  - наблюдение 1 раз в 6–12 месяцев
  explanation: До 5 баллов MIDAS и менее 4 дней мигрени в месяц. Критерии более срочных строк исключены.
sources:
- 'Ailani J. et al. The American Headache Society Consensus Statement: Update on integrating new migraine treatments into clinical practice. Headache. 2021;61(7):1021–1039.'
- Eigenbrodt A.K. et al. Diagnosis and management of migraine in ten steps. Nat Rev Neurol. 2021;17:501–514.
- Клинические рекомендации «Мигрень». Минздрав РФ, 2024.
clinical_guidelines:
- AHS Consensus Statement on migraine treatment, 2021
- КР «Мигрень», Минздрав РФ, 2024
last_medical_review: '2026-05-06'
medical_reviewer: модельная верификация (учебный проект)
author: Инженер знаний №3
version: '2.1'
date_created: '2026-05-02'
date_updated: '2026-09-21'
status: approved
disclaimer: true
---

# Маршрутизация пациента: Мигрень

> ⚕️ Документ определяет дальнейшие действия и направление пациента.

## Входные условия
- [[DIAG-DISEASE-005]] – установленный диагноз мигрени.
- Оценка тяжести по MIDAS (PROT-SCALE-006).
- Отсутствие «красных флагов» (при их наличии – сначала исключить вторичные причины).

## Категории маршрута

### 🟢 Амбулаторное ведение (терапевт / невролог поликлиники)
**Условия:**
- MIDAS 0–5 (минимальная и лёгкая степень).
- Приступы редкие (<4 дней/мес), хорошо купируются НПВС или триптанами.
- Отсутствие неврологического дефицита, нормальный неврологический осмотр.

**Действия:**
- Обучение пациента, назначение купирующей терапии.
- Плановое наблюдение 1 раз в 6–12 месяцев.

### 🟡 Направление к неврологу для профилактической терапии
**Условия:**
- MIDAS ≥ 11 (умеренная или тяжёлая степень) или ≥4 мигренозных дней в месяц.
- Неэффективность купирующей терапии (триптаны не снимают боль, частые анальгетики).
- Сопутствующие неврологические симптомы (аура, но без красных флагов).

**Действия:**
- Назначение профилактической терапии (бета-блокаторы, топирамат, амитриптилин).
- Оценка эффективности через 2–3 месяца.
- При неэффективности – смена препарата.

### 🔴 Экстренная помощь (скорая помощь, неврологическое отделение)
**Условия:**
- [[DIAG-REDFLAG-002]] – внезапная сильнейшая головная боль (подозрение на субарахноидальное кровоизлияние или инсульт).
- Мигренозный статус (приступ >72 часов с выраженными симптомами).
- Появление очаговой неврологической симптоматики, спутанность сознания.

**Действия:**
- Немедленный вызов скорой помощи.
- Переход к [[PROT-EMERGENCY_P-006]] (стационарное лечение).
- Нейровизуализация (КТ, МРТ) для исключения органической патологии.

## Направление к специалистам
- **Терапевт (ПМСП)**: ведение лёгкой эпизодической мигрени.
- **Невролог**: частые приступы, рефрактерное течение, необходимость профилактики.
- **Нейрохирург / радиолог**: при подозрении на объёмное образование, аневризму.

## Связь с клиническим протоколом
- [[PROT-PROTOCOL-006]]

## Ограничения
- Дифференциация между мигренью и другими первичными головными болями может быть сложной.

## Источники
1. Ailani J. et al. The American Headache Society Consensus Statement: Update on integrating new migraine treatments into clinical practice. Headache. 2021;61(7):1021–1039.
2. Eigenbrodt A.K. et al. Diagnosis and management of migraine in ten steps. Nat Rev Neurol. 2021;17:501–514.
3. Клинические рекомендации «Мигрень». Минздрав РФ, 2024.
