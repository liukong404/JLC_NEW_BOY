# R-I2C-PULLUP-MISSING

- code: `I2C_PULLUP_MISSING`
- trigger: `I2C_PULLUP_MISSING`
- title: U1 · I2C 接口
- added in skill version: 0.3.0
- ledger entry: `ledger.jsonl` seq 2

## Action

核对项 `I2C_PULLUP_MISSING` 触发时：I2C_SDA / I2C_SCL 必须通过 4.7kΩ 上拉电阻接到 3.3V（U1 的 VDD 域）。

## Citation

- kind: manual
- document: mcu-datasheet
- location: p.3 §7.2 I2C 接口
- card: `mcu-i2c-pullup`
- doc_sha256: `376687c383830fe58b5cc28e92b8dbc018fe15f5b913870a9e0545c2b6b4f7be`
- quote_sha256: `ba06e26c2e0734af9f42eae57f33b585ea45db1a0d5a5bca03faaafb32ab9da4`

> SDA and SCL are open-drain and require external pull-up resistors (typically 4.7 kΩ) to the 3.3 V supply.

## Provenance

- origin: evolve
- from_case: `flawed-board`
- evidence_sha256: `28d338d831c58c810f9e43c80f129caa2ffb628e053baadba986303fab668427`
- generator: agentlens-evolve-v1
