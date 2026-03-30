import asyncio
import random
import aiosqlite
import logging
from aiogram import Bot, Dispatcher, types, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest

# ================= CONFIG =================
TOKEN = "8712313430:AAH2piHnnVm6z_uKR7sr1ygStQlt5E-748E"
OWNER_ID = 6370436328  # ВАШ TELEGRAM ID
DB_NAME = "moscow_night_v11.db"


# ================= STATES =================
class OrderStates(StatesGroup):
    choosing_cat = State()
    choosing_service = State()
    choosing_duration = State()
    waiting_payment = State()


class AdminStates(StatesGroup):
    add_cat = State()
    add_name = State()
    add_price = State()
    adding_admin_id = State()
    edit_select_field = State()
    edit_wait_name = State()
    edit_wait_price = State()
    edit_requisites = State()
    add_tarif_label = State()
    add_tarif_mult = State()


router = Router()


# ================= DATABASE =================
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            category TEXT, 
            name TEXT, 
            price INTEGER)""")

        await db.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            user_id INTEGER, 
            username TEXT,
            amount INTEGER, 
            status TEXT DEFAULT 'Pending')""")

        await db.execute("CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)")
        await db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        await db.execute(
            "CREATE TABLE IF NOT EXISTS tariffs (id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT, mult REAL)")

        # Начальные настройки реквизитов
        cursor = await db.execute("SELECT value FROM settings WHERE key = 'requisites'")
        if not await cursor.fetchone():
            await db.execute("INSERT INTO settings (key, value) VALUES (?, ?)",
                             ("requisites", "💳 `2204120137230120` (Юмани)\n👤 Получатель: Куратор Владислав"))

        # Начальные тарифы
        cursor = await db.execute("SELECT COUNT(*) FROM tariffs")
        if (await cursor.fetchone())[0] == 0:
            await db.executemany("INSERT INTO tariffs (label, mult) VALUES (?, ?)",
                                 [("1 час ⏱️", 1.0), ("2 часа ⏳", 1.8), ("На ночь 🌙", 4)])

        # Начальные услуги (если пусто)
        cursor = await db.execute("SELECT COUNT(*) FROM services")
        if (await cursor.fetchone())[0] == 0:
            await db.executemany("INSERT INTO services (category, name, price) VALUES (?, ?, ?)",
                                 [("Массаж 🥂", "Specialist Zlata", 5000),
                                  ("Массаж 🥂", "Specialist Kristina", 7500),
                                  ("Массаж 🥂", "Specialist Milana", 3500),
                                  ("Массаж 🥂", "Specialist Diana", 5500),
                                  ("Массаж 🥂", "Specialist Arina", 9000),
                                  ("VIP 👑", "В лимузине", 15000),
                                  ("VIP 👑", "В отеле", 10500),
                                  ("VIP 👑", "В апартаментах", 25000),
                                  ("Мероприятия ✨", "Standard Pass", 12500),
                                  ("Мероприятия ✨", "VIP Pass", 23500),
                                  ("Трансфер 🏎️", "Mercedes S-Class", 15000)])
        await db.commit()


# ================= HELPERS =================
async def is_admin(uid):
    if uid == OWNER_ID: return True
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT 1 FROM admins WHERE user_id = ?", (uid,))
        return await cursor.fetchone() is not None


async def get_reqs():
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT value FROM settings WHERE key = 'requisites'")
        res = await cursor.fetchone()
        return res[0] if res else "Не установлено"


# ================= CLIENT UI RENDERERS =================
async def ui_categories(event, state: FSMContext):
    await state.clear()
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT DISTINCT category FROM services")
        cats = await cursor.fetchall()

    builder = InlineKeyboardBuilder()
    for c in cats:
        builder.row(types.InlineKeyboardButton(text=c[0], callback_data=f"cat_{c[0]}"))

    text = "🌟 **MOSCOW NIGHT | ESCORT**\n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\nВыберите категорию услуг:"
    if isinstance(event, types.CallbackQuery):
        try:
            await event.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="Markdown")
        except TelegramBadRequest:
            pass
    else:
        await event.answer(text, reply_markup=builder.as_markup(), parse_mode="Markdown")
    await state.set_state(OrderStates.choosing_cat)


