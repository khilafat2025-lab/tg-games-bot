"""
╔══════════════════════════════════════════════════════════════════╗
║  🎮 GAMES BOT — Bot 5                                            ║
║  Word Guess | Math Challenge | Number Guessing | Hangman         ║
║  Trivia | Scores | Streaks | Leaderboard | Multi-language        ║
╚══════════════════════════════════════════════════════════════════╝
Env vars:
  BOT_TOKEN  — from BotFather
  OWNER_IDS  — comma-separated admin IDs
  WEBHOOK_URL — (optional) for production
"""
import asyncio
import logging
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    filters, ContextTypes
)
from aiohttp import web
import aiosqlite

from shared.i18n import get_text, LANGUAGES, get_language_keyboard
from shared.db.database import Database
from shared.security.security import RateLimiter, validator
from shared.admin.admin_panel import attach_admin_handlers

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
    handlers=[logging.StreamHandler(), logging.FileHandler("games_bot.log")]
)
logger = logging.getLogger(__name__)

BOT_TOKEN   = os.environ["BOT_TOKEN"]
OWNER_IDS   = [int(x) for x in os.environ.get("OWNER_IDS", "0").split(",") if x.strip()]
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")
PORT        = int(os.environ.get("PORT", 10000))
WEBHOOK_PATH = "/webhook"

db = Database("games_bot.db")
rl = RateLimiter(max_calls=20, period=60)

# ─────────────────────────────────────────────────────────────────────────────
# Game Data
# ─────────────────────────────────────────────────────────────────────────────
WORD_LIST = [
    ("PYTHON",   "🐍 A popular programming language"),
    ("TELEGRAM", "📱 A messaging app"),
    ("ROBOT",    "🤖 An automated machine"),
    ("OCEAN",    "🌊 A large body of salt water"),
    ("GALAXY",   "🌌 A system of stars"),
    ("DIAMOND",  "💎 The hardest natural substance"),
    ("VOLCANO",  "🌋 A mountain that erupts"),
    ("LIBRARY",  "📚 A place with many books"),
    ("THUNDER",  "⛈️ Sound during a storm"),
    ("PENGUIN",  "🐧 A flightless bird from Antarctica"),
    ("QUANTUM",  "⚛️ Related to quantum physics"),
    ("JOURNEY",  "🗺️ A long trip or travel"),
    ("CRYSTAL",  "💠 A clear mineral structure"),
    ("PHOENIX",  "🔥 A mythical fire bird"),
    ("ECLIPSE",  "🌑 When one celestial body blocks another"),
]

HANGMAN_STAGES = [
    "```\n  +---+\n  |   |\n      |\n      |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n      |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n  |   |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|   |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n /    |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n / \\  |\n      |\n=========```",
]

def main_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔤 Word Guess",      callback_data="gm_word"),
            InlineKeyboardButton("🔢 Number Guess",    callback_data="gm_number"),
        ],
        [
            InlineKeyboardButton("🧮 Math Challenge",  callback_data="gm_math"),
            InlineKeyboardButton("🪢 Hangman",         callback_data="gm_hangman"),
        ],
        [
            InlineKeyboardButton("🏆 Leaderboard",     callback_data="gm_leaderboard"),
            InlineKeyboardButton("📊 My Stats",        callback_data="gm_stats"),
        ],
        [
            InlineKeyboardButton("🌐 Language",        callback_data="gm_lang"),
            InlineKeyboardButton("❓ Help",             callback_data="gm_help"),
        ],
    ])

