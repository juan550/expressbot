from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def pm_parser_kb(db, p_id):
    row = db.cursor.execute(
        "SELECT parse_model, parse_bg, parse_pattern FROM folders WHERE id=?",
        (p_id,),
    ).fetchone()
    model = row[0] if row and row[0] else "Не вибрано"
    bg = row[1] if row and row[1] else "Будь-який"
    pattern = row[2] if row and row[2] else "Будь-який"

    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"💎 Модель: {model}", callback_data=f"parse_set:model:{p_id}")],
            [
                InlineKeyboardButton(f"🎨 Фон: {bg}", callback_data=f"parse_set:bg:{p_id}"),
                InlineKeyboardButton(f"✨ Узор: {pattern}", callback_data=f"parse_set:pattern:{p_id}"),
            ],
            [InlineKeyboardButton("🗑 Скинути фільтри", callback_data=f"parse_reset:{p_id}")],
            [InlineKeyboardButton("🔍 ПОЧАТИ ПАРСИНГ", callback_data=f"parse_start:{p_id}")],
            [InlineKeyboardButton("🔙 Назад", callback_data=f"proj:menu:{p_id}")],
        ]
    )