async def ui_services(callback: types.CallbackQuery, state: FSMContext, category: str):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT name, price FROM services WHERE category = ?", (category,))
        items = await cursor.fetchall()

    builder = InlineKeyboardBuilder()
    for n, p in items:
        builder.row(types.InlineKeyboardButton(text=f"{n} — {p}₽", callback_data=f"item_{n}_{p}"))
    builder.row(types.InlineKeyboardButton(text="⬅️ НАЗАД", callback_data="back_to_cats"))

    text = f"📍 **КАТЕГОРИЯ: {category}**\n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\nВыберите специалиста:"
    await callback.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="Markdown")
    await state.set_state(OrderStates.choosing_service)


# ================= USER HANDLERS =================
@router.message(Command("start"))
@router.message(F.text == "💎 Заказать")
async def cmd_start(msg: types.Message, state: FSMContext):
    kb = ReplyKeyboardBuilder()
    kb.row(types.KeyboardButton(text="💎 Заказать"), types.KeyboardButton(text="👤 Профиль"))
    if await is_admin(msg.from_user.id):
        kb.row(types.KeyboardButton(text="🛠 Админ-панель"))

    if msg.text == "/start":
        await msg.answer("✨ Добро пожаловать в Moscow Night Premium. \n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\n Мы предоставляем доступ к лучшим локациям столицы и премиальному времепровождению.", reply_markup=kb.as_markup(resize_keyboard=True))
    await ui_categories(msg, state)


@router.message(F.text == "👤 Профиль")
async def show_profile(msg: types.Message):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT COUNT(*), SUM(amount) FROM orders WHERE user_id = ? AND status = 'Paid'",
                                  (msg.from_user.id,))
        count, total = await cursor.fetchone()

    total = total or 0
    status = "👑 VIP GOLD" if total > 100000 else "🌟 ПРЕМИУМ" if count > 0 else "👣 ГОСТЬ"

    text = (f"👤 **ВАШ ПРОФИЛЬ**\n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\n🆔 ID: `{msg.from_user.id}`\n"
            f"🏆 Статус: `{status}`\n📊 Заказов: `{count}`\n💎 Оборот: `{total} ₽`")
    await msg.answer(text, parse_mode="Markdown")


@router.callback_query(F.data == "back_to_cats")
async def cb_back_cats(call: types.CallbackQuery, state: FSMContext):
    await ui_categories(call, state)
    await call.answer()


@router.callback_query(OrderStates.choosing_cat, F.data.startswith("cat_"))
async def cb_cat_selected(call: types.CallbackQuery, state: FSMContext):
    cat = call.data.split("_")[1]
    await state.update_data(current_cat=cat)
    await ui_services(call, state, cat)
    await call.answer()


