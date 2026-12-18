#!/usr/bin/env python3
# ============================================================
#   InstaReport Bot  —  one-file Telegram Instagram reporter
#   auto-installing deps + auto-deleting UI
# ============================================================



import sys, subprocess, importlib, os
from aiogram import BaseMiddleware
from aiogram.types import FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton

ACCESS_PASSWORD = "RZBOT"
AUTHORIZED_USERS = set()

CHANNELS = [
    ("@lostanz", "https://t.me/lostanz"),
    ("@clanredzonee", "https://t.me/clanredzonee")
]

PHOTO_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "welcome_spiderman.jpg"
)


class PasswordMiddleware(BaseMiddleware):

    async def __call__(self, handler, event, data):
        user = event.from_user

        if not user:
            return

        if user.id in AUTHORIZED_USERS:
            return await handler(event, data)

        if not hasattr(event, "answer"):
            return

        if event.text == "/start":

            username = f"@{user.username}" if user.username else user.first_name

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Join Channel 1",
                            url="https://t.me/lostanz"
                        ),
                        InlineKeyboardButton(
                            text="Join Channel 2",
                            url="https://t.me/clanredzonee"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="✅ VERIFY",
                            callback_data="verify_join"
                        )
                    ]
                ]
            )

            caption = (
                f"Hey {username}!\n\n"
                "Please Join All My Update Channels To Use Me!"
            )

            if os.path.isfile(PHOTO_PATH):
                await event.answer_photo(
                    photo=FSInputFile(PHOTO_PATH),
                    caption=caption,
                    reply_markup=keyboard
                )
            else:
                await event.answer(
                    caption,
                    reply_markup=keyboard
                )

            return

        if (event.text or "").strip() == ACCESS_PASSWORD:

            await event.answer(
                "⚠️ First click VERIFY and complete channel verification."
            )
            return

        await event.answer("❌ Wrong password!")


class VerifyCallback:

    async def __call__(self, callback: CallbackQuery):
        user = callback.from_user

        for channel, link in CHANNELS:
            try:
                member = await callback.bot.get_chat_member(
                    chat_id=channel,
                    user_id=user.id
                )

                if member.status not in ("member", "administrator", "creator"):
                    await callback.answer(
                        "❌ Please join both channels first!",
                        show_alert=True
                    )
                    return

            except Exception:
                await callback.answer(
                    "⚠️ Membership check failed. Try again later.",
                    show_alert=True
                )
                return

        await callback.message.answer("✅ Verification successful!\n\n🔐 Enter password:")
        await callback.answer()


def _ensure_pip_basics():
    for pkg in ("pip", "setuptools", "wheel"):
        try:
            importlib.import_module(pkg)
        except Exception:
            pass


def _run_pip(args: list[str]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "pip", *args]
    r = subprocess.run(cmd, capture_output=True, text=True)

    if r.returncode and "externally-managed" in (r.stderr or ""):
        r = subprocess.run(
            [*cmd, "--break-system-packages"],
            capture_output=True,
            text=True
        )

    return r
  


def _auto_import(mod_name: str, pip_spec: str | None = None):
    """Import a module and auto-install via pip if missing."""
    try:
        return importlib.import_module(mod_name)
    except ModuleNotFoundError:
        spec = pip_spec or mod_name
        print(f"[auto-module] installing missing module: {spec}")
        r = _run_pip(["install", "--upgrade", spec])
        if r.returncode:
            base_pkg = spec.split(">=")[0].split("==")[0].split("<")[0].split("[")[0].strip()
            if base_pkg and base_pkg != spec:
                print(f"[auto-module] retrying fallback package: {base_pkg}")
                r2 = _run_pip(["install", "--upgrade", base_pkg])
                if r2.returncode:
                    print(f"[auto-module] pip failed ({r2.returncode}):\n{(r2.stderr or r2.stdout or '').strip()[-800:]}")
            else:
                print(f"[auto-module] pip failed ({r.returncode}):\n{(r.stderr or r.stdout or '').strip()[-800:]}")
        importlib.invalidate_caches()
        try:
            return importlib.import_module(mod_name)
        except ModuleNotFoundError as exc:
            print(f"[auto-module] '{mod_name}' still unavailable on this device: {exc}")
            raise

