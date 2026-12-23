import asyncio
import csv
import logging
import os
import urllib.request
from aiohttp import web
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

API_TOKEN = os.environ.get("API_TOKEN", "8735041657:AAHILJgf72t9IzJswxlIUeJK2rsRbhsCNXs")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7927059374"))
ADMIN_USERNAME = "@Alaaa057"
SPREADSHEET_ID = os.environ.get("SPREADSHEET_ID", "1ZKVQTAMGb70ptWjj5eE9QsHg2Fyn-P2UeSiyUKi5Wdc")

USDT_TRC20_WALLET = "TAuVtaQATX9TNyNQjKQK11pFKsx6X2hGJx"
USDT_BEP20_WALLET = "0xd22ccb682b5a8f1dbf6152882673b0130620cb11"

logging.basicConfig(level=logging.INFO)
bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# القواميس الذاكرية للتفاعل السريع (تُحمّل من Balances عند بدء التشغيل)
user_balances = {}
user_purchases = {}
user_referrals = {}
user_history = {}
sold_emails_set = set()
used_txids = set()
blocked_users_set = set()


def fetch_sheet_csv(sheet_name: str):
    try:
        url = (
            f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}"
            f"/gviz/tq?tqx=out:csv&sheet={sheet_name}"
        )
        with urllib.request.urlopen(url, timeout=10) as web_page:
            lines = [line.decode("utf-8", errors="ignore") for line in web_page.readlines()]
        return list(csv.reader(lines))
    except Exception as e:
        logging.error(f"Error fetching sheet {sheet_name}: {e}")
        return []


def load_data_from_sheets():
    global user_balances
    rows = fetch_sheet_csv("Balances")
    for row in rows:
        if len(row) >= 2:
            try:
                u_id = int(row[0].strip())
                bal = float(row[1].strip())
                user_balances[u_id] = round(bal, 2)
            except ValueError:
                continue


def fetch_emails_from_sheet(col_index: int):
    rows = fetch_sheet_csv("Emails")
    emails_list = []
    for row in rows:
        if len(row) > col_index and row[col_index].strip():
            val = row[col_index].strip().strip('"')
            if "@" in val and val not in sold_emails_set:
                emails_list.append(val)
    return emails_list


load_data_from_sheets()


def get_user_balance(user_id: int) -> float:
    if user_id not in user_balances:
        user_balances[user_id] = 0.0
    return round(user_balances.get(user_id, 0.0), 2)


def update_user_balance(user_id: int, amount: float) -> float:
    current = get_user_balance(user_id)
    new_bal = round(current + amount, 2)
    user_balances[user_id] = new_bal
    return new_bal


def set_user_balance(user_id: int, new_balance: float) -> float:
    bal = round(new_balance, 2)
    user_balances[user_id] = bal
    return bal


class DepositState(StatesGroup):
    waiting_for_sham_proof = State()
    waiting_for_crypto_txid = State()


class BuyState(StatesGroup):
    waiting_for_quantity = State()


admin_action_target = {}


def get_stock(cat: str):
    if cat == "cat_old":
        return fetch_emails_from_sheet(0)
    if cat == "cat_new":
        return fetch_emails_from_sheet(1)
    if cat == "cat_medium":
        return fetch_emails_from_sheet(2)
    return []


def main_menu(user_id: int):
    bal = get_user_balance(user_id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📧 قائمة الإيميلات والمخزن", callback_data="list_emails")],
            [InlineKeyboardButton(text="💳 شحن الرصيد وطرق الدفع", callback_data="payment_methods")],
            [InlineKeyboardButton(text="👤 حسابي وسجلي الشامل", callback_data="my_profile")],
            [InlineKeyboardButton(text="🎁 نظام الإحالة والمكافآت", callback_data="referral_system")],
            [InlineKeyboardButton(text="🛠 الدعم الفني", callback_data="support_info")],
        ]
    )
    return kb, bal


