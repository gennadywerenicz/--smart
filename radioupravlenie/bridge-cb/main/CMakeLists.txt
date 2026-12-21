idf_component_register(
    SRCS "../../app/app_main.c" "../../app/cb_radio.c"
         "../../common/rc_protocol.c" "../../common/rc_logic.c"
         "../../common/rc_cb.c" "../../common/rc_afsk.c"
    INCLUDE_DIRS "../../app" "../../common")
target_compile_definitions(${COMPONENT_LIB} PRIVATE RC_ROLE_BRIDGE_CB=1 RC_ENABLE_CB=1 RC_ENABLE_LORA=0)
