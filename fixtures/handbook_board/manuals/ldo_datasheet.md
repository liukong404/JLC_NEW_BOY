# LDO-33 低压差线性稳压器数据手册（自编摘要）

> 文档 ID: ldo-datasheet
> 类型: ldo
> 适用器件: U2
> 型号: LDO-33
> 说明: 参赛作品自编摘要，仅用于演示“手册→知识卡→板级手册/技能”链路，不是厂商原文。

## [p.1] §2 引脚与典型应用

原文摘录：VIN is the 4.5 V to 5.5 V input, VOUT is the regulated 3.3 V output, and GND is ground.

- **card `ldo-pinout`** — 分类 pinout · 标签 pinout, power
  - 事实: VIN 接 4.5–5.5V 输入；VOUT 输出 3.3V；GND 接地；EN 为使能。
  - 规则: U2.VIN 接 5V 输入，U2.VOUT 输出 3V3，U2.GND 接地。
  - 电源引脚: VIN, GND, VOUT
  - 参数: VIN=5V, VOUT=3.3V, EN_HIGH=5V
  - 依据原文:
    > VIN is the 4.5 V to 5.5 V input, VOUT is the regulated 3.3 V output, and GND is ground.

## [p.2] §4 使能控制

原文摘录：EN is an active-high enable input and must not be left floating; tie EN to VIN for always-on operation.

- **card `ldo-enable`** — 分类 enable · 标签 enable, floating
  - 事实: EN 为高电平有效使能输入；悬空时输出状态不确定。
  - 规则: U2.EN 不得悬空；常开应用应将 EN 接到 VIN（5V）。
  - 引脚: EN
  - 依据原文:
    > EN is an active-high enable input and must not be left floating; tie EN to VIN for always-on operation.

## [p.2] §5 输出电容

原文摘录：A low-ESR output capacitor of at least 1 µF is required between VOUT and GND for stability.

- **card `ldo-output-cap`** — 分类 cap-output · 标签 output-cap, capacitor, stability
  - 事实: 为保证环路稳定，VOUT 到 GND 至少需要 1µF 低 ESR 电容。
  - 规则: U2.VOUT（3V3 网络）对 GND 必须存在 ≥1µF 的输出电容。
  - 引脚: VOUT
  - 参数: C_MIN=1uF
  - 依据原文:
    > A low-ESR output capacitor of at least 1 µF is required between VOUT and GND for stability.
