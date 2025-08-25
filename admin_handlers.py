# admin_handlers.py
import logging
import random
import string
import json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler
import database as db

# --- Conversation States ---
(
    A_CAT_NAME_EN, A_CAT_NAME_RU, A_CAT_NAME_UZ,
    A_PROD_CAT, A_PROD_NAME_EN, A_PROD_NAME_RU, A_PROD_NAME_UZ,
    A_PROD_DESC_EN, A_PROD_DESC_RU, A_PROD_DESC_UZ, A_PROD_PRICE, A_PROD_PHOTO,
    PROMO_DISCOUNT, PROMO_USES,
    BROADCAST_MESSAGE
) = range(15)

# --- Main Admin Panel ---
async def admin_panel(message, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("📦 Product Management", callback_data="admin_products")],
        [InlineKeyboardButton("🗂️ Category Management", callback_data="admin_categories")],
        [InlineKeyboardButton("📢 Broadcast Message", callback_data="admin_broadcast")],
        [InlineKeyboardButton("🎁 Promo Codes", callback_data="admin_promo")],
    ]
    await message.reply_text("👑 *Admin Panel*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# --- Verification ---
async def admin_verify_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, status_part, purchase_id_str = query.data.split("_")
    purchase_id = int(purchase_id_str)
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM purchases WHERE id = ?", (purchase_id,))
    result = cursor.fetchone()
    if not result:
        await query.message.edit_caption(caption=f"{query.message.caption}\n\n⚠️ Error: Purchase not found.", parse_mode="Markdown")
        conn.close()
        return
    user_id = result[0]
    if status_part == "approved":
        cursor.execute("UPDATE purchases SET status = 'approved' WHERE id = ?", (purchase_id,))
        cursor.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
        cursor.execute("UPDATE users SET discount = 0 WHERE user_id = ?", (user_id,))
        context.user_data.pop('promo_discount', None)
        await context.bot.send_message(user_id, "✅ Your purchase has been approved! Thank you.")
        await query.message.edit_caption(caption=f"{query.message.caption}\n\n*Action: Approved ✅*", parse_mode="Markdown")
    else:
        status = status_part.split('-')[1]
        cursor.execute(f"UPDATE purchases SET status = 'rejected_{status}' WHERE id = ?", (purchase_id,))
        reason = "invalid receipt" if status == "fake" else "insufficient sum"
        await context.bot.send_message(user_id, f"⚠️ Your payment was rejected ({reason}). Please try again.")
        action_text = "Rejected (Fake) ❌" if status == "fake" else "Rejected (Sum) 💰"
        await query.message.edit_caption(caption=f"{query.message.caption}\n\n*Action: {action_text}*", parse_mode="Markdown")
    conn.commit()
    conn.close()

# --- Category Management ---
async def category_management_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("➕ Add Category", callback_data="add_category")],
        [InlineKeyboardButton("❌ Delete Category", callback_data="delete_category_start")],
    ]
    await query.message.edit_text("🗂️ *Category Management*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def add_category_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data['category_names'] = {}
    await query.message.edit_text("Enter category name in English (EN):")
    return A_CAT_NAME_EN

async def add_category_name_en(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['category_names']['en'] = update.message.text
    await update.message.reply_text("Enter category name in Russian (RU):")
    return A_CAT_NAME_RU

async def add_category_name_ru(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['category_names']['ru'] = update.message.text
    await update.message.reply_text("Enter category name in Uzbek (UZ):")
    return A_CAT_NAME_UZ

async def add_category_name_uz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['category_names']['uz'] = update.message.text
    names_json = json.dumps(context.user_data['category_names'])
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO categories (name) VALUES (?)", (names_json,))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ Category added successfully!")
    context.user_data.clear()
    return ConversationHandler.END

async def delete_category_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM categories")
    categories = cursor.fetchall()
    conn.close()
    if not categories:
        await query.message.edit_text("No categories to delete.")
        return
    keyboard = [[InlineKeyboardButton(f"❌ {db.get_multilang_text(name, 'en')}", callback_data=f"delete_cat_confirm_{cid}")] for cid, name in categories]
    await query.message.edit_text("Select a category to delete:", reply_markup=InlineKeyboardMarkup(keyboard))

async def delete_category_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    category_id = int(query.data.split("_")[3])
    conn = db.db_connect()
    cursor = conn.cursor()
    # Note: In a real-world app, you might want to handle products in a deleted category
    # (e.g., set their category to NULL or delete them). Here we just delete the category.
    cursor.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    conn.commit()
    conn.close()
    await query.message.edit_text("✅ Category deleted successfully!")

# --- Product Management ---
async def product_management_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton("➕ Add Product", callback_data="add_product")]]
    await query.message.edit_text("📦 *Product Management*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def add_product_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM categories")
    categories = cursor.fetchall()
    conn.close()
    if not categories:
        await query.message.edit_text("Please add a category first.")
        return ConversationHandler.END
    keyboard = [[InlineKeyboardButton(db.get_multilang_text(name, 'en'), callback_data=f"add_prod_cat_{cid}")] for cid, name in categories]
    await query.message.edit_text("Select a category for the new product:", reply_markup=InlineKeyboardMarkup(keyboard))
    return A_PROD_CAT