# ─────────────────────────────────────────────────────────────────────────────
# Handlers
# ─────────────────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await db.upsert_user(user.id, user.username, user.first_name, user.last_name)
    lang = await db.get_user_language(user.id)
    text = (
        f"🎮 *Games Bot*\n\n"
        f"{get_text('welcome', lang, name=user.first_name)}\n\n"
        f"Choose a game to play:\n\n"
        f"🔤 *Word Guess* — Guess the hidden word\n"
        f"🔢 *Number Guess* — Find the secret number\n"
        f"🧮 *Math Challenge* — Solve math problems fast\n"
        f"🪢 *Hangman* — Classic letter-guessing game\n\n"
        f"🏆 Earn points and climb the leaderboard!"
    )
    await update.message.reply_text(text, parse_mode="Markdown",
                                    reply_markup=main_keyboard(lang))

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    lang = await db.get_user_language(user.id)
    text = (
        f"📖 *{get_text('help_title', lang)}*\n\n"
        f"*Games:*\n\n"
        f"🔤 *Word Guess*\n"
        f"  Guess a hidden word letter by letter\n"
        f"  You have 6 wrong guesses allowed\n\n"
        f"🔢 *Number Guess*\n"
        f"  Guess a number between 1-100\n"
        f"  I'll say higher/lower after each guess\n\n"
        f"🧮 *Math Challenge*\n"
        f"  Solve 5 math problems as fast as possible\n"
        f"  Speed = more points!\n\n"
        f"🪢 *Hangman*\n"
        f"  Classic hangman with word hints\n"
        f"  Guess letters to reveal the word\n\n"
        f"*Commands:*\n"
        f"/start — Main menu\n"
        f"/leaderboard — Top players\n"
        f"/stats — Your stats\n"
        f"/stop — Stop current game\n"
        f"/language — Change language"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def cmd_leaderboard(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = await db.get_user_language(update.effective_user.id)
    await _show_leaderboard(update.message, lang)

async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    lang = await db.get_user_language(user.id)
    await _show_stats(update.message, user.id, lang)

async def cmd_stop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.clear()
    lang = await db.get_user_language(update.effective_user.id)
    await update.message.reply_text(
        "🛑 Game stopped. Choose a new game:",
        reply_markup=main_keyboard(lang)
    )

async def cmd_language(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        get_text("choose_language", "en"),
        reply_markup=get_language_keyboard()
    )

async def _show_leaderboard(message, lang: str):
    async with aiosqlite.connect("games_bot.db") as dbc:
        async with dbc.execute("""
            SELECT u.first_name, u.username, gs.total_score, gs.games_won
            FROM game_scores gs
            JOIN users u ON u.user_id = gs.user_id
            ORDER BY gs.total_score DESC LIMIT 10
        """) as cur:
            rows = await cur.fetchall()

    if not rows:
        await message.reply_text("🏆 No scores yet! Be the first to play.")
        return

    medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
    lines  = []
    for i, (name, uname, score, wins) in enumerate(rows):
        display = f"@{uname}" if uname else name or "Player"
        lines.append(f"{medals[i]} {display} — `{score}` pts ({wins} wins)")

    await message.reply_text(
        f"🏆 *Games Leaderboard*\n\n" + "\n".join(lines),
        parse_mode="Markdown"
    )

async def _show_stats(message, user_id: int, lang: str):
    async with aiosqlite.connect("games_bot.db") as dbc:
        async with dbc.execute(
            "SELECT total_score, games_played, games_won, best_streak FROM game_scores WHERE user_id=?",
            (user_id,)
        ) as cur:
            row = await cur.fetchone()

    if not row:
        await message.reply_text("📊 No game history yet. Play a game first!")
        return

    score, played, won, streak = row
    win_rate = f"{won/played*100:.0f}%" if played > 0 else "0%"
    await message.reply_text(
        f"📊 *Your Game Stats*\n\n"
        f"🏆 Total Score: `{score}`\n"
        f"🎮 Games Played: `{played}`\n"
        f"✅ Games Won: `{won}` ({win_rate})\n"
        f"🔥 Best Streak: `{streak}`",
        parse_mode="Markdown"
    )

async def callback_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user  = query.from_user
    lang  = await db.get_user_language(user.id)
    data  = query.data

    if data == "gm_lang":
        await query.message.edit_text(
            get_text("choose_language", lang),
            reply_markup=get_language_keyboard()
        )
    elif data.startswith("lang_"):
        new_lang = data[5:]
        if validator.is_valid_language(new_lang):
            await db.set_user_language(user.id, new_lang)
            await query.message.edit_text(
                get_text("language_set", new_lang),
                reply_markup=main_keyboard(new_lang)
            )
    elif data == "gm_leaderboard":
        await _show_leaderboard(query.message, lang)
    elif data == "gm_stats":
        await _show_stats(query.message, user.id, lang)
    elif data == "gm_help":
        await query.message.edit_text(
            "📖 Choose a game from the menu and follow the instructions!",
            reply_markup=main_keyboard(lang)
        )
    elif data == "gm_word":
        await _start_word_guess(query, ctx, user.id, lang)
    elif data == "gm_number":
        await _start_number_guess(query, ctx, user.id, lang)
    elif data == "gm_math":
        await _start_math_challenge(query, ctx, user.id, lang)
    elif data == "gm_hangman":
        await _start_hangman(query, ctx, user.id, lang)
    elif data == "gm_menu":
        await query.message.edit_text(
            "🎮 *Games Bot* — Choose a game:",
            parse_mode="Markdown",
            reply_markup=main_keyboard(lang)
        )


# ─────────────────────────────────────────────────────────────────────────────
# Word Guess Game
# ─────────────────────────────────────────────────────────────────────────────
async def _start_word_guess(query, ctx, user_id: int, lang: str):
    word, hint = random.choice(WORD_LIST)
    ctx.user_data["game"]         = "word"
    ctx.user_data["word"]         = word
    ctx.user_data["guessed"]      = set()
    ctx.user_data["wrong_count"]  = 0
    ctx.user_data["game_start"]   = time.time()

    display = " ".join("_" if c not in set() else c for c in word)
    await query.message.edit_text(
        f"🔤 *Word Guess*\n\n"
        f"💡 Hint: {hint}\n\n"
        f"Word: `{display}`\n"
        f"Letters: {len(word)}\n\n"
        f"Type a letter to guess! (6 wrong guesses allowed)",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🛑 Stop Game", callback_data="gm_menu")
        ]])
    )


