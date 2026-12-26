# R-LDO-OUTPUT-CAP-MISSING

- code: `LDO_OUTPUT_CAP_MISSING`
- trigger: `LDO_OUTPUT_CAP_MISSING`
- title: U2 · 输出电容
- added in skill version: 0.3.0
- ledger entry: `ledger.jsonl` seq 2

## Action

核对项 `LDO_OUTPUT_CAP_MISSING` 触发时：U2.VOUT（3V3 网络）对 GND 必须存在 ≥1µF 的输出电容。

## Citation

- kind: manual
- document: ldo-datasheet
- location: p.2 §5 输出电容
- card: `ldo-output-cap`
- doc_sha256: `d9c09dea98123c3206fb8003527be1119e0d41cb0c169cc9903c3ca0bc4a8fe5`
- quote_sha256: `5644fcc1656a35331468c8341dad87dad7cc957adcbbb08648202e91288f309f`

> A low-ESR output capacitor of at least 1 µF is required between VOUT and GND for stability.

## Provenance

- origin: evolve
- from_case: `flawed-board`
- evidence_sha256: `28d338d831c58c810f9e43c80f129caa2ffb628e053baadba986303fab668427`
- generator: agentlens-evolve-v1
