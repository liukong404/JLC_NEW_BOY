## v0.2.0 (evolve seq 1; target `tc2-naive`)

- ADOPT `R-NETLIST-DRIFT` ← `NETLIST_DRIFT` — skill clause: Non-negotiable rules #4 (from tc2-naive, evidence `03c9111970230e90…`)
- regression: coverage 1/7 → 2/7, false positives 0 → 0, no regression across 4 cases.

## v0.3.0 (evolve seq 2; target `flawed-board`)

- ADOPT `R-I2C-PULLUP-MISSING` ← `I2C_PULLUP_MISSING` — manual `mcu-i2c-pullup` mcu-datasheet p.3 §7.2 (from flawed-board, evidence `28d338d831c58c81…`)
- ADOPT `R-LDO-ENABLE-FLOATING` ← `LDO_ENABLE_FLOATING` — manual `ldo-enable` ldo-datasheet p.2 §4 (from flawed-board, evidence `28d338d831c58c81…`)
- ADOPT `R-LDO-OUTPUT-CAP-MISSING` ← `LDO_OUTPUT_CAP_MISSING` — manual `ldo-output-cap` ldo-datasheet p.2 §5 (from flawed-board, evidence `28d338d831c58c81…`)
- ADOPT `R-MCU-DECOUPLING-MISSING` ← `MCU_DECOUPLING_MISSING` — manual `mcu-decouple` mcu-datasheet p.2 §4.1 (from flawed-board, evidence `28d338d831c58c81…`)
- ADOPT `R-MCU-IO-OVER-VOLTAGE` ← `MCU_IO_OVER_VOLTAGE` — manual `mcu-io-voltage` mcu-datasheet p.2 §5.1 (from flawed-board, evidence `28d338d831c58c81…`)
- regression: coverage 2/7 → 7/7, false positives 0 → 0, no regression across 4 cases.