async def add_product_category(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data['product_cat_id'] = int(query.data.split("_")[3])
    context.user_data['product_names'] = {}
    await query.message.edit_text("Enter product name in English (EN):")
    return A_PROD_NAME_EN

async def add_product_name_en(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['product_names']['en'] = update.message.text
    await update.message.reply_text("Enter product name in Russian (RU):")
    return A_PROD_NAME_RU

async def add_product_name_ru(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['product_names']['ru'] = update.message.text
    await update.message.reply_text("Enter product name in Uzbek (UZ):")
    return A_PROD_NAME_UZ

async def add_product_name_uz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['product_names']['uz'] = update.message.text
    context.user_data['product_descs'] = {}
    await update.message.reply_text("Enter product description in English (EN):")
    return A_PROD_DESC_EN

async def add_product_desc_en(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['product_descs']['en'] = update.message.text
    await update.message.reply_text("Enter product description in Russian (RU):")
    return A_PROD_DESC_RU

async def add_product_desc_ru(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['product_descs']['ru'] = update.message.text
    await update.message.reply_text("Enter product description in Uzbek (UZ):")
    return A_PROD_DESC_UZ

async def add_product_desc_uz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['product_descs']['uz'] = update.message.text
    await update.message.reply_text("Enter product price (e.g., 10.99):")
    return A_PROD_PRICE

async def add_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        context.user_data["product_price"] = float(update.message.text)
        await update.message.reply_text("Send a photo for the product.")
        return A_PROD_PHOTO
    except ValueError:
        await update.message.reply_text("Invalid price. Please enter a number.")
        return A_PROD_PRICE

async def add_product_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    photo_id = update.message.photo[-1].file_id
    cat_id = context.user_data['product_cat_id']
    names = json.dumps(context.user_data['product_names'])
    descs = json.dumps(context.user_data['product_descs'])
    price = context.user_data['product_price']
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO products (category_id, name, description, price, photo_id) VALUES (?, ?, ?, ?, ?)",
                   (cat_id, names, descs, price, photo_id))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ Product added successfully!")
    context.user_data.clear()
    return ConversationHandler.END

# Other admin handlers
async def promo_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("➕ Add Promo Code", callback_data="promo_add")],
        [InlineKeyboardButton("🗑️ View/Delete Codes", callback_data="promo_view")],
    ]
    await query.message.edit_text("🎁 *Promo Code Management*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def promo_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.message.edit_text("Enter discount percentage for the new code (e.g., 15):")
    return PROMO_DISCOUNT

async def promo_add_discount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        context.user_data['promo_discount_val'] = float(update.message.text)
        await update.message.reply_text("How many times can this code be used?")
        return PROMO_USES
    except ValueError:
        await update.message.reply_text("Invalid number.")
        return PROMO_DISCOUNT

async def promo_add_uses(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        uses = int(update.message.text)
        discount = context.user_data['promo_discount_val']
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        conn = db.db_connect()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO promo_codes (code, discount_percent, uses_left) VALUES (?, ?, ?)", (code, discount, uses))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ Promo code created!\n\n`{code}` - {discount}% off, {uses} uses", parse_mode="Markdown")
        return ConversationHandler.END
    except ValueError:
        await update.message.reply_text("Invalid number.")
        return PROMO_USES

async def promo_view(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT id, code, discount_percent, uses_left FROM promo_codes")
    codes = cursor.fetchall()
    conn.close()
    if not codes:
        await query.message.edit_text("No promo codes found.")
        return
    text = "*Available Promo Codes:*\n\n"
    keyboard = []
    for cid, code, discount, uses in codes:
        text += f"`{code}` - {discount}% off, {uses} uses left\n"
        keyboard.append([InlineKeyboardButton(f"🗑️ Delete {code}", callback_data=f"promo_delete_{cid}")])
    await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def promo_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    code_id = int(query.data.split("_")[2])
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM promo_codes WHERE id = ?", (code_id,))
    conn.commit()
    conn.close()
    await query.message.edit_text("✅ Promo code deleted.")
    await promo_view(update, context)

async def broadcast_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.message.edit_text("Send the message to broadcast (text or photo with caption).")
    return BROADCAST_MESSAGE

async def broadcast_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    conn.close()
    successful_sends = 0
    for user_id, in users:
        try:
            await context.bot.copy_message(chat_id=user_id, from_chat_id=update.message.chat_id, message_id=update.message.message_id)
            successful_sends += 1
        except Exception as e:
            logging.error(f"Failed to send broadcast to {user_id}: {e}")
    await update.message.reply_text(f"📢 Broadcast sent to {successful_sends}/{len(users)} users.")
    return ConversationHandler.END

async def cancel_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancels any active admin conversation."""
    await update.message.reply_text("Admin operation cancelled.")
    context.user_data.clear()
    return ConversationHandler.END