#!/usr/bin/env python3
"""Логика меню дисплея конечным автоматом, без железа.

Та же таблица переходов переносится в C (LVGL или своё меню на OLED).
События: up/down/ok/back/tick/alarm. Запуск: python3 menu_logic.py --selftest
Идея: Геннадий Веренич · Реализация: Muse
"""
import sys

ITEMS = ["порог влажности", "период опроса", "яркость"]
LIMITS = [(10, 90), (1, 60), (0, 100)]


class Menu:
    def __init__(self, settings=None, idle_timeout_ticks=30):
        self.screen = "main"          # main|menu|edit|alarm
        self.cursor = 0
        self.settings = list(settings or [35, 15, 70])
        self.edit_value = None
        self.idle = 0
        self.idle_timeout = idle_timeout_ticks
        self._before_alarm = "main"

    def event(self, ev):
        if ev == "alarm":
            if self.screen != "alarm":
                self._before_alarm = self.screen
            self.screen = "alarm"     # тревога поверх любого экрана
            return
        if self.screen == "alarm":
            if ev == "ok":            # выход только подтверждением
                self.screen = self._before_alarm
            return
        if ev == "tick":
            self.idle += 1
            if self.idle >= self.idle_timeout and self.screen != "main":
                self.screen = "main"  # бездействие -> главный экран
                self.edit_value = None
            return
        self.idle = 0
        if self.screen == "main":
            if ev == "ok":
                self.screen = "menu"
        elif self.screen == "menu":
            if ev == "down":
                self.cursor = (self.cursor + 1) % len(ITEMS)
            elif ev == "up":
                self.cursor = (self.cursor - 1) % len(ITEMS)
            elif ev == "ok":
                self.edit_value = self.settings[self.cursor]
                self.screen = "edit"
            elif ev == "back":
                self.screen = "main"
        elif self.screen == "edit":
            lo, hi = LIMITS[self.cursor]
            if ev == "up":
                self.edit_value = min(hi, self.edit_value + 1)
            elif ev == "down":
                self.edit_value = max(lo, self.edit_value - 1)
            elif ev == "ok":          # сохранить
                self.settings[self.cursor] = self.edit_value
                self.screen = "menu"
            elif ev == "back":        # отмена без сохранения
                self.edit_value = None
                self.screen = "menu"


def selftest():
    m = Menu()
    assert m.screen == "main"
    m.event("ok"); assert m.screen == "menu"
    m.event("down"); assert m.cursor == 1
    m.event("up"); m.event("up"); assert m.cursor == 2  # кольцо списка
    m.event("back"); assert m.screen == "main"
    # правка с сохранением и с отменой (курсор сейчас на пункте 2)
    m.event("ok"); m.event("down")                    # меню, курсор -> 0
    assert m.cursor == 0
    m.event("ok")                                     # edit порога
    assert m.screen == "edit" and m.edit_value == 35
    m.event("up"); m.event("up"); m.event("ok")
    assert m.settings[0] == 37 and m.screen == "menu"
    m.event("ok"); m.event("down"); m.event("back")   # отмена
    assert m.settings[0] == 37 and m.screen == "menu"
    # пределы значения
    m.event("ok")
    for _ in range(200):
        m.event("up")
    assert m.edit_value == 90
    m.event("back")
    # тревога поверх любого экрана, выход только OK
    m.event("alarm"); assert m.screen == "alarm"
    m.event("back"); assert m.screen == "alarm"
    m.event("ok"); assert m.screen == "menu"
    # таймаут бездействия возвращает на главный
    for _ in range(30):
        m.event("tick")
    assert m.screen == "main"
    print("menu_logic selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
