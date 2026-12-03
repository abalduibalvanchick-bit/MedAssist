---
id: PROT-PROTOCOL-002
schema_version: 2
title: 'Клинический протокол: Сахарный диабет 2 типа'
domain: prot
category: protocol
body_system:
- endocrine
tags:
- protocol
- diabetes
- type2
urgency: routine
access_level: professional
target_specialist:
- therapist
- endocrinologist
age_group:
- adult
evidence_level: Ia
recommendation_class: I
relations:
- target: DIAG-DISEASE-006
  type: protocol_for
  description: Клинический протокол предназначен для ведения пациента с сахарным диабетом 2 типа.
- target: PHARM-REGIMEN-002
  type: recommends
  description: Протокол использует терапевтическую схему из фармакологического контура.
- target: PROT-SCALE-002
  type: assessed_by
  description: Используется шкала риска осложнений (например, SCORE2-Diabetes).
- target: PROT-ROUTING-002
  type: has_routing
  description: Протокол связан с маршрутизацией пациента.
- target: PROT-EMERGENCY_P-002
  type: has_emergency_protocol
  description: При тяжёлой гипергликемии или осложнениях выполняется переход к неотложному алгоритму.
- target: PROT-PATIENT_INFO-002
  type: has_patient_info
  description: К протоколу привязана пациентская памятка.
- target: PROT-FOLLOW_UP-002
  type: has_follow_up
  description: Протокол связан с дальнейшим наблюдением пациента.
- target: PROT-CHECKLIST-002
  type: has_checklist
  description: Протокол поддерживается чек-листом первичного приёма.
- target: PROT-SCREENING-002
  type: has_screening
  description: Протокол связан со скринингом сахарного диабета 2 типа.
for:
- DIAG-DISEASE-006
entry:
  any:
  - disease: DIAG-DISEASE-006
  - fact: known_diabetes
  - param: hba1c
    op: '>='
    value: 6.5
  - param: glucose
    op: '>='
    value: 7
steps:
- id: confirm
  action: 'подтвердить диагноз: глюкоза плазмы натощак и HbA1c'
  refs:
  - DIAG-EXAM-005
  - DIAG-EXAM-006
- id: risk
  action: оценить риск осложнений
  refs:
  - PROT-SCALE-002
- id: lifestyle
  action: питание, снижение массы тела, физическая активность, обучение в школе диабета
  refs:
  - PHARM-NONPHARM-002
- id: metformin
  action: начать метформин при отсутствии противопоказаний
  when:
    param: egfr
    op: '>='
    value: 30
  refs:
  - PHARM-DRUG-020
  - PHARM-REGIMEN-002
- id: organ_protection
  action: при атеросклеротических ССЗ, ХСН или ХБП добавить иНГЛТ-2 или арГПП-1 независимо от HbA1c
  when:
    any:
    - fact: prior_cv_event
    - fact: heart_failure
    - param: egfr
      op: <
      value: 60
  refs:
  - PHARM-DRUGCLASS-008
  - PHARM-DRUGCLASS-009
- id: complications
  action: 'ежегодный скрининг осложнений: глазное дно, альбуминурия, СКФ, осмотр стоп'
  refs:
  - DIAG-EXAM-011
  - DIAG-EXAM-015
  - DIAG-EXAM-016
- id: follow_up
  action: контроль HbA1c каждые 3 месяца до достижения цели
  refs:
  - PROT-FOLLOW_UP-002
branches:
- when:
    any:
    - emergency: DIAG-EMERGENCY-004
    - redflag: DIAG-REDFLAG-004
  then: PROT-EMERGENCY_P-002
  explanation: гипергликемический криз
- when:
    param: egfr
    op: <
    value: 30
  then: PROT-ROUTING-002
  explanation: метформин противопоказан, требуется пересмотр терапии эндокринологом
- when:
    scale_category: PROT-SCALE-002
    value: very_high
  then: PROT-ROUTING-002
  explanation: очень высокий риск осложнений
targets:
- param: hba1c
  op: <
  value: 7
  label: HbA1c менее 7 % для большинства взрослых
- param: sbp
  op: <
  value: 130
  label: САД менее 130 мм рт. ст.