# ─────────────────────────────────────────────────────────────────────────────
# Number Guess Game
# ─────────────────────────────────────────────────────────────────────────────
async def _start_number_guess(query, ctx, user_id: int, lang: str):
    secret = random.randint(1, 100)
    ctx.user_data["game"]       = "number"
    ctx.user_data["secret"]     = secret
    ctx.user_data["attempts"]   = 0
    ctx.user_data["game_start"] = time.time()

    await query.message.edit_text(
        f"🔢 *Number Guess*\n\n"
        f"I'm thinking of a number between *1 and 100*.\n"
        f"Can you guess it?\n\n"
        f"Type your guess!",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🛑 Stop Game", callback_data="gm_menu")
        ]])
    )


# ─────────────────────────────────────────────────────────────────────────────
# Math Challenge
# ─────────────────────────────────────────────────────────────────────────────
async def _start_math_challenge(query, ctx, user_id: int, lang: str):
    problems = _generate_math_problems(5)
    ctx.user_data["game"]         = "math"
    ctx.user_data["problems"]     = problems
    ctx.user_data["current_idx"]  = 0
    ctx.user_data["correct"]      = 0
    ctx.user_data["game_start"]   = time.time()

    p = problems[0]
    await query.message.edit_text(
        f"🧮 *Math Challenge* (1/5)\n\n"
        f"Solve: `{p['question']}`\n\n"
        f"Type your answer!",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🛑 Stop Game", callback_data="gm_menu")
        ]])
    )

def _generate_math_problems(count: int) -> list:
    problems = []
    for _ in range(count):
        op = random.choice(["+", "-", "*"])
        if op == "+":
            a, b = random.randint(1, 50), random.randint(1, 50)
            ans = a + b
        elif op == "-":
            a, b = random.randint(10, 100), random.randint(1, 50)
            ans = a - b
        else:
            a, b = random.randint(2, 12), random.randint(2, 12)
            ans = a * b
        problems.append({"question": f"{a} {op} {b}", "answer": ans})
    return problems


