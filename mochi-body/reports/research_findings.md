# 元件调研 · 首轮结论

核对日期：2026-11-27。详细来源、可采购产品与仅可询价项目见 [BOM](../research/BOM.md)。数据手册归档失败项保留失败原因，没有用网页或错误响应冒充 PDF。

## 已明确的工程区别

1. **N16R8 是存储配置，不是唯一 PCB。** 本轮以 Waveshare SKU28409 为开发板候选，板框 63.30×25.40 mm；裸 WROOM 模组 18×25.5×3.1 mm 不能代替开发板模型。板厚、孔径、排针装配与 USB 突出量仍须匹配准确版本。[原厂模组资料](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf)、[开发板尺寸图入口](https://docs.waveshare.com/ESP32-S3-DEV-KIT-N8R8)

2. **2.4 英寸不保证 IPS。** 本轮候选 EastRising ER-TFTM024IPS-3 明确为 IPS/ST7789，PCB 56×72.70 mm，横屏有效区 48.96×36.72 mm。候选无触摸版本、SPI/供电选项、插接形式还未冻结；CAD 暂保留手册有触摸版本的保守层叠，不能据此宣称最终无触摸件高度已确认。[原厂手册](https://www.buydisplay.com/download/manual/ER-TFTM024IPS-3_Datasheet.pdf)

3. **INMP441 的 1.4 mA 有电压条件。** 3.3V 正常工作应参考 2.2mA 典型、2.5mA 最大，而不是宣传页中的 1.8V 条件数值。芯片尺寸不等于转接板尺寸；实际模块仍未选。[TDK 手册](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/inmp441.pdf)

4. **功放高度有版本风险。** Adafruit #3006 页面列出的 3mm 高度不能直接用于新版本预焊端子。模型为端子另设高度预算。功放输出功率、扬声器额定功率和内部热损耗是不同量。[板卡页面](https://www.adafruit.com/product/3006)、[芯片手册](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf)

5. **SG90 的体积、堵转电流与完整安装尺寸不能混为一谈。** 原厂确认本体23×12.2×29mm及4.8V工况，但没有足够资料冻结轴/耳片/孔距、峰值电流和行程。±25°只是本项目尾巴机构的假设指令范围。[TowerPro](https://towerpro.com.tw/product/sg90-analog/)

6. **PCM 不等于 NTC。** DNK806090 的厂家资料支持5000mAh、PCM及标称92×60×8mm，但未确认NTC。最终要求仍是带匹配NTC的具体保护电池组，本轮没有找到足以放行的确切组包型号。必须补全含PCM、NTC、线束/接头、公差及膨胀要求的最大装配外形。[厂家候选规格](https://www.dnkpower.com/wp-content/uploads/2023/11/DNK806090-3.7V-5000mAh-Lipo-Battery-Specification.pdf)

7. **芯片手册不能充当充电模块手册。** BQ25895 是开关型充电IC候选；40×25×8mm是CAD设计预算，不是某款已经选中的真实板。未把芯片4×4mm封装当作模块尺寸，也未把其最大充电能力作为项目设定电流。[TI](https://www.ti.com/product/BQ25895)

## 冻结前应补齐的资料

- E01/E02/E04/E09/E10：确切板卡修订号、装配图或原始PCB/CAD，孔径/孔坐标、连接器方向与带插头最大外形。
- E03/E11：真实模块厂家与原理图；目前只有芯片事实，不能写成已确认PCB尺寸。
- E07：具体3线组包的厂家规格及NTC曲线，不能自行给候选两线包补一根线后视为满足要求。
- E08/E12/E13/E14：充电板/入口/开关/保护链的可审阅原理图、默认态、额定值及真实尺寸。
- 以上未闭合前，BOM与结构都维持候选状态。页面价格和尺寸有修订风险，采购前须重新核验。
