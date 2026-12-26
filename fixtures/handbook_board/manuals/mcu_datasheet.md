# XM32F103 微控制器数据手册（自编摘要）

> 文档 ID: mcu-datasheet
> 类型: mcu
> 适用器件: U1
> 型号: XM32F103
> 说明: 参赛作品自编摘要，仅用于演示“手册→知识卡→板级手册/技能”链路，不是厂商原文。

## [p.1] §1 引脚与供电

原文摘录：U1 is a 3.3 V microcontroller: VDD is the supply pin, GND is ground, and all remaining pins are 3.3 V I/O.

- **card `mcu-pinout`** — 分类 pinout · 标签 pinout, power
  - 事实: U1 为 3.3V 微控制器；VDD 为电源引脚，GND 为地；其余引脚为 3.3V 电平 IO。
  - 规则: U1.VDD 接 3.3V 网络、U1.GND 接地；其余引脚按功能接入 3.3V 域网络。
  - 电源引脚: VDD, GND
  - 参数: VDD=3.3V, VIO=3.3V
  - 依据原文:
    > U1 is a 3.3 V microcontroller: VDD is the supply pin, GND is ground, and all remaining pins are 3.3 V I/O.

## [p.2] §4.1 电源去耦

原文摘录：A 100 nF ceramic decoupling capacitor must be placed close to every VDD pin of U1.

- **card `mcu-decouple`** — 分类 decouple · 标签 decoupling, capacitor
  - 事实: 每个 VDD 引脚需要一颗 100nF 陶瓷去耦电容，并就近放置。
  - 规则: U1.VDD（3V3 网络）与 GND 之间必须存在 100nF 去耦电容，否则去耦不合格。
  - 引脚: VDD
  - 参数: C=100nF
  - 依据原文:
    > A 100 nF ceramic decoupling capacitor must be placed close to every VDD pin of U1.

## [p.2] §5.1 绝对最大额定值

原文摘录：All GPIO pins are 3.3 V only; absolute maximum pin voltage is VDD + 0.3 V.

- **card `mcu-io-voltage`** — 分类 io-voltage · 标签 io-voltage, overvoltage, 5v
  - 事实: 所有 GPIO 仅耐受 3.3V；引脚绝对最大电压为 VDD+0.3V（即 3.6V）。
  - 规则: U1 的 IO 引脚不得直连 5V 网络；5V 信号必须经过电平转换后再接 GPIO。
  - 参数: VIO_MAX=3.6V
  - 依据原文:
    > All GPIO pins are 3.3 V only; absolute maximum pin voltage is VDD + 0.3 V.

## [p.3] §7.2 I2C 接口

原文摘录：SDA and SCL are open-drain and require external pull-up resistors (typically 4.7 kΩ) to the 3.3 V supply.

- **card `mcu-i2c-pullup`** — 分类 i2c · 标签 i2c, pullup, open-drain
  - 事实: SDA/SCL 为开漏输出，需要外部上拉电阻。
  - 规则: I2C_SDA / I2C_SCL 必须通过 4.7kΩ 上拉电阻接到 3.3V（U1 的 VDD 域）。
  - 引脚: SDA, SCL
  - 参数: PULLUP=4.7k, PULLUP_V=3.3V
  - 依据原文:
    > SDA and SCL are open-drain and require external pull-up resistors (typically 4.7 kΩ) to the 3.3 V supply.

## [p.3] §8 复位

原文摘录：The NRST pin has an internal pull-up; external filter component values are application specific and are not specified in this summary.

- **card `mcu-reset-gap`** — 分类 gap · 标签 reset, gap
  - 事实: NRST 内部已有上拉；外部滤波元件取值取决于应用，本摘要未给出。
  - 规则: 手册未覆盖外部 RC 取值，待人工确认；不得据此自动判定复位电路合格或不合格。
  - 引脚: NRST
  - 依据原文:
    > The NRST pin has an internal pull-up; external filter component values are application specific and are not specified in this summary.
