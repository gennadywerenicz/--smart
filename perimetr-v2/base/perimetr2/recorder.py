"""Запись RTSP сегментами через ffmpeg без перекодирования."""
import os
import shutil
import subprocess
import time

# Лог ffmpeg одной камеры не даём расти бесконечно: при старте,
# если файл перевалил порог, старый уезжает в .1 (один, не архив логов).
FFMPEG_LOG_MAX_BYTES = 1_000_000
# Процесс, проживший дольше этого, считаем рабочим: его смерть —
# новый сбой, а не продолжение серии быстрых падений.
HEALTHY_RUN_SECONDS = 60


def ffmpeg_available():
    return shutil.which("ffmpeg") is not None


def record_command(rtsp_url, out_pattern, segment_seconds):
    """Команда записи сегментами. -c copy: процессор почти не занят,
    поток пишется как отдаёт камера. TCP надёжнее UDP в локальной сети."""
    return [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-rtsp_transport", "tcp",
        "-i", rtsp_url,
        "-c", "copy", "-an",
        "-f", "segment", "-segment_time", str(segment_seconds),
        "-reset_timestamps", "1", "-strftime", "1",
        out_pattern,
    ]


def snapshot_command(rtsp_url, out_jpg):
    return [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-rtsp_transport", "tcp", "-i", rtsp_url,
        "-frames:v", "1", "-q:v", "3", "-y", out_jpg,
    ]


def clip_command(segment_file, out_mp4, seconds):
    """Последние `seconds` секунд сегмента, без перекодирования.

    -sseof -N: отмотка от конца файла. Если сегмент короче N,
    ffmpeg честно отдаёт его целиком (проверено на синтетике).
    Резка по ключевым кадрам: начало может уехать на ближайший
    ключевой кадр, длина клипа — примерно N, не кадр в кадр.
    """
    return [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-sseof", f"-{seconds}", "-i", segment_file,
        "-t", str(seconds),
        "-c", "copy", "-y", out_mp4,
    ]


def day_dirs(target_dir, camera_name, now=None):
    """Папки сегодня и завтра для сегментов камеры.

    ffmpeg папку дня сам НЕ создаёт: шаблон .../%Y-%m-%d/%H%M%S.mp4
    при отсутствующей папке дня умирает сразу (exit 254, "Failed to
    open segment ... No such file or directory"). Завтрашняя папка
    нужна, чтобы переход через полночь не убил запись: служба
    дополнительно гарантирует обе папки в своём цикле.
    """
    now = time.time() if now is None else now
    return [os.path.join(target_dir, camera_name,
                         time.strftime("%Y-%m-%d", time.localtime(now + delta)))
            for delta in (0, 86400)]


def ensure_day_dirs(target_dir, camera_name, now=None):
    """Создать папки сегодня+завтра; вернуть их пути."""
    dirs = day_dirs(target_dir, camera_name, now)
    for path in dirs:
        os.makedirs(path, exist_ok=True)
    return dirs


def restart_delay_seconds(failures):
    """Пауза перед перезапуском после серии быстрых падений:
    5, 10, 20, 40, дальше потолок 60 с. Камера, которая не отвечает,
    не должна долбиться каждые 5 секунд вечно и заваливать журнал."""
    if failures <= 0:
        return 5
    return min(60, 5 * 2 ** (failures - 1))


