# R-MCU-IO-OVER-VOLTAGE

- code: `MCU_IO_OVER_VOLTAGE`
- trigger: `MCU_IO_OVER_VOLTAGE`
- title: U1 · 绝对最大额定值
- added in skill version: 0.3.0
- ledger entry: `ledger.jsonl` seq 2

## Action

核对项 `MCU_IO_OVER_VOLTAGE` 触发时：U1 的 IO 引脚不得直连 5V 网络；5V 信号必须经过电平转换后再接 GPIO。

## Citation

- kind: manual
- document: mcu-datasheet
- location: p.2 §5.1 绝对最大额定值
- card: `mcu-io-voltage`
- doc_sha256: `376687c383830fe58b5cc28e92b8dbc018fe15f5b913870a9e0545c2b6b4f7be`
- quote_sha256: `b845e4f7f2c9bdf6951a426309e4fcc49d4f02742fea1b88106c88dd21b9a367`

> All GPIO pins are 3.3 V only; absolute maximum pin voltage is VDD + 0.3 V.

## Provenance

- origin: evolve
- from_case: `flawed-board`
- evidence_sha256: `28d338d831c58c810f9e43c80f129caa2ffb628e053baadba986303fab668427`
- generator: agentlens-evolve-v1