# ─────────────────────────────────────────────────────────────────────────────
# Hangman
# ─────────────────────────────────────────────────────────────────────────────
async def _start_hangman(query, ctx, user_id: int, lang: str):
    word, hint = random.choice(WORD_LIST)
    ctx.user_data["game"]        = "hangman"
    ctx.user_data["word"]        = word
    ctx.user_data["guessed"]     = set()
    ctx.user_data["wrong"]       = []
    ctx.user_data["game_start"]  = time.time()

    display = " ".join("_" for _ in word)
    await query.message.edit_text(
        f"🪢 *Hangman*\n\n"
        f"{HANGMAN_STAGES[0]}\n\n"
        f"💡 Hint: {hint}\n"
        f"Word: `{display}`\n"
        f"Wrong guesses: 0/6\n\n"
        f"Type a letter to guess!",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🛑 Stop Game", callback_data="gm_menu")
        ]])
    )


# ─────────────────────────────────────────────────────────────────────────────
# Text message handler (game input)
# ─────────────────────────────────────────────────────────────────────────────
async def handle_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    lang = await db.get_user_language(user.id)
    text = update.message.text.strip().upper()
    game = ctx.user_data.get("game")

    if not game:
        await update.message.reply_text(
            "🎮 No active game. Choose one:",
            reply_markup=main_keyboard(lang)
        )
        return

    if game == "word":
        await _handle_word_guess(update, ctx, text, user.id, lang)
    elif game == "number":
        await _handle_number_guess(update, ctx, text, user.id, lang)
    elif game == "math":
        await _handle_math_answer(update, ctx, text, user.id, lang)
    elif game == "hangman":
        await _handle_hangman_guess(update, ctx, text, user.id, lang)


async def _handle_word_guess(update, ctx, letter: str, user_id: int, lang: str):
    if len(letter) != 1 or not letter.isalpha():
        await update.message.reply_text("Please type a single letter!")
        return

    word    = ctx.user_data["word"]
    guessed = ctx.user_data["guessed"]
    wrong   = ctx.user_data["wrong_count"]

    if letter in guessed:
        await update.message.reply_text(f"You already guessed `{letter}`!", parse_mode="Markdown")
        return

    guessed.add(letter)
    if letter not in word:
        wrong += 1
        ctx.user_data["wrong_count"] = wrong

    display = " ".join(c if c in guessed else "_" for c in word)
    remaining = 6 - wrong

    if "_" not in display:
        # Won!
        elapsed = time.time() - ctx.user_data["game_start"]
        points  = max(10, 50 - int(elapsed))
        await _add_score(user_id, points, won=True)
        ctx.user_data.clear()
        await update.message.reply_text(
            f"🎉 *You won!* The word was `{word}`!\n\n"
            f"⏱️ Time: {elapsed:.1f}s\n"
            f"🏆 Points earned: +{points}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔄 Play Again", callback_data="gm_word"),
                InlineKeyboardButton("🏠 Menu",       callback_data="gm_menu"),
            ]])
        )
    elif wrong >= 6:
        # Lost
        await _add_score(user_id, 0, won=False)
        ctx.user_data.clear()
        await update.message.reply_text(
            f"💀 *Game Over!* The word was `{word}`.",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔄 Try Again", callback_data="gm_word"),
                InlineKeyboardButton("🏠 Menu",      callback_data="gm_menu"),
            ]])
        )
    else:
        emoji = "✅" if letter in word else "❌"
        await update.message.reply_text(
            f"{emoji} `{letter}` — {'In the word!' if letter in word else 'Not in the word!'}\n\n"
            f"Word: `{display}`\n"
            f"Wrong guesses: {wrong}/6 (remaining: {remaining})\n"
            f"Guessed: {', '.join(sorted(guessed))}",
            parse_mode="Markdown"
        )


