# user_handlers.py
import json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler
import database as db
from config import PAYMENT_CARD_NUMBER
from translations import get_text
from admin_handlers import admin_panel

# --- Conversation States ---
AWAITING_CHEQUE, AWAITING_PROMO, AWAITING_SEARCH = range(3)


# --- Main Menu and Navigation ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT language_code FROM users WHERE user_id = ?", (user.id,))
    user_data = cursor.fetchone()
    is_new_user = user_data is None

    if is_new_user:
        cursor.execute("INSERT INTO users (user_id, username, language_code, referral_code) VALUES (?, ?, ?, ?)",
                       (user.id, user.username, 'en', f"ref_{user.id}"))
        conn.commit()
        await language_switcher(update, context)
    else:
        await main_menu(update, context)
    conn.close()


async def main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    lang = db.get_user_lang(user_id)
    keyboard = [
        [get_text('menu_products', lang), get_text('menu_cart', lang)],
        [get_text('menu_account', lang), get_text('menu_language', lang)]
    ]
    if db.is_admin(user_id):
        keyboard.append([get_text('menu_admin', lang)])
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

    # Use update.message if available, otherwise it's from a callback query
    message_obj = update.message if update.message else update.callback_query.message
    await message_obj.reply_text(get_text('welcome', lang), reply_markup=reply_markup)


async def handle_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text
    user_id = update.effective_user.id
    lang = db.get_user_lang(user_id)

    if text == get_text('menu_products', lang):
        await show_categories(update, context)
    elif text == get_text('menu_cart', lang):
        await view_cart(update.message, context)
    elif text == get_text('menu_account', lang):
        await my_account(update.message, context)
    elif text == get_text('menu_language', lang):
        await language_switcher(update, context)
    elif text == get_text('menu_admin', lang) and db.is_admin(user_id):
        await admin_panel(update.message, context)


# --- Language ---
async def language_switcher(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        [InlineKeyboardButton("English 🇬🇧", callback_data="set_lang_en")],
        [InlineKeyboardButton("Русский 🇷🇺", callback_data="set_lang_ru")],
        [InlineKeyboardButton("O'zbekcha 🇺🇿", callback_data="set_lang_uz")],
    ]
    await update.message.reply_text(
        "Please select your language / Пожалуйста, выберите ваш язык / Iltimos, tilingizni tanlang:",
        reply_markup=InlineKeyboardMarkup(keyboard))


async def set_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    lang_code = query.data.split("_")[2]
    user_id = query.from_user.id
    db.set_user_lang(user_id, lang_code)
    await query.message.delete()
    await context.bot.send_message(chat_id=user_id, text=get_text('language_selected', lang_code))
    await main_menu(query, context)