_ensure_pip_basics()
_auto_import("requests", "requests>=2.31")
_auto_import("aiogram", "aiogram>=3.4")
_auto_import("instagrapi", "instagrapi>=3.1")
try:
    _auto_import("certifi", "certifi")
except Exception:
    pass

import asyncio, html, json, logging, os, re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import requests
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatAction, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)
from instagrapi import Client
from instagrapi.exceptions import (BadPassword, ChallengeRequired, ClientError,
                                   LoginRequired, TwoFactorRequired)

try:
    import certifi
except Exception:
    certifi = None

try:
    from instagrapi.devices import random_device
except Exception:
    random_device = None

FALLBACK_DEVICE = {
    "manufacturer": "samsung", "model": "SM-G991B", "device": "o1s",
    "brand": "samsung", "hardware": "exynos2100", "cpu": "exynos2100",
    "chipset": "exynos2100", "android_version": 30, "android_release": "11.0",
    "dpi": "480dpi", "resolution": "1080x2400",
    "screen_dpi": 480, "screen_resolution": "1080x2400",
    "bluetooth_version": "5.0", "has_nfc": True, "has_bluetooth": True,
    "app_name": "Instagram", "app_version": "269.0.0.18.75",
    "app_build": "314665256", "version_code": "314665256",
    "user_agent": ("Instagram 269.0.0.18.75 Android (30/11.0; 480dpi; 1080x2400; "
                   "samsung; SM-G991B; o1s; exynos2100; en_US; 314665256)"),
}

# ─────────────────────────── CONFIG ───────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN", "9199029928:AAGu0QUZqylRzN04lGlIhmPL6XAZ1empC28")
CHAT_ID   = int(os.getenv("CHAT_ID", "1634381495"))
PROXY     = os.getenv("IG_PROXY", "").strip() or None
DELAY     = int(os.getenv("REPORT_DELAY", "6"))
AUTO_DEL  = int(os.getenv("AUTO_DELETE", "25"))     # 0 = keep everything
BASE_DIR  = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
SESS_DIR  = BASE_DIR / "ig_sessions"
SESS_DIR.mkdir(parents=True, exist_ok=True)

REASONS = [
    (1,  "🚫 It's spam"),
    (2,  "🕵️ Fake account"),
    (3,  "🤖 Bot / automation"),
    (4,  "💬 Inappropriate content"),
    (5,  "🔞 Nudity / sexual content"),
    (6,  "🩸 Violence / gore"),
    (7,  "📢 Scam / fraud"),
    (8,  "🎭 Impersonation"),
    (9,  "🔓 Account is hacked"),
    (10, "🕯 Account is deceased"),
    (11, "©️ Copyright violation"),
    (12, "🏷 Trademark violation"),
    (13, "🧒 Underage user (<13)"),
    (14, "💰 Crypto / finance spam"),
    (15, "🛒 Shop / seller spam"),
    (16, "🖼 Stolen content / reposts"),
    (17, "🗣 Hate speech / harassment"),
    (18, "🩺 Health misinformation"),
    (19, "🗳 Political misinformation"),
    (20, "🔗 Bio link spam"),
    (21, "♾ Follow / unfollow spam"),
    (22, "🌫 Low-quality spam comments"),
    (23, "📵 Unwanted DM spam"),
    (24, "🚨 Something else"),
]
PER_PAGE = 6
SPIN = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

# ───────────────────────── FANCY TEXT ─────────────────────────
_BOLD = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵",
)
def B(t: str) -> str:
    return t.translate(_BOLD)

def banner(sub: str) -> str:
    return (f"<b>{B('ANZ  REPORT  BOT')}</b>\n"
            f"<i>{B('auto reporter  •  unlimited loop')}</i>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n{sub}")

# ─────────────────────── AUTO-DELETE ──────────────────────────
def _burn(msg: Message, delay: int | None = None):
    """Delete a message after `delay` seconds (default AUTO_DEL). 0 disables."""
    d = AUTO_DEL if delay is None else delay
    if d <= 0:
        return
    async def _job():
        await asyncio.sleep(d)
        try:
            await msg.delete()
        except Exception:
            pass
    asyncio.create_task(_job())

