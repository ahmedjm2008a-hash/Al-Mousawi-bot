import json
import os
import logging
import asyncio
import re
from telethon import TelegramClient, events, Button
from telethon.tl.functions.bots import SetBotCommandsRequest
from telethon.tl.types import BotCommand, BotCommandScopeDefault

# تفعيل تسجيل الأخطاء لمراقبة عمل البوت بدقة
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# بياناتك الخاصة
api_id = 37789635
api_hash = "fdb91993189c49f83798fd293de096d0"
bot_token = "8950484176:AAF7Vko4XBUgp_VFkBlEii3j3uPWBwMzra8"

user_client = TelegramClient("user_session", api_id, api_hash)
bot_client = TelegramClient("bot_session", api_id, api_hash)

CONFIG_FILE = "advanced_config.json"
user_steps = {}  
album_cache = {} 

def load_config():
    if not os.path.exists(CONFIG_FILE):
        return {
            "pairs": {}, 
            "msg_mapping": {}, 
            "enabled": True,
            "signature": "",
            "delay_minutes": 0,
            "blacklisted_words": [],
            "replacements": {}
        }
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        try:
            config = json.load(f)
            config.setdefault("pairs", {})
            config.setdefault("msg_mapping", {})
            config.setdefault("enabled", True)
            config.setdefault("signature", "")
            config.setdefault("delay_minutes", 0)
            config.setdefault("blacklisted_words", [])
            config.setdefault("replacements", {})
            return config
        except json.JSONDecodeError:
            return {"pairs": {}, "msg_mapping": {}, "enabled": True, "signature": "", "delay_minutes": 0, "blacklisted_words": [], "replacements": {}}

def save_config(data):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

async def resolve_peer_id(client, chat_input):
    chat_input = chat_input.strip()
    if "joinchat/" in chat_input or "+" in chat_input:
        try:
            entity = await client.get_entity(chat_input)
            return entity.id
        except Exception:
            return chat_input
    
    if chat_input.startswith("https://t.me/"):
        chat_input = chat_input.replace("https://t.me/", "")
    
    if not chat_input.startswith("@") and not chat_input.replace("-", "").isdigit():
        chat_input = f"@{chat_input}"
        
    try:
        entity = await client.get_entity(chat_input)
        return entity.id
    except Exception as e:
        logging.error(f"تعذر استخراج ID للقناة {chat_input}: {e}")
        return None

def auto_clean_text(text):
    if not text:
        return text
    text = re.sub(r'https?://(?:www\.)?(?:t\.me|telegram\.me)/[a-zA-Z0-9_+/]+', '', text)
    text = re.sub(r'@[a-zA-Z0-9_]+', '', text)
    text = re.sub(r'\n\s*\n', '\n', text).strip()
    return text

@bot_client.on(events.NewMessage(pattern="/start"))
async def start_cmd(event):
    config = load_config()
    status = "🟢 مشغل" if config.get("enabled", True) else "🔴 متوقف"
    
    text = (
        f"🤖 **مرحباً بك في لوحة تحكم البوت الاحترافي**\n\n"
        f"حالة البوت: {status}\n"
        f"النسخ المتأخر: `{config['delay_minutes']}` دقيقة.\n"
        f"التوقيع الحالي: `{config['signature'] if config['signature'] else 'غير محدد'}`\n\n"
        f"استخدم الأزرار أدناه للتحكم الشامل والمطور:"
    )
    buttons = [
        [Button.inline("➕ مجموعة نسخ جديدة", b"add_pair")],
        [Button.inline("🗑️ حذف مجموعة بالكامل", b"del_pair"), Button.inline("➖ حذف مصدر معين", b"del_src_init")],
        [Button.inline("📝 ضبط التوقيع التلقائي", b"set_sig"), Button.inline("⏳ ضبط وقت التأخير", b"set_delay")],
        [Button.inline("🚫 فلاتر الكلمات (حظر)", b"set_block"), Button.inline("🔄 استبدال النصوص", b"set_replace")],
        [Button.inline("📋 عرض المجموعات والفلترة", b"list_pairs")],
        [Button.inline("🟢 تشغيل", b"status_on"), Button.inline("🔴 إيقاف", b"status_off")]
    ]
    await event.reply(text, buttons=buttons)