@router.callback_query(F.data == "back_to_services")
async def cb_back_services(call: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cat = data.get("current_cat")
    if not cat:
        await ui_categories(call, state)
    else:
        await ui_services(call, state, cat)
    await call.answer()


@router.callback_query(OrderStates.choosing_service, F.data.startswith("item_"))
async def cb_item_selected(call: types.CallbackQuery, state: FSMContext):
    _, name, price = call.data.split("_")
    await state.update_data(selected_name=name, base_price=int(price))

    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT label, mult FROM tariffs")
        tariffs = await cursor.fetchall()

    builder = InlineKeyboardBuilder()
    for l, m in tariffs:
        total = int(int(price) * m)
        builder.row(types.InlineKeyboardButton(text=f"{l} — {total}₽", callback_data=f"p_{l}_{total}"))
    builder.row(types.InlineKeyboardButton(text="⬅️ НАЗАД", callback_data="back_to_services"))

    await call.message.edit_text(f"⏳ **ВЫБРАНО: {name}**\nВыберите длительность:", reply_markup=builder.as_markup())
    await state.set_state(OrderStates.choosing_duration)


@router.callback_query(OrderStates.choosing_duration, F.data.startswith("p_"))
async def cb_pay_step(call: types.CallbackQuery, state: FSMContext):
    _, label, total = call.data.split("_")
    data = await state.get_data()
    reqs = await get_reqs()
    order_id = random.randint(1000, 9999)
    await state.update_data(total=total, order_id=order_id)

    text = (f"🥂 **ВАШ ЧЕК #{order_id}**\n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\n"
            f"🛠 Услуга: `{data['selected_name']}`\n⏳ Время: `{label}`\n💰 Сумма: `{total} ₽`\n"
            f"⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\n💳 **РЕКВИЗИТЫ:**\n{reqs}\n\n⚠️ Пришлите скриншот чека.")
    await call.message.edit_text(text, parse_mode="Markdown")
    await state.set_state(OrderStates.waiting_payment)


@router.message(OrderStates.waiting_payment, F.photo)
async def handle_payment_photo(msg: types.Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT user_id FROM admins")
        admins = [r[0] for r in await cursor.fetchall()]
        await db.execute("INSERT INTO orders (user_id, username, amount) VALUES (?, ?, ?)",
                         (msg.from_user.id, msg.from_user.username, data['total']))
        await db.commit()

    admins.append(OWNER_ID)
    await msg.answer("✅ **Чек принят на модерацию.**\nОжидайте подтверждения.")

    kb = InlineKeyboardBuilder()
    kb.row(types.InlineKeyboardButton(text="✅ ПРИНЯТЬ", callback_data=f"admok_{msg.from_user.id}_{data['order_id']}"),
           types.InlineKeyboardButton(text="❌ ОТКЛОНИТЬ", callback_data=f"admno_{msg.from_user.id}_{data['order_id']}"))

    caption = f"🔔 **ЗАКАЗ #{data['order_id']}**\n💵 `{data['total']} ₽`\n👤 @{msg.from_user.username or 'NoUser'}"
    for a in set(admins):
        try:
            await bot.send_photo(a, msg.photo[-1].file_id, caption=caption, reply_markup=kb.as_markup())
        except:
            pass
    await state.clear()


# ================= ADMIN PANEL =================
async def ui_admin_main(event, state: FSMContext):
    await state.clear()
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="➕ УСЛУГА", callback_data="adm_add_start"),
                types.InlineKeyboardButton(text="✏️ ИЗМЕНИТЬ", callback_data="adm_edit_list"))

    uid = event.from_user.id
    if uid == OWNER_ID:
        builder.row(types.InlineKeyboardButton(text="👥 ПЕРСОНАЛ", callback_data="adm_staff"),
                    types.InlineKeyboardButton(text="💳 РЕКВИЗИТЫ", callback_data="adm_reqs"))
        builder.row(types.InlineKeyboardButton(text="📈 ТАРИФЫ", callback_data="adm_tariffs"))

    text = "🛠 **АДМИН-ПАНЕЛЬ**\n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\nВыберите раздел управления:"
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="Markdown")
    else:
        await event.answer(text, reply_markup=builder.as_markup(), parse_mode="Markdown")


@router.message(F.text == "🛠 Админ-панель")
async def admin_entry(msg: types.Message, state: FSMContext):
    if not await is_admin(msg.from_user.id): return
    await ui_admin_main(msg, state)


@router.callback_query(F.data == "back_admin")
async def cb_back_admin(call: types.CallbackQuery, state: FSMContext):
    await ui_admin_main(call, state)
    await call.answer()


# --- Управление услугами ---
@router.callback_query(F.data == "adm_add_start")
async def adm_add_1(call: types.CallbackQuery, state: FSMContext):
    await call.message.answer("Введите название КАТЕГОРИИ (напр. `Охрана 🛡️`):")
    await state.set_state(AdminStates.add_cat)


@router.message(AdminStates.add_cat)
async def adm_add_2(msg: types.Message, state: FSMContext):
    await state.update_data(ac_cat=msg.text)
    await msg.answer("Введите имя СПЕЦИАЛИСТА / название УСЛУГИ:")
    await state.set_state(AdminStates.add_name)