@dp.message(Command("start"))
async def send_welcome(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if user_id in blocked_users_set:
        await message.answer("❌ عذراً، أنت محظور من استخدام هذا البوت.")
        return

    await state.clear()
    if user_id not in user_balances:
        user_balances[user_id] = 0.0

    args = message.text.split()
    if len(args) > 1:
        try:
            referrer_id = int(args[1])
            if referrer_id != user_id and user_id not in user_referrals.setdefault(referrer_id, []):
                user_referrals[referrer_id].append(user_id)
        except ValueError:
            pass

    kb, bal = main_menu(user_id)
    await message.answer(
        f"أهلاً بك في متجر الإيميلات الفوري! 📧✨\n\n"
        f"💰 **رصيدك الحالي:** `{bal:.2f}$`\n\n"
        f"اختر الخدمة من الأزرار أدناه:",
        parse_mode="Markdown",
        reply_markup=kb,
    )


@dp.message(Command("setbal"))
async def set_balance_cmd(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    args = message.text.split()
    if len(args) != 3:
        await message.answer("⚠️ الاستخدام الصحيح:\n`/setbal USER_ID AMOUNT`", parse_mode="Markdown")
        return
    try:
        target_id = int(args[1])
        new_bal = set_user_balance(target_id, float(args[2]))
        user_history.setdefault(target_id, []).append(f"🛠 تعديل إداري للرصيد إلى `{new_bal:.2f}$`")
        await message.answer(f"✅ تم ضبط رصيد `{target_id}` إلى `{new_bal:.2f}$` في الذاكرة.", parse_mode="Markdown")
    except ValueError:
        await message.answer("⚠️ تأكد من أن الـ ID رقم صحيح والمبلغ رقم صالح.")


@dp.message(Command("reload_sheets"))
async def reload_sheets_cmd(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    load_data_from_sheets()
    await message.answer(f"✅ تم تحديث الأرصدة من الشيت. عدد المستخدمين المحملين: `{len(user_balances)}`", parse_mode="Markdown")


@dp.message(Command("ban"))
async def ban_user(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    args = message.text.split()
    if len(args) > 1:
        try:
            b_id = int(args[1])
            blocked_users_set.add(b_id)
            await message.answer(f"🚫 تم حظر المستخدم ذو الأيدي: `{b_id}` بنجاح.", parse_mode="Markdown")
            try:
                await bot.send_message(chat_id=b_id, text="❌ تم حظرك من استخدام البوت.")
            except Exception:
                pass
        except ValueError:
            await message.answer("⚠️ يرجى كتابة ID صحيح بعد الأمر.")
    else:
        await message.answer("⚠️ الاستخدام الصحيح:\n`/ban [USER_ID]`", parse_mode="Markdown")


@dp.message(Command("unban"))
async def unban_user(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    args = message.text.split()
    if len(args) > 1:
        try:
            b_id = int(args[1])
            if b_id in blocked_users_set:
                blocked_users_set.remove(b_id)
                await message.answer(f"✅ تم إلغاء حظر المستخدم: `{b_id}`", parse_mode="Markdown")
            else:
                await message.answer("⚠️ هذا المستخدم ليس محظوراً أساساً.")
        except ValueError:
            await message.answer("⚠️ يرجى كتابة ID صحيح.")
    else:
        await message.answer("⚠️ الاستخدام الصحيح:\n`/unban [USER_ID]`", parse_mode="Markdown")


@dp.message(Command("bc"))
async def broadcast_message(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    text_to_send = message.text.replace("/bc", "", 1).strip()
    if not text_to_send:
        await message.answer("⚠️ يرجى كتابة النص بعد الأمر.")
        return
    all_users = list(user_balances.keys())
    for u_id in all_users:
        try:
            await bot.send_message(
                chat_id=u_id,
                text=f"📢 **إعلان من الإدارة:**\n\n{text_to_send}",
                parse_mode="Markdown",
            )
            await asyncio.sleep(0.05)
        except Exception:
            pass
    await message.answer("✅ تم الإرسال بنجاح.")


@dp.callback_query()
async def handle_callbacks(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    if user_id in blocked_users_set:
        await callback.answer("❌ أنت محظور من استخدام البوت.", show_alert=True)
        return

    data = callback.data

    if data == "list_emails":
        await state.clear()
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="1️⃣ إيميلات قديمة (0.6$)", callback_data="cat_old")],
                [InlineKeyboardButton(text="2️⃣ إيميلات جديدة (0.35$)", callback_data="cat_new")],
                [InlineKeyboardButton(text="3️⃣ إيميلات (7-30 يوم) (0.6$)", callback_data="cat_medium")],
                [InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")],
            ]
        )
        await callback.message.edit_text("📦 **اختر فئة الإيميلات المطلوبة:**", parse_mode="Markdown", reply_markup=kb)

    elif data in ["cat_old", "cat_new", "cat_medium"]:
        await state.clear()
        stock = get_stock(data)
        count = len(stock)

        if data == "cat_old":
            details = (
                f"📌 **إيميلات قديمة**\n"
                f"💵 **السعر لكل منتج:** `0.60$`\n"
                f"📊 **الكمية المتاحة:** `{count}`\n"
                f"🗓 **تاريخ الإنشاء:** من نصف سنة حتى 5 سنين\n"
                f"🛡 **الكفالة:** يومين من تاريخ الشراء\n"
                f"⚠️ **تنبيه:** يجب إدخالهم أول مرة بإنترنت سوري، وفي حال طلب الإيميل تحقق يرجى التواصل مع الدعم."
            )
        elif data == "cat_new":
            details = (
                f"📌 **إيميلات جديدة**\n"
                f"💵 **السعر لكل منتج:** `0.35$`\n"
                f"📊 **الكمية المتاحة:** `{count}`\n"
                f"🛡 **الكفالة:** 24 ساعة من تاريخ الشراء"
            )
        else:
            details = (
                f"📌 **إيميلات (7-30 يوم)**\n"
                f"💵 **السعر لكل منتج:** `0.60$`\n"
                f"📊 **الكمية المتاحة:** `{count}`\n"
                f"🗓 **تاريخ الإنشاء:** من (7 - 30 أيام)\n"
                f"🛡 **الكفالة:** يومين من تاريخ الشراء"
            )

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🛒 شراء إيميلات", callback_data=f"buy_req_{data}")],
                [InlineKeyboardButton(text="🔙 العودة", callback_data="list_emails")],
            ]
        )
        await callback.message.edit_text(
            f"{details}\n\nاضغط على **شراء إيميلات** لتحديد الكمية:",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data.startswith("buy_req_"):
        cat = data.replace("buy_req_", "", 1)
        stock = get_stock(cat)
        max_count = len(stock)

        if max_count == 0:
            await callback.answer("❌ عذراً، هذه الفئة نفدت من المخزن حالياً!", show_alert=True)
            return

        await state.update_data(selected_cat=cat)
        await state.set_state(BuyState.waiting_for_quantity)

        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 إلغاء", callback_data="list_emails")]])
        await callback.message.edit_text(
            f"📥 **يرجى إدخال الكمية المطلوبة:**\nاكتب رقماً من `1` إلى `{max_count}` (العدد المتوفر):",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data == "payment_methods":
        await state.clear()
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="1️⃣ شام كاش", callback_data="pay_sham")],
                [InlineKeyboardButton(text="2️⃣ USDT - شبكة TRC20", callback_data="pay_trc20")],
                [InlineKeyboardButton(text="3️⃣ USDT - شبكة BEP20", callback_data="pay_bep20")],
                [InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")],
            ]
        )
        await callback.message.edit_text(
            f"💳 **شحن الرصيد وطرق الدفع:**\n\n💰 **رصيدك الحالي:** `{get_user_balance(user_id):.2f}$`",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data == "my_profile":
        await state.clear()
        bal = get_user_balance(user_id)
        total_p = user_purchases.get(user_id, 0)
        history_list = user_history.get(user_id, ["لا توجد عمليات سابقة حتى الآن."])
        history_str = "\n".join(history_list[-5:])

        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")]])
        await callback.message.edit_text(
            f"👤 **ملفك الشخصي وسجلك:**\n\n"
            f"🆔 **معرفك (ID):** `{user_id}`\n"
            f"💰 **رصيدك الحالي:** `{bal:.2f}$`\n"
            f"🛒 **إجمالي الإيميلات المشتراة:** `{total_p}` إيميل\n\n"
            f"📜 **سجل آخر عملياتك وحسابك:**\n{history_str}",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data == "pay_sham":
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="✅ إرسال رقم العملية", callback_data="check_sham_payment")],
                [InlineKeyboardButton(text="🔙 العودة", callback_data="payment_methods")],
            ]
        )
        await callback.message.edit_text(
            "📌 **1️⃣ شام كاش**\n\n"
            "العنوان:\n`18a4c2941387daeaf0256639ffc705e8`\n\n"
            "💵 **سعر الصرف المعتمد:** يتم الاعتماد حصراً على سعر الصرف الرسمي المحدث وقت التحويل.\n\n"
            "⚠️ بعد التحويل اضغط على الزر أدناه وأرسل **رقم العملية** للمراجعة.",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data == "check_sham_payment":
        await state.set_state(DepositState.waiting_for_sham_proof)
        await callback.message.edit_text("📩 **يرجى إرسال رقم العملية لشام كاش:**", parse_mode="Markdown")

    elif data == "pay_trc20":
        await state.update_data(crypto_network="TRC20")
        await state.set_state(DepositState.waiting_for_crypto_txid)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 إلغاء", callback_data="payment_methods")]])
        await callback.message.edit_text(
            f"📌 **USDT - شبكة TRC20**\n\n"
            f"العنوان:\n`{USDT_TRC20_WALLET}`\n\n"
            f"🔗 بعد إتمام التحويل، أرسل **رقم العملية (TxID)** هنا ليتم إرساله للإدارة:",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data == "pay_bep20":
        await state.update_data(crypto_network="BEP20")
        await state.set_state(DepositState.waiting_for_crypto_txid)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 إلغاء", callback_data="payment_methods")]])
        await callback.message.edit_text(
            f"📌 **USDT - شبكة BEP20**\n\n"
            f"العنوان:\n`{USDT_BEP20_WALLET}`\n\n"
            f"🔗 بعد إتمام التحويل، أرسل **رقم العملية (TxID)** هنا ليتم إرساله للإدارة:",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data.startswith("adm_app_"):
        client_id = int(data.replace("adm_app_", "", 1))
        admin_action_target[ADMIN_ID] = client_id
        await callback.message.answer("✍️ **أرسل المبلغ بالدولار (مثلاً 0.3) لإضافته للزبون:**", parse_mode="Markdown")

    elif data.startswith("adm_rej_"):
        client_id = int(data.replace("adm_rej_", "", 1))
        try:
            await bot.send_message(chat_id=client_id, text="❌ **تم رفض طلب الشحن من قبل الإدارة.**", parse_mode="Markdown")
        except Exception:
            pass
        user_history.setdefault(client_id, []).append("❌ رفض الإدارة لطلب إيداع.")
        await callback.message.edit_text(f"{callback.message.text}\n\n❌ **تم رفض الطلب.**", parse_mode="Markdown")

    elif data == "referral_system":
        await state.clear()
        bot_info = await bot.get_me()
        referred_users = user_referrals.get(user_id, [])
        completed_refs = sum(1 for ref_id in referred_users if user_purchases.get(ref_id, 0) > 0)
        ref_link = f"https://t.me/{bot_info.username}?start={user_id}"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")]])
        await callback.message.edit_text(
            f"🎁 **برنامج الإحالة والمكافآت:**\n\n"
            f"دعوة أصدقائك تمنحك إيميل قديم مجاناً (0.60$) عندما يقوم **5 من أصدقائك المدعوين** بإتمام **عملية شراء واحدة** على الأقل!\n\n"
            f"📊 **تقدمك الحالي:** `{completed_refs} / 5` أصدقاء أتموا الشراء.\n\n"
            f"🔗 **رابط الدعوة الخاص بك:**\n`{ref_link}`",
            parse_mode="Markdown",
            reply_markup=kb,
        )

    elif data == "support_info":
        await state.clear()
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")]])
        await callback.message.edit_text(f"🛠 **الدعم الفني:**\nتواصل مع المالك: {ADMIN_USERNAME}", parse_mode="Markdown", reply_markup=kb)

    elif data == "back_to_main":
        await state.clear()
        kb, bal = main_menu(user_id)
        await callback.message.edit_text(f"القائمة الرئيسية 📧:\n\n💰 **رصيدك الحالي:** `{bal:.2f}$`", parse_mode="Markdown", reply_markup=kb)

    await callback.answer()


@dp.message(BuyState.waiting_for_quantity)
async def process_buy_quantity(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if user_id in blocked_users_set:
        return

    user_data = await state.get_data()
    cat = user_data.get("selected_cat")

    if not cat:
        await state.clear()
        await message.answer("❌ حدث خطأ، يرجى المحاولة من جديد.")
        return

    stock = get_stock(cat)
    price = 0.35 if cat == "cat_new" else 0.60
    max_count = len(stock)

    if not message.text or not message.text.strip().isdigit():
        await message.answer(f"❌ يرجى كتابة رقم صحيح (من 1 إلى {max_count}):")
        return

    qty = int(message.text.strip())
    if qty <= 0 or qty > max_count:
        await message.answer(f"❌ الكمية غير صالحة. المتوفر: {max_count}")
        return

    total_cost = round(qty * price, 2)
    bal = get_user_balance(user_id)

    if bal < total_cost:
        await message.answer(f"❌ رصيدك غير كافٍ! (متوفر: {bal:.2f}$، المطلوب: {total_cost:.2f}$)")
        await state.clear()
        return

    new_bal = update_user_balance(user_id, -total_cost)

    purchased_emails = []
    for i in range(qty):
        email_item = stock[i]
        purchased_emails.append(email_item)
        sold_emails_set.add(email_item)

    user_purchases[user_id] = user_purchases.get(user_id, 0) + qty
    user_history.setdefault(user_id, []).append(f"🛒 شراء {qty} إيميل بقيمة `{total_cost:.2f}$`")

    emails_str = "\n".join(purchased_emails)

    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")]])
    await message.answer(
        f"✅ **تمت عملية الشراء بنجاح!**\n\n"
        f"📦 **الكمية:** {qty}\n"
        f"💰 **الرصيد المتبقي:** `{new_bal:.2f}$`\n\n"
        f"📧 **الإيميلات الخاصة بك:**\n`{emails_str}`",
        parse_mode="Markdown",
        reply_markup=kb,
    )

    cat_name = "إيميلات قديمة" if cat == "cat_old" else ("إيميلات جديدة" if cat == "cat_new" else "إيميلات (7-30 يوم)")
    username_str = f"@{message.from_user.username}" if message.from_user.username else "لا يوجد"
    admin_notification = (
        f"🛒 **عملية شراء جديدة تمت!**\n\n"
        f"👤 **الزبون:** {message.from_user.full_name}\n"
        f"🔗 **المعرف:** {username_str}\n"
        f"🆔 **ID:** `{user_id}`\n"
        f"📂 **الفئة:** {cat_name}\n"
        f"📦 **الكمية:** {qty}\n"
        f"💰 **الرصيد المتبقي:** `{new_bal:.2f}$`\n\n"
        f"📧 **الإيميلات المباعة:**\n`{emails_str}`"
    )
    try:
        await bot.send_message(chat_id=ADMIN_ID, text=admin_notification, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Failed to send admin notification: {e}")

    await state.clear()


@dp.message(DepositState.waiting_for_sham_proof)
async def process_sham_proof(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if user_id in blocked_users_set:
        return

    await state.clear()
    text_content = (message.text or message.caption or "").strip()
    user_history.setdefault(user_id, []).append(f"📥 طلب شحن شام كاش (رقم: {text_content})")

    kb_back = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")]])
    await message.answer(
        "⏳ **تم استلام رقم العملية، جاري المراجعة من الإدارة وإضافة الرصيد...**",
        parse_mode="Markdown",
        reply_markup=kb_back,
    )

    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ قبول وتحديد المبلغ", callback_data=f"adm_app_{user_id}")],
            [InlineKeyboardButton(text="❌ رفض الطلب", callback_data=f"adm_rej_{user_id}")],
        ]
    )

    username_str = f"@{message.from_user.username}" if message.from_user.username else "لا يوجد"
    await bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            f"📥 **طلب شحن شام كاش جديد!**\n\n"
            f"👤 الاسم: {message.from_user.full_name}\n"
            f"🔗 المعرف: {username_str}\n"
            f"🆔 ID: `{user_id}`\n"
            f"📝 العملية: `{text_content}`"
        ),
        parse_mode="Markdown",
        reply_markup=admin_kb,
    )


@dp.message(DepositState.waiting_for_crypto_txid)
async def process_crypto_txid(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if user_id in blocked_users_set:
        return

    txid = (message.text or "").strip()
    data = await state.get_data()
    network = data.get("crypto_network", "USDT")
    await state.clear()

    if txid in used_txids:
        await message.answer("❌ **عذراً، رقم العملية هذا تم استخدامه مسبقاً!**")
        return

    used_txids.add(txid)
    user_history.setdefault(user_id, []).append(f"📥 طلب شحن USDT ({network})")

    kb_back = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 العودة للقائمة الرئيسية", callback_data="back_to_main")]])
    await message.answer(
        "⏳ **تم استلام رقم العملية (TxID)، جاري مراجعة التحويل من الإدارة وتنزيل الرصيد...**",
        parse_mode="Markdown",
        reply_markup=kb_back,
    )

    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ إدخال المبلغ وتأكيد الشحن", callback_data=f"adm_app_{user_id}")],
            [InlineKeyboardButton(text="❌ رفض", callback_data=f"adm_rej_{user_id}")],
        ]
    )

    username_str = f"@{message.from_user.username}" if message.from_user.username else "لا يوجد"
    await bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            f"📥 **طلب شحن عملات رقمية جديد!**\n\n"
            f"👤 الاسم: {message.from_user.full_name}\n"
            f"🔗 المعرف: {username_str}\n"
            f"🆔 ID: `{user_id}`\n"
            f"🌐 الشبكة: `{network}`\n"
            f"🔗 TxID: `{txid}`\n\n"
            f"*(اضغط على زر القبول وأرسل المبلغ الحقيقي مثل 0.3 لتضاف للزبون)*"
        ),
        parse_mode="Markdown",
        reply_markup=admin_kb,
    )