sources:
- Клинические рекомендации «Сахарный диабет 2 типа у взрослых». Минздрав РФ, 2022.
- American Diabetes Association Professional Practice Committee. Standards of Care in Diabetes — 2025. Diabetes Care. 2025;48(Suppl 1).
clinical_guidelines:
- КР «Сахарный диабет 2 типа у взрослых», Минздрав РФ, 2022
- ADA Standards of Care in Diabetes — 2025
last_medical_review: '2026-05-02'
medical_reviewer: модельная верификация (учебный проект)
author: Инженер знаний №3
version: '2.2'
date_created: '2026-05-02'
date_updated: '2026-09-30'
status: approved
disclaimer: true
---

# Клинический протокол: Сахарный диабет 2 типа

> ⚕️ Документ предназначен для медицинских специалистов.

## Назначение протокола
Описание алгоритма ведения пациента с сахарным диабетом 2 типа (СД2) на амбулаторном этапе.  
Используется шкала оценки риска: [[PROT-SCALE-002]]

## Область применения
- Сахарный диабет 2 типа
- Взрослые пациенты
- Амбулаторная практика, стационар (при плановом лечении)

## Входные условия
- [[DIAG-DISEASE-006]]
- Подтверждение диагноза (глюкоза натощак ≥ 7.0 ммоль/л, или HbA1c ≥ 6.5%, или ПГТТ)
- Отсутствие тяжёлой декомпенсации (кетоз, гиперосмолярность) – при наличии → переход к неотложному протоколу

## Критерии начала применения
- Впервые выявленный СД2
- Ранее диагностированный СД2 для контроля лечения и профилактики осложнений

## Алгоритм ведения пациента
1. Подтверждение диагноза, оценка клинической картины и наличия осложнений.
2. Оценка сердечно-сосудистого риска и факторов риска (курение, ожирение, АГ, дислипидемия).
3. Назначение немедикаментозной терапии (диета, физическая активность, снижение веса).
4. Назначение медикаментозной терапии согласно [[PHARM-REGIMEN-002]]:
   - Стартовая терапия: метформин (при отсутствии противопоказаний).
   - При непереносимости или недостаточной эффективности – добавление/замена на другие классы.
   - При достижении целевых показателей – продолжение поддерживающей терапии.
5. Организация обучения в школе диабета, самоконтроль гликемии.
6. Плановое наблюдение, контроль осложнений.

## Ключевые решения и развилки
- Низкий риск, компенсированный СД2 → немедикаментозное лечение + метформин.
- Высокий сердечно-сосудистый риск, ХБП или ХСН → добавление ингибитора SGLT2 или агониста ГПП-1.
- Недостижение целевого HbA1c через 3–6 месяцев на монотерапии → переход на двойную комбинацию.
- Декомпенсация, кетоз, тяжёлая гипергликемия → срочная госпитализация и переход к [[PROT-EMERGENCY_P-002]].

## Критерии срочности
- **Routine**: стабильное течение, плановый визит.
- **Urgent**: непредвиденное ухудшение контроля (глюкоза > 13–15 ммоль/л), развитие интеркуррентного заболевания.
- **Emergency**: признаки гипергликемического криза или острое нарушение сознания. Основание и срок экстренного маршрута задаёт таблица [[PROT-ROUTING-002]].

## Связанные маршруты пациента
- [[PROT-ROUTING-002]]

## Связанные шкалы
- [[PROT-SCALE-002]] (SCORE2-Diabetes или подобная)

## Неотложные состояния и действия
- [[PROT-EMERGENCY_P-002]] – Алгоритм неотложной помощи при тяжёлой гипергликемии / ГГС

## Рекомендации по терапии
- [[PHARM-REGIMEN-002]] (схема лечения СД2)
- [[PHARM-DRUG-020]] (метформин)
- Другие классы по показаниям

## Памятка пациенту
- [[PROT-PATIENT_INFO-002]]

## Дальнейшее наблюдение
- [[PROT-FOLLOW_UP-002]]

## Особенности у отдельных групп
- Пожилые: индивидуализация целевого HbA1c (7.5–8.5%), меньше жёстких комбинаций.
- Пациенты с ХБП: коррекция доз метформина, предпочтение ингибиторам SGLT2 и агонистам ГПП-1.
- Беременные: СД2 до беременности – переход на инсулин, метформин может использоваться, но только по показаниям.

## Ограничения применения
- Не применяется при острых состояниях без очной оценки врача.
- Не заменяет индивидуальную тактику лечения.

## Источники
1. Клинические рекомендации «Сахарный диабет 2 типа у взрослых». Минздрав РФ, 2022.
2. American Diabetes Association Professional Practice Committee. Standards of Care in Diabetes — 2025. Diabetes Care. 2025;48(Suppl 1).