class CameraRecorder:
    """Один процесс ffmpeg на камеру.

    Перезапуск при обрыве — забота службы, но учёт падений и пауза
    (backoff) живут здесь: служба спрашивает check_exit()/should_restart()
    и не перезапускает раньше срока. stderr ffmpeg пишется в лог-файл
    камеры <archive>/logs/<камера>-ffmpeg.log, а не в DEVNULL: причина
    смерти процесса должна быть видна, а не угадываться.
    """

    def __init__(self, camera, archive_dir, segment_seconds, target_dir=None):
        self.camera = camera
        self.archive_dir = archive_dir
        # continuous пишет прямо в архив, motion — короткими сегментами
        # в кольцевой буфер предыстории (target_dir), откуда окно
        # события переносится в архив
        self.target_dir = target_dir or archive_dir
        self.segment_seconds = segment_seconds
        self.proc = None
        self.started_at = None
        self.failures = 0            # серия быстрых падений подряд
        self.next_restart_at = None  # раньше этого служба не стартует
        self._exit_reported = True   # смерть процесса уже учтена
        self._log_file = None

    @property
    def log_path(self):
        return os.path.join(self.archive_dir, "logs",
                            f"{self.camera['name']}-ffmpeg.log")

    def ensure_dirs(self, now=None):
        """Папки сегодня+завтра на месте (служба зовёт в цикле —
        переход через полночь)."""
        return ensure_day_dirs(self.target_dir, self.camera["name"], now)

    def pattern(self, now=None):
        self.ensure_dirs(now)
        return os.path.join(self.target_dir, self.camera["name"],
                            "%Y-%m-%d", "%H%M%S.mp4")

    def _open_log(self):
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        try:
            if os.path.getsize(self.log_path) > FFMPEG_LOG_MAX_BYTES:
                os.replace(self.log_path, self.log_path + ".1")
        except OSError:
            pass
        log = open(self.log_path, "a", encoding="utf-8", errors="replace")
        log.write(f"--- старт ffmpeg {time.strftime('%Y-%m-%d %H:%M:%S')} "
                  f"камера {self.camera['name']} ---\n")
        log.flush()
        return log

    def start(self, now=None):
        if self.alive():
            return False
        now = time.time() if now is None else now
        cmd = record_command(self.camera["rtsp_url"], self.pattern(now),
                             self.segment_seconds)
        self._log_file = self._open_log()
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                         stderr=self._log_file)
        except OSError:
            self._close_log()
            raise
        self.started_at = now
        self._exit_reported = False
        return True

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def check_exit(self, now=None):
        """Учесть смерть процесса один раз.

        Возвращает (код выхода, пауза до перезапуска, серия падений)
        в первый вызов после смерти и None во все остальные. Долгая
        здоровая работа сбрасывает серию: пауза снова минимальная.
        """
        if self.proc is None or self._exit_reported:
            return None
        code = self.proc.poll()
        if code is None:
            return None
        now = time.time() if now is None else now
        self._exit_reported = True
        self._close_log()
        lived = now - (self.started_at or now)
        self.failures = 1 if lived >= HEALTHY_RUN_SECONDS \
            else self.failures + 1
        delay = restart_delay_seconds(self.failures)
        self.next_restart_at = now + delay
        return code, delay, self.failures

    def should_restart(self, now=None):
        now = time.time() if now is None else now
        return (not self.alive()
                and (self.next_restart_at is None
                     or now >= self.next_restart_at))

    def _close_log(self):
        if self._log_file is not None:
            try:
                self._log_file.close()
            except OSError:
                pass
            self._log_file = None

    def stop(self):
        if self.alive():
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
        self._exit_reported = True
        self._close_log()


def take_snapshot(camera, archive_dir):
    """Снимок JPEG с камеры; путь или None при ошибке."""
    snap_dir = os.path.join(archive_dir, "snapshots")
    os.makedirs(snap_dir, exist_ok=True)
    name = f"{camera['name']}-{time.strftime('%Y%m%d-%H%M%S')}.jpg"
    out = os.path.join(snap_dir, name)
    result = subprocess.run(snapshot_command(camera["rtsp_url"], out),
                            capture_output=True, timeout=30)
    return out if result.returncode == 0 and os.path.exists(out) else None


def make_clip(archive_dir, camera_name, seconds, now=None):
    """Вырезать последние `seconds` секунд из последнего закрытого
    сегмента архива камеры (команда /clip).

    Возвращает (путь клипа, путь сегмента) или (None, причина текстом):
    архивного сегмента нет / ffmpeg не смог. Клип кладётся в
    <archive>/clips/, удаление после успешной отправки — забота бота.
    """
    from .archive import latest_closed_segment
    segment = latest_closed_segment(archive_dir, camera_name, now=now)
    if segment is None:
        return None, (f"у камеры {camera_name} в архиве пока нет закрытых "
                      f"сегментов: в режиме motion сегмент появляется "
                      f"после первого события, в continuous — после "
                      f"первого отрезка записи")
    clip_dir = os.path.join(archive_dir, "clips")
    os.makedirs(clip_dir, exist_ok=True)
    name = (f"{camera_name}-{time.strftime('%Y%m%d-%H%M%S')}"
            f"-clip{seconds}s.mp4")
    out = os.path.join(clip_dir, name)
    try:
        result = subprocess.run(clip_command(segment, out, seconds),
                                capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"ffmpeg не вырезал клип: {exc}"
    if result.returncode != 0 or not os.path.exists(out) \
            or os.path.getsize(out) == 0:
        tail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        detail = tail[-1] if tail else f"код {result.returncode}"
        return None, f"ffmpeg не вырезал клип из {os.path.basename(segment)}: {detail}"
    return out, segment
