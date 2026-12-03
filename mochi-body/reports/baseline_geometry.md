# P0.1 几何检查（计算生成）

状态：仅概念模型检查；不构成装配、RF、散热、电池或制造安全验证。

配置 SHA-256：`b753ad42c870045402fc2acb35eb877078e35b8a6d0bfffb1acdb1ae5fe2d097`。物理部件 20 组；无效形状 0 组。

## 静态实体交叠

- `{"a": "display", "b": "frame", "volume_mm3": 2.3757}`
- `{"a": "display", "b": "screen_bracket", "volume_mm3": 18.0621}`
- `{"a": "speaker", "b": "touch", "volume_mm3": 116.0152}`
- `{"a": "servo", "b": "servo_cradle", "volume_mm3": 190.32}`
- `{"a": "battery", "b": "usb", "volume_mm3": 105.45}`
- `{"a": "usb", "b": "battery_tray", "volume_mm3": 105.45}`
- `{"a": "frame", "b": "screen_bracket", "volume_mm3": 158.5352}`
- `{"a": "frame", "b": "servo_cradle", "volume_mm3": 19.1316}`

## 小于 1 mm 的接触/间隙

- `{"a": "speaker", "b": "speaker_retainer", "distance_mm": 0.4}`
- `{"a": "battery", "b": "battery_tray", "distance_mm": 0.0}`
- `{"a": "touch", "b": "speaker_retainer", "distance_mm": 0.9152}`
- `{"a": "battery_tray", "b": "battery_lid", "distance_mm": 0.0}`
- `{"a": "battery_lid", "b": "frame", "distance_mm": 0.0}`

这些接触可能是设计配合，也可能缺少公差；没有自动豁免任何正体积交叠。

## 曲面内腔检查

- `{"part": "mic", "outside_volume_mm3": 25.796}`
- `{"part": "charger", "outside_volume_mm3": 17.858}`
- `{"part": "bottom_cover", "outside_volume_mm3": 34.173}`
- `{"part": "servo_cradle", "outside_volume_mm3": 16.614}`
- `{"part": "speaker_retainer", "outside_volume_mm3": 21.11}`

原始 112×90×110 矩形包络放入当前椭球内腔，最小化最大角点归一化平方和 q=1.935>1，不能把整个长方体当作可用空间。本轮改用圆角托盘、分散部件及局部屏幕空腔；不是对原图真实曲面的逆向测量。

## 天线导电物净空

- 本轮简化几何未检出。

## 线材、通道及插头预留被占用

- `{"corridor": "screen_harness", "part": "battery_tray", "intersection_mm3": 176.0}`
- `{"corridor": "screen_harness", "part": "battery_lid", "intersection_mm3": 256.0}`
- `{"corridor": "screen_harness", "part": "frame", "intersection_mm3": 360.0}`
- `{"corridor": "screen_harness", "part": "screen_bracket", "intersection_mm3": 208.222}`
- `{"corridor": "servo_harness", "part": "battery_lid", "intersection_mm3": 224.0}`
- `{"corridor": "servo_harness", "part": "frame", "intersection_mm3": 336.0}`
- `{"corridor": "vent_channel", "part": "touch", "intersection_mm3": 9.6}`
- `{"corridor": "vent_channel", "part": "speaker_retainer", "intersection_mm3": 39.998}`

## 尾巴活动检查

按配置检查 51 个角度；下列为离散碰撞，不是连续扫掠证明。

- 本轮简化几何未检出。

## 电池向下抽出路径

仅移除底盖的连续矩形扫掠：

- `{"part": "usb", "intersection_mm3": 246.05}`
- `{"part": "battery_tray", "intersection_mm3": 16560.0}`

托盘底面会阻挡单独电池向下穿出，这是结构事实。正确候选步骤应先断开电池、解除固定、取出托盘，再开上盖取电池；托盘整体取出及毛绒开口仍需设计，不能宣称可维护性已通过。

## 填充厚度敏感性

- `{"soft_layer_mm": 8, "outside": [{"part": "mic", "outside_mm3": 25.8}, {"part": "charger", "outside_mm3": 17.86}, {"part": "bottom_cover", "outside_mm3": 34.17}, {"part": "servo_cradle", "outside_mm3": 16.61}, {"part": "speaker_retainer", "outside_mm3": 21.11}]}`
- `{"soft_layer_mm": 12, "outside": [{"part": "mcu", "outside_mm3": 74.08}, {"part": "mic", "outside_mm3": 116.84}, {"part": "speaker", "outside_mm3": 57.5}, {"part": "servo", "outside_mm3": 85.12}, {"part": "charger", "outside_mm3": 258.95}, {"part": "touch", "outside_mm3": 20.89}, {"part": "battery_tray", "outside_mm3": 1357.28}, {"part": "bottom_cover", "outside_mm3": 922.9}, {"part": "frame", "outside_mm3": 450.45}, {"part": "servo_cradle", "outside_mm3": 255.61}, {"part": "speaker_retainer", "outside_mm3": 160.79}]}`
- `{"soft_layer_mm": 16, "outside": [{"part": "mcu", "outside_mm3": 414.74}, {"part": "mic", "outside_mm3": 270.07}, {"part": "speaker", "outside_mm3": 593.05}, {"part": "servo", "outside_mm3": 498.83}, {"part": "battery", "outside_mm3": 32.44}, {"part": "charger", "outside_mm3": 844.55}, {"part": "touch", "outside_mm3": 141.61}, {"part": "battery_tray", "outside_mm3": 5802.71}, {"part": "battery_lid", "outside_mm3": 418.33}, {"part": "bottom_cover", "outside_mm3": 2536.9}, {"part": "frame", "outside_mm3": 1933.08}, {"part": "servo_cradle", "outside_mm3": 703.53}, {"part": "speaker_retainer", "outside_mm3": 235.77}]}`

## 检查边界

- `"Proxy dimensions and incomplete mounting features prevent production validation."`
- `"Near pairs are not tolerance stack checks. Header positions and cable dimensions remain assumptions."`
- `"RF check is conductive-object geometry only; dielectrics, body loading and throughput untested."`
- `"Tail test is a discrete 1-degree rigid-link check; shaft, horn, soft tail and harness not validated."`
- `"Battery extraction prism excludes disconnected leads and flexible textiles; real sequence requires unplugging and freeing the tray."`
- `"No thermal/CFD/FEA, impact, fatigue, pinch force, battery abuse or electrical certification was performed."`