@router.message(AdminStates.add_name)
async def adm_add_3(msg: types.Message, state: FSMContext):
    await state.update_data(ac_name=msg.text)
    await msg.answer("Введите БАЗОВУЮ ЦЕНУ (только цифры):")
    await state.set_state(AdminStates.add_price)


@router.message(AdminStates.add_price)
async def adm_add_4(msg: types.Message, state: FSMContext):
    if not msg.text.isdigit(): return await msg.answer("❌ Только цифры!")
    data = await state.get_data()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT INTO services (category, name, price) VALUES (?, ?, ?)",
                         (data['ac_cat'], data['ac_name'], int(msg.text)))
        await db.commit()
    await msg.answer(f"✅ Успешно добавлено: {data['ac_name']}")
    await ui_admin_main(msg, state)


@router.callback_query(F.data == "adm_edit_list")
async def adm_edit_list(call: types.CallbackQuery):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT id, category, name, price FROM services")
        items = await cursor.fetchall()
    builder = InlineKeyboardBuilder()
    for i, c, n, p in items:
        builder.row(types.InlineKeyboardButton(text=f"{c[:5]}. | {n} | {p}₽", callback_data=f"editsrv_{i}"))
    builder.row(types.InlineKeyboardButton(text="⬅️ НАЗАД", callback_data="back_admin"))
    await call.message.edit_text("✏️ **РЕДАКТИРОВАНИЕ**\nВыберите позицию:", reply_markup=builder.as_markup())


@router.callback_query(F.data.startswith("editsrv_"))
async def adm_edit_item(call: types.CallbackQuery, state: FSMContext):
    sid = int(call.data.split("_")[1])
    await state.update_data(edit_id=sid)
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="📝 ИМЯ", callback_data="act_editname"),
                types.InlineKeyboardButton(text="💰 ЦЕНА", callback_data="act_editprice"))
    builder.row(types.InlineKeyboardButton(text="❌ УДАЛИТЬ", callback_data="act_editdel"))
    builder.row(types.InlineKeyboardButton(text="⬅️ НАЗАД", callback_data="adm_edit_list"))
    await call.message.edit_text("⚙️ **ДЕЙСТВИЕ:**", reply_markup=builder.as_markup())


@router.callback_query(F.data == "act_editdel")
async def adm_del_final(call: types.CallbackQuery, state: FSMContext):
    d = await state.get_data()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM services WHERE id = ?", (d['edit_id'],))
        await db.commit()
    await call.answer("Удалено")
    await adm_edit_list(call)


@router.callback_query(F.data == "act_editname")
async def adm_edit_name_s(call: types.CallbackQuery, state: FSMContext):
    await call.message.answer("Введите новое имя:")
    await state.set_state(AdminStates.edit_wait_name)


@router.message(AdminStates.edit_wait_name)
async def adm_edit_name_f(msg: types.Message, state: FSMContext):
    d = await state.get_data()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE services SET name = ? WHERE id = ?", (msg.text, d['edit_id']))
        await db.commit()
    await msg.answer("✅ Сохранено")
    await ui_admin_main(msg, state)


# --- Тарифы и Реквизиты (Owner Only) ---
@router.callback_query(F.data == "adm_reqs")
async def adm_reqs_s(call: types.CallbackQuery, state: FSMContext):
    if call.from_user.id != OWNER_ID: return
    await call.message.answer("Отправьте новый текст реквизитов (Markdown поддерживается):")
    await state.set_state(AdminStates.edit_requisites)


@router.message(AdminStates.edit_requisites)
async def adm_reqs_f(msg: types.Message, state: FSMContext):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE settings SET value = ? WHERE key = 'requisites'", (msg.text,))
        await db.commit()
    await msg.answer("✅ Реквизиты обновлены.")
    await ui_admin_main(msg, state)


