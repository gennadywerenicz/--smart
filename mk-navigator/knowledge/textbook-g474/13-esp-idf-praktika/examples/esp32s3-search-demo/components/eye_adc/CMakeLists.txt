idf_component_register(SRCS "eye_adc.c"
                    INCLUDE_DIRS "include"
                    REQUIRES esp_common
                    PRIV_REQUIRES esp_adc)
