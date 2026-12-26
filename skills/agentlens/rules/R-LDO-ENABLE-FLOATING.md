# R-LDO-ENABLE-FLOATING

- code: `LDO_ENABLE_FLOATING`
- trigger: `LDO_ENABLE_FLOATING`
- title: U2 · 使能控制
- added in skill version: 0.3.0
- ledger entry: `ledger.jsonl` seq 2

## Action

核对项 `LDO_ENABLE_FLOATING` 触发时：U2.EN 不得悬空；常开应用应将 EN 接到 VIN（5V）。

## Citation

- kind: manual
- document: ldo-datasheet
- location: p.2 §4 使能控制
- card: `ldo-enable`
- doc_sha256: `d9c09dea98123c3206fb8003527be1119e0d41cb0c169cc9903c3ca0bc4a8fe5`
- quote_sha256: `4959d41e4b68d9f8648f482ba80967918df1d00031f1f4065bf0c10ce82893cb`

> EN is an active-high enable input and must not be left floating; tie EN to VIN for always-on operation.

## Provenance

- origin: evolve
- from_case: `flawed-board`
- evidence_sha256: `28d338d831c58c810f9e43c80f129caa2ffb628e053baadba986303fab668427`
- generator: agentlens-evolve-v1
