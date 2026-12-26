# R-MCU-DECOUPLING-MISSING

- code: `MCU_DECOUPLING_MISSING`
- trigger: `MCU_DECOUPLING_MISSING`
- title: U1 · 电源去耦
- added in skill version: 0.3.0
- ledger entry: `ledger.jsonl` seq 2

## Action

核对项 `MCU_DECOUPLING_MISSING` 触发时：U1.VDD（3V3 网络）与 GND 之间必须存在 100nF 去耦电容，否则去耦不合格。

## Citation

- kind: manual
- document: mcu-datasheet
- location: p.2 §4.1 电源去耦
- card: `mcu-decouple`
- doc_sha256: `376687c383830fe58b5cc28e92b8dbc018fe15f5b913870a9e0545c2b6b4f7be`
- quote_sha256: `36cb2d29b9fd1248dd3f389044d1f3380866fcf728bd11e26987e17921745193`

> A 100 nF ceramic decoupling capacitor must be placed close to every VDD pin of U1.

## Provenance

- origin: evolve
- from_case: `flawed-board`
- evidence_sha256: `28d338d831c58c810f9e43c80f129caa2ffb628e053baadba986303fab668427`
- generator: agentlens-evolve-v1
