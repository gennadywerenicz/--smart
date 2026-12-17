idf_component_register(
    SRCS
        "perimetr_protocol.c"
        "perimetr_espnow.c"
    INCLUDE_DIRS "include"
    REQUIRES
        esp_wifi
        freertos
)
