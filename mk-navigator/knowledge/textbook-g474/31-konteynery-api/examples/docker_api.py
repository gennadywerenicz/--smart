#!/usr/bin/env python3
"""Управление контейнерами из Python через Docker/Podman API.

Использование:
  docker_api.py              список контейнеров и их состояние
  docker_api.py restart NAME перезапуск одного контейнера
  docker_api.py --selftest   проверка логики на моках, Docker не нужен

Нужна библиотека docker: apt install python3-docker или
pip install docker. Для Podman: DOCKER_HOST=unix://$XDG_RUNTIME_DIR/podman/podman.sock
Помнить: доступ к сокету равен root на хосте.
"""
import sys


def list_containers(client):
    rows = []
    for c in client.containers.list(all=True):
        rows.append((c.name, c.status, ",".join(c.image.tags) or c.image.short_id))
    return rows


def restart_one(client, name, timeout=10):
    """Перезапуск по имени. Возвращает статус после рестарта.

    NotFound пробрасывается наружу: вызывающий различает
    «нет такого» и «демон недоступен».
    """
    container = client.containers.get(name)
    container.restart(timeout=timeout)
    container.reload()
    return container.status


def main(argv):
    if "--selftest" in argv:
        return selftest()
    try:
        import docker
    except ImportError:
        print("нет библиотеки docker: apt install python3-docker")
        return 2
    client = docker.from_env()
    try:
        client.ping()
    except Exception as exc:
        print(f"демон недоступен: {exc}")
        return 1
    if len(argv) == 3 and argv[1] == "restart":
        try:
            status = restart_one(client, argv[2])
        except docker.errors.NotFound:
            print(f"контейнера {argv[2]} нет")
            return 1
        print(f"{argv[2]}: {status}")
        return 0
    for name, status, image in list_containers(client):
        print(f"{name:24} {status:12} {image}")
    return 0


# --- selftest на моках: Docker и библиотека не нужны ---

class _Image:
    tags = ["eclipse-mosquitto:2.0.18"]
    short_id = "sha256:abc"


class _Container:
    def __init__(self, name, status):
        self.name, self.status, self.image = name, status, _Image()
        self.restarted = False

    def restart(self, timeout=10):
        self.restarted = True
        self.status = "running"

    def reload(self):
        pass


class _Containers:
    def __init__(self, items):
        self._items = {c.name: c for c in items}

    def list(self, all=False):
        return list(self._items.values())

    def get(self, name):
        if name not in self._items:
            raise KeyError(name)
        return self._items[name]


class _Client:
    def __init__(self):
        self.containers = _Containers(
            [_Container("mosquitto", "running"), _Container("app", "exited")])


def selftest():
    client = _Client()
    rows = list_containers(client)
    assert rows[0] == ("mosquitto", "running", "eclipse-mosquitto:2.0.18"), rows
    assert rows[1][1] == "exited", rows
    assert restart_one(client, "app") == "running"
    assert client.containers.get("app").restarted
    try:
        restart_one(client, "нет-такого")
        raise AssertionError("KeyError не поднялся")
    except KeyError:
        pass
    print("selftest OK: список, рестарт, отсутствующий контейнер")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
