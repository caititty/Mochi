#pragma once
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/spi_master.h"

namespace mochi::pins {

// Aligned with Mochi Body B2/B3 standard-edition allocation and firmware/wokwi/diagram.json
// Local inputs (active-high touch, active-low PS1/PS2 TPS2553 branch fault flags, active-low charge detect)
inline constexpr gpio_num_t kTouchInput       = GPIO_NUM_4;   // Head TTP223 (active-high)
inline constexpr gpio_num_t kTouchBellyInput  = GPIO_NUM_40;  // Optional Belly/Chin TTP223 (desktop kit)
inline constexpr gpio_num_t kServoPwm         = GPIO_NUM_5;
inline constexpr gpio_num_t kFaultMcuN        = GPIO_NUM_6;
inline constexpr gpio_num_t kFaultAudioN      = GPIO_NUM_7;
inline constexpr gpio_num_t kFaultServoN      = GPIO_NUM_8;
inline constexpr gpio_num_t kChargePresentN   = GPIO_NUM_9;

// I2S audio allocation (N16R8-safe GPIOs; avoids Octal PSRAM GPIO 35/36/37 and strapping pins)
inline constexpr gpio_num_t kI2sMicSck        = GPIO_NUM_15;  // INMP441 SCK
inline constexpr gpio_num_t kI2sMicWs         = GPIO_NUM_16;  // INMP441 WS
inline constexpr gpio_num_t kI2sMicSd         = GPIO_NUM_17;  // INMP441 SD
inline constexpr gpio_num_t kI2sAmpBclk       = GPIO_NUM_18;  // MAX98357A BCLK
inline constexpr gpio_num_t kI2sAmpLrc        = GPIO_NUM_38;  // MAX98357A LRC
inline constexpr gpio_num_t kI2sAmpDin        = GPIO_NUM_39;  // MAX98357A DIN

// 2.4" SPI TFT display (ER-TFTM024IPS-3 / ILI9341-compatible SPI interface)
inline constexpr spi_host_device_t kDisplaySpiHost = SPI2_HOST;
inline constexpr gpio_num_t kDisplayCs        = GPIO_NUM_10;
inline constexpr gpio_num_t kDisplayMosi      = GPIO_NUM_11;
inline constexpr gpio_num_t kDisplaySclk      = GPIO_NUM_12;
inline constexpr gpio_num_t kDisplayDc        = GPIO_NUM_13;
inline constexpr gpio_num_t kDisplayRst       = GPIO_NUM_14;
inline constexpr gpio_num_t kDisplayBlPwm     = GPIO_NUM_21;

// I2C telemetry bus (MAX17048 gauge + isolated power supervision bus)
inline constexpr gpio_num_t kI2cSda           = GPIO_NUM_1;
inline constexpr gpio_num_t kI2cScl           = GPIO_NUM_2;

// LEDC PWM assignments
inline constexpr ledc_mode_t kLedcMode        = LEDC_LOW_SPEED_MODE;
inline constexpr ledc_timer_t kServoTimer     = LEDC_TIMER_0;
inline constexpr ledc_channel_t kServoChannel = LEDC_CHANNEL_0;
inline constexpr ledc_timer_t kBlTimer        = LEDC_TIMER_1;
inline constexpr ledc_channel_t kBlChannel    = LEDC_CHANNEL_1;

}  // namespace mochi::pins
