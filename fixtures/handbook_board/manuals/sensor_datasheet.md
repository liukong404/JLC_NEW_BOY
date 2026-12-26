# I2C-TEMP 数字温度传感器数据手册（自编摘要）

> 文档 ID: sensor-datasheet
> 类型: sensor
> 适用器件: U3
> 型号: I2C-TEMP
> 说明: 参赛作品自编摘要，仅用于演示“手册→知识卡→板级手册/技能”链路，不是厂商原文。

## [p.1] §1 概述与引脚

原文摘录：VDD must be supplied from a 3.0 V to 3.6 V rail; SDA and SCL connect to the I2C bus; INT is an open-drain interrupt output that may be left unconnected.

- **card `sensor-pinout`** — 分类 pinout · 标签 pinout, power
  - 事实: VDD 由 3.0–3.6V 供电；SDA/SCL 接 I2C 总线；INT 为开漏中断输出，可悬空。
  - 规则: U3.VDD 接 3V3，U3.GND 接地，SDA/SCL 接入 I2C 总线。
  - 电源引脚: VDD, GND
  - 参数: VDD=3.3V
  - 依据原文:
    > VDD must be supplied from a 3.0 V to 3.6 V rail; SDA and SCL connect to the I2C bus; INT is an open-drain interrupt output that may be left unconnected.

## [p.2] §3 绝对最大额定值

原文摘录：VDD absolute maximum is 3.6 V; the device is not 5 V tolerant.

- **card `sensor-vdd-limit`** — 分类 abs-max · 标签 abs-max, overvoltage, 5v
  - 事实: VDD 绝对最大 3.6V；器件不耐 5V。
  - 规则: U3.VDD 不得接 5V 或高于 3.6V 的网络。
  - 引脚: VDD
  - 参数: VDD_MAX=3.6V
  - 依据原文:
    > VDD absolute maximum is 3.6 V; the device is not 5 V tolerant.

## [p.2] §4 I2C 总线

原文摘录：The I2C bus requires external pull-ups (typically 4.7 kΩ to 3.3 V) and the device responds at 7-bit address 0x48.

- **card `sensor-i2c`** — 分类 i2c · 标签 i2c, pullup, address
  - 事实: I2C 总线需要外部上拉（典型 4.7kΩ 至 3.3V）；7 位地址 0x48。
  - 规则: U3 的 SDA/SCL 必须与 U1 共总线，并通过上拉电阻接到 3.3V。
  - 引脚: SDA, SCL
  - 参数: PULLUP=4.7k, PULLUP_V=3.3V
  - 依据原文:
    > The I2C bus requires external pull-ups (typically 4.7 kΩ to 3.3 V) and the device responds at 7-bit address 0x48.
