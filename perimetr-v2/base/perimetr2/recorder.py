"""Запись RTSP сегментами через ffmpeg без перекодирования."""
import os
import shutil
import subprocess
import time

from .archive import segment_path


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
    return [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-i", segment_file, "-t", str(seconds),
        "-c", "copy", "-y", out_mp4,
    ]


class CameraRecorder:
    """Один процесс ffmpeg на камеру. Перезапуск при обрыве потока —
    забота службы, здесь только старт/стоп и проверка живости."""

    def __init__(self, camera, archive_dir, segment_seconds, target_dir=None):
        self.camera = camera
        self.archive_dir = archive_dir
        # continuous пишет прямо в архив, motion — короткими сегментами
        # в кольцевой буфер предыстории (target_dir), откуда окно
        # события переносится в архив
        self.target_dir = target_dir or archive_dir
        self.segment_seconds = segment_seconds
        self.proc = None

    def pattern(self):
        day_dir = os.path.join(self.target_dir, self.camera["name"], "%Y-%m-%d")
        os.makedirs(os.path.join(self.target_dir, self.camera["name"]), exist_ok=True)
        return os.path.join(day_dir, "%H%M%S.mp4")

    def start(self):
        if self.alive():
            return False
        cmd = record_command(self.camera["rtsp_url"], self.pattern(),
                             self.segment_seconds)
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        return True

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        if self.alive():
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None


def take_snapshot(camera, archive_dir):
    """Снимок JPEG с камеры; путь или None при ошибке."""
    snap_dir = os.path.join(archive_dir, "snapshots")
    os.makedirs(snap_dir, exist_ok=True)
    name = f"{camera['name']}-{time.strftime('%Y%m%d-%H%M%S')}.jpg"
    out = os.path.join(snap_dir, name)
    result = subprocess.run(snapshot_command(camera["rtsp_url"], out),
                            capture_output=True, timeout=30)
    return out if result.returncode == 0 and os.path.exists(out) else None
