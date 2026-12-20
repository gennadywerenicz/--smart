#include "eye_adc.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_check.h"

static adc_oneshot_unit_handle_t s_adc;
static adc_channel_t s_channel;

esp_err_t eye_adc_init(int gpio_num)
{
    adc_unit_t unit;
    ESP_RETURN_ON_ERROR(adc_oneshot_io_to_channel(gpio_num, &unit, &s_channel), "eye_adc", "GPIO is not ADC");
    if (unit != ADC_UNIT_1) return ESP_ERR_INVALID_ARG;
    adc_oneshot_unit_init_cfg_t unit_cfg = {.unit_id = ADC_UNIT_1};
    ESP_RETURN_ON_ERROR(adc_oneshot_new_unit(&unit_cfg, &s_adc), "eye_adc", "new unit");
    adc_oneshot_chan_cfg_t chan_cfg = {.bitwidth = ADC_BITWIDTH_DEFAULT, .atten = ADC_ATTEN_DB_12};
    return adc_oneshot_config_channel(s_adc, s_channel, &chan_cfg);
}

esp_err_t eye_adc_read_raw(int *out_raw)
{
    if (!s_adc || !out_raw) return ESP_ERR_INVALID_STATE;
    return adc_oneshot_read(s_adc, s_channel, out_raw);
}
