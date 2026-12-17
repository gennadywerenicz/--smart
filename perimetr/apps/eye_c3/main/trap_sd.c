#include "trap_sd.h"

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

static const char *TAG = "trap_sd";
static sdmmc_card_t *s_card;
static bool s_bus_ready;

static void set_power(bool trap_on, bool sd_from_eye, bool bus_connected)
{
    gpio_set_level(EYE_SD_BUS_EN_GPIO, bus_connected ? 1 : 0);
    gpio_set_level(EYE_SD_POWER_GPIO, sd_from_eye ? 1 : 0);
    gpio_set_level(EYE_TRAP_POWER_GPIO, trap_on ? 1 : 0);
}

void trap_sd_give_back(void)
{
    if (s_card != NULL) {
        esp_vfs_fat_sdcard_unmount("/sdcard", s_card);
        s_card = NULL;
    }
    if (s_bus_ready) {
        spi_bus_free(SPI2_HOST);
        s_bus_ready = false;
    }
    set_power(false, false, false);
    vTaskDelay(pdMS_TO_TICKS(100));
    set_power(true, false, false);  /* ловушка снова хозяин карты */
}

esp_err_t trap_sd_take_over(void)
{
    /* Ловушка дописывает файл после тишины PIR. */
    vTaskDelay(pdMS_TO_TICKS(EYE_TRAP_WRITE_WAIT_MS));

    set_power(false, false, false);
    vTaskDelay(pdMS_TO_TICKS(200));
    set_power(false, true, true);
    vTaskDelay(pdMS_TO_TICKS(200));

    sdmmc_host_t host = SDSPI_HOST_DEFAULT();
    host.slot = SPI2_HOST;
    host.max_freq_khz = 10000;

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
        trap_sd_give_back();
        return err;
    }
    s_bus_ready = true;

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
    err = esp_vfs_fat_sdspi_mount("/sdcard", &host, &slot_cfg,
                                  &mount_cfg, &s_card);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "SD не смонтировалась: %s", esp_err_to_name(err));
        trap_sd_give_back();
        return err;
    }
    ESP_LOGI(TAG, "SD-карта ловушки у Глаза");
    return ESP_OK;
}

static uint8_t file_kind(const char *name)
{
    size_t len = strlen(name);
    if (len > 4 && (strcasecmp(name + len - 4, ".jpg") == 0 ||
                    strcasecmp(name + len - 5, ".jpeg") == 0)) {
        return 0;
    }
    if (len > 4 && (strcasecmp(name + len - 4, ".mp4") == 0 ||
                    strcasecmp(name + len - 4, ".avi") == 0 ||
                    strcasecmp(name + len - 4, ".mov") == 0)) {
        return 1;
    }
    return 2;
}

static void collect_files(const char *dir_path, int depth,
                          trap_file_t *files, int max_files, int *count,
                          time_t *mtimes)
{
    if (depth > 3 || *count >= max_files) {
        return;
    }
    DIR *dir = opendir(dir_path);
    if (dir == NULL) {
        return;
    }
    struct dirent *entry;
    while ((entry = readdir(dir)) != NULL && *count < max_files) {
        if (strcmp(entry->d_name, ".") == 0 ||
            strcmp(entry->d_name, "..") == 0) {
            continue;
        }
        char path[160];
        if (snprintf(path, sizeof(path), "%s/%s", dir_path, entry->d_name) >=
            (int)sizeof(path)) {
            continue;
        }
        struct stat st;
        if (stat(path, &st) != 0) {
            continue;
        }
        if (S_ISDIR(st.st_mode)) {
            collect_files(path, depth + 1, files, max_files, count, mtimes);
        } else if (file_kind(entry->d_name) != 2 && st.st_size > 0) {
            trap_file_t *f = &files[*count];
            strncpy(f->path, path, sizeof(f->path) - 1);
            strncpy(f->name, entry->d_name, sizeof(f->name) - 1);
            f->size = (uint32_t)st.st_size;
            f->kind = file_kind(entry->d_name);
            mtimes[*count] = st.st_mtime;
            (*count)++;
        }
    }
    closedir(dir);
}

int trap_sd_list_files(trap_file_t *files, int max_files)
{
    if (max_files > TRAP_SD_MAX_FILES) {
        max_files = TRAP_SD_MAX_FILES;
    }
    time_t *mtimes = calloc(max_files, sizeof(time_t));
    if (mtimes == NULL) {
        return 0;
    }
    int count = 0;
    collect_files("/sdcard", 0, files, max_files, &count, mtimes);

    /* Сортировка от старых к новым: время, при равенстве - имя.
     * Часы дешёвой ловушки могут врать, имя файла обычно растёт по порядку. */
    for (int i = 0; i < count; i++) {
        for (int j = i + 1; j < count; j++) {
            if (mtimes[j] < mtimes[i] ||
                (mtimes[j] == mtimes[i] &&
                 strcmp(files[j].name, files[i].name) < 0)) {
                trap_file_t tmp = files[i];
                files[i] = files[j];
                files[j] = tmp;
                time_t t = mtimes[i];
                mtimes[i] = mtimes[j];
                mtimes[j] = t;
            }
        }
    }
    free(mtimes);
    return count;
}
