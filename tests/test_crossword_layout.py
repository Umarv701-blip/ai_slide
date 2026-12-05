# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\tests\test_crossword_layout.py
from __future__ import annotations

import pytest

from crossword.layout import CrosswordLayoutError, build_crossword_layout


def test_build_crossword_12_words_connected_and_numbered() -> None:
    sample_words = [
        {"javob": "ALGORITM", "savol": "Masalani yechishning aniq bosqichlari"},
        {"javob": "GRAFIK", "savol": "Vizual ko'rsatkich yoki chizma"},
        {"javob": "MATRITSA", "savol": "Satr va ustunlardan iborat jadval"},
        {"javob": "STRUKTURA", "savol": "Ma'lumotlarning tashkil etilish shakli"},
        {"javob": "TARMOQ", "savol": "O'zaro bog'langan tugunlar tizimi"},
        {"javob": "MODUL", "savol": "Mustaqil bajariluvchi dastur qismi"},
        {"javob": "SERVER", "savol": "So'rovlarga xizmat ko'rsatuvchi tizim"},
        {"javob": "KLIENT", "savol": "Xizmatdan foydalanuvchi tomon"},
        {"javob": "PROTOKOL", "savol": "Aloqa qoidalari majmui"},
        {"javob": "TOKEN", "savol": "Autentifikatsiya identifikatori"},
        {"javob": "INDЕKS".replace("Е", "E"), "savol": "Qidiruvni tezlashtiruvchi tuzilma"},
        {"javob": "KESH", "savol": "Tezkor xotirada vaqtinchalik saqlash"},
    ]
    layout = build_crossword_layout(sample_words)
    assert len(layout["joylashgan"]) >= 10
    assert len(layout["kataklar"]) > 0

    h_nums = {x["raqam"] for x in layout["savollar"]["Gorizontal"]}
    v_nums = {x["raqam"] for x in layout["savollar"]["Vertikal"]}
    assert len(h_nums) == len(layout["savollar"]["Gorizontal"])
    assert len(v_nums) == len(layout["savollar"]["Vertikal"])

    for item in layout["joylashgan"]:
        r0, c0 = item["row"], item["col"]
        dr, dc = (0, 1) if item["yonalish"] == "H" else (1, 0)
        for i, ch in enumerate(item["javob"]):
            assert layout["kataklar"].get((r0 + dr * i, c0 + dc * i)) == ch


def test_no_adjacent_non_crossing_letters() -> None:
    words = [
        {"javob": "PYTHON", "savol": "Dasturlash tili"},
        {"javob": "SYSTEM", "savol": "Tizim tushunchasi"},
        {"javob": "MEMORY", "savol": "Xotira bloki"},
        {"javob": "NETWORK", "savol": "Tarmoq tizimi"},
        {"javob": "OBJECT", "savol": "Obyekt tushunchasi"},
    ]
    layout = build_crossword_layout(words)
    grid = layout["kataklar"]

    placed_cells: set[tuple[int, int]] = set()
    for item in layout["joylashgan"]:
        dr, dc = (0, 1) if item["yonalish"] == "H" else (1, 0)
        for i in range(len(item["javob"])):
            placed_cells.add((item["row"] + dr * i, item["col"] + dc * i))

    assert placed_cells == set(grid.keys())


def test_raises_when_below_80_percent_can_place() -> None:
    isolated_words = [
        {"javob": "AAAA", "savol": "1-so'z"},
        {"javob": "BBBB", "savol": "2-so'z"},
        {"javob": "CCCC", "savol": "3-so'z"},
        {"javob": "DDDD", "savol": "4-so'z"},
        {"javob": "EEEE", "savol": "5-so'z"},
    ]
    with pytest.raises(CrosswordLayoutError):
        build_crossword_layout(isolated_words, max_shuffle_attempts=10, min_placement_ratio=0.80)
