idf_component_register(SRCS "eye_espnow.c"
                    INCLUDE_DIRS "include"
                    REQUIRES esp_common
                    PRIV_REQUIRES esp_wifi nvs_flash esp_netif esp_event)
