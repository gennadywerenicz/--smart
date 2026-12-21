"""Самый простой RAG без векторов и базы: поиск по словам в своих .md.

Для маленькой базы (десятки файлов) этого хватает и это прозрачно:
видно, какой кусок и из какого файла попал в контекст. Режем по
заголовкам, а не по словам: код и таблицы не рвутся посредине.
Сотни файлов и ключи-синонимы — это уже key_db.py (FTS5).

Проверка:  python3 simple_rag.py --selftest
Использование: python3 simple_rag.py 'doc/*.md' 'dead time TIM1'
"""
import glob
import os
import re
import sys
import tempfile


def load_chunks(pattern: str = "doc/*.md", max_chars: int = 1500):
    chunks = []
    for path in sorted(glob.glob(pattern)):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        parts = re.split(r"\n(?=#{1,3} )", text)
        for part in parts:
            part = part.strip()
            if part:
                chunks.append({"source": path, "text": part[:max_chars]})
    return chunks


def search(chunks, query: str, limit: int = 3):
    words = set(re.findall(r"[a-z0-9а-я]+", query.lower()))
    scored = []
    for chunk in chunks:
        text_words = set(re.findall(r"[a-z0-9а-я]+", chunk["text"].lower()))
        score = len(words & text_words)
        if score:
            scored.append((score, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:limit]]


def selftest() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "tim.md"), "w", encoding="utf-8") as f:
            f.write("# TIM1\n\n## Dead time\n\nBDTR DTG задаёт dead time "
                    "между верхним и нижним ключом.\n\n## Break\n\n"
                    "Break от компаратора останавливает ШИМ.\n")
        with open(os.path.join(tmp, "adc.md"), "w", encoding="utf-8") as f:
            f.write("# ADC\n\nDMA circular для непрерывного потока замеров.\n")
        chunks = load_chunks(os.path.join(tmp, "*.md"))
        assert len(chunks) == 4, chunks  # заголовки: TIM1, Dead time, Break, ADC
        hits = search(chunks, "dead time TIM1")
        assert hits and "DTG" in hits[0]["text"], hits
        assert search(chunks, "квантовая хромодинамика") == []
    print("simple_rag selftest OK: чанки по заголовкам, поиск по словам")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        pattern = sys.argv[1] if len(sys.argv) > 1 else "doc/*.md"
        query = sys.argv[2] if len(sys.argv) > 2 else "dead time TIM1"
        for hit in search(load_chunks(pattern), query):
            print(hit["source"], hit["text"][:200], "\n---")
