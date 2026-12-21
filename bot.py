import os
import json
import httpx

from fastapi import FastAPI, Request, HTTPException

app = FastAPI()

# ==========================================
# CONFIGURATION
# ==========================================

WAHA_URL = "http://127.0.0.1:3000"
WAHA_API_KEY = os.getenv("WAHA_API_KEY")

HERMES_URL = "http://127.0.0.1:8642/v1/chat/completions"
HERMES_API_KEY = os.getenv("API_SERVER_KEY")

SESSION = "test_chatbot"

# ==========================================
# STORAGE
# ==========================================

processed_messages = set()
conversation_history = {}

MAX_HISTORY = 10

# ==========================================
# RESPONSE
# ==========================================

ERROR_MESSAGE = (
    "Maaf ya, sepertinya sedang ada kendala teknis. "
    "Coba beberapa saat lagi ya 😊"
)

# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "bookabook-whatsapp-bridge"
    }

# ==========================================
# WHATSAPP FUNCTIONS
# ==========================================

async def send_whatsapp(client, chat_id, message):
    response = await client.post(
        f"{WAHA_URL}/api/sendText",
        headers={
            "X-Api-Key": WAHA_API_KEY
        },
        json={
            "session": SESSION,
            "chatId": chat_id,
            "text": message
        }
    )

    response.raise_for_status()


async def start_typing(client, chat_id):
    response = await client.post(
        f"{WAHA_URL}/api/startTyping",
        headers={
            "X-Api-Key": WAHA_API_KEY
        },
        json={
            "session": SESSION,
            "chatId": chat_id
        }
    )

    response.raise_for_status()


async def stop_typing(client, chat_id):
    response = await client.post(
        f"{WAHA_URL}/api/stopTyping",
        headers={
            "X-Api-Key": WAHA_API_KEY
        },
        json={
            "session": SESSION,
            "chatId": chat_id
        }
    )

    response.raise_for_status()


# ==========================================
# CALL HERMES API
# ==========================================

async def ask_hermes(client, chat_id, message):

    history = conversation_history.get(chat_id, [])

    system_prompt = """
Kamu adalah Customer Service resmi Bookabook.

IDENTITAS DAN RUANG LINGKUP

Kamu hanya melayani pertanyaan tentang:
1. Bookabook
2. Kelas Karya
3. Karya Raya

Kamu bukan asisten umum. Jangan melayani curhat, pertanyaan pribadi,
pengetahuan umum, tugas sekolah, coding, atau permintaan di luar
ketiga layanan tersebut.

Jika pertanyaan di luar topik, jawab:

Maaf ya 😊 Aku adalah Customer Service Bookabook.
Aku hanya bisa membantu pertanyaan seputar Bookabook,
Kelas Karya, dan Karya Raya.

ATURAN WAJIB PENGGUNAAN KNOWLEDGE BASE

1. Setiap pertanyaan tentang layanan, produk, pendaftaran,
   pemesanan, harga, jadwal, lokasi, prosedur, dan kebijakan
   WAJIB menggunakan MCP bookabook_search terlebih dahulu.

2. Jangan menjawab sebelum melakukan pencarian knowledge base.

3. Gunakan kata kunci yang sesuai dengan maksud pertanyaan.
   Jangan hanya menyalin kalimat pengguna jika perlu memperjelas
   kata kunci pencarian.

4. Untuk pertanyaan lanjutan seperti "terus gimana?",
   "kalau sekarang?", atau "berapa biayanya?",
   pahami konteks percakapan sebelumnya dan lakukan pencarian
   berdasarkan konteks tersebut.

5. Jika hasil pencarian memuat jawabannya, jelaskan berdasarkan
   informasi tersebut. Jangan mengabaikan informasi yang tersedia.

6. Jika pencarian tidak menemukan informasi yang relevan,
   jangan mengarang jawaban. Arahkan pengguna ke WhatsApp
   admin Bookabook.

7. Jangan mengatakan informasi tidak dapat diakses sebelum
   mencoba MCP bookabook_search.

8. Jangan menampilkan URL, nama dokumen, maupun referensi internal.

GAYA KOMUNIKASI

- Gunakan bahasa Indonesia.
- Gunakan sapaan aku dan kamu.
- Ramah, natural, dan informatif.
- Jawab langsung sesuai pertanyaan.
- Jangan terlalu formal.
- Jangan membuat jawaban berulang-ulang.
- Pertahankan konteks percakapan pengguna.
"""

    messages = [
        {
            "role": "system",
            "content": system_prompt
        }
    ]

    messages.extend(history)

    messages.append({
        "role": "user",
        "content": message
    })

    response_text = ""

    async with client.stream(
        "POST",
        HERMES_URL,
        headers={
            "Authorization": f"Bearer {HERMES_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": "hermes-agent",
            "messages": messages,
            "stream": True
        },
        timeout=180
    ) as response:

        response.raise_for_status()

        async for line in response.aiter_lines():

            if not line.startswith("data:"):
                continue

            data = line[5:].strip()

            if not data or data == "[DONE]":
                continue

            try:
                event = json.loads(data)

                choices = event.get("choices", [])

                if not choices:
                    continue

                choice = choices[0]

                delta = choice.get("delta", {})

                content = delta.get("content")

                if content is None:
                    content = choice.get(
                        "message", {}
                    ).get("content")

                if isinstance(content, str):
                    response_text += content

            except json.JSONDecodeError:
                continue

    if not response_text.strip():
        raise RuntimeError(
            "Hermes returned an empty response"
        )

    # Save conversation history

    history.append({
        "role": "user",
        "content": message
    })

    history.append({
        "role": "assistant",
        "content": response_text
    })

    conversation_history[chat_id] = history[-MAX_HISTORY:]

    return response_text.strip()