async def _show(msg: Message, text: str, markup: InlineKeyboardMarkup | None = None):
    """Edit a message that may or may not carry a photo."""
    if msg.photo:
        try:
            return await msg.edit_caption(caption=text, reply_markup=markup)
        except TelegramBadRequest:
            pass
    try:
        return await msg.edit_text(text, reply_markup=markup)
    except TelegramBadRequest:
        return await msg.answer(text, reply_markup=markup)

# ─────────────────────────── STATE ────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("instareport")

router = Router()
clients:       dict[int, Client] = {}
targets:       dict[int, dict]   = {}
tasks:         dict[int, asyncio.Task] = {}
stoppers:      dict[int, asyncio.Event] = {}
pending:       dict[int, dict]   = {}
strategies:    dict[int, str]    = {}
disabled_flag: set[int]          = set()

class S(StatesGroup):
    method   = State()
    username = State()
    password = State()
    twofa    = State()
    session  = State()
    target   = State()
    reason   = State()
    custom   = State()

# ─────────────────────── INSTAGRAM HELPERS ────────────────────
def _ca_bundle() -> str | bool:
    if certifi is not None:
        try:
            p = certifi.where()
            if p and os.path.exists(p):
                return p
        except Exception:
            pass
    for candidate in (
        "/etc/ssl/certs/ca-certificates.crt",
        "/data/data/com.termux/files/usr/etc/tls/cert.pem",
    ):
        if os.path.exists(candidate):
            return candidate
    return True

def _http_get_bytes(url: str, timeout: int = 25) -> bytes:
    ca = _ca_bundle()
    try:
        r = requests.get(url, timeout=timeout, verify=ca)
        r.raise_for_status()
        return r.content
    except requests.exceptions.SSLError:
        r = requests.get(url, timeout=timeout, verify=False)
        r.raise_for_status()
        return r.content

def _new_client() -> Client:
    device = None
    if random_device is not None:
        try:
            device = random_device()
        except Exception:
            device = None
    try:
        c = Client(device=device or FALLBACK_DEVICE)
    except Exception:
        c = Client()
    c.set_locale("en_US")
    c.set_country("US")
    c.set_country_code(1)
    c.set_timezone_offset(-18000)
    c.delay_range = [2, 5]
    if PROXY:
        c.set_proxy(PROXY)
    return c

def _session_file(uid: int) -> Path:
    return SESS_DIR / f"{uid}.json"

# Instagram's FRX tag chain mappings per reason_id (with dynamic prompt tag discovery).
_DEFAULT_FRX_TAGS = (
    "ig_report_account",
    "ig_its_inappropriate",
    "ig_spam_v3",
    "ig_fake_account",
    "ig_impersonation",
    "ig_hate_speech",
    "ig_bullying_harassment",
    "ig_violence",
    "ig_nudity",
    "ig_scam_fraud",
    "ig_intellectual_property",
    "ig_something_else",
)
_FRX_TAGS: dict[int, tuple[str, ...]] = {
    1:  ("ig_report_account", "ig_spam_v3", "ig_its_inappropriate"),
    2:  ("ig_report_account", "ig_fake_account", "ig_spam_v3"),
    3:  ("ig_report_account", "ig_spam_v3", "ig_fake_account"),
    4:  ("ig_report_account", "ig_its_inappropriate", "ig_something_else"),
    5:  ("ig_report_account", "ig_nudity", "ig_its_inappropriate"),
    6:  ("ig_report_account", "ig_violence", "ig_its_inappropriate"),
    7:  ("ig_report_account", "ig_scam_fraud", "ig_spam_v3"),
    8:  ("ig_report_account", "ig_impersonation", "ig_fake_account"),
    9:  ("ig_report_account", "ig_fake_account", "ig_something_else"),
    10: ("ig_report_account", "ig_something_else"),
    11: ("ig_report_account", "ig_intellectual_property"),
    12: ("ig_report_account", "ig_intellectual_property"),
    13: ("ig_report_account", "ig_bullying_harassment", "ig_something_else"),
    14: ("ig_report_account", "ig_scam_fraud", "ig_spam_v3"),
    15: ("ig_report_account", "ig_scam_fraud", "ig_spam_v3"),
    16: ("ig_report_account", "ig_intellectual_property", "ig_spam_v3"),
    17: ("ig_report_account", "ig_hate_speech", "ig_bullying_harassment"),
    18: ("ig_report_account", "ig_something_else", "ig_its_inappropriate"),
    19: ("ig_report_account", "ig_something_else", "ig_its_inappropriate"),
    20: ("ig_report_account", "ig_spam_v3", "ig_scam_fraud"),
    21: ("ig_report_account", "ig_spam_v3"),
    22: ("ig_report_account", "ig_spam_v3"),
    23: ("ig_report_account", "ig_spam_v3", "ig_bullying_harassment"),
    24: ("ig_report_account", "ig_something_else", "ig_its_inappropriate"),
}

