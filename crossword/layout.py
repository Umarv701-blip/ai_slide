# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\crossword\layout.py
from __future__ import annotations

import random
from typing import Any


class CrosswordLayoutError(Exception):
    """Krossvord panjarasini qurishda xatolik."""


def _normalize_entries(words_data: list[dict[str, Any]]) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in words_data or []:
        if not isinstance(item, dict):
            continue
        word = str(item.get("javob") or "").strip().upper()
        if not word or not word.isalpha() or not word.isascii():
            continue
        if word in seen:
            continue
        seen.add(word)
        savol = " ".join(str(item.get("savol") or "Ta'rif").strip().split())
        normalized.append({"javob": word, "savol": savol})
    return normalized


def _can_place(
    grid: dict[tuple[int, int], str],
    word: str,
    row: int,
    col: int,
    direction: str,
) -> tuple[bool, int]:
    """
    So'zni (row, col) dan boshlab 'H' (gorizontal) yoki 'V' (vertikal) yo'nalishda
    joylashtirish mumkinligini tekshiradi. Qaytaradi: (mumkinmi, kesishishlar_soni).
    """
    dr, dc = (0, 1) if direction == "H" else (1, 0)
    perp_dr, perp_dc = (1, 0) if direction == "H" else (0, 1)
    n = len(word)

    # So'z boshidan oldingi va oxiridan keyingi katak bo'sh bo'lishi kerak
    before_pos = (row - dr, col - dc)
    after_pos = (row + dr * n, col + dc * n)
    if before_pos in grid or after_pos in grid:
        return False, 0

    crossings = 0
    for i, ch in enumerate(word):
        r = row + dr * i
        c = col + dc * i
        existing = grid.get((r, c))

        if existing is not None:
            # Mavjud harf faqat aynan bir xil bo'lsa kesishishga ruxsat
            if existing != ch:
                return False, 0
            # Yonma-yon parallel so'zlarning harflari bir-biriga yopishmasligi uchun
            # kesishgan katakning perpendikulyar qo'shnilari tekshiriladi
            p1 = (r + perp_dr, c + perp_dc)
            p2 = (r - perp_dr, c - perp_dc)
            if p1 in grid or p2 in grid:
                return False, 0
            crossings += 1
        else:
            # Bo'sh katakka qo'yilayotgan harfning perpendikulyar qo'shnilari bo'sh bo'lishi shart,
            # aks holda kesishmasdan yonma-yon yopishib qoladi
            p1 = (r + perp_dr, c + perp_dc)
            p2 = (r - perp_dr, c - perp_dc)
            if p1 in grid or p2 in grid:
                return False, 0

    return True, crossings


def _place_word(
    grid: dict[tuple[int, int], str],
    word: str,
    row: int,
    col: int,
    direction: str,
) -> None:
    dr, dc = (0, 1) if direction == "H" else (1, 0)
    for i, ch in enumerate(word):
        grid[(row + dr * i, col + dc * i)] = ch


def _grid_dimensions(grid: dict[tuple[int, int], str]) -> tuple[int, int]:
    if not grid:
        return 0, 0
    rows = [pos[0] for pos in grid]
    cols = [pos[1] for pos in grid]
    return (max(rows) - min(rows) + 1), (max(cols) - min(cols) + 1)