@router.callback_query(F.data == "adm_tariffs")
async def adm_tariffs_list(call: types.CallbackQuery):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT id, label, mult FROM tariffs")
        ts = await cursor.fetchall()
    builder = InlineKeyboardBuilder()
    for i, l, m in ts:
        builder.row(types.InlineKeyboardButton(text=f"❌ {l} (x{m})", callback_data=f"deltar_{i}"))
    builder.row(types.InlineKeyboardButton(text="➕ ДОБАВИТЬ ТАРИФ", callback_data="addtar_s"))
    builder.row(types.InlineKeyboardButton(text="⬅️ НАЗАД", callback_data="back_admin"))
    await call.message.edit_text("📈 **УПРАВЛЕНИЕ КОЭФФИЦИЕНТАМИ**", reply_markup=builder.as_markup())


@router.callback_query(F.data == "addtar_s")
async def addtar_1(call: types.CallbackQuery, state: FSMContext):
    await call.message.answer("Введите название (напр. `3 часа ⚡️`):")
    await state.set_state(AdminStates.add_tarif_label)


@router.message(AdminStates.add_tarif_label)
async def addtar_2(msg: types.Message, state: FSMContext):
    await state.update_data(tl=msg.text)
    await msg.answer("Введите коэффициент (напр. `2.5`):")
    await state.set_state(AdminStates.add_tarif_mult)


@router.message(AdminStates.add_tarif_mult)
async def addtar_3(msg: types.Message, state: FSMContext):
    try:
        m = float(msg.text.replace(",", "."))
        d = await state.get_data()
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("INSERT INTO tariffs (label, mult) VALUES (?, ?)", (d['tl'], m))
            await db.commit()
        await msg.answer("✅ Тариф добавлен.")
    except:
        await msg.answer("❌ Ошибка ввода числа.")
    await ui_admin_main(msg, state)


# --- Персонал ---
@router.callback_query(F.data == "adm_staff")
async def adm_staff_list(call: types.CallbackQuery):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT user_id FROM admins")
        adms = await cursor.fetchall()
    builder = InlineKeyboardBuilder()
    for a in adms:
        builder.row(types.InlineKeyboardButton(text=f"❌ Удалить {a[0]}", callback_data=f"deladm_{a[0]}"))
    builder.row(types.InlineKeyboardButton(text="➕ ДОБАВИТЬ ID", callback_data="addadm_s"))
    builder.row(types.InlineKeyboardButton(text="⬅️ НАЗАД", callback_data="back_admin"))
    await call.message.edit_text("👥 **АДМИНИСТРАТОРЫ**", reply_markup=builder.as_markup())


@router.callback_query(F.data == "addadm_s")
async def addadm_1(call: types.CallbackQuery, state: FSMContext):
    await call.message.answer("Введите Telegram ID:")
    await state.set_state(AdminStates.adding_admin_id)


@router.message(AdminStates.adding_admin_id)
async def addadm_2(msg: types.Message, state: FSMContext):
    if msg.text.isdigit():
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (int(msg.text),))
            await db.commit()
        await msg.answer("✅ Добавлен")
    await ui_admin_main(msg, state)


# --- Финал: Подтверждение ---
@router.callback_query(F.data.startswith("admok_"))
async def adm_ok(call: types.CallbackQuery, bot: Bot):
    _, uid, oid = call.data.split("_")
    await bot.send_message(uid, f"✅ **Ваш заказ #{oid} подтвержден!**\nС вами скоро свяжутся.")
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE orders SET status = 'Paid' WHERE user_id = ? AND status = 'Pending'", (uid,))
        await db.commit()
    await call.message.edit_caption(caption=call.message.caption + f"\n\n✅ ОДОБРИЛ: {call.from_user.first_name}")


@router.callback_query(F.data.startswith("admno_"))
async def adm_no(call: types.CallbackQuery, bot: Bot):
    _, uid, oid = call.data.split("_")
    await bot.send_message(uid, f"❌ **Заказ #{oid} отклонен.**\nПроверьте данные или свяжитесь с поддержкой.")
    await call.message.edit_caption(caption=call.message.caption + f"\n\n❌ ОТКЛОНИЛ: {call.from_user.first_name}")


# ================= GLOBAL HANDLERS =================
@router.callback_query()
async def global_cb(call: types.CallbackQuery):
    try:
        await call.answer()
    except:
        pass


async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()
    bot = Bot(token=TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())