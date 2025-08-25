# main.py
import logging
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    CallbackQueryHandler, ConversationHandler, ContextTypes
)
import config
import database as db
import user_handlers
import admin_handlers

# --- Setup Logging ---
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)


# --- Error Handling ---
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log Errors caused by Updates."""
    logger.error("Exception while handling an update:", exc_info=context.error)
    # You can optionally notify yourself via Telegram about errors
    # if context.bot_data.get('developer_chat_id'):
    #     await context.bot.send_message(
    #         chat_id=context.bot_data['developer_chat_id'],
    #         text=f"An error occurred: {context.error}"
    #     )


def main() -> None:
    """Start the bot."""
    db.create_tables()
    conn = db.db_connect()
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (config.ADMIN_USER_ID,))
    conn.commit()
    conn.close()

    application = Application.builder().token(config.BOT_TOKEN).build()

    # Add the error handler
    application.add_error_handler(error_handler)

    # --- Conversation Handlers ---
    checkout_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(user_handlers.checkout_start, pattern="^checkout$")],
        states={user_handlers.AWAITING_CHEQUE: [MessageHandler(filters.PHOTO, user_handlers.receive_cheque)]},
        fallbacks=[CommandHandler("cancel", user_handlers.cancel)],
        per_message=False
    )
    promo_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(user_handlers.promo_start, pattern="^promo_start$")],
        states={user_handlers.AWAITING_PROMO: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, user_handlers.promo_receive)]},
        fallbacks=[CommandHandler("cancel", user_handlers.cancel)],
        per_message=False
    )
    search_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(user_handlers.search_start, pattern="^search_start$")],
        states={user_handlers.AWAITING_SEARCH: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, user_handlers.search_receive)]},
        fallbacks=[CommandHandler("cancel", user_handlers.cancel)],
        per_message=False
    )
    add_cat_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_handlers.add_category_start, pattern="^add_category$")],
        states={
            admin_handlers.A_CAT_NAME_EN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_category_name_en)],
            admin_handlers.A_CAT_NAME_RU: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_category_name_ru)],
            admin_handlers.A_CAT_NAME_UZ: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_category_name_uz)],
        },
        fallbacks=[CommandHandler("cancel", admin_handlers.cancel_admin)],
        per_message=False
    )
    add_prod_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_handlers.add_product_start, pattern="^add_product$")],
        states={
            admin_handlers.A_PROD_CAT: [
                CallbackQueryHandler(admin_handlers.add_product_category, pattern="^add_prod_cat_")],
            admin_handlers.A_PROD_NAME_EN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_product_name_en)],
            admin_handlers.A_PROD_NAME_RU: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_product_name_ru)],
            admin_handlers.A_PROD_NAME_UZ: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_product_name_uz)],
            admin_handlers.A_PROD_DESC_EN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_product_desc_en)],
            admin_handlers.A_PROD_DESC_RU: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_product_desc_ru)],
            admin_handlers.A_PROD_DESC_UZ: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_product_desc_uz)],
            admin_handlers.A_PROD_PRICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.add_product_price)],
            admin_handlers.A_PROD_PHOTO: [MessageHandler(filters.PHOTO, admin_handlers.add_product_photo)],
        },
        fallbacks=[CommandHandler("cancel", admin_handlers.cancel_admin)],
        per_message=False
    )
    broadcast_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_handlers.broadcast_start, pattern="^admin_broadcast$")],
        states={admin_handlers.BROADCAST_MESSAGE: [
            MessageHandler(filters.ALL & ~filters.COMMAND, admin_handlers.broadcast_receive)]},
        fallbacks=[CommandHandler("cancel", admin_handlers.cancel_admin)],
        per_message=False
    )
    add_promo_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_handlers.promo_add_start, pattern="^promo_add$")],
        states={
            admin_handlers.PROMO_DISCOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.promo_add_discount)],
            admin_handlers.PROMO_USES: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_handlers.promo_add_uses)],
        },
        fallbacks=[CommandHandler("cancel", admin_handlers.cancel_admin)],
        per_message=False
    )

    # --- Handler Registration ---
    application.add_handler(CommandHandler("start", user_handlers.start))
    application.add_handler(checkout_conv)
    application.add_handler(promo_conv)
    application.add_handler(search_conv)
    application.add_handler(add_cat_conv)
    application.add_handler(add_prod_conv)
    application.add_handler(broadcast_conv)
    application.add_handler(add_promo_conv)

    application.add_handler(CallbackQueryHandler(admin_handlers.admin_verify_payment, pattern="^verify_"))
    application.add_handler(CallbackQueryHandler(user_handlers.update_cart_quantity, pattern="^cart_"))
    application.add_handler(CallbackQueryHandler(admin_handlers.promo_delete, pattern="^promo_delete_"))
    application.add_handler(CallbackQueryHandler(user_handlers.set_language, pattern="^set_lang_"))
    application.add_handler(CallbackQueryHandler(user_handlers.view_products, pattern="^cat_"))
    application.add_handler(
        CallbackQueryHandler(admin_handlers.delete_category_confirm, pattern="^delete_cat_confirm_"))

    application.add_handler(CallbackQueryHandler(admin_handlers.admin_panel, pattern="^admin_panel$"))
    application.add_handler(CallbackQueryHandler(admin_handlers.product_management_panel, pattern="^admin_products$"))
    application.add_handler(
        CallbackQueryHandler(admin_handlers.category_management_panel, pattern="^admin_categories$"))
    application.add_handler(CallbackQueryHandler(admin_handlers.promo_panel, pattern="^admin_promo$"))
    application.add_handler(CallbackQueryHandler(admin_handlers.promo_view, pattern="^promo_view$"))
    application.add_handler(
        CallbackQueryHandler(admin_handlers.delete_category_start, pattern="^delete_category_start$"))

    application.add_handler(CallbackQueryHandler(generic_button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, user_handlers.handle_text_message))

    # This will run the bot until you press Ctrl-C
    application.run_polling()


async def generic_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    data = query.data
    if data.startswith("add_to_cart_"):
        await user_handlers.add_to_cart(query, context, int(data.split("_")[3]))
    elif data == "cart_ignore":
        await query.answer()


if __name__ == "__main__":
    main()