def _extract_prompt_tags(payload: dict) -> list[str]:
    """Extract candidate tag strings from an FRX prompt response if present."""
    found: list[str] = []
    def _walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("tag", "tag_type", "selected_tag_types", "tags") and isinstance(v, str) and v:
                    if v not in found:
                        found.append(v)
                else:
                    _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)
    _walk(payload)
    return found

def _rep_builtin(api: Client, user_id: str, reason_id: int) -> bool:
    if not hasattr(api, "user_report"):
        raise RuntimeError("user_report missing")
    try:
        return bool(api.user_report(user_id, "spam"))
    except (ValueError, TypeError):
        return bool(api.user_report(user_id, int(reason_id)))

def _frx_report(api: Client, user_id: str, tags: tuple[str, ...]) -> bool:
    """Drive the FRX report prompt cleanly, handling 400/tag variations."""
    base = {
        "object_id": str(user_id), "object_type": "5",
        "container_module": "profile", "entry_point": "1", "location": "2",
        "is_dark_mode": "false", "nua_action": "", "_uuid": api.uuid,
    }
    r = api.private_request(
        "reports/get_frx_prompt/",
        data={**base, "frx_prompt_request_type": "1"},
        with_signature=False,
    ) or {}
    ctx = r.get("context")
    if not ctx:
        if r.get("status") == "ok" or r.get("follow_up_actions"):
            return True
        raise ClientError(f"no prompt context: {str(r)[:120]}")

    discovered = _extract_prompt_tags(r)
    candidate_tags = list(dict.fromkeys([*discovered, *tags, *_DEFAULT_FRX_TAGS]))

    finished = False
    step_200 = False
    for tag in candidate_tags:
        try:
            r2 = api.private_request(
                "reports/get_frx_prompt/",
                data={
                    **base,
                    "frx_prompt_request_type": "2",
                    "context": ctx,
                    "selected_tag_types": json.dumps([tag], separators=(",", ":")),
                },
                with_signature=False,
            ) or {}
        except ClientError as exc:
            # Step 2 can return 400 for tags not valid on that specific prompt node;
            # try remaining candidate tags before giving up.
            msg = str(exc)
            if "400" in msg or "status 400" in msg.lower():
                continue
            raise

        step_200 = True
        next_ctx = r2.get("context")
        if not next_ctx:
            finished = True
            break
        ctx = next_ctx
        if r2.get("follow_up_actions"):
            finished = True
            break

    return finished or step_200

def _rep_frx(api: Client, user_id: str, reason_id: int) -> bool:
    return _frx_report(api, str(user_id), _FRX_TAGS.get(int(reason_id), _DEFAULT_FRX_TAGS))

def _rep_flag(api: Client, user_id: str, reason_id: int, reason_text: str) -> bool:
    api.private_request(
        f"users/{user_id}/flag/",
        data={"reason_id": int(reason_id), "reason": reason_text,
              "is_confirm": "true", "source": "profile"},
    )
    return True

