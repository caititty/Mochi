idf_component_register(
    SRCS "main.cpp"
    INCLUDE_DIRS "."
    REQUIRES
        body
        driver
        esp_driver_gpio
        esp_driver_ledc
        esp_driver_spi
        esp_driver_i2c
        esp_driver_i2s
        esp_driver_uart
        esp_timer
        esp_wifi
        esp_netif
        esp_event
        nvs_flash
        bt
        json
        mbedtls
        esp-tls
)

target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_17)
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Werror -Wno-missing-field-initializers)