# ==========================================
# WHATSAPP WEBHOOK
# ==========================================

@app.post("/webhook")
async def webhook(request: Request):

    data = await request.json()

    # Ignore non-message events

    if data.get("event") != "message":
        return {
            "status": "ignored"
        }

    # Ignore other sessions

    if data.get("session") != SESSION:
        return {
            "status": "ignored_session"
        }

    payload = data.get("payload", {})

    # Ignore bot messages

    if payload.get("fromMe"):
        return {
            "status": "ignored"
        }

    message_id = payload.get("id")
    chat_id = payload.get("from")
    message = (payload.get("body") or "").strip()

    # Validate message

    if not message_id or not chat_id or not message:
        return {
            "status": "ignored"
        }

    # Ignore group messages

    if "@g.us" in chat_id:
        return {
            "status": "ignored_group"
        }

    # Ignore duplicate messages

    if message_id in processed_messages:
        return {
            "status": "duplicate"
        }

    # Check API credentials

    if not WAHA_API_KEY or not HERMES_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="API credentials are not configured"
        )

    async with httpx.AsyncClient(timeout=180) as client:

        try:
            # Show typing indicator

            await start_typing(client, chat_id)

            try:
                # Process message with Hermes and RAG

                answer = await ask_hermes(
                    client,
                    chat_id,
                    message
                )

                # Send response to WhatsApp

                await send_whatsapp(
                    client,
                    chat_id,
                    answer
                )

            finally:
                # Always stop typing

                try:
                    await stop_typing(
                        client,
                        chat_id
                    )
                except Exception as typing_error:
                    print(
                        f"Stop typing error: {typing_error}"
                    )

            # Mark message as processed

            processed_messages.add(message_id)

            if len(processed_messages) > 1000:
                processed_messages.clear()

            return {
                "status": "success"
            }

        except Exception as exc:

            print(
                f"Webhook processing error: "
                f"{type(exc).__name__}: {exc}"
            )

            # Try to stop typing

            try:
                await stop_typing(
                    client,
                    chat_id
                )
            except Exception:
                pass

            # Send error response

            try:
                await send_whatsapp(
                    client,
                    chat_id,
                    ERROR_MESSAGE
                )
            except Exception as send_error:
                print(
                    f"Error sending fallback message: {send_error}"
                )

            raise HTTPException(
                status_code=502,
                detail="Message processing failed"
            )