@bot_client.on(events.CallbackQuery)
async def callback_handler(event):
    data = event.data
    sender_id = event.sender_id
    config = load_config()

    if data == b"status_on":
        config["enabled"] = True
        save_config(config)
        await event.answer("🟢 تم تفعيل نظام النسخ التلقائي", alert=True)
        
    elif data == b"status_off":
        config["enabled"] = False
        save_config(config)
        await event.answer("🔴 تم إيقاف نظام النسخ مؤقتاً", alert=True)

    elif data == b"add_pair":
        user_steps[sender_id] = {"step": "waiting_target", "sources": []}
        await event.respond("🎯 **الخطوة 1:** أرسل رابط أو معرف **القناة الهدف**:")
        await event.answer()

    elif data == b"set_sig":
        user_steps[sender_id] = {"step": "waiting_sig"}
        await event.respond("📝 أرسل الآن **التوقيع** المطلوب (لإلغائه أرسل كلمة `حذف`):")
        await event.answer()

    elif data == b"set_delay":
        user_steps[sender_id] = {"step": "waiting_delay"}
        await event.respond("⏳ أرسل وقت التأخير المطلوب **بالدقائق** كـ (رقم فقط):")
        await event.answer()

    elif data == b"set_block":
        user_steps[sender_id] = {"step": "waiting_block"}
        await event.respond("🚫 أرسل الكلمة التي تريد حظرها من النسخ بالكامل:")
        await event.answer()

    elif data == b"set_replace":
        user_steps[sender_id] = {"step": "waiting_replace"}
        await event.respond("🔄 أرسل الكلمة القديمة والمراد استبدالها بالشكل التالي:\n`الكلمة القديمة = الكلمة الجديدة`")
        await event.answer()

    elif data == b"list_pairs":
        pairs = config.get("pairs", {})
        msg = "📋 **إعدادات البوت الحالية:**\n\n"
        msg += f"✍️ التوقيع: `{config['signature']}`\n"
        msg += f"⏱️ التأخير: `{config['delay_minutes']} دقيقة`\n"
        msg += f"🚫 كلمات محظورة: `{', '.join(config['blacklisted_words'])}`\n⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\n"
        if not pairs:
            msg += "⚠️ لا توجد أي مجموعات نسخ حالياً."
        else:
            for target, sources in pairs.items():
                msg += f"🎯 **الهدف:** `{target}`\n📥 **المصادر:**\n"
                for src in sources: msg += f" ├ `{src}`\n"
                msg += "⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯\n"
        await event.respond(msg)
        await event.answer()

    elif data == b"del_pair":
        pairs = config.get("pairs", {})
        if not pairs:
            await event.respond("⚠️ لا توجد مجموعات نسخ لحذفها.")
            await event.answer()
            return
        buttons = []
        for index, target in enumerate(pairs.keys()):
            buttons.append([Button.inline(f"🎯 هدف: {target}", f"dt_{index}".encode('utf-8'))])
        await event.respond("🗑️ اختر القناة الهدف لحذفها بالكامل مع مصادرها من القائمة:", buttons=buttons)
        await event.answer()

    elif data.startswith(b"dt_"):
        index_to_del = int(data.decode('utf-8').split("_")[1])
        pairs = config.get("pairs", {})
        keys_list = list(pairs.keys())
        if index_to_del < len(keys_list):
            target_key = keys_list[index_to_del]
            del config["pairs"][target_key]
            save_config(config)
            await event.respond(f"✅ تم حذف المجموعة المرتبطة بالهدف `{target_key}` بالكامل بنجاح.")
        else:
            await event.respond("⚠️ حدث خطأ أثناء الحذف، يرجى إعادة المحاولة.")
        await event.answer()

    elif data == b"del_src_init":
        pairs = config.get("pairs", {})
        if not pairs:
            await event.respond("⚠️ لا توجد أي مجموعات مضافة حالياً لتعديل مصادرها.")
            await event.answer()
            return
        buttons = []
        for index, target in enumerate(pairs.keys()):
            buttons.append([Button.inline(f"🎯 تعديل أهداف: {target}", f"dsg_{index}".encode('utf-8'))])
        await event.respond("➖ اختر القناة الهدف التي ترغب في حذف أحد مصادرها:", buttons=buttons)
        await event.answer()

    elif data.startswith(b"dsg_"):
        target_index = int(data.decode('utf-8').split("_")[1])
        pairs = config.get("pairs", {})
        keys_list = list(pairs.keys())
        if target_index < len(keys_list):
            target_key = keys_list[target_index]
            sources = pairs[target_key]
            if not sources:
                await event.respond("⚠️ هذه المجموعة لا تحتوي على مصادر حالياً.")
                await event.answer()
                return
            buttons = []
            for s_idx, src in enumerate(sources):
                buttons.append([Button.inline(f"📥 مصدر: {src}", f"dss_{target_index}_{s_idx}".encode('utf-8'))])
            await event.respond(f"➖ اضغط على المصدر المراد حذفه من الهدف `{target_key}`:", buttons=buttons)
        await event.answer()

    elif data.startswith(b"dss_"):
        _, t_idx, s_idx = data.decode('utf-8').split("_")
        t_idx, s_idx = int(t_idx), int(s_idx)
        pairs = config.get("pairs", {})
        keys_list = list(pairs.keys())
        if t_idx < len(keys_list):
            target_key = keys_list[t_idx]
            if s_idx < len(pairs[target_key]):
                removed_source = pairs[target_key].pop(s_idx)
                if not pairs[target_key]:
                    del config["pairs"][target_key]
                save_config(config)
                await event.respond(f"✅ تم حذف المصدر الرقمي `{removed_source}` بنجاح.")
            else:
                await event.respond("⚠️ تعذر العثور على المصدر المحدد.")
        else:
            await event.respond("⚠️ تعذر العثور على المجموعة.")
        await event.answer()

    elif data == b"finish_sources":
        step_data = user_steps.get(sender_id)
        if step_data and step_data["step"] == "waiting_sources":
            config["pairs"][str(step_data["target"])] = step_data["sources"]
            save_config(config)
            await event.respond(f"✅ **تم الحفظ بنجاح والربط بالهدف المكتوب.**")
            user_steps.pop(sender_id, None)
        await event.answer()

