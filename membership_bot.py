# ============================================================
#  membership_bot.py  —  ربات عضویت
#  python-telegram-bot v20+
# ============================================================

import logging
from datetime import datetime
from telegram import (
    Update, ReplyKeyboardMarkup, ReplyKeyboardRemove,
    KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, filters,
    ContextTypes
)
from config import (
    MEMBERSHIP_BOT_TOKEN, ADMIN_IDS, BROKERS,
    PRICING, PAYMENT_INFO, IB_CHANGE_INFO
)
import database as db

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# ── مراحل Conversation ────────────────────────────────────────
(
    STEP_NAME,
    STEP_CAPITAL,
    STEP_TRADE_TYPE,
    STEP_CONTACT,
    STEP_HAS_BROKER,
    STEP_BROKER_SELECT,
    STEP_MEMBERSHIP_PATH,
    STEP_RECEIPT,
) = range(8)

# ── helpers ───────────────────────────────────────────────────

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS or user_id in db.get_db_admins()


def brokers_text() -> str:
    lines = ["🏦 *بروکرهای پیشنهادی ما:*\n"]
    for i, b in enumerate(BROKERS, 1):
        lines.append(f"{i}. *{b['name']}*\n   {b['description']}\n   🔗 {b['link']}")
    return "\n".join(lines)


def pricing_text(membership_type: str) -> str:
    if membership_type == "prop":
        m = PRICING["prop_monthly"]
        q = PRICING["prop_quarterly"]
        label = "حساب پراپ"
    else:
        m = PRICING["indie_monthly"]
        q = PRICING["indie_quarterly"]
        label = "عضویت مستقل"

    return (
        f"💰 *هزینه عضویت — {label}*\n\n"
        f"🗓 ماهیانه:\n"
        f"  • {m['tether']} USDT\n"
        f"  • {m['rial']:,} تومان\n\n"
        f"🗓 سه‌ماهه:\n"
        f"  • {q['tether']} USDT\n"
        f"  • {q['rial']:,} تومان"
    )


def payment_text() -> str:
    p = PAYMENT_INFO
    return (
        "💳 *اطلاعات پرداخت*\n\n"
        f"🔹 کیف پول تتر (TRC20):\n`{p['tether_wallet']}`\n\n"
        f"🔹 کارت بانکی:\n`{p['rial_card']}`\n"
        f"  به نام: {p['rial_owner']}\n\n"
        "⬇️ پس از واریز، تصویر فیش رو ارسال کنید."
    )


def plan_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("ماهیانه 🗓", callback_data="plan_monthly"),
            InlineKeyboardButton("سه‌ماهه 📅", callback_data="plan_quarterly"),
        ]
    ])


# ═══════════════════════════════════════════════════════════════
#  CONVERSATION HANDLERS
# ═══════════════════════════════════════════════════════════════

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.upsert_user(
        user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )
    existing = db.get_user(user.id)
    if existing and existing["status"] == "active":
        await update.message.reply_text(
            f"✅ سلام {user.first_name}!\nعضویت شما فعاله.\n"
            f"تاریخ انقضا: {existing['expires_at'][:10]}"
        )
        return ConversationHandler.END

    await update.message.reply_text(
        f"👋 سلام {user.first_name}!\n\n"
        "به ربات عضویت کانال سیگنال خوش اومدید.\n"
        "برای ثبت‌نام، لطفاً *نام و نام خانوادگی* خود را وارد کنید:",
        parse_mode="Markdown"
    )
    return STEP_NAME


async def step_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["full_name"] = update.message.text.strip()
    await update.message.reply_text(
        "💵 میزان *سرمایه* شما چقدر است؟ (مثال: ۱۰۰۰ دلار)",
        parse_mode="Markdown"
    )
    return STEP_CAPITAL