async def _handle_number_guess(update, ctx, text: str, user_id: int, lang: str):
    try:
        guess = int(text)
    except ValueError:
        await update.message.reply_text("Please type a number between 1 and 100!")
        return

    secret   = ctx.user_data["secret"]
    attempts = ctx.user_data["attempts"] + 1
    ctx.user_data["attempts"] = attempts

    if guess == secret:
        elapsed = time.time() - ctx.user_data["game_start"]
        points  = max(5, 30 - attempts * 2)
        await _add_score(user_id, points, won=True)
        ctx.user_data.clear()
        await update.message.reply_text(
            f"🎉 *Correct!* The number was `{secret}`!\n\n"
            f"🔢 Attempts: {attempts}\n"
            f"⏱️ Time: {elapsed:.1f}s\n"
            f"🏆 Points: +{points}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔄 Play Again", callback_data="gm_number"),
                InlineKeyboardButton("🏠 Menu",       callback_data="gm_menu"),
            ]])
        )
    elif attempts >= 10:
        await _add_score(user_id, 0, won=False)
        ctx.user_data.clear()
        await update.message.reply_text(
            f"💀 *Out of attempts!* The number was `{secret}`.",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔄 Try Again", callback_data="gm_number"),
                InlineKeyboardButton("🏠 Menu",      callback_data="gm_menu"),
            ]])
        )
    else:
        direction = "📈 Higher!" if guess < secret else "📉 Lower!"
        remaining = 10 - attempts
        await update.message.reply_text(
            f"{direction}\n\nAttempt {attempts}/10 — {remaining} left"
        )


async def _handle_math_answer(update, ctx, text: str, user_id: int, lang: str):
    problems = ctx.user_data["problems"]
    idx      = ctx.user_data["current_idx"]
    p        = problems[idx]

    try:
        answer = int(text)
    except ValueError:
        await update.message.reply_text("Please type a number!")
        return

    is_correct = (answer == p["answer"])
    if is_correct:
        ctx.user_data["correct"] += 1
        feedback = "✅ Correct!"
    else:
        feedback = f"❌ Wrong! Answer was `{p['answer']}`"

    idx += 1
    ctx.user_data["current_idx"] = idx

    if idx >= len(problems):
        # Game over
        correct  = ctx.user_data["correct"]
        elapsed  = time.time() - ctx.user_data["game_start"]
        points   = correct * 10 + max(0, 20 - int(elapsed))
        await _add_score(user_id, points, won=(correct >= 3))
        ctx.user_data.clear()
        await update.message.reply_text(
            f"{feedback}\n\n"
            f"🧮 *Math Challenge Complete!*\n\n"
            f"✅ Correct: {correct}/5\n"
            f"⏱️ Time: {elapsed:.1f}s\n"
            f"🏆 Points: +{points}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔄 Play Again", callback_data="gm_math"),
                InlineKeyboardButton("🏠 Menu",       callback_data="gm_menu"),
            ]])
        )
    else:
        next_p = problems[idx]
        await update.message.reply_text(
            f"{feedback}\n\n"
            f"🧮 *Problem {idx+1}/5*\n\n"
            f"Solve: `{next_p['question']}`",
            parse_mode="Markdown"
        )


async def _handle_hangman_guess(update, ctx, letter: str, user_id: int, lang: str):
    if len(letter) != 1 or not letter.isalpha():
        await update.message.reply_text("Please type a single letter!")
        return

    word    = ctx.user_data["word"]
    guessed = ctx.user_data["guessed"]
    wrong   = ctx.user_data["wrong"]

    if letter in guessed:
        await update.message.reply_text(f"Already guessed `{letter}`!", parse_mode="Markdown")
        return

    guessed.add(letter)
    if letter not in word:
        wrong.append(letter)

    display  = " ".join(c if c in guessed else "_" for c in word)
    stage    = HANGMAN_STAGES[min(len(wrong), 6)]
    wrong_str = ", ".join(wrong) if wrong else "none"

    if "_" not in display:
        elapsed = time.time() - ctx.user_data["game_start"]
        points  = max(10, 40 - len(wrong) * 5)
        await _add_score(user_id, points, won=True)
        ctx.user_data.clear()
        await update.message.reply_text(
            f"🎉 *You won!* The word was `{word}`!\n\n"
            f"Wrong guesses: {len(wrong)}\n"
            f"🏆 Points: +{points}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔄 Play Again", callback_data="gm_hangman"),
                InlineKeyboardButton("🏠 Menu",       callback_data="gm_menu"),
            ]])
        )
    elif len(wrong) >= 6:
        await _add_score(user_id, 0, won=False)
        ctx.user_data.clear()
        await update.message.reply_text(
            f"{stage}\n\n💀 *Game Over!* The word was `{word}`.",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔄 Try Again", callback_data="gm_hangman"),
                InlineKeyboardButton("🏠 Menu",      callback_data="gm_menu"),
            ]])
        )
    else:
        emoji = "✅" if letter in word else "❌"
        await update.message.reply_text(
            f"{stage}\n\n"
            f"{emoji} `{letter}` — {'In the word!' if letter in word else 'Not in the word!'}\n\n"
            f"Word: `{display}`\n"
            f"Wrong ({len(wrong)}/6): {wrong_str}",
            parse_mode="Markdown"
        )


