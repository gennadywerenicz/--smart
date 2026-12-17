#include "panel.h"

#include "app_config.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_log.h"

static const char *TAG = "panel";
static i2c_master_bus_handle_t s_bus;
static i2c_master_dev_handle_t s_buttons_dev;
static i2c_master_dev_handle_t s_leds_dev;

static esp_err_t add_device(uint8_t addr, i2c_master_dev_handle_t *out)
{
    const i2c_device_config_t cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = addr,
        .scl_speed_hz = 100000,  /* панель не спешит, 100 кГц надёжнее */
    };
    return i2c_master_bus_add_device(s_bus, &cfg, out);
}

esp_err_t panel_init(void)
{
    const i2c_master_bus_config_t bus_cfg = {
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .i2c_port = I2C_NUM_0,
        .scl_io_num = BRAIN_I2C_SCL_GPIO,
        .sda_io_num = BRAIN_I2C_SDA_GPIO,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    esp_err_t err = i2c_new_master_bus(&bus_cfg, &s_bus);
    if (err != ESP_OK) {
        return err;
    }
    err = add_device(BRAIN_PCF_BUTTONS_ADDR, &s_buttons_dev);
    if (err != ESP_OK) {
        return err;
    }
    err = add_device(BRAIN_PCF_LEDS_ADDR, &s_leds_dev);
    if (err != ESP_OK) {
        return err;
    }

    /* PCF8574: чтобы пины работали входами, в них надо записать 1.
     * В исходном примере этого не было, и панель читала бы мусор. */
    uint8_t all_ones = 0xFF;
    err = i2c_master_transmit(s_buttons_dev, &all_ones, 1, 100);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "PCF8574 кнопок не отвечает: %s", esp_err_to_name(err));
        return err;
    }
    return panel_set_leds(0);
}

bool panel_read(uint8_t *value)
{
    if (s_buttons_dev == NULL) {
        return false;
    }
    return i2c_master_receive(s_buttons_dev, value, 1, 100) == ESP_OK;
}

esp_err_t panel_set_leds(uint8_t led_mask)
{
    if (s_leds_dev == NULL) {
        return ESP_ERR_INVALID_STATE;
    }
    uint8_t raw = (uint8_t)~led_mask;  /* 0 = светодиод горит */
    return i2c_master_transmit(s_leds_dev, &raw, 1, 100);
}

esp_err_t panel_siren_init(void)
{
    const gpio_config_t cfg = {
        .pin_bit_mask = (1ULL << BRAIN_SIREN_GPIO) |
                        (1ULL << BRAIN_STATUS_LED_GPIO),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    esp_err_t err = gpio_config(&cfg);
    if (err != ESP_OK) {
        return err;
    }
    gpio_set_level(BRAIN_SIREN_GPIO, 0);
    gpio_set_level(BRAIN_STATUS_LED_GPIO, 0);
    return ESP_OK;
}

void panel_siren_set(bool on)
{
    gpio_set_level(BRAIN_SIREN_GPIO, on ? 1 : 0);
}