def _do_report(api: Client, user_id: str, reason_id: int, reason_text: str,
               hint: str | None = None, uid: int | None = None):
    """Try strategies in order, best-known first. Returns (ok, error, strategy)."""
    order = ["frx", "builtin", "flag"]
    if uid is not None and uid in disabled_flag and "flag" in order:
        order.remove("flag")
    if hint in order:
        order.remove(hint)
        order.insert(0, hint)

    errors = []
    for name in order:
        try:
            if name == "builtin":
                ok = _rep_builtin(api, str(user_id), reason_id)
            elif name == "frx":
                ok = _rep_frx(api, user_id, reason_id)
            else:
                ok = _rep_flag(api, user_id, reason_id, reason_text)
            if ok:
                return True, "", name
            errors.append(f"{name}: not confirmed")
        except LoginRequired:
            raise
        except Exception as e:
            err_s = str(e)
            if "404" in err_s or "does not exist" in err_s.lower():
                if uid is not None:
                    disabled_flag.add(uid)
                if name == "builtin":
                    # instagrapi's user_report often hits /users/{id}/flag/ internally
                    if uid is not None:
                        disabled_flag.add(uid)
            errors.append(f"{name}:{e}")
    return False, " | ".join(errors), None

def _resolve_target(api: Client, username: str) -> dict:
    info = api.user_info_by_username(username)
    pic = b""
    if info.profile_pic_url:
        try:
            pic = _http_get_bytes(str(info.profile_pic_url), timeout=25)
        except Exception:
            pic = b""
    return {"pk": str(info.pk), "username": info.username,
            "full_name": info.full_name or "—",
            "followers": info.follower_count, "pic": pic}

