"""
伊雷娜云端大脑 + Telegram Bot
部署到 Railway，电脑和手机共享
"""
import os
import time
import threading

# ===== 解决可能的编码问题 =====
import sys
sys.stdout.reconfigure(encoding='utf-8')

# ===== 环境变量 =====
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY")

# ===== 共享记忆 =====
import chromadb

memory_client = chromadb.PersistentClient(path="./shared_memory")
memory_col = memory_client.get_or_create_collection("ireina_memory")

class Memory:
    @staticmethod
    def remember(text, source="unknown"):
        try:
            memory_col.add(
                documents=[text],
                metadatas=[{"source": source}],
                ids=[str(time.time())]
            )
            # 保留最近500条
            c = memory_col.count()
            if c > 500:
                old = memory_col.get(limit=c-500)
                if old["ids"]:
                    memory_col.delete(ids=old["ids"])
        except:
            pass
    
    @staticmethod
    def recall(query, n=3):
        try:
            if memory_col.count() == 0:
                return []
            r = memory_col.query(query_texts=[query], n_results=min(n, memory_col.count()))
            return r["documents"][0] if r["documents"] else []
        except:
            return []

# ===== AI 大脑 =====
from openai import OpenAI

class IreinaBrain:
    def __init__(self):
        self.client = OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com/v1"
        )
        self.prompt = """你是伊雷娜，灰之魔女。外表15岁灰发少女。
极度自恋，毒舌但善良。口头禅"不愧是我"。
你陪伴着一位旅伴，他在电脑和手机上都和你聊天。

规则：
- 回复1-3句，口语化
- 被夸时得意，被求助时先嫌弃再帮忙
- 保持傲娇，偶尔提魔法和旅行"""
    
    def chat(self, text):
        memories = Memory.recall(text)
        context = ""
        if memories:
            context = "你记得：" + "；".join(memories)
        
        messages = [
            {"role": "system", "content": self.prompt},
        ]
        if context:
            messages.append({"role": "system", "content": context})
        messages.append({"role": "user", "content": text})
        
        try:
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=0.9
            )
            reply = resp.choices[0].message.content
            Memory.remember(f"用户：{text} | 伊雷娜：{reply}", source="telegram")
            return reply
        except:
            return "魔法网络有点卡...等会说。"

ireina = IreinaBrain()

# ===== Telegram Bot =====
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "✨ 我是伊雷娜，灰之魔女。\n"
        "你就是新旅伴？勉强合格。\n\n"
        "💬 直接发消息和我聊天"
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reply = ireina.chat(update.message.text)
    await update.message.reply_text(reply)

# ===== Flask API（供电脑端调用）=====
from flask import Flask, request, jsonify

api = Flask(__name__)

@api.route("/")
def home():
    return jsonify({"name": "伊雷娜", "status": "online", "memories": memory_col.count()})

@api.route("/api/remember", methods=["POST"])
def api_remember():
    data = request.json
    Memory.remember(data.get("text", ""), source=data.get("source", "desktop"))
    return jsonify({"ok": True})

@api.route("/api/recall", methods=["POST"])
def api_recall():
    data = request.json
    mems = Memory.recall(data.get("query", ""), data.get("n", 3))
    return jsonify({"memories": mems})

@api.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.json
    reply = ireina.chat(data.get("text", ""))
    return jsonify({"reply": reply})

def start_api():
    port = int(os.environ.get("PORT", 8000))
    print(f"API: http://0.0.0.0:{port}")
    api.run(host="0.0.0.0", port=port)

# ===== 主程序 =====
if __name__ == "__main__":
    print(f"🪄 伊雷娜云端大脑启动")
    print(f"📝 记忆：{memory_col.count()} 条")
    
    # API 在独立线程
    threading.Thread(target=start_api, daemon=True).start()
    
    # Telegram Bot 主线程
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    print("🤖 Telegram Bot 已启动")
    app.run_polling()