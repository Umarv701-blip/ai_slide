from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

EXTRAS_ITEMS: tuple[tuple[str, str], ...] = (
    ("video_script", "🎬 Video skript"),
    ("defense_speech", "🎤 Himoya nutqi"),
    ("qa", "❓ Q&A"),
    ("glossary", "📖 Glossariy"),
    ("case_study", "💼 Case study"),
    ("uzbekistan_analysis", "🇺🇿 O'zbekiston tahlili"),
    ("innovations", "💡 Innovatsion g'oyalar"),
    ("startup_analysis", "🚀 Startup tahlili"),
    ("social_post", "📱 Ijtimoiy tarmoq"),
    ("one_minute_summary", "⏱ 1 daqiqalik mazmun"),
    ("quick_note", "📝 Tezkor eslatma"),
    ("risks", "⚠️ Risklar"),
    ("rating", "⭐ Baho"),
    ("ten_of_ten", "🔟 10/10 takliflari"),
)

QA_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("barchasi", "Barchasi"),
    ("tanlov", "Tanlov"),
    ("metodologiya", "Metodologiya"),
    ("manba", "Manba"),
    ("tahlil", "Tahlil"),
    ("xulosa", "Xulosa"),
    ("amaliy", "Amaliy"),
    ("tanqidiy", "Tanqidiy"),
)


def extras_menu_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for key, label in EXTRAS_ITEMS:
        pair.append(InlineKeyboardButton(text=label, callback_data=f"extras:{key}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def video_duration_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="60 soniya", callback_data="extras:vid_dur:60"),
                InlineKeyboardButton(text="75 soniya", callback_data="extras:vid_dur:75"),
                InlineKeyboardButton(text="90 soniya", callback_data="extras:vid_dur:90"),
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def video_script_docx_keyboard(duration: int = 60) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📄 .docx jadval yuklash",
                    callback_data=f"extras:vid_docx:{int(duration)}",
                )
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def defense_speech_docx_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📄 Himoya nutqini .docx yuklash",
                    callback_data="extras:speech_docx",
                )
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def qa_pagination_keyboard(
    current_page: int,
    total_pages: int,
    active_category: str = "barchasi",
) -> InlineKeyboardMarkup:
    cat_safe = (active_category or "barchasi").lower()
    rows: list[list[InlineKeyboardButton]] = []

    cat_row_1: list[InlineKeyboardButton] = []
    cat_row_2: list[InlineKeyboardButton] = []
    for idx, (c_key, c_label) in enumerate(QA_CATEGORIES):
        prefix = "✅ " if c_key == cat_safe else ""
        btn = InlineKeyboardButton(
            text=f"{prefix}{c_label}",
            callback_data=f"extras:qa_cat:{c_key}:0",
        )
        if idx < 4:
            cat_row_1.append(btn)
        else:
            cat_row_2.append(btn)
    rows.append(cat_row_1)
    rows.append(cat_row_2)

    nav_row: list[InlineKeyboardButton] = []
    if current_page > 0:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️ Oldingi 5 ta",
                callback_data=f"extras:qa_page:{cat_safe}:{current_page - 1}",
            )
        )
    if current_page + 1 < total_pages:
        nav_row.append(
            InlineKeyboardButton(
                text="Keyingi 5 ta ➡️",
                callback_data=f"extras:qa_page:{cat_safe}:{current_page + 1}",
            )
        )
    if nav_row:
        rows.append(nav_row)

    rows.append(
        [
            InlineKeyboardButton(
                text="📄 Barcha 15 Q&A (.docx)",
                callback_data="extras:qa_docx",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def glossary_docx_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📄 Glossariy jadvali (.docx)",
                    callback_data="extras:glossary_docx",
                )
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def case_study_docx_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📄 Case study (.docx)",
                    callback_data="extras:case_study_docx",
                )
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def uzbekistan_analysis_docx_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📄 O'zbekiston tahlili (.docx)",
                    callback_data="extras:uz_analysis_docx",
                )
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def ideas_pagination_keyboard(current_page: int, total_pages: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    nav_row: list[InlineKeyboardButton] = []
    if current_page > 0:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️ Oldingi 5 ta",
                callback_data=f"extras:ideas_page:{current_page - 1}",
            )
        )
    if current_page + 1 < total_pages:
        nav_row.append(
            InlineKeyboardButton(
                text="Keyingi 5 ta ➡️",
                callback_data=f"extras:ideas_page:{current_page + 1}",
            )
        )
    if nav_row:
        rows.append(nav_row)

    rows.append(
        [
            InlineKeyboardButton(
                text="📄 Barcha 10 g'oya (.docx)",
                callback_data="extras:ideas_docx",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def startup_budget_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Kichik byudjet", callback_data="extras:startup_b:kichik"),
                InlineKeyboardButton(text="O'rta byudjet", callback_data="extras:startup_b:orta"),
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def startup_idea_mode_keyboard(budget: str = "orta") -> InlineKeyboardMarkup:
    b_safe = "kichik" if str(budget).lower() == "kichik" else "orta"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💡 Mavzu asosida g'oya",
                    callback_data=f"extras:startup_idea:{b_safe}",
                )
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def startup_docx_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📄 Startup tahlili (.docx)",
                    callback_data="extras:startup_docx",
                )
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def social_tone_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Rasmiy", callback_data="extras:social_t:rasmiy"),
                InlineKeyboardButton(text="Samimiy", callback_data="extras:social_t:samimiy"),
                InlineKeyboardButton(text="Ilhomlantiruvchi", callback_data="extras:social_t:ilhomlantiruvchi"),
            ],
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ],
        ]
    )


