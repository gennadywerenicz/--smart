"""Архив по кольцу: сегменты, срок хранения, свободное место.

База удаляет только свои сегменты по шаблону имени
<камера>/ГГГГ-ММ-ДД/ЧЧММСС.mp4, чужие файлы не трогает.
"""
import os
import re
import shutil
import time

SEGMENT_RE = re.compile(r"^\d{6}\.mp4$")


def segment_path(archive_dir, camera, when=None):
    when = when or time.localtime()
    day = time.strftime("%Y-%m-%d", when)
    name = time.strftime("%H%M%S", when) + ".mp4"
    return os.path.join(archive_dir, camera, day, name)


def list_segments(archive_dir):
    """Все сегменты архива, старые первыми: (mtime, путь, размер)."""
    out = []
    if not os.path.isdir(archive_dir):
        return out
    for cam in sorted(os.listdir(archive_dir)):
        cam_dir = os.path.join(archive_dir, cam)
        if not os.path.isdir(cam_dir):
            continue
        for day in sorted(os.listdir(cam_dir)):
            day_dir = os.path.join(cam_dir, day)
            if not os.path.isdir(day_dir):
                continue
            for name in sorted(os.listdir(day_dir)):
                if SEGMENT_RE.match(name):
                    path = os.path.join(day_dir, name)
                    st = os.stat(path)
                    out.append((st.st_mtime, path, st.st_size))
    return sorted(out)


def free_gb(path):
    os.makedirs(path, exist_ok=True)
    return shutil.disk_usage(path).free / 1e9


def prune(archive_dir, retention_days, disk_free_min_gb, now=None, dry_run=False):
    """Удалить сегменты старше срока и пока мало свободного места.

    Возвращает список удалённых (или намеченных при dry_run) путей.
    """
    now = now or time.time()
    cutoff = now - retention_days * 86400
    removed = []
    segments = list_segments(archive_dir)
    for mtime, path, _size in segments:
        if mtime < cutoff:
            removed.append(path)
    if not dry_run:
        for path in removed:
            os.unlink(path)
    # место: удаляем самые старые, пока не хватит; при dry_run считаем
    # освобождаемый объём арифметически, диск не трогаем
    freed = 0
    remaining = [s for s in segments if s[1] not in set(removed)]
    for _mtime, path, size in remaining:
        if free_gb(archive_dir) + freed / 1e9 >= disk_free_min_gb:
            break
        removed.append(path)
        freed += size
        if not dry_run:
            os.unlink(path)
    return removed


def segment_start_time(path):
    """Время начала сегмента из пути <камера>/ГГГГ-ММ-ДД/ЧЧММСС.mp4.

    Возвращает epoch или None, если путь не наш шаблон.
    """
    parts = path.replace(os.sep, "/").rstrip("/").split("/")
    if len(parts) < 2 or not SEGMENT_RE.match(parts[-1]):
        return None
    try:
        tm = time.strptime(parts[-2] + " " + parts[-1][:-4],
                           "%Y-%m-%d %H%M%S")
    except ValueError:
        return None
    return time.mktime(tm)


def latest_closed_segment(archive_dir, camera, now=None,
                          closed_age_seconds=15):
    """Последний закрытый сегмент архива камеры или None (для /clip).

    Закрытый — файл, в который ffmpeg уже не пишет: размер больше
    нуля и mtime не свежее closed_age_seconds. Пишущийся сегмент
    ffmpeg трогает постоянно, его mtime свежий; резать клип из
    открытого MP4 нельзя, у него ещё нет финального индекса.
    Буфер .buffer не смотрим: клип — из архива, как обещано боту.
    """
    now = time.time() if now is None else now
    cam_dir = os.path.join(archive_dir, camera)
    if not os.path.isdir(cam_dir):
        return None
    best = None                     # (начало сегмента, mtime, путь)
    for day in sorted(os.listdir(cam_dir)):
        day_dir = os.path.join(cam_dir, day)
        if not os.path.isdir(day_dir):
            continue
        for name in sorted(os.listdir(day_dir)):
            if not SEGMENT_RE.match(name):
                continue
            path = os.path.join(day_dir, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            if st.st_size == 0 or st.st_mtime > now - closed_age_seconds:
                continue            # пустой или ещё пишется
            start = segment_start_time(path)
            key = (start if start is not None else st.st_mtime,
                   st.st_mtime, path)
            if best is None or key > best:
                best = key
    return best[2] if best else None


def buffer_dir(archive_dir, camera):
    """Кольцевой буфер предыстории камеры внутри архива."""
    return os.path.join(archive_dir, ".buffer", camera)


def promote_buffer(archive_dir, camera, keep_from, keep_until,
                   segment_seconds, now=None, pre_seconds=15):
    """Перенести из буфера в архив сегменты окна события, остальные
    старше предыстории удалить.

    Сегмент держим, если его интервал [начало, начало+длина]
    пересекается с [keep_from, keep_until]. Текущий, ещё пишущийся
    сегмент не трогаем: он пересечётся с окном и уедет следующим
    проходом, когда ffmpeg его закроет.
    Возвращает (перенесённые, удалённые) пути.
    """
    now = now or time.time()
    buf = os.path.join(archive_dir, ".buffer")
    promoted, removed = [], []
    for mtime, path, _size in list_segments(buf):
        if os.path.basename(os.path.dirname(os.path.dirname(path))) != camera:
            continue
        start = segment_start_time(path)
        if start is None:
            continue
        end = start + segment_seconds
        if end > now:                # ещё пишется
            continue
        keep = (keep_from is not None and end >= keep_from
                and start <= keep_until)
        if keep:
            day = time.strftime("%Y-%m-%d", time.localtime(start))
            dest_dir = os.path.join(archive_dir, camera, day)
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, os.path.basename(path))
            if os.path.exists(dest):
                os.unlink(path)
            else:
                os.replace(path, dest)
            promoted.append(dest)
        elif end < now - pre_seconds - segment_seconds:
            # вне окна и старше предыстории: буфер кольцевой, чистим
            os.unlink(path)
            removed.append(path)
    return promoted, removed
