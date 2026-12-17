idf_component_register(
    SRCS "main.c" "vision_blob.c" "kalman_bearing.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_adc esp_timer app_update nvs_flash freertos
)
