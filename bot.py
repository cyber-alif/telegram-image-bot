import os
import io
import threading
import base64
import requests
import time
from dotenv import load_dotenv
from PIL import Image
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes

from identity import face_box, build_mask
from health import serve

load_dotenv()

TOKEN = os.getenv("TELEGRAM_TOKEN")
HF_TOKEN = os.getenv("HF_TOKEN")
HF_URL = "https://api-inference.huggingface.co/stable-diffusion-2-inpainting"

# Prompt Templates
TEMPLATES = {
    "nude": "highly detailed nude body, realistic skin texture, cinematic lighting",
    "sexy": "wearing sexy lingerie, elegant lace, high fashion, seductive lighting",
    "inpaint": "" # Custom prompt
}

async def _inpaint_request(image_bytes, mask_bytes, prompt):
    """Sends the composite request to HF Inpainting API."""
    # Encode images to Base64 for the API
    img_b64 = base64.b64encode(image_bytes).decode("utf-8")
    mask_b64 = base64.b64encode(mask_bytes).decode("utf-8")

    headers = {"Authorization": f"Bearer {HF_TOKEN}"}
    
    # Construction per SD Inpainting API requirements
    # Note: Some HF endpoints require a specific payload format
    payload = {
        "inputs": prompt,
        "image": img_b64,
        "mask": mask_b64,
        "parameters": {
            "negative_prompt": "deformed, blurry, low quality, face change, distant person, changed skin tone, extra limbs",
            "guidance_scale": 7.5, # Corrected from 0.92 (0.92 is too low for CFG)
            "strength": 0.92
        }
    }

    try:
        response = requests.post(HF_URL, headers=headers, json=payload, timeout=180)
        if response.status_code == 503:
            return "The AI is waking up... try again in 30 seconds.", None
        
        if response.status_code == 200:
            return None, response.content
        else:
            return f"Error: {response.text}", None
    except Exception as e:
        return f"Request failed: {str(e)}", None

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    photo_file = await update.message.photo[-1].get_file()
    img_bytes = await photo_file.download_as_bytearray()
    img_bytes = bytes(img_bytes)

    message = await update.message.reply_text("🔍 Analyzing identity...")
    
    f_rect = face_box(img_bytes)
    if not f_rect:
        await message.edit_text("⚠️ No face detected. Identity lock will be loose.")
    
    mask_bytes = build_mask(img_bytes, f_rect)
    
    # Determine prompt
    cmd_arg = context.args[0] if context.args else "inpaint"
    user_prompt = context.args[1] if len(context.args) > 1 else ""
    
    if cmd_arg == "nude":
        base_prompt = TEMPLATES["nude"]
    elif cmd_arg == "sexy":
        base_prompt = TEMPLATES["sexy"]
    else:
        base_prompt = user_prompt if user_prompt else "highly detailed, professional photography"

    full_prompt = f"same person, same face, identical identity, unchanged skin tone, {base_prompt}"
    
    await message.edit_text("🪄 Applying transformation...")
    
    error, result_bytes = await _inpaint_request(img_bytes, mask_bytes, full_prompt)
    
    if error:
        await message.edit_text(error)
    else:
        await update.message.reply_photo(photo=result_bytes)
        await message.delete()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("XPT Bot Ready.\nUsage: Send a photo and then /nude or /sexy or /inpaint <prompt>")

if __name__ == "__main__":
    # 1. Start Flask in a background thread
    flask_thread = threading.Thread(target=serve, daemon=True)
    flask_thread.start()

    # 2. Start Telegram Bot
    application = ApplicationBuilder().token(TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("nude", lambda u, c: handle_photo(u, c))) # Simplification for handler logic
    application.add_handler(CommandHandler("sexy", lambda u, c: handle_photo(u, c)))
    application.add_handler(CommandHandler("inpaint", lambda u, c: handle_photo(u, c)))
    # Actual photo handler
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    print("Bot is running...")
    application.run_polling()