async def step_capital(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["capital"] = update.message.text.strip()
    kb = ReplyKeyboardMarkup(
        [["ریل ترید (Real)", "پراپ (Prop)"]],
        one_time_keyboard=True, resize_keyboard=True
    )
    await update.message.reply_text(
        "📊 نوع تریدینگ شما چیست؟",
        reply_markup=kb
    )
    return STEP_TRADE_TYPE


async def step_trade_type(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    ctx.user_data["trade_type"] = "real" if "Real" in text or "ریل" in text else "prop"

    kb = ReplyKeyboardMarkup(
        [[KeyboardButton("📱 ارسال شماره تماس", request_contact=True)]],
        one_time_keyboard=True, resize_keyboard=True
    )
    await update.message.reply_text(
        "📞 لطفاً شماره تماس خود را از طریق دکمه زیر به اشتراک بگذارید:",
        reply_markup=kb
    )
    return STEP_CONTACT


async def step_contact(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    contact = update.message.contact
    ctx.user_data["phone"] = contact.phone_number

    db.upsert_user(
        update.effective_user.id,
        full_name=ctx.user_data["full_name"],
        capital=ctx.user_data["capital"],
        trade_type=ctx.user_data["trade_type"],
        phone=contact.phone_number,
    )

    trade_type = ctx.user_data["trade_type"]

    if trade_type == "prop":
        # پراپ‌کار → مستقیم هزینه عضویت
        await update.message.reply_text(
            pricing_text("prop"),
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardRemove()
        )
        await update.message.reply_text(
            payment_text(),
            parse_mode="Markdown"
        )
        db.upsert_user(update.effective_user.id, membership_type="prop")
        ctx.user_data["membership_type"] = "prop"
        return STEP_RECEIPT
    else:
        # ریل‌تریدر → سوال دارد بروکر
        kb = ReplyKeyboardMarkup(
            [["بله، در یکی از بروکرها حساب دارم"],
             ["می‌خوام حساب جدید باز کنم"],
             ["نه، نمی‌خوام ثبت‌نام کنم"]],
            one_time_keyboard=True, resize_keyboard=True
        )
        await update.message.reply_text(
            "🏦 آیا در یکی از بروکرهای پیشنهادی ما حساب دارید؟",
            reply_markup=kb
        )
        return STEP_HAS_BROKER


async def step_has_broker(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text

    if "بله" in text:
        # دارد حساب → IB change
        await update.message.reply_text(
            IB_CHANGE_INFO,
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardRemove()
        )
        await update.message.reply_text(
            "✅ بعد از تغییر IB، برای تایید عضویت رایگان با ادمین در ارتباط باشید.\n"
            "در صورت نیاز به راهنمایی بیشتر، پیام بدید."
        )
        db.upsert_user(update.effective_user.id, membership_type="ib", has_broker="yes_listed")
        return ConversationHandler.END

    elif "جدید" in text:
        # می‌خواد حساب باز کنه → لیست بروکرها
        await update.message.reply_text(
            brokers_text(),
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardRemove()
        )
        await update.message.reply_text(
            "🔗 از لینک‌های بالا ثبت‌نام کنید.\n"
            "بعد از ثبت‌نام با ادمین در ارتباط باشید تا IB شما تنظیم بشه.\n"
            "عضویت کانال برای شما *رایگان* خواهد بود. ✅",
            parse_mode="Markdown"
        )
        db.upsert_user(update.effective_user.id, membership_type="ib", has_broker="no")
        return ConversationHandler.END

    else:
        # نمی‌خواد → هزینه مستقل
        await update.message.reply_text(
            pricing_text("indie"),
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardRemove()
        )
        await update.message.reply_text(
            payment_text(),
            parse_mode="Markdown"
        )
        db.upsert_user(update.effective_user.id, membership_type="indie", has_broker="no")
        ctx.user_data["membership_type"] = "indie"
        return STEP_RECEIPT


async def step_receipt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """دریافت فیش پرداخت"""
    if update.message.photo:
        file_id = update.message.photo[-1].file_id
    elif update.message.document:
        file_id = update.message.document.file_id
    else:
        await update.message.reply_text("⚠️ لطفاً تصویر فیش پرداخت را ارسال کنید.")
        return STEP_RECEIPT

    user = update.effective_user
    db.upsert_user(user.id, receipt_file_id=file_id, status="pending")

    # اطلاع به همه ادمین‌ها
    user_data = db.get_user(user.id)
    caption = (
        f"🔔 *فیش جدید دریافت شد*\n\n"
        f"👤 نام: {user_data['full_name']}\n"
        f"🆔 آیدی: `{user.id}`\n"
        f"📞 تلفن: {user_data['phone']}\n"
        f"💵 سرمایه: {user_data['capital']}\n"
        f"📊 نوع ترید: {user_data['trade_type']}\n"
        f"🏷 نوع عضویت: {user_data['membership_type']}"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ تایید ماهیانه", callback_data=f"approve_{user.id}_monthly"),
            InlineKeyboardButton("✅ تایید سه‌ماهه", callback_data=f"approve_{user.id}_quarterly"),
        ],
        [InlineKeyboardButton("❌ رد کردن", callback_data=f"reject_{user.id}")]
    ])

    all_admins = list(set(ADMIN_IDS + db.get_db_admins()))
    for admin_id in all_admins:
        try:
            await ctx.bot.send_photo(
                chat_id=admin_id,
                photo=file_id,
                caption=caption,
                parse_mode="Markdown",
                reply_markup=kb
            )
        except Exception:
            pass

    await update.message.reply_text(
        "✅ فیش شما دریافت شد.\n"
        "⏳ پس از تایید توسط ادمین، عضویت شما فعال می‌شود.\n"
        "معمولاً این فرآیند کمتر از ۲۴ ساعت طول می‌کشد."
    )
    return ConversationHandler.END


async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❌ ثبت‌نام لغو شد. برای شروع مجدد /start بزنید.",
        reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


# ═══════════════════════════════════════════════════════════════
#  ADMIN CALLBACKS (تایید / رد فیش)
# ═══════════════════════════════════════════════════════════════

async def admin_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        await query.answer("⛔ دسترسی ندارید.", show_alert=True)
        return

    data = query.data  # approve_USERID_PLAN یا reject_USERID
    parts = data.split("_")
    action = parts[0]
    user_id = int(parts[1])

    if action == "approve":
        plan = parts[2]  # monthly / quarterly
        db.approve_user(user_id, plan, query.from_user.id)
        user_data = db.get_user(user_id)
        plan_fa = "ماهیانه" if plan == "monthly" else "سه‌ماهه"

        # اطلاع به کاربر
        try:
            await ctx.bot.send_message(
                chat_id=user_id,
                text=(
                    f"🎉 *عضویت شما تایید شد!*\n\n"
                    f"🗓 پلن: {plan_fa}\n"
                    f"📅 تاریخ انقضا: {user_data['expires_at'][:10]}\n\n"
                    "به زودی سیگنال‌ها برای شما ارسال می‌شود. 📈"
                ),
                parse_mode="Markdown"
            )
        except Exception:
            pass

        await query.edit_message_caption(
            caption=query.message.caption + f"\n\n✅ *تایید شد ({plan_fa}) توسط ادمین*",
            parse_mode="Markdown"
        )

    elif action == "reject":
        db.set_user_status(user_id, "rejected")
        try:
            await ctx.bot.send_message(
                chat_id=user_id,
                text=(
                    "❌ متأسفانه فیش پرداخت شما تایید نشد.\n"
                    "لطفاً با پشتیبانی در ارتباط باشید یا مجدداً اقدام کنید."
                )
            )
        except Exception:
            pass

        await query.edit_message_caption(
            caption=query.message.caption + "\n\n❌ *رد شد توسط ادمین*",
            parse_mode="Markdown"
        )


# ═══════════════════════════════════════════════════════════════
#  ADMIN PANEL COMMANDS
# ═══════════════════════════════════════════════════════════════

async def admin_panel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("👥 لیست کاربران", callback_data="admin_list")],
        [InlineKeyboardButton("⏰ در حال انقضا (۳ روز)", callback_data="admin_expiring")],
        [InlineKeyboardButton("📊 آمار کلی", callback_data="admin_stats")],
    ])
    await update.message.reply_text("🔧 *پنل ادمین*", parse_mode="Markdown", reply_markup=kb)


