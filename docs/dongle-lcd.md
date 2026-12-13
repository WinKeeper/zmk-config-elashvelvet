# 键盘 + 接收器（Dongle）架构

Velvet 现在由 **一个接收器 + 左右两个键盘半体** 组成：

```text
                 ┌──────────────────────────────┐
  左半体 ──BLE──▶ │  接收器 (eyelash_nano)        │ ──USB/BLE──▶ 主机
  velvet_         │  velvet_dongle + dongle-lcd   │
  peripheral_left │  split central / 屏幕 / UI     │
                 └──────────────────────────────┘
  右半体 ──BLE──▶        ▲
  velvet_peripheral_right│ 轨迹球（PMW3610）
```

- **接收器** 负责 split central、USB / BLE 输出、ST7789 屏幕、portrait 状态屏、电池/连接 RGB、ZMK Studio。
- **左右半体** 负责采集矩阵按键、左半 EC11 编码器、右半 PMW3610 轨迹球，并在各自的
  **nice!view**（Sharp 160×68）上运行 **ZMK-HUD** 状态屏。
- 轨迹球事件由右半体通过 `zmk,input-split` 中继到接收器，由接收器发送鼠标报告。

接收器的硬件与 UI 定义 **全部来自** [ZMK-DONGLE-LCD](https://github.com/a741725193/ZMK-DONGLE-LCD) 模块的 `dongle-lcd` shield；半体屏幕使用 ZMK 的 `nice_view` shield + [zmk-hud](https://github.com/a741725193/zmk-hud)。本仓库负责键盘侧定义与 nice!view 引脚。

## 1. 责任划分

| 内容 | 归属 |
|---|---|
| USB / BLE / Studio RPC / 5 个 host profile | ZMK-DONGLE-LCD |
| split central 角色、mock kscan | ZMK-DONGLE-LCD |
| ST7789 240×280 面板、SPI3 / MIPI-DBI、背光 PWM | ZMK-DONGLE-LCD |
| portrait 状态屏（Operator）、字体、LVGL 配置 | ZMK-DONGLE-LCD |
| 空闲熄屏 / 唤醒（split 按键、轨迹球、编码器） | ZMK-DONGLE-LCD |
| 电池 / 连接状态 RGB（WS2812） | ZMK-DONGLE-LCD |
| 轨迹球中继（`split_inputs` / `pointer_listener`） | ZMK-DONGLE-LCD |
| matrix transform | 本仓库 |
| physical layout（Studio 显示） | 本仓库 |
| 左半 EC11 编码器 / `sensors` | 本仓库 |
| keymap、层名（`display-name`） | 本仓库 |
| 左右半体矩阵、轨迹球 SPI | 本仓库 |
| 半体 nice!view 面板（160×68、SPI0） | 本仓库引脚 + ZMK `nice_view` shield |
| 半体状态屏 UI | zmk-hud 模块（`CONFIG_ZMK_HUD`） |
| 半体 PWM 背光（P1.13） | 本仓库（`CONFIG_ZMK_BACKLIGHT`） |

## 2. 构建矩阵

`build.yaml`：

| artifact | board | shield | 说明 |
|---|---|---|---|
| `velvet_dongle_operator` | `eyelash_nano` | `velvet_dongle dongle-lcd` | 接收器，Operator 主题（模块默认） |
| `velvet_dongle_v3` | `eyelash_nano` | `velvet_dongle dongle-lcd` | 接收器，V3 主题（Morandi + 亮黄，亮度 100） |
| `velvet_dongle_a` | `eyelash_nano` | `velvet_dongle dongle-lcd` | 接收器，A 主题（工业风，亮度 100） |
| `velvet_peripheral_left` | `eyelash_nano` | `velvet_peripheral_left nice_view` | 左半体（EC11 + nice!view/ZMK-HUD） |
| `velvet_peripheral_right` | `eyelash_nano` | `velvet_peripheral_right nice_view` | 右半体（轨迹球 + nice!view/ZMK-HUD） |
| `settings_reset` | `eyelash_nano` | `settings_reset` | 清空配对/设置 |

shield 顺序很重要：`velvet_dongle` 在前，`dongle-lcd` 在后；后者提供 receiver 硬件与 UI。

主题是**编译期 Kconfig 选择**（`CONFIG_ZMK_DONGLE_LCD_UI_THEME_OPERATOR/V3/A`），
模块仓库自己的 `build.yaml` 只用于它的独立编译测试，不会被本仓库使用。
所以每个主题都必须在**本仓库**的 `build.yaml` 里各写一条矩阵项，否则只会产出默认主题。

### 半体屏幕（nice!view + ZMK-HUD）

半体不使用接收器的 ST7789，而是各自一块 nice!view（Sharp memory LCD，160×68）：

| 信号 | 引脚 |
|---|---|
| SCK | P0.20 |
| MOSI | P0.17 |
| MISO | P0.25（ls0xx 不使用，PCB 上有走线） |
| CS | P0.06（active high） |

- 引脚定义在 `boards/shields/velvet/velvet.dtsi` 的 `nice_view_spi` 节点。
- ZMK 的 `nice_view` shield 提供 `ls0xx` 节点和驱动；**ZMK-HUD**（`config/west.yml` 的
  `a741725193/zmk-hud`）只替换状态屏，不改屏幕硬件。
- 配置在 `velvet_peripheral_{left,right}.conf`：
  `CONFIG_ZMK_HUD=y`、`STATUS_SCREEN_CUSTOM=y`、`BUILT_IN=n`、
  `NICE_VIEW_WIDGET_STATUS=n`、LVGL 内存池 20 KiB。
- 两个半体都是 peripheral，HUD 显示外设版界面（电量 + LINK/NO LINK + `VELVET` 文字）。

半体另有一个 PWM 背光 LED（P1.13，PWM0 通道 1），只在左右半体定义：

- DT：`backlight: pwmleds` + `chosen zmk,backlight`，以及 `&pwm0`（`velvet.dtsi`）。
- Kconfig：`velvet_peripheral_{left,right}.conf` 里 `CONFIG_ZMK_BACKLIGHT=y`，
  开机亮度 100、开机常亮、空闲不自动关闭；`Kconfig.defconfig` 打开
  `PWM` / `LED_PWM`。
- 接收器不启用键盘背光（`dongle-lcd` 也是 `CONFIG_ZMK_BACKLIGHT=n`）；
  接收器屏幕的亮度是 ST7789 的 `disp_bl`，与这个背光 LED 无关。

接收器的 ST7789 与半体的 nice!view 是**两套完全独立的硬件和驱动**，互不影响。

## 3. west.yml 引用

```yaml
    - name: ZMK-DONGLE-LCD
      remote: a741725193
      revision: main
```

说明：

- `main`（2026-12-13 更新，`a4d8174`）现在是**自包含的接收器定义**：
  vendored ST7789 驱动、Operator portrait 状态屏与字库、背光/方向/空闲熄屏、
  split 连接状态桥、mock kscan + 轨迹球中继、按半体数推导 profile 数，
  以及 `docs/NEW_KEYBOARD.md` 的接入契约。
- `TEST-A-ui` 是在 main 之上做 A-UI 主题（工业风黄色）的分支，结构相同；
  如果想要 A-UI 外观，把 `revision` 改成 `TEST-A-ui` 即可。
- 本仓库按 main 的契约实现：接收器侧只提供 transform / physical layout / sensors，
  不定义 kscan、屏幕、背光、RGB、split 输入和任何接收器引脚。
- 同时移除了不再需要的 `prospector-zmk-module` 与 `tokyo2006/zmk-battery-rgb`：
  - 屏幕、UI、背光和驱动都改由 ZMK-DONGLE-LCD 提供，不再使用 `prospector_adapter`；
  - 电池 RGB 已内置在 ZMK-DONGLE-LCD（`CONFIG_ZMK_BATTERY_RGB`），两个模块同时存在会重复定义该符号。

## 4. 本仓库的结构变化

```text
boards/shields/velvet/
├── velvet_transform.dtsi      # 新增：matrix transform（三个固件共用）
├── velvet_sensors.dtsi        # 新增：EC11 + sensors（三个固件共用）
├── velvet-layouts.dtsi        # physical layout
├── velvet.dtsi                # 仅左右半体：kscan + chosen
├── velvet_dongle.overlay      # 新增：接收器的键盘侧定义（无 kscan/屏幕）
├── velvet_dongle.conf         # 新增：键盘名 / 半体数 / UI 品牌
├── velvet_peripheral_left.*
├── velvet_peripheral_right.*
├── trackball.dtsi
└── split_input_common.dtsi
```

已删除：

- `velvet_central_dongle.overlay` / `velvet_central_dongle.conf` — 旧接收器定义整体由 `dongle-lcd` 接管；
- `boards/shields/velvet/boards/eyelash_nano.overlay` — 里面的 ST7789 SPI3 / PWM1 / WS2812 / MIPI-DBI 引脚全部是接收器的，现已由 ZMK-DONGLE-LCD 的同名 board overlay 提供。保留会导致 `battery_rgb` 节点重复定义。

`config/velvet.keymap` 不需要改名：ZMK 会按 shield 目录名 `velvet` 查找，三个固件共用同一份 keymap。

## 5. 接收器 conf 只写键盘信息

```ini
CONFIG_ZMK_KEYBOARD_NAME="Velvet"
CONFIG_ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS=2
CONFIG_ZMK_DONGLE_LCD_USER_NAME="VELVET"
```

不要在这里重复：

- `CONFIG_BT_MAX_PAIRED`：模块按 `ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS` 推导，保证 5 个 host profile；
- `CONFIG_ZMK_SPLIT_ROLE_CENTRAL`：`dongle-lcd` 的 `Kconfig.defconfig` 已设置；
- LVGL / VDB / 内存池 / 线程栈 / 背光 / 熄屏：模块统一维护；
- RGB 状态灯、触摸、环境光：模块自己定义。

UI 里 `ZMK_BLE_PROFILE_COUNT == CONFIG_ZMK_DONGLE_LCD_PROFILE_COUNT` 有编译期断言：
2 个半体 + 7 个 bond 槽位 → 5 个 profile。改半体数量时只需改 `CONFIG_ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS`。

### 休眠策略

| 固件 | 配置位置 | 设置 |
|---|---|---|
| 左半体 | `velvet_peripheral_left.conf` | `CONFIG_ZMK_SLEEP=y`、`CONFIG_ZMK_IDLE_SLEEP_TIMEOUT=7200000` |
| 右半体 | `velvet_peripheral_right.conf` | 同上 |
| 接收器 | `velvet_dongle.conf`（`dongle-lcd` 也设了） | `CONFIG_ZMK_SLEEP=n` |

- 2 小时 = `2 × 60 × 60 × 1000 = 7200000` ms。ZMK 每秒检查一次无操作时间，
  到时调用 `sys_poweroff()` 进入深度休眠。
- 左右半体的 `kscan0` 带 `wakeup-source`（`velvet.dtsi`），任意按键都能唤醒；
  **轨迹球移动、编码器转动不能**唤醒深度休眠。
- 接收器永不休眠，保持两条 split 链路和 USB/BLE 输出。屏幕 5 分钟无操作只是熄屏
  （`CONFIG_ZMK_DONGLE_LCD_DISPLAY_IDLE` + `CONFIG_ZMK_DONGLE_LCD_IDLE_TIMEOUT_MS`），
  不是系统休眠。
- **不要**把 `CONFIG_ZMK_SLEEP` / `CONFIG_ZMK_IDLE_SLEEP_TIMEOUT` 写进 `config/velvet.conf`：
  该文件会同时作用于三个固件（包括接收器）。而且它在 Zephyr 的 Kconfig 合并顺序里
  排在 shield conf 之后（`BOARD_DEFCONFIG → CONF_FILE → shield_conf_files → EXTRA_CONF_FILE`），
  **会覆盖** `velvet_dongle.conf` / `dongle-lcd.conf` 里的 `CONFIG_ZMK_SLEEP=n`。
- 如果 flash 里已经保存过 `activity/s`（例如通过 RPC 改过休眠时间），
  保存值会覆盖编译值；刷一次 `settings_reset` 可恢复成编译时的 2 小时。

## 6. 接收器硬件接线（模块定义）

| 信号 | 引脚 |
|---|---|
| SCK | P0.19 |
| MOSI | P0.07 |
| CS | P0.17 |
| DC | P0.14 |
| RESET | P0.03 |
| BLK | P0.23（PWM1，反相） |
| 电池/连接 RGB | P0.06（3 颗 WS2812 并联，按 1 颗驱动，3 像素逻辑） |

接收器引脚**完全按 ZMK-DONGLE-LCD 的 `dongle-lcd` 定义**，本仓库不再覆盖任何接收器引脚。
下表就是构建时实际生效的接线（来自模块的 `boards/shields/dongle-lcd/boards/eyelash_nano.overlay`
和 `dongle_lcd.dtsi`）：

| 信号 | 引脚 |
|---|---|
| SCK | P0.19 |
| MOSI | P0.07 |
| CS | P0.17 |
| DC | P0.14 |
| RESET | P0.03 |
| BLK | P0.23（PWM1，反相） |
| 电池/连接 RGB | P0.06（3 颗 WS2812 并联，按 1 颗驱动，3 像素逻辑） |

与旧版 `velvet_central_dongle` 的差异：

1. **RGB 数据脚**：旧版 dongle overlay 用 `P0.11`，该定义已删除；接收器现在按模块的 `P0.06`。
   如果实际 PCB 不是 `P0.06`，应在 ZMK-DONGLE-LCD 模块里改引脚，而不是在本仓库覆盖，
   这样接收器定义始终只有一份。
2. **触摸 / 环境光**：旧版接收器使用 CST816S（I2C0，P0.08/P0.12，INT P0.21，RST P0.30）和
   APDS9960（I2C1，INT P0.10）。ZMK-DONGLE-LCD 的接收器不使用这两个器件（固定亮度 + 空闲熄屏），
   模块会把 `&i2c0` 关掉，因此本仓库也不再声明 I2C / 触摸 / 环境光。

## 7. 排查

| 现象 | 检查 |
|---|---|
| 屏幕全黑 | 确认 build.yaml 里 shield 是 `velvet_dongle dongle-lcd`；不要覆盖 `CONFIG_LV_COLOR_DEPTH` / `LV_Z_*` |
| 编译期 profile 断言失败 | `ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS` 与 `CONFIG_ZMK_DONGLE_LCD_PROFILE_COUNT` 不匹配 |
| Studio 连不上 | 确认 dongle 目标带 `snippet: studio-rpc-usb-uart` 和 `-DCONFIG_ZMK_STUDIO=y` |
| 轨迹球不动 | 右半体 `CONFIG_PMW3610=y`；接收器 `dongle-lcd` 的 `pointer_split`（reg 0）与右半体 `trackball_split`（reg 0）必须同号 |
| 电池灯不亮/颜色不对 | 上面第 6 节的 RGB 引脚差异；模块的 1 像素逻辑会显示最低电量 |

## 8. 相关文件

- 模块：`config/west.yml`
- 构建：`build.yaml`
- 接收器：`boards/shields/velvet/velvet_dongle.{overlay,conf}`、`Kconfig.shield/defconfig`
- 半体：`boards/shields/velvet/velvet_peripheral_{left,right}.{overlay,conf}`
- 键位：`config/velvet.keymap`
