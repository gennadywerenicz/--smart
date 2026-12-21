idf_component_register(
    SRCS "../../app/app_main.c" "../../app/lora_sx127x.c"
         "../../common/rc_protocol.c" "../../common/rc_logic.c"
    INCLUDE_DIRS "../../app" "../../common")
target_compile_definitions(${COMPONENT_LIB} PRIVATE RC_ROLE_RX=1 RC_CB_PROFILE=1 RC_ENABLE_LORA=0)
