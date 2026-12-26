# 温控节点板用户手册/需求摘要（自编）

> 文档 ID: board-user-manual
> 类型: board
> 适用器件: BOARD
> 型号: HANDBOOK-BOARD-V1
> 说明: 自编的需求与用户手册摘要，用于生成板级用户/维修手册。

## [p.1] §1 功能与接口

原文摘录：The board accepts a 5 V supply, regulates it to 3.3 V, reads a temperature sensor over I2C, and provides one key input and one status LED.

- **card `user-functions`** — 分类 function · 标签 function, overview
  - 事实: 5V 输入经 LDO 转 3.3V；MCU 通过 I2C 读取温度传感器，KEY 输入，LED 状态指示。
  - 规则: 整板由 5V 供电，3V3 为逻辑域；SW1 按下拉低 KEY；LED1 为状态指示。
  - 依据原文:
    > The board accepts a 5 V supply, regulates it to 3.3 V, reads a temperature sensor over I2C, and provides one key input and one status LED.

## [p.1] §2 上电与操作顺序

原文摘录：Apply 5 V to VIN; EN follows 5 V and VOUT establishes 3V3; 3V3 powers the MCU, sensor and pull-ups; the MCU releases reset and initialises the sensor; pressing the key triggers a reading and the LED indicates status.

- **card `user-power-up`** — 分类 power-up · 标签 power-sequence, bringup
  - 事实: 上电顺序由 LDO 使能、3V3 建立、器件得电、MCU 初始化 I2C、按键采样点亮 LED 组成。
  - 规则: 按以下顺序上电与操作，并在每一步确认对应网络电压。
  - 步骤: 接入 5V 到 U2.VIN；U2.EN 随 5V 拉高，U2.VOUT 建立 3V3；3V3 为 U1、U3 与 I2C 上拉供电；U1 退出复位并初始化 U3（I2C 地址 0x48）；按下 SW1 拉低 KEY 触发采样，U1 驱动 LED1 指示状态
  - 依据原文:
    > Apply 5 V to VIN; EN follows 5 V and VOUT establishes 3V3; 3V3 powers the MCU, sensor and pull-ups; the MCU releases reset and initialises the sensor; pressing the key triggers a reading and the LED indicates status.

## [p.2] §3 已知边界

原文摘录：The LED series resistor value depends on the LED forward voltage and is not specified in this summary.

- **card `user-led-resistor`** — 分类 gap · 标签 led, gap
  - 事实: LED 串联限流电阻取决于具体 LED 的正向压降，本摘要未给出。
  - 规则: 手册未覆盖 LED 限流电阻取值，需按实际 LED 规格人工确认。
  - 依据原文:
    > The LED series resistor value depends on the LED forward voltage and is not specified in this summary.