async def _add_score(user_id: int, points: int, won: bool):
    async with aiosqlite.connect("games_bot.db") as dbc:
        await dbc.execute("""
            INSERT INTO game_scores (user_id, total_score, games_played, games_won)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                total_score  = total_score + ?,
                games_played = games_played + 1,
                games_won    = games_won + ?
        """, (user_id, points, 1 if won else 0, points, 1 if won else 0))
        await dbc.commit()


async def init_games_tables():
    async with aiosqlite.connect("games_bot.db") as dbc:
        await dbc.execute("""
            CREATE TABLE IF NOT EXISTS game_scores (
                user_id      INTEGER PRIMARY KEY,
                total_score  INTEGER DEFAULT 0,
                games_played INTEGER DEFAULT 0,
                games_won    INTEGER DEFAULT 0,
                best_streak  INTEGER DEFAULT 0,
                updated_at   TEXT DEFAULT (datetime('now'))
            )
        """)
        await dbc.commit()


async def health_handler(request):
    return web.Response(text='{"status":"alive","bot":"games"}',
                        content_type="application/json")

async def webhook_handler(request, application):
    from telegram import Update
    data   = await request.json()
    update = Update.de_json(data, application.bot)
    await application.process_update(update)
    return web.Response(text="OK")


async def main():
    await db.init()
    await init_games_tables()

    app = Application.builder().token(BOT_TOKEN).build()

    await app.bot.set_my_commands([
        BotCommand("start",       "🎮 Welcome & game menu"),
        BotCommand("leaderboard", "🏆 Top players"),
        BotCommand("stats",       "📊 Your statistics"),
        BotCommand("stop",        "🛑 Stop current game"),
        BotCommand("language",    "🌐 Change language"),
        BotCommand("help",        "📖 Help guide"),
        BotCommand("admin",       "⚙️ Admin panel"),
    ])

    app.add_handler(CommandHandler("start",       cmd_start))
    app.add_handler(CommandHandler("help",        cmd_help))
    app.add_handler(CommandHandler("leaderboard", cmd_leaderboard))
    app.add_handler(CommandHandler("stats",       cmd_stats))
    app.add_handler(CommandHandler("stop",        cmd_stop))
    app.add_handler(CommandHandler("language",    cmd_language))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    attach_admin_handlers(app, db, OWNER_IDS, "Games Bot")

    logger.info("🎮 Games Bot starting...")

    if WEBHOOK_URL:
        await app.initialize(); await app.start()
        await app.bot.set_webhook(
            url=WEBHOOK_URL.rstrip("/") + WEBHOOK_PATH,
            allowed_updates=Update.ALL_TYPES, drop_pending_updates=True
        )
        web_app = web.Application()
        web_app.router.add_get("/health", health_handler)
        web_app.router.add_get("/",       health_handler)
        web_app.router.add_post(WEBHOOK_PATH, lambda r: webhook_handler(r, app))
        runner = web.AppRunner(web_app)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", PORT).start()
        try:
            await asyncio.Event().wait()
        finally:
            await app.stop(); await app.shutdown(); await runner.cleanup()
    else:
        await app.bot.delete_webhook(drop_pending_updates=True)
        await app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    asyncio.run(main())