@bot_client.on(events.NewMessage)
async def incoming_text_handler(event):
    sender_id = event.sender_id
    if sender_id not in user_steps: return

    step_data = user_steps[sender_id]
    text = event.raw_text.strip()
    config = load_config()

    if text.startswith("/"): return

    if step_data["step"] == "waiting_sig":
        if text == "حذف":
            config["signature"] = ""
            await event.reply("✅ تم حذف التوقيع التلقائي.")
        else:
            config["signature"] = text
            await event.reply(f"✅ تم حفظ التوقيع التلقائي:\n\n{text}")
        save_config(config)
        user_steps.pop(sender_id, None)

    elif step_data["step"] == "waiting_delay":
        if text.isdigit():
            config["delay_minutes"] = int(text)
            save_config(config)
            await event.reply(f"✅ تم ضبط تأخير النسخ بمقدار `{text}` دقيقة بنجاح.")
            user_steps.pop(sender_id, None)
        else:
            await event.reply("⚠️ خطأ، يرجى إرسال رقم صحيح فقط (دقائق):")

    elif step_data["step"] == "waiting_block":
        if text == "عرض":
            await event.reply(f"🚫 الكلمات المحظورة حالياً:\n`{', '.join(config['blacklisted_words'])}`")
        else:
            if text not in config["blacklisted_words"]:
                config["blacklisted_words"].append(text)
                save_config(config)
                await event.reply(f"✅ تم حظر كلمة `{text}`. أي منشور يحتوي عليها لن ينتسخ.")
            user_steps.pop(sender_id, None)

    elif step_data["step"] == "waiting_replace":
        if "=" in text:
            old_w, new_w = text.split("=", 1)
            config["replacements"][old_w.strip()] = new_w.strip()
            save_config(config)
            await event.reply(f"✅ تم إضافة أمر الاستبدال الفوري:\n`{old_w.strip()}` ⬅️ `{new_w.strip()}`")
            user_steps.pop(sender_id, None)
        else:
            await event.reply("⚠️ صيغة خاطئة، يرجى كتابتها بالشكل التالي:\n`الكلمة القديمة = الكلمة الجديدة`")

    elif step_data["step"] == "waiting_target":
        target_id = await resolve_peer_id(user_client, text)
        if not target_id:
            await event.reply("❌ تعذر الوصول للهدف. تأكد أن حسابك الشخصي مشترك/مشرف بالقناة.")
            return
        user_steps[sender_id]["target"] = target_id
        user_steps[sender_id]["step"] = "waiting_sources"
        buttons = [[Button.inline("✅ إتمام وحفظ المجموعات", b"finish_sources")]]
        await event.reply(f"📥 تم تعيين الهدف بالرقم: `{target_id}`\nالآن أرسل روابط **المصادر** تلو الآخر ثم اضغط زر الإتمام:", buttons=buttons)

    elif step_data["step"] == "waiting_sources":
        source_id = await resolve_peer_id(user_client, text)
        if not source_id:
            await event.reply("❌ تعذر العثور على القناة المصدر. تأكد من أن الحساب الشخصي مشترك فيها.")
            return
        if source_id not in user_steps[sender_id]["sources"]:
            user_steps[sender_id]["sources"].append(source_id)
            await event.reply(f"➕ تم إضافة مصدر: `{source_id}`\nأرسل المصدر التالي أو اضغط زر الإتمام.")

