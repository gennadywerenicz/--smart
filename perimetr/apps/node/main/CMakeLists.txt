idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES
        driver
        esp_event
        esp_netif
        esp_timer
        esp_wifi
        freertos
        nvs_flash
        perimetr_common
)