def social_back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⬅️ Qo'shimcha materiallar", callback_data="extras:back_menu"),
            ]
        ]
    )

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

ALL_MENU_BUTTONS: tuple[str, ...] = (
    "Qo'shimcha materiallar",
    "Referat",
    "Mustaqil ish",
    "Kurs ishi",
    "Tezis",
    "Maqola",
    "Esse",
)

BTN_BALANCE = "💰 Balans"
BTN_HELP = "ℹ️ Yordam"
BTN_NEW_SLIDES = "📊 Yangi taqdimot"
BTN_EXTRAS = "Qo'shimcha materiallar"

def balance_keyboard() -> ReplyKeyboardMarkup:
    return main_menu_keyboard()

def back_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⬅️ Orqaga")]],
        resize_keyboard=True,
    )

BTN_FREE_GET = "🎁 Bepul olish"

BTN_MY_FILES = "📁 Mening fayllarim"

BTN_SETTINGS = "⚙️ Sozlamalar"

BTN_SLIDE = "📊 Slayd yaratish"

BTN_SUB_BALANCE = "💳 Balansni to'ldirish"

COMING_SOON_BUTTONS: tuple[str, ...] = ()

BTN_SLIDE = "🆕 Taqdimot (Slayd)"
BTN_3D_SLIDE = "🧊 3D taqdimot"
BTN_ANIM_OUTRO = "🎬 Animatsiyali yakun"
BTN_PRO_SLIDE = "🖼️ Professional slayd"
BTN_VIDEO_LESSON = "🎬 Video dars"

BTN_MUSTAQIL = "📄 Mustaqil Ish Yaratish"
BTN_REFERAT = "📚 Referat Yaratish"
BTN_KURS_ISHI = "📘 Kurs ishi yaratish"
BTN_DIPLOM_ISHI = "📗 Diplom ishi yaratish"
BTN_MAQOLA = "✅ Maqola yaratish"
BTN_TEZIS = "🎓 Tezis yaratish"
BTN_INSHO = "📝 Insho/Essey yaratish"

BTN_QUIZ = "📝 Quiz/Test yaratish"
BTN_CROSSWORD = "🧩 Krosword yaratish"
BTN_INFOGRAPHIC = "📊 Infografika yaratish"
BTN_TEACHERS = "👩‍🏫 O'qituvchilar uchun"
BTN_OTHER_TOOLS = "🧰 Boshqa vositalar"

BTN_MY_FILES = "📁 Mening fayllarim"
BTN_BALANCE = "💰 Balans"
BTN_FREE_GET = "🆓 Bepul olish"
BTN_SETTINGS = "⚙️ Sozlamalar"

BTN_NEW_SLIDES = BTN_SLIDE
BTN_EXTRAS = BTN_OTHER_TOOLS
BTN_SUB_BALANCE = BTN_BALANCE
BTN_HELP = BTN_SETTINGS

