import json
import logging
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# Nastavení logování
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# ================== KONFIGURACE ==================
BOT_TOKEN = "8514852844:AAFP5pYdkbOFIieo3oGEvhM3sDGJX7yVKKY"            # od @BotFather
ADMIN_ID = 7983404966                    # 👈 změněno na tvé ID
ITEMS_FILE = "items.json"                 # soubor s položkami
# =================================================

# Reply klávesnice s tlačítky pro rychlé příkazy
reply_keyboard = ReplyKeyboardMarkup(
    [
        [KeyboardButton("/list")],        # tlačítko pro seznam položek
        [KeyboardButton("/admin")],       # tlačítko pro admin nápovědu
        [KeyboardButton("/start")]        # tlačítko pro restart
    ],
    resize_keyboard=True,                 # přizpůsobí velikost klávesnice
    one_time_keyboard=False                # klávesnice zůstane viditelná
)

# Načtení / uložení položek
def load_items():
    if Path(ITEMS_FILE).exists():
        with open(ITEMS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}  # {název: cena_v_hvězdách}

def save_items(items):
    with open(ITEMS_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=4, ensure_ascii=False)

items = load_items()

# Ověření admina
def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

# ================== PŘÍKAZY ==================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Úvodní zpráva s reply klávesnicí."""
    await update.message.reply_text(
        "Vítej v nákupním botu!\n"
        "Používej tlačítka níže nebo piš příkazy.\n"
        "/list – zobrazit položky na prodej\n"
        "/admin – pokud jsi admin, zobrazí se nápověda",
        reply_markup=reply_keyboard       # 👈 připojíme klávesnici
    )

async def admin_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Nemáš oprávnění.")
        return
    await update.message.reply_text(
        "Admin příkazy:\n"
        "/setprice <název> <cena> – nastaví cenu položky (v Telegram Stars)\n"
        "/list – zobrazí všechny položky"
    )

async def set_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Nemáš oprávnění.")
        return

    try:
        # Očekáváme: /setprice název 100
        args = context.args
        if len(args) < 2:
            await update.message.reply_text("Použití: /setprice <název> <cena>")
            return
        price = int(args[-1])
        name = " ".join(args[:-1])

        items[name] = price
        save_items(items)
        await update.message.reply_text(f"Položka '{name}' nastavena na {price} ⭐")
    except ValueError:
        await update.message.reply_text("Cena musí být celé číslo.")
    except Exception as e:
        await update.message.reply_text(f"Chyba: {e}")

async def list_items(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not items:
        await update.message.reply_text("Žádné položky k prodeji.")
        return

    keyboard = []
    for name, price in items.items():
        keyboard.append([InlineKeyboardButton(f"{name} – {price} ⭐", callback_data=f"buy:{name}")])

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("Vyber položku k zakoupení:", reply_markup=reply_markup)

# ================== PLATBY ==================
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data
    if not data.startswith("buy:"):
        return

    item_name = data[4:]  # odstraní "buy:"
    price = items.get(item_name)
    if price is None:
        await query.edit_message_text("Položka již není dostupná.")
        return

    # Uložíme do uživatelských dat, co kupuje (pro použití po zaplacení)
    context.user_data["pending_purchase"] = item_name

    # Vytvoření faktury
    # Měna "XTR" = Telegram Stars, cena v nejmenší jednotce (1 star = 1)
    prices = [LabeledPrice(label=item_name, amount=price)]

    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title="Nákup za Telegram Stars",
        description=f"Kupuješ: {item_name}",
        payload=f"purchase_{item_name}",          # libovolný identifikátor platby
        provider_token="",                          # pro XTR se nevyplňuje
        currency="XTR",
        prices=prices,
        start_parameter="buy_item",
    )

async def pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Potvrzení platby – vše je v pořádku."""
    query = update.pre_checkout_query
    # Můžeš zde zkontrolovat, jestli je položka stále skladem atd.
    await query.answer(ok=True)

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Co se stane po úspěšné platbě."""
    payment = update.message.successful_payment
    # Z payloadu nebo user_data zjistíme, co uživatel koupil
    item_name = context.user_data.get("pending_purchase", "neznámá položka")

    await update.message.reply_text(
        f"Děkujeme za nákup! Položka '{item_name}' byla odemčena."
        "\nZde je tvůj obsah: [odkaz nebo soubor]"
    )
    # Zde můžeš poslat soubor, odkaz, přidat práva do skupiny atd.
    # Po dokončení smažeme rozpracovaný nákup
    context.user_data.pop("pending_purchase", None)

# ================== HLAVNÍ ==================
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # Handlery
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_help))
    app.add_handler(CommandHandler("setprice", set_price))
    app.add_handler(CommandHandler("list", list_items))
    app.add_handler(CallbackQueryHandler(button_callback, pattern="^buy:"))
    app.add_handler(PreCheckoutQueryHandler(pre_checkout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))

    logger.info("Bot spuštěn...")
    app.run_polling()

if __name__ == "__main__":
    main()
