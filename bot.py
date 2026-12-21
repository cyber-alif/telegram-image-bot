import os, io, base64, requests
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from masking import clothing_mask   # from the file above

load_dotenv()
TOKEN = os.environ["TELEGRAM_TOKEN"]
HF_TOKEN = os.environ["HF_TOKEN"]

# Inpainting model — accepts image + mask + strength
API_URL = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-2-inpainting"
HEADERS = {"Authorization": f"Bearer {HF_TOKEN}"}

user_data = {}

# --- prompts: describe ONLY the change; let pixels carry identity ---
NEGATIVE = (
    "different face, changed face, different hair colour, changed body shape, "
    "altered skin tone, blurry, low quality, deformed, extra fingers, watermark, text"
)
PRESETS = {
    "/nude":  "topless, bare shoulders, nude torso, natural bare skin, soft window light",
    "/sexy":  "revealing outfit, cleavage, tight clothes, sheer fabric, seductive, studio lighting",
    "/dress": "fashion outfit",
    "/body":  "well-fitting clothes showing body contours",
}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Send me a photo first, then:\n"
        "/nude               — clothes off, face & body preserved\n"
        "/sexy [desc]        — revealing outfit\n"
        "/dress [desc]       — any outfit\n"
        "/mask               — send your own mask (white = region to change)\n"
        "/withmask [prompt]  — generate using your last sent mask\n\n"
        "Prompt tip: describe only the clothing, not the face/body."
    )

async def _photo_bytes(update: Update) -> bytes:
    f = await update.message.photo[-1].get_file()
    b = io.BytesIO()
    await f.download_to_memory(b)
    return b.getvalue()

async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user_data[uid] = {"image": await _photo_bytes(update), "mask": None}
    await update.message.reply_text("Image saved. Use /nude, /sexy or /dress.")

async def set_mask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in user_data:
        await update.message.reply_text("Send the base photo first.")
        return
    # mask sent as a document (PNG) so Telegram doesn't recompress it
    doc = update.message.document
    if not doc or not doc.file_name.lower().endswith((".png", ".jpg")):
        await update.message.reply_text("Send the mask as a PNG document (white = change).")
        return
    f = await doc.get_file()
    b = io.BytesIO()
    await f.download_to_memory(b)
    user_data[uid]["mask"] = b.getvalue()
    await update.message.reply_text("Custom mask saved. Use /withmask <prompt>.")

def _inpaint(image: bytes, mask: bytes, prompt: str, strength: float) -> bytes:
    payload = {
        "inputs": prompt,
        "parameters": {
            "image":            base64.b64encode(image).decode(),
            "mask_image":       base64.b64encode(mask).decode(),
            "negative_prompt":  NEGATIVE,
            "strength":         strength,
            "guidance_scale":   7.5,
            "num_inference_steps": 35,
        },
    }
    r = requests.post(API_URL, headers=HEADERS, json=payload, timeout=180)
    ct = r.headers.get("content-type", "")
    if r.status_code != 200 or ct.startswith("application/json"):
        try:    raise RuntimeError(r.json())
        except: raise RuntimeError(f"{r.status_code}: {r.text[:300]}")
    return r.content

async def _run(update, ctx, prompt, strength, label, mask=None, region="torso"):
    uid = update.effective_user.id
    d = user_data.get(uid)
    if not d: return await update.message.reply_text("Send a photo first.")
    m = mask or d.get("mask") or clothing_mask(d["image"], region)
    await update.message.reply_text("Generating…")
    try:
        out = _inpaint(d["image"], m, prompt, strength)
    except Exception as e:
        return await update.message.reply_text(f"Failed: {e}")
    await update.message.reply_photo(io.BytesIO(out), caption=label)

async def nude(update, ctx):  await _run(update, ctx, PRESETS["/nude"], 0.92, "Nude")
async def sexy(update: Update, ctx):
    d = " ".join(ctx.args) or "lingerie, lace, sheer fabric"
    await _run(update, ctx, f"{d}, {PRESETS['/sexy']}", 0.88, f"Outfit: {d}")
async def dress(update: Update, ctx):
    d = " ".join(ctx.args) or "casual outfit"
    await _run(update, ctx, f"wearing {d}, fashion photo", 0.82, f"Outfit: {d}")

async def withmask(update: Update, ctx):
    prompt = " ".join(ctx.args) or "nude, bare skin"
    await _run(update, ctx, prompt, 0.9, f"Custom: {prompt}")

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    for name, fn in [("start", start), ("nude", nude), ("sexy", sexy),
                     ("dress", dress), ("mask", set_mask), ("withmask", withmask)]:
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(MessageHandler(filters.PHOTO, handle_image))
    app.add_handler(MessageHandler(filters.Document.IMAGE, set_mask))
    print("running")
    app.run_polling()