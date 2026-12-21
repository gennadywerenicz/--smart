"""Проверка ответа модели скриптом (модуль 29, файл 06).

Коды выхода — решение для автоматики:
  0  блоки кода скомпилировались, ответ можно читать и применять;
  2  модель задала вопрос по протоколу NEED_* — это не ошибка;
  1  ответ битый: нет блоков кода или блок не компилируется.

Python-блоки — py_compile. C-блоки — gcc -fsyntax-only; фрагмент с
HAL-заголовками без путей включения не соберётся, и это предупреждение
о границах проверки, а не приговор: полная сборка — cmake/make/
idf.py build вашего проекта, затем тесты и плата.

Проверка:      python3 verify_answer.py --selftest
Использование: python3 verify_answer.py answer.md   (или stdin)
"""
import os
import py_compile
import re
import subprocess
import sys
import tempfile

NEED_RE = re.compile(r"^\s*(NEED_INFO|NEED_CHOICE|NEED_MANUAL)\s*:\s*(.+)$")
BLOCK_RE = re.compile(r"```(c|python|py)\n(.*?)```", re.DOTALL)


def verify(answer: str) -> int:
    first = next((ln for ln in answer.splitlines() if ln.strip()), "")
    m = NEED_RE.match(first)
    if m:
        print(f"Модель спрашивает [{m.group(1)}]: {m.group(2).strip()}")
        return 2
    blocks = BLOCK_RE.findall(answer)
    if not blocks:
        print("Блоков кода нет: форма ответа битая.")
        return 1
    ok = True
    for i, (lang, code) in enumerate(blocks, 1):
        with tempfile.TemporaryDirectory() as tmp:
            if lang in ("python", "py"):
                path = os.path.join(tmp, f"block{i}.py")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(code)
                try:
                    py_compile.compile(path, doraise=True)
                    print(f"блок {i} (python): компилируется")
                except py_compile.PyCompileError as e:
                    print(f"блок {i} (python): ОШИБКА {e.msg.strip()}")
                    ok = False
            else:
                path = os.path.join(tmp, f"block{i}.c")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(code)
                r = subprocess.run(["gcc", "-fsyntax-only", "-std=c11", path],
                                   capture_output=True, text=True, timeout=30)
                if r.returncode == 0:
                    print(f"блок {i} (c): синтаксис в порядке")
                else:
                    first_err = (r.stderr.strip().splitlines() or ["?"])[0]
                    print(f"блок {i} (c): ОШИБКА {first_err}")
                    ok = False
    return 0 if ok else 1


def selftest() -> None:
    assert verify("NEED_INFO: какой пин и частота ШИМ?") == 2
    assert verify("```python\ndef f(x):\n    return x + 1\n```\n"
                  "```c\nint add(int a, int b) { return a + b; }\n```") == 0
    assert verify("```python\ndef f(:\n```") == 1
    assert verify("просто текст без кода") == 1
    print("verify_answer selftest OK: NEED_*=2, рабочий код=0, битый=1")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as f:
            sys.exit(verify(f.read()))
    else:
        sys.exit(verify(sys.stdin.read()))