DOC_BUTTON_TO_TYPE = {
    BTN_MUSTAQIL: "mustaqil_ish",
    "Mustaqil ish": "mustaqil_ish",
    BTN_REFERAT: "referat",
    "Referat": "referat",
    BTN_KURS_ISHI: "kurs_ishi",
    "Kurs ishi": "kurs_ishi",
    BTN_DIPLOM_ISHI: "diplom_ishi",
    "Diplom ishi": "diplom_ishi",
    BTN_MAQOLA: "maqola",
    "Maqola": "maqola",
    BTN_TEZIS: "tezis",
    "Tezis": "tezis",
    BTN_INSHO: "insho",
    "Insho/Essay": "insho",
    "Esse": "insho",
}

ALL_MENU_BUTTONS: tuple[str, ...] = (
    BTN_3D_SLIDE,
    BTN_ANIM_OUTRO,
    BTN_PRO_SLIDE,
    BTN_VIDEO_LESSON,
    BTN_MUSTAQIL,
    BTN_REFERAT,
    BTN_KURS_ISHI,
    BTN_DIPLOM_ISHI,
    BTN_MAQOLA,
    BTN_TEZIS,
    BTN_QUIZ,
    BTN_CROSSWORD,
    BTN_INFOGRAPHIC,
    BTN_INSHO,
    BTN_TEACHERS,
    BTN_OTHER_TOOLS,
    BTN_MY_FILES,
    BTN_BALANCE,
    BTN_FREE_GET,
    BTN_SETTINGS,
    *tuple(DOC_BUTTON_TO_TYPE.keys()),
)



def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_SLIDE), KeyboardButton(text=BTN_3D_SLIDE)],
            [KeyboardButton(text=BTN_ANIM_OUTRO)],
            [KeyboardButton(text=BTN_PRO_SLIDE), KeyboardButton(text=BTN_VIDEO_LESSON)],
            [KeyboardButton(text=BTN_MUSTAQIL), KeyboardButton(text=BTN_REFERAT)],
            [KeyboardButton(text=BTN_KURS_ISHI), KeyboardButton(text=BTN_DIPLOM_ISHI)],
            [KeyboardButton(text=BTN_MAQOLA), KeyboardButton(text=BTN_TEZIS)],
            [KeyboardButton(text=BTN_QUIZ), KeyboardButton(text=BTN_CROSSWORD)],
            [KeyboardButton(text=BTN_INFOGRAPHIC), KeyboardButton(text=BTN_INSHO)],
            [KeyboardButton(text=BTN_TEACHERS), KeyboardButton(text=BTN_OTHER_TOOLS)],
            [KeyboardButton(text=BTN_MY_FILES), KeyboardButton(text=BTN_BALANCE)],
            [KeyboardButton(text=BTN_FREE_GET)],
            [KeyboardButton(text=BTN_SETTINGS)],
        ],
        resize_keyboard=True,
    )


def slide_count_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📑 5 slayd", callback_data="sc:5"),
                InlineKeyboardButton(text="📑 7 slayd", callback_data="sc:7"),
                InlineKeyboardButton(text="📑 10 slayd", callback_data="sc:10"),
            ],
            [
                InlineKeyboardButton(text="📊 12 slayd", callback_data="sc:12"),
                InlineKeyboardButton(text="📊 15 slayd", callback_data="sc:15"),
            ],
            [
                InlineKeyboardButton(text="❌ Bekor qilish", callback_data="sc:cancel"),
            ],
        ]
    )


def design_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💼 Biznes & Moliya", callback_data="design:finance"),
                InlineKeyboardButton(text="✨ Zamonaviy Minimal", callback_data="design:minimal"),
            ],
            [
                InlineKeyboardButton(text="🎓 Akademik & Ilmiy", callback_data="design:academic"),
                InlineKeyboardButton(text="🌊 To'q Ko'k Premium", callback_data="design:navy"),
            ],
            [
                InlineKeyboardButton(text="🌿 Yashil & Tabiiy", callback_data="design:emerald"),
                InlineKeyboardButton(text="🚀 Kreativ & Dinamik", callback_data="design:creative"),
            ],
            [
                InlineKeyboardButton(text="⬅️ Slayd soniga qaytish", callback_data="design:back_sc"),
                InlineKeyboardButton(text="❌ Bekor qilish", callback_data="design:cancel"),
            ],
        ]
    )