async def admin_panel_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        return

    data = query.data

    if data == "admin_list":
        users = db.get_all_users()
        if not users:
            await query.message.reply_text("هیچ کاربری ثبت‌نام نکرده.")
            return

        # نمایش ۱۵ تا اول با دکمه inline
        buttons = []
        for u in users[:15]:
            status_icon = {"active": "✅", "pending": "⏳", "expired": "❌", "rejected": "🚫"}.get(u["status"], "❓")
            name = u["full_name"] or u["first_name"] or str(u["user_id"])
            buttons.append([InlineKeyboardButton(
                f"{status_icon} {name}", callback_data=f"user_info_{u['user_id']}"
            )])

        await query.message.reply_text(
            f"👥 *لیست کاربران* ({len(users)} نفر)\n\nروی نام کاربر کلیک کنید:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(buttons)
        )

    elif data == "admin_expiring":
        users = db.get_users_expiring_soon(3)
        if not users:
            await query.message.reply_text("✅ هیچ کاربری در ۳ روز آینده منقضی نمی‌شود.")
            return
        text = "⏰ *کاربران در حال انقضا:*\n\n"
        for u in users:
            text += f"• {u['full_name']} — {u['expires_at'][:10]}\n"
        await query.message.reply_text(text, parse_mode="Markdown")

    elif data == "admin_stats":
        all_users = db.get_all_users()
        active = sum(1 for u in all_users if u["status"] == "active")
        pending = sum(1 for u in all_users if u["status"] == "pending")
        text = (
            f"📊 *آمار کلی*\n\n"
            f"👥 کل کاربران: {len(all_users)}\n"
            f"✅ فعال: {active}\n"
            f"⏳ در انتظار تایید: {pending}\n"
            f"❌ منقضی / رد شده: {len(all_users) - active - pending}"
        )
        await query.message.reply_text(text, parse_mode="Markdown")

    elif data.startswith("user_info_"):
        uid = int(data.split("_")[-1])
        u = db.get_user(uid)
        if not u:
            await query.message.reply_text("کاربر یافت نشد.")
            return

        status_fa = {"active": "فعال ✅", "pending": "در انتظار ⏳", "expired": "منقضی ❌", "rejected": "رد شده 🚫"}.get(u["status"], u["status"])
        text = (
            f"👤 *اطلاعات کاربر*\n\n"
            f"نام: {u['full_name'] or '—'}\n"
            f"یوزرنیم: @{u['username'] or '—'}\n"
            f"آیدی: `{u['user_id']}`\n"
            f"تلفن: {u['phone'] or '—'}\n"
            f"سرمایه: {u['capital'] or '—'}\n"
            f"نوع ترید: {u['trade_type'] or '—'}\n"
            f"نوع عضویت: {u['membership_type'] or '—'}\n"
            f"پلن: {u['plan'] or '—'}\n"
            f"وضعیت: {status_fa}\n"
            f"تاریخ ثبت‌نام: {(u['created_at'] or '')[:10]}\n"
            f"تاریخ انقضا: {(u['expires_at'] or '—')[:10]}\n"
            f"توضیحات: {u['admin_note'] or '—'}"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🗑 حذف کاربر", callback_data=f"del_user_{uid}")],
            [InlineKeyboardButton("✏️ افزودن توضیح", callback_data=f"note_user_{uid}")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="admin_list")],
        ])
        await query.message.reply_text(text, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("del_user_"):
        uid = int(data.split("_")[-1])
        db.delete_user(uid)
        await query.message.reply_text(f"✅ کاربر {uid} حذف شد.")

    elif data.startswith("note_user_"):
        uid = int(data.split("_")[-1])
        ctx.user_data["note_target"] = uid
        await query.message.reply_text(
            "✏️ توضیح مورد نظر را تایپ کنید:"
        )
        ctx.user_data["awaiting_note"] = True


async def handle_admin_note(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """ذخیره توضیح ادمین برای کاربر"""
    if not is_admin(update.effective_user.id):
        return
    if not ctx.user_data.get("awaiting_note"):
        return

    uid = ctx.user_data.get("note_target")
    note = update.message.text
    db.upsert_user(uid, admin_note=note)
    ctx.user_data.pop("awaiting_note", None)
    ctx.user_data.pop("note_target", None)
    await update.message.reply_text("✅ توضیح ذخیره شد.")


# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    db.init_db()
    app = Application.builder().token(MEMBERSHIP_BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            STEP_NAME:         [MessageHandler(filters.TEXT & ~filters.COMMAND, step_name)],
            STEP_CAPITAL:      [MessageHandler(filters.TEXT & ~filters.COMMAND, step_capital)],
            STEP_TRADE_TYPE:   [MessageHandler(filters.TEXT & ~filters.COMMAND, step_trade_type)],
            STEP_CONTACT:      [MessageHandler(filters.CONTACT, step_contact)],
            STEP_HAS_BROKER:   [MessageHandler(filters.TEXT & ~filters.COMMAND, step_has_broker)],
            STEP_RECEIPT:      [MessageHandler(filters.PHOTO | filters.Document.ALL, step_receipt)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern=r"^(approve|reject)_"))
    app.add_handler(CallbackQueryHandler(admin_panel_callback, pattern=r"^admin_|^user_info_|^del_user_|^note_user_"))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        handle_admin_note
    ))

    print("✅ Membership bot started...")
    app.run_polling()


if __name__ == "__main__":
    main()