def apply_filters_and_signature(message_text, config):
    if not message_text:
        return message_text, True

    for word in config["blacklisted_words"]:
        if word in message_text:
            return "", False

    message_text = auto_clean_text(message_text)

    for old_word, new_word in config["replacements"].items():
        message_text = message_text.replace(old_word, new_word)

    if config["signature"]:
        message_text = f"{message_text}\n\n{config['signature']}"

    return message_text, True

async def process_and_send(dest, messages, config, original_chat_id, original_msg_ids):
    if config["delay_minutes"] > 0:
        logging.info(f"⏳ سيتم تأخير الإرسال لمدة {config['delay_minutes']} دقيقة...")
        await asyncio.sleep(config["delay_minutes"] * 60)
        
    try:
        destination = int(dest) if str(dest).replace("-","").isdigit() else dest
        
        main_text, should_copy = apply_filters_and_signature(messages[0].text, config)
        if not should_copy:
            logging.info(f"🚫 تم تخطي المنشور لاحتوائه على كلمة محظورة.")
            return

        sent_msgs = []
        if len(messages) > 1:
            for idx, m in enumerate(messages):
                m.text = main_text if idx == 0 else ""
            sent_msgs = await user_client.send_file(destination, [m.media for m in messages], caption=[m.text for m in messages])
        else:
            messages[0].text = main_text
            sent_msg = await user_client.send_message(destination, messages[0])
            sent_msgs = [sent_msg]

        current_config = load_config()
        if "msg_mapping" not in current_config: 
            current_config["msg_mapping"] = {}
            
        for orig_id, s_msg in zip(original_msg_ids, sent_msgs):
            current_config["msg_mapping"][f"{original_chat_id}_{orig_id}"] = f"{destination}_{s_msg.id}"
            
        save_config(current_config)
        logging.info(f"🟢 تم النسخ بنجاح إلى {destination}")
    except Exception as e:
        logging.error(f"🔴 خطأ في الإرسال والنسخ: {e}")