# --- Product Browsing and Search ---
async def show_categories(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = db.get_user_lang(update.effective_user.id)
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM categories")
    categories = cursor.fetchall()
    conn.close()
    keyboard = [[InlineKeyboardButton(db.get_multilang_text(name, lang), callback_data=f"cat_{cid}")] for cid, name in
                categories]
    keyboard.append([InlineKeyboardButton("🔍 Search", callback_data="search_start")])
    await update.message.reply_text(get_text('category_select', lang), reply_markup=InlineKeyboardMarkup(keyboard))


async def view_products(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    category_id = int(query.data.split("_")[1])
    user_id = query.from_user.id
    lang = db.get_user_lang(user_id)
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, description, price, photo_id FROM products WHERE category_id = ?", (category_id,))
    products = cursor.fetchall()
    conn.close()
    if not products:
        await query.message.reply_text(get_text('no_products', lang))
        return
    await query.message.reply_text(get_text('products_title', lang))
    for pid, name_json, desc_json, price, photo_id in products:
        caption = f"*{db.get_multilang_text(name_json, lang)}*\n_{db.get_multilang_text(desc_json, lang)}_\n\nPrice: ${price:.2f}"
        keyboard = [[InlineKeyboardButton("🛒 Add to Cart", callback_data=f"add_to_cart_{pid}")]]
        if photo_id:
            await context.bot.send_photo(chat_id=user_id, photo=photo_id, caption=caption, parse_mode="Markdown",
                                         reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            await context.bot.send_message(chat_id=user_id, text=caption, parse_mode="Markdown",
                                           reply_markup=InlineKeyboardMarkup(keyboard))


async def search_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    lang = db.get_user_lang(query.from_user.id)
    await query.message.edit_text(get_text('search_prompt', lang))
    return AWAITING_SEARCH


async def search_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    search_term = update.message.text.lower()
    user_id = update.effective_user.id
    lang = db.get_user_lang(user_id)
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, description, price, photo_id FROM products")
    all_products = cursor.fetchall()
    conn.close()
    results = []
    for product in all_products:
        names = json.loads(product[1])
        if any(search_term in str(val).lower() for val in names.values()):
            results.append(product)
    if not results:
        await update.message.reply_text(get_text('search_no_results', lang))
        return ConversationHandler.END
    await update.message.reply_text(get_text('search_results_title', lang))
    for pid, name_json, desc_json, price, photo_id in results:
        caption = f"*{db.get_multilang_text(name_json, lang)}*\n_{db.get_multilang_text(desc_json, lang)}_\n\nPrice: ${price:.2f}"
        keyboard = [[InlineKeyboardButton("🛒 Add to Cart", callback_data=f"add_to_cart_{pid}")]]
        if photo_id:
            await context.bot.send_photo(chat_id=user_id, photo=photo_id, caption=caption, parse_mode="Markdown",
                                         reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            await context.bot.send_message(chat_id=user_id, text=caption, parse_mode="Markdown",
                                           reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationHandler.END


async def add_to_cart(query, context: ContextTypes.DEFAULT_TYPE, product_id: int):
    user_id = query.from_user.id
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    item = cursor.fetchone()
    if item:
        cursor.execute("UPDATE cart SET quantity = quantity + 1 WHERE id = ?", (item[0],))
    else:
        cursor.execute("INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, ?)", (user_id, product_id, 1))
    conn.commit()
    conn.close()
    await query.answer("Added to cart!", show_alert=False)


async def view_cart(message, context: ContextTypes.DEFAULT_TYPE, is_callback=False):
    user_id = message.chat.id
    lang = db.get_user_lang(user_id)
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT c.id, p.name, p.price, c.quantity FROM cart c JOIN products p ON c.product_id = p.id WHERE c.user_id = ?",
        (user_id,))
    cart_items = cursor.fetchall()
    if not cart_items:
        text = get_text('cart_empty', lang)
        if is_callback:
            await message.edit_text(text, reply_markup=None)
        else:
            await message.reply_text(text)
        return
    cart_message, total_price, keyboard = f"{get_text('cart_title', lang)}\n\n", 0, []
    for cid, name_json, price, qty in cart_items:
        item_total = price * qty
        total_price += item_total
        cart_message += f"*{db.get_multilang_text(name_json, lang)}*\n_{qty} x ${price:.2f} = ${item_total:.2f}_\n"
        keyboard.append([
            InlineKeyboardButton("➖", callback_data=f"cart_decrease_{cid}"),
            InlineKeyboardButton(f"{qty}", callback_data="cart_ignore"),
            InlineKeyboardButton("➕", callback_data=f"cart_increase_{cid}")
        ])
    cursor.execute("SELECT discount FROM users WHERE user_id = ?", (user_id,))
    ref_discount = cursor.fetchone()[0]
    conn.close()
    promo_discount = context.user_data.get('promo_discount', 0)
    final_price = total_price * (1 - ref_discount / 100) * (1 - promo_discount / 100)
    cart_message += f"\n{get_text('subtotal', lang)}: `${total_price:.2f}`\n"
    if ref_discount > 0: cart_message += f"{get_text('ref_discount', lang)}: `{ref_discount}%`\n"
    if promo_discount > 0: cart_message += f"{get_text('promo_discount', lang)}: `{promo_discount}%`\n"
    cart_message += f"*{get_text('total', lang)}: `${final_price:.2f}`*"
    keyboard.append([InlineKeyboardButton(get_text('promo_button', lang), callback_data="promo_start")])
    keyboard.append([InlineKeyboardButton(get_text('checkout_button', lang), callback_data="checkout")])
    if is_callback:
        await message.edit_text(cart_message, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await message.reply_text(cart_message, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def update_cart_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, action, cart_id_str = query.data.split("_")
    cart_id = int(cart_id_str)
    conn = db.db_connect()
    cursor = conn.cursor()
    if action == "increase":
        cursor.execute("UPDATE cart SET quantity = quantity + 1 WHERE id = ?", (cart_id,))
    elif action == "decrease":
        cursor.execute("SELECT quantity FROM cart WHERE id = ?", (cart_id,))
        if cursor.fetchone()[0] > 1:
            cursor.execute("UPDATE cart SET quantity = quantity - 1 WHERE id = ?", (cart_id,))
        else:
            cursor.execute("DELETE FROM cart WHERE id = ?", (cart_id,))
    conn.commit()
    conn.close()
    await view_cart(query.message, context, is_callback=True)


async def my_account(message, context: ContextTypes.DEFAULT_TYPE):
    user_id = message.from_user.id
    lang = db.get_user_lang(user_id)
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT referral_code, discount FROM users WHERE user_id = ?", (user_id,))
    ref_code, discount = cursor.fetchone()
    conn.close()
    bot_username = (await context.bot.get_me()).username
    ref_link = f"https://t.me/{bot_username}?start={ref_code}"
    text = f"{get_text('account_title', lang)}\n\n"
    text += f"{get_text('referral_link', lang)} `{ref_link}`\n\n"
    text += f"{get_text('referral_desc', lang)}\n\n"
    text += f"{get_text('current_discount', lang)}: *{discount}%*"
    await message.reply_text(text, parse_mode="Markdown")


async def promo_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.message.reply_text("Please enter your promo code:")
    return AWAITING_PROMO


async def promo_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    code = update.message.text.upper()
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT discount_percent, uses_left FROM promo_codes WHERE code = ?", (code,))
    promo = cursor.fetchone()
    if promo and promo[1] > 0:
        discount = promo[0]
        context.user_data['promo_discount'] = discount
        cursor.execute("UPDATE promo_codes SET uses_left = uses_left - 1 WHERE code = ?", (code,))
        conn.commit()
        await update.message.reply_text(f"✅ Success! A {discount}% discount has been applied.")
    else:
        await update.message.reply_text("❌ Invalid or expired promo code.")
        context.user_data.pop('promo_discount', None)
    conn.close()
    await view_cart(update.message, context)
    return ConversationHandler.END


async def checkout_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT p.price, c.quantity FROM cart c JOIN products p ON c.product_id = p.id WHERE c.user_id = ?",
                   (user_id,))
    items = cursor.fetchall()
    if not items:
        await query.message.edit_text("Your cart is empty.")
        return ConversationHandler.END
    total_price = sum(p * q for p, q in items)
    cursor.execute("SELECT discount FROM users WHERE user_id = ?", (user_id,))
    ref_discount = cursor.fetchone()[0]
    promo_discount = context.user_data.get('promo_discount', 0)
    final_price = total_price * (1 - ref_discount / 100) * (1 - promo_discount / 100)
    context.user_data['final_price'] = final_price
    text = (f"Your total is *${final_price:.2f}*.\n\n"
            f"Please transfer to:\n`{PAYMENT_CARD_NUMBER}`\n\n"
            "Then send a photo of your receipt here.")
    await query.message.edit_text(text, parse_mode="Markdown")
    return AWAITING_CHEQUE


async def receive_cheque(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    photo_id = update.message.photo[-1].file_id
    final_price = context.user_data.get('final_price', 0)
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT p.name, c.quantity FROM cart c JOIN products p ON c.product_id = p.id WHERE c.user_id = ?",
                   (user.id,))
    cart_items = cursor.fetchall()
    cart_details_str = "\n".join([f"- {db.get_multilang_text(n, 'en')} (x{q})" for n, q in cart_items])
    cursor.execute("INSERT INTO purchases (user_id, cart_details, total_price, cheque_photo_id) VALUES (?, ?, ?, ?)",
                   (user.id, json.dumps(cart_items), final_price, photo_id))
    purchase_id = cursor.lastrowid
    conn.commit()
    conn.close()
    await update.message.reply_text("Thank you! Your payment is being verified.")
    admin_message = (f"🚨 *New Purchase* 🚨\n\n*User:* {user.full_name} (`{user.id}`)\n"
                     f"*Products:*\n{cart_details_str}\n*Total:* ${final_price:.2f}")
    keyboard = [
        [InlineKeyboardButton("✅ Approve", callback_data=f"verify_approved_{purchase_id}")],
        [InlineKeyboardButton("❌ Fake Receipt", callback_data=f"verify_rejected-fake_{purchase_id}")],
        [InlineKeyboardButton("💰 Insufficient Sum", callback_data=f"verify_rejected-sum_{purchase_id}")],
    ]
    for admin_id in db.get_admins():
        await context.bot.send_photo(chat_id=admin_id, photo=photo_id, caption=admin_message,
                                     parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Operation cancelled.")
    await view_cart(update.message, context)
    return ConversationHandler.END