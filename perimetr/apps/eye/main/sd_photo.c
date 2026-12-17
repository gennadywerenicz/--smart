#include "sd_photo.h"

#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>

#include "app_config.h"
#include "driver/gpio.h"
#include "driver/sdspi_host.h"
#include "driver/spi_master.h"
#include "esp_log.h"
#include "esp_vfs_fat.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdmmc_cmd.h"

static const char *TAG = "sd_photo";

static void set_power(bool trap_on, bool sd_from_eye, bool bus_connected)
{
    gpio_set_level(EYE_SD_BUS_EN_GPIO, bus_connected ? 1 : 0);
    gpio_set_level(EYE_SD_POWER_GPIO, sd_from_eye ? 1 : 0);
    gpio_set_level(EYE_TRAP_POWER_GPIO, trap_on ? 1 : 0);
}

static void restore_trap(void)
{
    set_power(false, false, false);
    vTaskDelay(pdMS_TO_TICKS(100));
    set_power(true, false, false);
}

/* Рекурсивный поиск самого свежего JPG, глубина ограничена:
 * фотоловушки любят папки вида DCIM/100MEDIA/IMG_0001.JPG. */
static void find_latest_jpg(const char *dir_path, int depth,
                            char *best_path, size_t best_path_len,
                            time_t *best_mtime)
{
    if (depth > 3) {
        return;
    }
    DIR *dir = opendir(dir_path);
    if (dir == NULL) {
        return;
    }
    struct dirent *entry;
    while ((entry = readdir(dir)) != NULL) {
        if (strcmp(entry->d_name, ".") == 0 ||
            strcmp(entry->d_name, "..") == 0) {
            continue;
        }
        char path[256];
        if (snprintf(path, sizeof(path), "%s/%s", dir_path, entry->d_name) >=
            (int)sizeof(path)) {
            continue;  /* слишком длинный путь: пропускаем, а не режем молча */
        }
        struct stat st;
        if (stat(path, &st) != 0) {
            continue;
        }
        if (S_ISDIR(st.st_mode)) {
            find_latest_jpg(path, depth + 1, best_path, best_path_len,
                            best_mtime);
        } else {
            size_t name_len = strlen(entry->d_name);
            if (name_len > 4 &&
                strcasecmp(entry->d_name + name_len - 4, ".jpg") == 0 &&
                st.st_mtime >= *best_mtime) {
                *best_mtime = st.st_mtime;
                strncpy(best_path, path, best_path_len - 1);
                best_path[best_path_len - 1] = '\0';
            }
        }
    }
    closedir(dir);
}

esp_err_t sd_photo_read_latest(uint8_t **out_buf, size_t *out_len)
{
    *out_buf = NULL;
    *out_len = 0;

    /* 1. Ловушка дописывает файл. Резать питание раньше - портить FAT. */
    vTaskDelay(pdMS_TO_TICKS(EYE_TRAP_WRITE_WAIT_MS));

    /* 2-3. Питание и шина переходят к Глазу. */
    set_power(false, false, false);
    vTaskDelay(pdMS_TO_TICKS(200));
    set_power(false, true, true);
    vTaskDelay(pdMS_TO_TICKS(200));

    sdmmc_host_t host = SDSPI_HOST_DEFAULT();
    host.slot = SPI2_HOST;
    host.max_freq_khz = 10000;  /* чужая карта на чужих проводах: не гоним */

    const spi_bus_config_t bus_cfg = {
        .mosi_io_num = EYE_SD_MOSI_GPIO,
        .miso_io_num = EYE_SD_MISO_GPIO,
        .sclk_io_num = EYE_SD_SCK_GPIO,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = 4096,
    };
    esp_err_t err = spi_bus_initialize(SPI2_HOST, &bus_cfg, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) {
        restore_trap();
        return err;
    }

    const sdspi_device_config_t slot_cfg = {
        .host_id = SPI2_HOST,
        .gpio_cs = EYE_SD_CS_GPIO,
        .gpio_cd = SDSPI_SLOT_NO_CD,
        .gpio_wp = SDSPI_SLOT_NO_WP,
        .gpio_int = GPIO_NUM_NC,
    };
    const esp_vfs_fat_sdmmc_mount_config_t mount_cfg = {
        .format_if_mount_failed = false,  /* карту ловушки не форматируем никогда */
        .max_files = 3,
        .allocation_unit_size = 16 * 1024,
    };
    sdmmc_card_t *card = NULL;
    err = esp_vfs_fat_sdspi_mount("/sdcard", &host, &slot_cfg,
                                  &mount_cfg, &card);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "SD не смонтировалась: %s. Проверь изоляцию шины и питание",
                 esp_err_to_name(err));
        spi_bus_free(SPI2_HOST);
        restore_trap();
        return err;
    }

    char best_path[256] = {0};
    time_t best_mtime = 0;
    find_latest_jpg("/sdcard", 0, best_path, sizeof(best_path), &best_mtime);
    if (best_path[0] == '\0') {
        esp_vfs_fat_sdcard_unmount("/sdcard", card);
        spi_bus_free(SPI2_HOST);
        restore_trap();
        return ESP_ERR_NOT_FOUND;
    }
    ESP_LOGI(TAG, "Последнее фото: %s", best_path);

    FILE *f = fopen(best_path, "rb");
    if (f == NULL) {
        esp_vfs_fat_sdcard_unmount("/sdcard", card);
        spi_bus_free(SPI2_HOST);
        restore_trap();
        return ESP_FAIL;
    }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size <= 0 || size > 2 * 1024 * 1024) {
        fclose(f);
        esp_vfs_fat_sdcard_unmount("/sdcard", card);
        spi_bus_free(SPI2_HOST);
        restore_trap();
        return ESP_ERR_INVALID_SIZE;
    }
    uint8_t *buf = malloc(size);
    if (buf == NULL) {
        fclose(f);
        esp_vfs_fat_sdcard_unmount("/sdcard", card);
        spi_bus_free(SPI2_HOST);
        restore_trap();
        return ESP_ERR_NO_MEM;
    }
    size_t read = fread(buf, 1, size, f);
    fclose(f);

    /* 5-6. Карту отдаём обратно ловушке в любом случае. */
    esp_vfs_fat_sdcard_unmount("/sdcard", card);
    spi_bus_free(SPI2_HOST);
    restore_trap();

    if (read != (size_t)size) {
        free(buf);
        return ESP_FAIL;
    }
    *out_buf = buf;
    *out_len = size;
    return ESP_OK;
}