@user_client.on(events.NewMessage)
async def copy_engine(event):
    config = load_config()
    if not config.get("enabled", True): return

    try:
        chat = await event.get_input_chat()
        chat_id = getattr(chat, 'channel_id', getattr(chat, 'chat_id', getattr(chat, 'user_id', None)))
        if not chat_id: return
    except Exception:
        chat_id = event.chat_id

    pairs = config.get("pairs", {})
    def clean_id(i): return str(i).replace("-100", "").replace("-", "")
    clean_chat_id = clean_id(chat_id)

    matched_targets = []
    for target_channel, sources in pairs.items():
        if clean_chat_id in [clean_id(s) for s in sources]:
            matched_targets.append(target_channel)

    if not matched_targets: return

    if event.message.grouped_id:
        gid = event.message.grouped_id
        if gid not in album_cache:
            album_cache[gid] = {"messages": [], "ids": [], "task": None}
        
        album_cache[gid]["messages"].append(event.message)
        album_cache[gid]["ids"].append(event.id)
        
        if album_cache[gid]["task"]:
            album_cache[gid]["task"].cancel()

        async def wait_and_send(g_id):
            await asyncio.sleep(1.5)
            data = album_cache.pop(g_id, None)
            if data:
                data["messages"].sort(key=lambda x: x.id)
                for target in matched_targets:
                    asyncio.create_task(process_and_send(target, data["messages"], config, chat_id, data["ids"]))

        album_cache[gid]["task"] = asyncio.create_task(wait_and_send(gid))
    else:
        for target in matched_targets:
            asyncio.create_task(process_and_send(target, [event.message], config, chat_id, [event.id]))

@user_client.on(events.MessageEdited)
async def edit_engine(event):
    config = load_config()
    if not config.get("enabled", True): return

    key = f"{event.chat_id}_{event.id}"
    mapping = config.get("msg_mapping", {})
    
    if key in mapping:
        target_data = mapping[key]
        target_channel, target_msg_id = target_data.split("_", 1)
        try:
            destination = int(target_channel) if str(target_channel).replace("-","").isdigit() else target_channel
            new_text, _ = apply_filters_and_signature(event.text, config)
            await user_client.edit_message(destination, int(target_msg_id), text=new_text)
            logging.info(f"🔄 تم تعديل الرسالة بنجاح في القناة الهدف {destination}")
        except Exception as e: 
            logging.error(f"خطأ أثناء التعديل: {e}")

@user_client.on(events.Raw)
async def delete_engine(event):
    from telethon.tl.types import UpdateDeleteChannelMessages, UpdateDeleteMessages
    config = load_config()
    mapping = config.get("msg_mapping", {})
    
    deleted_ids = []
    if isinstance(event, UpdateDeleteChannelMessages): deleted_ids = event.messages
    elif isinstance(event, UpdateDeleteMessages): deleted_ids = event.messages

    if deleted_ids:
        for msg_id in deleted_ids:
            for map_key, map_val in list(mapping.items()):
                if map_key.endswith(f"_{msg_id}"):
                    target_channel, target_msg_id = map_val.split("_", 1)
                    try:
                        destination = int(target_channel) if str(target_channel).replace("-","").isdigit() else target_channel
                        await user_client.delete_messages(destination, int(target_msg_id))
                        del config["msg_mapping"][map_key]
                        save_config(config)
                        logging.info(f"🗑️ تم حذف الرسالة بنجاح من القناة الهدف {destination}")
                    except Exception as e: 
                        logging.error(f"خطأ أثناء الحذف: {e}")

async def main():
    commands = [BotCommand(command="start", description="🔄 تشغيل وعرض لوحة التحكم التفاعلية المتقدمة")]
    await bot_client.start(bot_token=bot_token)
    await bot_client(SetBotCommandsRequest(scope=BotCommandScopeDefault(), lang_code="ar", commands=commands))
    await user_client.start()
    print("⚡ البوت الاحترافي المتكامل جاهز ومضمون بنسبة 100% ويعمل الآن بنجاح ⚡")
    await bot_client.run_until_disconnected()

if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())
