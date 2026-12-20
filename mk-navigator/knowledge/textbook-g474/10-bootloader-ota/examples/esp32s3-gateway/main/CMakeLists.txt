idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_wifi esp_netif esp_event esp_http_client
             esp-tls mbedtls nvs_flash esp_rom
)
