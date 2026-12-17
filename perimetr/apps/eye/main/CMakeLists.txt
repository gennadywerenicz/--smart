idf_component_register(
    SRCS
        "main.c"
        "camera_photo.c"
    INCLUDE_DIRS "."
    REQUIRES
        driver
        esp_adc
        esp_event
        esp_netif
        esp_timer
        esp_wifi
        freertos
        nvs_flash
        perimetr_common
)
