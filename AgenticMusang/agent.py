import telebot
import schedule
import time
import json
import threading
import requests  # Kita gunakan direct request API, tidak pakai library Google lagi!

# --- KONFIGURASI ---
TELEGRAM_TOKEN = "7993147876:AAF80nKfPGEDWDwkO7ziFhxOyDnxArAFM0E"
GEMINI_API_KEY = "AIzaSyCcSlflZMlLtIl5ba--TfibjeWVhLZOqb4"
CHAT_ID = "6273705695" 

bot = telebot.TeleBot(TELEGRAM_TOKEN)
DATA_FILE = "database.json"

def load_tasks():
    try:
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"tasks": []}

def save_tasks(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=4)

# --- LOGIKA PENJADWALAN ---
def kirim_reminder_pagi():
    data = load_tasks()
    tasks = data.get("tasks", [])
    
    if not tasks:
        pesan = "Selamat pagi! ☀️ Tidak ada tugas yang menumpuk."
    else:
        pesan = "Selamat pagi! ☀️ Berikut list pekerjaan hari ini:\n"
        for i, task in enumerate(tasks, 1):
            pesan += f"{i}. {task}\n"
            
    if CHAT_ID:
        bot.send_message(CHAT_ID, pesan)

def kirim_reminder_sore():
    pesan = "Selamat sore! 🌇 Waktunya update. Balas pesan ini dengan tugas mana yang sudah selesai, atau tambahan untuk besok."
    if CHAT_ID:
        bot.send_message(CHAT_ID, pesan)

# --- LOGIKA BOT & AI ---
@bot.message_handler(commands=["start"])
def send_welcome(message):
    bot.reply_to(message, f"Bot aktif! CHAT_ID Anda: {message.chat.id}")

@bot.message_handler(func=lambda message: True)
def handle_update_sore(message):
    if str(message.chat.id) != CHAT_ID:
        return
        
    data = load_tasks()
    current_tasks = data.get("tasks", [])
    user_update = message.text
    
    prompt = f"""
    Berikut adalah daftar tugas saat ini: {current_tasks}
    Update dari user: "{user_update}"
    
    Tolong analisa update tersebut. Hapus tugas yang sudah selesai, dan tambahkan tugas baru jika disebutkan. 
    Kembalikan output HANYA dalam format list JSON yang valid, tanpa teks penjelasan apapun. 
    Contoh: ["Tugas A", "Tugas B"]
    """
    
    try:
        # 1. AUTO-DISCOVERY: Bot bertanya ke Google daftar model yang tersedia
        list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_API_KEY}"
        list_response = requests.get(list_url)
        
        if list_response.status_code != 200:
            bot.reply_to(message, f"Gagal mengecek daftar model API: {list_response.text}")
            return
            
        models_data = list_response.json().get('models', [])
        target_model = None
        
        # Mencari model apa saja yang valid dan mensupport generateContent
        for m in models_data:
            if 'generateContent' in m.get('supportedGenerationMethods', []) and 'gemini' in m['name']:
                target_model = m['name'] # Formatnya sudah otomatis "models/gemini-..."
                if 'flash' in target_model: # Prioritaskan versi flash karena lebih cepat untuk task ini
                    break
        
        if not target_model:
            bot.reply_to(message, "API Key Anda valid, tapi Google tidak menemukan model text yang aktif untuk key ini.")
            return

        # 2. EKSEKUSI: Tembak endpoint menggunakan model yang berhasil ditemukan
        generate_url = f"https://generativelanguage.googleapis.com/v1beta/{target_model}:generateContent?key={GEMINI_API_KEY}"
        headers = {'Content-Type': 'application/json'}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}]
        }
        
        response = requests.post(generate_url, headers=headers, json=payload)
        
        if response.status_code == 200:
            hasil_json = response.json()
            teks_kotor = hasil_json['candidates'][0]['content']['parts'][0]['text']
            
            backticks = chr(96) * 3 
            teks_bersih = teks_kotor.replace(f"{backticks}json", "").replace(backticks, "").strip()
            new_tasks = json.loads(teks_bersih)
            
            save_tasks({"tasks": new_tasks})
            
            # Bot akan memberi tahu model apa yang akhirnya berhasil memproses
            bot.reply_to(message, f"Update diterima! List pekerjaan untuk besok sudah saya sesuaikan. 🫡\n(Berhasil diproses menggunakan: {target_model})")
        else:
            bot.reply_to(message, f"API Error saat memproses: {response.status_code} - {response.text}")
            
    except Exception as e:
        bot.reply_to(message, f"Hmm, ada kendala internal sistem: {e}")

# --- THREADING UNTUK SCHEDULER ---
def run_scheduler():
    schedule.every().day.at("08:00").do(kirim_reminder_pagi)
    schedule.every().day.at("17:00").do(kirim_reminder_sore)
    
    while True:
        schedule.run_pending()
        time.sleep(1)

if __name__ == "__main__":
    thread = threading.Thread(target=run_scheduler)
    thread.daemon = True
    thread.start()
    
    print("Bot Agentic siap! Fitur Auto-Discovery Model aktif.")
    bot.infinity_polling()