# ─────────────────────────── UI ───────────────────────────────
def kb_method(has_session: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_session:
        rows.append([InlineKeyboardButton(text="⚡ Resume saved session", callback_data="resume")])
    rows += [
        [InlineKeyboardButton(text="👤 Username + password", callback_data="pw")],
        [InlineKeyboardButton(text="🔑 Session ID", callback_data="sid")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Confirm target", callback_data="ok")],
        [InlineKeyboardButton(text="🔁 Change username", callback_data="redo")],
    ])

def kb_reasons(page: int = 0) -> InlineKeyboardMarkup:
    pages = (len(REASONS) + PER_PAGE - 1) // PER_PAGE
    page = max(0, min(page, pages - 1))
    chunk = REASONS[page * PER_PAGE:(page + 1) * PER_PAGE]
    rows = []
    for i in range(0, len(chunk), 2):
        rows.append([InlineKeyboardButton(text=label, callback_data=f"r:{rid}")
                     for rid, label in chunk[i:i + 2]])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Back", callback_data=f"pg:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{pages}", callback_data="noop"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="More ➡️", callback_data=f"pg:{page + 1}"))
    rows.append(nav)
    rows.append([InlineKeyboardButton(text="✍️ Custom reason", callback_data="custom")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_stop() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⛔ STOP REPORTING", callback_data="stop")]])

# ─────────────────────────── HANDLERS ─────────────────────────
@router.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext):
    await state.clear()
    uid = msg.from_user.id
    await msg.bot.send_chat_action(msg.chat.id, ChatAction.TYPING)
    await asyncio.sleep(0.4)
    sent = await msg.answer(
        banner("👋 <b>Welcome!</b>\n\nLogin to an Instagram account, pick a target,\n"
               "then the bot reports it over and over until you stop it.\n\n"
               "<i>🔐 Choose your login method:</i>"),
        reply_markup=kb_method(_session_file(uid).exists()))
    _burn(msg, 10)
    _burn(sent, 0)

@router.callback_query(F.data == "noop")
async def cb_noop(cb: CallbackQuery):
    await cb.answer()

@router.callback_query(F.data == "pw")
async def cb_pw(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(S.username)
    await _show(cb.message, banner("👤 <b>Send the Instagram username</b> (no @):"))

@router.message(S.username)
async def get_username(msg: Message, state: FSMContext):
    if not msg.text:
        return await msg.answer("Send the username as text.")
    await state.update_data(username=msg.text.strip().lstrip("@"))
    await state.set_state(S.password)
    sent = await msg.answer(banner("🔒 <b>Send the password</b>\n<i>Auto-deleted after use.</i>"))
    _burn(msg, 5)
    _burn(sent, 90)

@router.message(S.password)
async def get_password(msg: Message, state: FSMContext):
    if not msg.text:
        return await msg.answer("Send the password as text.")
    uid = msg.from_user.id
    password = msg.text.strip()
    username = (await state.get_data()).get("username", "")
    _burn(msg, 5)
    if not username:
        await state.clear()
        return await msg.answer("Username lost — /start again.")
    await state.update_data(password=password)
    wait = await msg.answer(banner(f"{SPIN[0]} Logging in as <b>@{html.escape(username)}</b>…"))

    api = _new_client()
    last = None
    for attempt in range(2):
        try:
            await asyncio.to_thread(api.login, username, password)
            return await _after_login(uid, msg, state, api, wait)
        except TwoFactorRequired:
            pending[uid] = api
            await state.set_state(S.twofa)
            return await wait.edit_text(banner("🔐 <b>2FA required</b>\nSend the code:"))
        except BadPassword:
            await state.set_state(S.password)
            return await wait.edit_text(banner("❌ <b>Wrong password.</b>\nSend again:"))
        except ChallengeRequired:
            await state.set_state(S.password)
            return await wait.edit_text(banner("⚠️ <b>Challenge check.</b>\nApprove in the app, then send the password again."))
        except Exception as e:
            last = e
            if "encryption key" in str(e).lower() and attempt == 0:
                await wait.edit_text(banner(f"{SPIN[1]} Key endpoint refused — retrying on a fresh device…"))
                api = _new_client()
                continue
            break

    err = str(last or "unknown")
    await state.set_state(S.password)
    extra = ""
    if "encryption key" in err.lower():
        extra = "\n\n<i>Session ID login skips password encryption entirely.</i>"
    await wait.edit_text(
        banner(f"❌ <b>Login failed</b>\n<code>{html.escape(err[:250])}</code>{extra}"),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔑 Switch to session ID", callback_data="sid")]]))

@router.message(S.twofa)
async def get_twofa(msg: Message, state: FSMContext):
    if not msg.text:
        return await msg.answer("Send the code as text.")
    uid = msg.from_user.id
    api = pending.get(uid)
    data = await state.get_data()
    username, password = data.get("username"), data.get("password")
    _burn(msg, 5)
    if not api or not username or not password:
        pending.pop(uid, None)
        await state.clear()
        return await msg.answer("Login state lost — /start again.")
    wait = await msg.answer(banner(f"{SPIN[0]} Verifying code…"))
    fn = getattr(api, "two_factor_login", None)
    try:
        if fn:
            await asyncio.to_thread(fn, username, msg.text.strip())
        else:
            await asyncio.to_thread(api.login, username, password, True)
    except Exception as e:
        await wait.edit_text(banner(f"❌ <b>Code rejected</b>\n<code>{html.escape(str(e)[:250])}</code>\nTry again:"))
        return
    pending.pop(uid, None)
    await _after_login(uid, msg, state, api, wait)

@router.callback_query(F.data == "sid")
async def cb_sid(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(S.session)
    await _show(cb.message, banner(
        "🔑 <b>Send the sessionid cookie</b>\n\n"
        "<i>Browser dev-tools → Application → Cookies → sessionid.\n"
        "Bypasses password and 2FA. Auto-deleted after use.</i>"))

@router.message(S.session)
async def get_session(msg: Message, state: FSMContext):
    if not msg.text:
        return await msg.answer("Send the sessionid as text.")
    _burn(msg, 5)
    wait = await msg.answer(banner(f"{SPIN[0]} Validating session…"))
    api = _new_client()
    try:
        await asyncio.to_thread(api.login_by_sessionid, msg.text.strip())
        await asyncio.to_thread(api.get_timeline_feed)
    except Exception as e:
        await state.set_state(S.session)
        await wait.edit_text(banner(f"❌ <b>Session invalid</b>\n<code>{html.escape(str(e)[:250])}</code>\nSend another:"))
        return
    await _after_login(msg.from_user.id, msg, state, api, wait)

@router.callback_query(F.data == "resume")
async def cb_resume(cb: CallbackQuery, state: FSMContext):
    uid = cb.from_user.id
    await cb.answer()
    path = _session_file(uid)
    wait = await _show(cb.message, banner(f"{SPIN[0]} Restoring session…"))
    api = _new_client()
    try:
        await asyncio.to_thread(api.load_settings, str(path))
        await asyncio.to_thread(api.get_timeline_feed)
    except Exception:
        path.unlink(missing_ok=True)
        return await _show(cb.message, banner("⚠️ Session expired."), kb_method(False))
    await _after_login(uid, cb.message, state, api, wait)

async def _after_login(uid: int, msg: Message, state: FSMContext, api: Client, wait: Message):
    clients[uid] = api
    try:
        await asyncio.to_thread(api.dump_settings, str(_session_file(uid)))
        me = await asyncio.to_thread(api.account_info)
        who = f"@{html.escape(me.username)}"
    except Exception:
        who = "your account"
    await state.set_state(S.target)
    await wait.edit_text(banner(
        f"✅ <b>Logged in as {who}</b>\n\n"
        "🎯 <b>Now send the target username</b>\n<i>@ is optional.</i>"))

@router.message(S.target)
async def get_target(msg: Message, state: FSMContext):
    if not msg.text:
        return await msg.answer("Send the target username as text.")
    uid = msg.from_user.id
    api = clients.get(uid)
    if not api:
        await state.clear()
        return await msg.answer("Login first — /start")
    username = re.sub(r"^@", "", msg.text.strip())
    if not username:
        return await msg.answer("Send a valid username.")
    _burn(msg, 10)
    wait = await msg.answer(banner(f"{SPIN[0]} Fetching <b>@{html.escape(username)}</b>…"))
    try:
        tgt = await asyncio.to_thread(_resolve_target, api, username)
    except Exception as e:
        await wait.edit_text(banner(f"❌ <b>Profile not found</b>\n<code>{html.escape(str(e)[:250])}</code>\n\nSend another username:"))
        return
    targets[uid] = tgt
    cap = banner(
        f"🎯 <b>@{html.escape(tgt['username'])}</b>\n"
        f"👤 {html.escape(tgt['full_name'])}\n"
        f"👥 {tgt['followers']:,} followers\n\n"
        "<b>Confirm this target?</b>")
    await wait.delete()
    if tgt["pic"]:
        await msg.answer_photo(BufferedInputFile(tgt["pic"], "target.jpg"), caption=cap, reply_markup=kb_confirm())
    else:
        await msg.answer(cap, reply_markup=kb_confirm())

@router.callback_query(F.data == "redo")
async def cb_redo(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(S.target)
    await _show(cb.message, banner("🎯 Send the target username again:"))

@router.callback_query(F.data == "ok")
async def cb_ok(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(S.reason)
    await _show(cb.message,
                banner("📌 <b>Pick a report reason:</b>\n<i>More = full list • or write your own.</i>"),
                kb_reasons(0))

@router.callback_query(F.data.startswith("pg:"))
async def cb_page(cb: CallbackQuery):
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=kb_reasons(int(cb.data.split(":")[1])))

@router.callback_query(F.data == "custom")
async def cb_custom(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(S.custom)
    await _show(cb.message,
                banner("✍️ <b>Type your custom reason</b>\n<i>Sent verbatim with reason_id 24.</i>"))

@router.message(S.custom)
async def get_custom(msg: Message, state: FSMContext):
    if not msg.text:
        return await msg.answer("Send some text.")
    text = msg.text.strip()[:200]
    if not text:
        return await msg.answer("Send some text.")
    _burn(msg, 10)
    await _launch(msg, state, 24, text)

@router.callback_query(F.data.startswith("r:"))
async def cb_reason(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    rid = int(cb.data.split(":")[1])
    label = dict(REASONS).get(rid, "🚨 Something else")
    await _launch(cb.message, state, rid, label)

async def _launch(msg: Message, state: FSMContext, reason_id: int, reason_text: str):
    # FIX: on callback messages from_user is the BOT — always use the FSM key
    uid = state.key.user_id
    api, tgt = clients.get(uid), targets.get(uid)
    if not api or not tgt:
        return await msg.answer("State lost — /start")
    await state.set_state(None)
    old = tasks.pop(uid, None)
    if old and not old.done():
        old.cancel()
    stoppers[uid] = asyncio.Event()
    tasks[uid] = asyncio.create_task(
        _report_loop(msg, uid, api, tgt, reason_id, reason_text))

async def _report_loop(src: Message, uid: int, api: Client, tgt: dict, reason_id: int, reason_text: str):
    stop = stoppers[uid]
    ok = fail = streak = 0
    expired = False
    last_err = ""
    head = f"@{html.escape(tgt['username'])}"
    note = await src.answer(banner("🚀 <b>Reporter armed…</b>"))
    cancelled = False

    try:
        while not stop.is_set():
            try:
                success, err, used = await asyncio.to_thread(
                    _do_report, api, tgt["pk"], reason_id, reason_text, strategies.get(uid), uid)
            except LoginRequired:
                expired = True
                break
            except Exception as e:
                success, err, used = False, str(e)[:150], None

            if success:
                ok += 1
                streak = 0
                if used:
                    strategies[uid] = used
            else:
                fail += 1
                streak += 1
                last_err = err
                low = err.lower()
                if "few minutes" in low or "wait" in low:
                    await asyncio.sleep(DELAY * 3)
                elif streak >= 5:
                    streak = 0
                    await asyncio.sleep(30)

            for i in range(3):
                if stop.is_set():
                    break
                body = (f"{SPIN[i % len(SPIN)]} <b>Reporting {head}</b>\n"
                        f"🎯 {html.escape(reason_text)}\n"
                        f"━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"✅ sent: <b>{ok}</b>   ❌ failed: <b>{fail}</b>\n"
                        f"⏱ {DELAY}s interval • loop running")
                if fail:
                    body += f"\n<code>{html.escape(last_err[:200])}</code>"
                try:
                    await note.edit_text(banner(body), reply_markup=kb_stop())
                except Exception:
                    pass
                await asyncio.sleep(DELAY / 3)
    except asyncio.CancelledError:
        cancelled = True
    finally:
        if tasks.get(uid) is asyncio.current_task():
            tasks.pop(uid, None)
            stoppers.pop(uid, None)

    if cancelled:
        try:
            await note.edit_text(banner(f"♻️ <b>Switched</b>\n{head}\n✅ {ok} • ❌ {fail}"))
        except Exception:
            pass
        return

    if expired:
        summary = (f"🔑 <b>Session expired</b>\n{head}\n\n"
                   f"✅ sent: <b>{ok}</b>\n❌ failed: <b>{fail}</b>\n\n"
                   "<i>/logout then /start to log in again.</i>")
    else:
        summary = (f"⛔ <b>Stopped</b>\n{head}\n\n"
                   f"✅ total sent: <b>{ok}</b>\n❌ failed: <b>{fail}</b>")
    try:
        await note.edit_text(banner(summary))
    except Exception:
        pass

@router.callback_query(F.data == "stop")
async def cb_stop(cb: CallbackQuery):
    await cb.answer("Stopping…")
    ev = stoppers.get(cb.from_user.id)
    if ev:
        ev.set()

@router.message(Command("stop"))
async def cmd_stop(msg: Message):
    ev = stoppers.get(msg.from_user.id)
    if ev and not ev.is_set():
        ev.set()
        await msg.answer(banner("⛔ <b>Stopping loop…</b>"))
    else:
        await msg.answer("Nothing is running.")

@router.message(Command("logout"))
async def cmd_logout(msg: Message, state: FSMContext):
    uid = msg.from_user.id
    if ev := stoppers.get(uid):
        ev.set()
    if api := clients.pop(uid, None):
        try:
            await asyncio.to_thread(api.logout)
        except Exception:
            pass
    _session_file(uid).unlink(missing_ok=True)
    targets.pop(uid, None)
    pending.pop(uid, None)
    strategies.pop(uid, None)
    disabled_flag.discard(uid)
    await state.clear()
    await msg.answer(banner("👋 <b>Logged out & session wiped.</b>\n/start to begin again."))

# ─────────────────────────── MAIN ─────────────────────────────
async def main():
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.message.outer_middleware(PasswordMiddleware())
    dp.include_router(router)
    def _v(pkg):
        try:
            return version(pkg)
        except PackageNotFoundError:
            return "?"
    log.info("bot up — instagrapi %s / aiogram %s", _v("instagrapi"), _v("aiogram"))
    try:
        await bot.send_message(CHAT_ID, banner("🟢 <b>Bot online</b>"))
    except Exception:
        pass
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