def _run_single_attempt(ordered_words: list[dict[str, str]]) -> tuple[dict[tuple[int, int], str], list[dict[str, Any]], list[dict[str, str]]]:
    if not ordered_words:
        return {}, [], []

    grid: dict[tuple[int, int], str] = {}
    placed_entries: list[dict[str, Any]] = []
    unplaced_entries: list[dict[str, str]] = []

    first = ordered_words[0]
    first_word = first["javob"]
    start_col = -(len(first_word) // 2)
    _place_word(grid, first_word, 0, start_col, "H")
    placed_entries.append(
        {
            "javob": first_word,
            "savol": first["savol"],
            "yonalish": "H",
            "row": 0,
            "col": start_col,
            "uzunlik": len(first_word),
        }
    )

    queue: list[tuple[dict[str, str], int]] = [
        (item, 0) for item in ordered_words[1:]
    ]

    while queue:
        entry, retries_for_item = queue.pop(0)
        word = entry["javob"]
        best_candidate: tuple[int, int, str, int] | None = None  # (crossings, -area_penalty, dir, r, c) -> handled below
        best_score: tuple[int, int] | None = None
        best_coords: tuple[int, int, str] | None = None

        # Mavjud harflar bilan kesishish nuqtalarini izlash
        grid_snapshot = list(grid.items())
        for (gr, gc), gch in grid_snapshot:
            for idx_ch, wch in enumerate(word):
                if wch != gch:
                    continue
                for placed_item in placed_entries:
                    # Kesishish qarama-qarshi yo'nalishda bo'lsin
                    p_dir = placed_item["yonalish"]
                    cand_dir = "V" if p_dir == "H" else "H"
                    r0 = gr if cand_dir == "H" else gr - idx_ch
                    c0 = gc - idx_ch if cand_dir == "H" else gc

                    ok, crossings = _can_place(grid, word, r0, c0, cand_dir)
                    if ok and crossings > 0:
                        test_grid = dict(grid)
                        _place_word(test_grid, word, r0, c0, cand_dir)
                        h, w = _grid_dimensions(test_grid)
                        score = (crossings, -(h * w))
                        if best_score is None or score > best_score:
                            best_score = score
                            best_coords = (r0, c0, cand_dir)

        if best_coords is not None:
            r_sel, c_sel, dir_sel = best_coords
            _place_word(grid, word, r_sel, c_sel, dir_sel)
            placed_entries.append(
                {
                    "javob": word,
                    "savol": entry["savol"],
                    "yonalish": dir_sel,
                    "row": r_sel,
                    "col": c_sel,
                    "uzunlik": len(word),
                }
            )
        else:
            if retries_for_item < 2:
                queue.append((entry, retries_for_item + 1))
            else:
                unplaced_entries.append(entry)

    return grid, placed_entries, unplaced_entries


def build_crossword_layout(
    words_data: list[dict[str, Any]],
    max_shuffle_attempts: int = 200,
    min_placement_ratio: float = 0.80,
) -> dict[str, Any]:
    """
    So'zlar ro'yxatidan krossvord panjarasini quradi.
    - Uzunligi bo'yicha kamayish tartibida boshlaydi
    - Birinchi so'z markazda gorizontal joylashadi
    - Keyingi so'zlar kesishuvchi harflar orqali qarama-qarshi yo'nalishda joylashadi
    - Joylashmagan so'z navbat oxiriga o'tadi; barcha urinishlar muvaffaqiyatsiz bo'lsa
      tartibni shuffle qilib 200 martagacha qayta urinadi
    - Eng ko'p so'z joylashgan va eng kichik o'lchamli variantni tanlaydi
    """
    normalized = _normalize_entries(words_data)
    if not normalized:
        raise CrosswordLayoutError("Krossvord uchun yaroqli so'zlar topilmadi.")

    sorted_base = sorted(normalized, key=lambda x: (-len(x["javob"]), x["javob"]))

    best_grid, best_placed, best_unplaced = _run_single_attempt(sorted_base)
    best_h, best_w = _grid_dimensions(best_grid)

    def _is_better(
        p_list: list[dict[str, Any]],
        g_map: dict[tuple[int, int], str],
    ) -> bool:
        h_new, w_new = _grid_dimensions(g_map)
        if len(p_list) != len(best_placed):
            return len(p_list) > len(best_placed)
        return (h_new * w_new) < (best_h * best_w)

    rng = random.Random(42)
    for _ in range(max_shuffle_attempts):
        if len(best_placed) == len(sorted_base):
            break
        shuffled = list(sorted_base[1:])
        rng.shuffle(shuffled)
        cand_order = [sorted_base[0]] + shuffled
        g_cand, p_cand, u_cand = _run_single_attempt(cand_order)
        if _is_better(p_cand, g_cand):
            best_grid, best_placed, best_unplaced = g_cand, p_cand, u_cand
            best_h, best_w = _grid_dimensions(best_grid)

    total_count = len(sorted_base)
    placed_ratio = len(best_placed) / total_count if total_count else 0.0
    if placed_ratio < min_placement_ratio:
        raise CrosswordLayoutError(
            f"So'zlarning faqat {len(best_placed)}/{total_count} ({placed_ratio:.0%}) qismi joylashdi; "
            f"kamida {min_placement_ratio:.0%} joylashishi talab etiladi."
        )

    # Koordinatalarni 0-indeksli panjaraga ko'chirish
    min_r = min(r for r, _ in best_grid)
    min_c = min(c for _, c in best_grid)
    rows_count, cols_count = _grid_dimensions(best_grid)

    shifted_grid: dict[tuple[int, int], str] = {
        (r - min_r, c - min_c): ch for (r, c), ch in best_grid.items()
    }

    adjusted_placed: list[dict[str, Any]] = []
    for item in best_placed:
        adjusted_placed.append(
            {
                **item,
                "row": item["row"] - min_r,
                "col": item["col"] - min_c,
            }
        )

    # Raqamlash: yuqoridan pastga, chapdan o'ngga tartibda boshlanish kataklariga raqam berish
    adjusted_placed.sort(key=lambda x: (x["row"], x["col"], 0 if x["yonalish"] == "H" else 1))
    start_cell_to_num: dict[tuple[int, int], int] = {}
    next_num = 1
    for item in adjusted_placed:
        cell = (item["row"], item["col"])
        if cell not in start_cell_to_num:
            start_cell_to_num[cell] = next_num
            next_num += 1
        item["raqam"] = start_cell_to_num[cell]

    gorizontal_list = [
        {
            "raqam": item["raqam"],
            "javob": item["javob"],
            "savol": item["savol"],
            "row": item["row"],
            "col": item["col"],
            "uzunlik": item["uzunlik"],
        }
        for item in adjusted_placed
        if item["yonalish"] == "H"
    ]
    vertikal_list = [
        {
            "raqam": item["raqam"],
            "javob": item["javob"],
            "savol": item["savol"],
            "row": item["row"],
            "col": item["col"],
            "uzunlik": item["uzunlik"],
        }
        for item in adjusted_placed
        if item["yonalish"] == "V"
    ]

    gorizontal_list.sort(key=lambda x: (x["raqam"], x["row"], x["col"]))
    vertikal_list.sort(key=lambda x: (x["raqam"], x["row"], x["col"]))

    numbers_map: dict[tuple[int, int], int] = {
        cell: num for cell, num in start_cell_to_num.items()
    }

    return {
        "qatorlar": rows_count,
        "ustunlar": cols_count,
        "kataklar": shifted_grid,
        "raqamlar": numbers_map,
        "joylashgan": adjusted_placed,
        "joylashmadi": [u["javob"] for u in best_unplaced],
        "savollar": {
            "Gorizontal": gorizontal_list,
            "Vertikal": vertikal_list,
        },
    }
