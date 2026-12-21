#!/usr/bin/env python3
"""Расчёты аудио I2S и камеры DCMI (модуль 43, файлы 04/05).

Клоки I2S, DMA-буферы и латентность, память кадра и поток.
Чистый Python stdlib.
    python3 audio_camera_calc.py --selftest
"""
import sys


def i2s_clocks(fs, bits_per_channel=32, mclk_ratio=256):
    """Частоты MCLK/BCLK/LRCLK для стерео I2S.

    bits_per_channel -- ширина слота кадра (часто 32 даже при 16-бит
    данных). Возвращает dict в герцах.
    """
    return {
        "lrclk_hz": fs,
        "bclk_hz": fs * bits_per_channel * 2,
        "mclk_hz": fs * mclk_ratio,
    }


def dma_block(fs, block_samples, channels=2, bytes_per_sample=2):
    """DMA ping-pong: длительность блока, размер половины буфера, латентность.

    Латентность прикидкой: входной блок + выходной блок (обработка
    внутри дедлайна блока), без задержки кодека.
    """
    block_sec = block_samples / fs
    return {
        "block_ms": block_sec * 1000,
        "half_buffer_bytes": block_samples * channels * bytes_per_sample,
        "latency_ms_approx": 2 * block_sec * 1000,
        "interrupts_per_sec": fs / block_samples,
    }


def frame_bytes(width, height, fmt):
    """Память кадра. fmt: rgb565/yuv422=2 Б/пикс, y8=1, rgb888=3."""
    bpp = {"rgb565": 2, "yuv422": 2, "y8": 1, "rgb888": 3}.get(fmt)
    if bpp is None:
        raise ValueError(f"unknown format {fmt!r}")
    return width * height * bpp


def frame_stream_mbps(width, height, fmt, fps):
    """Поток DMA камеры, МБ/с (мегабайты десятичные)."""
    return frame_bytes(width, height, fmt) * fps / 1e6


def fits_ram(frame, ram_bytes, reserve_ratio=0.5):
    """Влезает ли кадр в RAM с резервом на программу/буферы обработки."""
    return frame <= ram_bytes * (1 - reserve_ratio)


def selftest():
    c = i2s_clocks(48000)
    assert c["lrclk_hz"] == 48000
    assert c["bclk_hz"] == 3_072_000
    assert c["mclk_hz"] == 12_288_000
    d = dma_block(48000, 256)
    assert abs(d["block_ms"] - 5.333) < 0.01, d
    assert d["half_buffer_bytes"] == 1024
    assert abs(d["interrupts_per_sec"] - 187.5) < 0.1
    # Кадры из файла 05.
    assert frame_bytes(640, 480, "rgb565") == 614400
    assert frame_bytes(320, 240, "rgb565") == 153600
    assert frame_bytes(160, 120, "y8") == 19200
    assert abs(frame_stream_mbps(640, 480, "rgb565", 30) - 18.432) < 0.01
    # VGA RGB565 не влезает в 128 КБ RAM даже без резерва; QQVGA Y8 влезает.
    assert not fits_ram(frame_bytes(640, 480, "rgb565"), 128 * 1024, 0)
    assert fits_ram(frame_bytes(160, 120, "y8"), 128 * 1024)
    print("audio_camera_calc selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