@dp.message(lambda message: message.from_user.id == ADMIN_ID and ADMIN_ID in admin_action_target)
async def process_admin_amount_input(message: types.Message):
    client_id = admin_action_target.pop(ADMIN_ID, None)
    if not client_id:
        return

    try:
        amount_to_add = float((message.text or "").strip())
    except ValueError:
        await message.answer("❌ يرجى إرسال رقم صحيح للمبلغ (مثال: `0.3`):")
        admin_action_target[ADMIN_ID] = client_id
        return

    new_bal = update_user_balance(client_id, amount_to_add)
    user_history.setdefault(client_id, []).append(f"💰 شحن رصيد مقبول بقيمة `+{amount_to_add:.2f}$`")

    try:
        await bot.send_message(
            chat_id=client_id,
            text=(
                f"🎉 **تم قبول الإيداع وإضافة الرصيد!**\n"
                f"➕ المضاف: `{amount_to_add:.2f}$`\n"
                f"💰 رصيدك الحالي: `{new_bal:.2f}$`"
            ),
            parse_mode="Markdown",
        )
    except Exception:
        pass

    await message.answer(
        f"✅ تمت إضافة `{amount_to_add:.2f}$` للزبون بنجاح.\n\n"
        f"⚠️ **تذكير الشيت (`Balances`):** `{client_id}` | `{new_bal:.2f}`"
    )


async def handle_ping(request):
    return web.Response(text="Bot is running!")


async def main():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info(f"Web server started on port {port}")

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot, handle_signals=False)


if __name__ == "__main__":
    asyncio.run(main())

