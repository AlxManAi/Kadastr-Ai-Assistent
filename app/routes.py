from flask import Blueprint, render_template, request, jsonify, send_file, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models import Lead, ChatMessage, Service, Setting, User
import requests
import json
import os
import pandas as pd
from datetime import datetime
import re

main_bp = Blueprint('main', __name__)

from app.prompts import get_system_prompt

# --- Auth Routes ---
# ... (Auth routes remain same)

# --- Main Routes ---

@main_bp.route('/')
def index():
    return render_template('index.html')

@main_bp.route('/api/chat', methods=['POST'])
def chat():
    data = request.json
    message = data.get('message', '').strip()
    lead_id = data.get('lead_id')
    state = data.get('state', {})
    action = None
    
    if not message:
        return jsonify({'error': 'Empty message'}), 400
    
    # Session Management: Create Lead if not exists
    if not lead_id:
        try:
            # Create a hollow lead to track session/history
            new_lead = Lead(status='new') # Assuming default fields are nullable
            db.session.add(new_lead)
            db.session.commit()
            lead_id = new_lead.id
        except Exception as e:
            print(f"Session creation error: {e}")
            return jsonify({'error': 'Session error'}), 500

    
    api_key = os.getenv('PERPLEXITY_API_KEY')
    if not api_key:
        return jsonify({'bot_response': 'Error: API Key missing'}), 500

    system_prompt = get_system_prompt()
    
    # Inject current time for context awareness
    now = datetime.now()
    current_time_str = now.strftime("%d.%m.%Y %H:%M") 
    weekday_str = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"][now.weekday()]
    
    system_prompt += f"\n\nСЕГОДНЯ: {current_time_str} ({weekday_str}). Учитывай это при записи."

    # Context construction
    messages = [{"role": "system", "content": system_prompt}]
    
    # Load history from DB if lead_id exists
    if lead_id:
        try:
            # Get last 6 messages to keep context window reasonable
            # Created_at is descending (newest first), so we fetch them, then reverse to chronological order
            history = ChatMessage.query.filter_by(lead_id=lead_id).order_by(ChatMessage.created_at.desc()).limit(6).all()
            
            # We must maintain chronological order: Oldest -> Newest
            for msg in reversed(history):
                # Only add if content exists
                if msg.user_message:
                    messages.append({"role": "user", "content": msg.user_message})
                if msg.bot_response:
                    messages.append({"role": "assistant", "content": msg.bot_response})
            
            # Context Switch: If history exists, tell bot not to greet
            if len(messages) > 1:
                 messages.append({"role": "system", "content": "ВАЖНО: Это продолжение диалога. НЕ ЗДОРОВАЙСЯ СНОВА (Привет/Здравствуйте - запрещено). Сразу отвечай на вопрос пользователя."})
                    
        except Exception as e:
            print(f"History load error: {e}")

    # Append current message
    messages.append({"role": "user", "content": message})

    try:
        url = "https://api.perplexity.ai/chat/completions"
        payload = {
            "model": "sonar-pro",
            "messages": messages
        }
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        
        response = requests.post(url, json=payload, headers=headers, timeout=15)
        response.raise_for_status()
        raw_response = response.json()['choices'][0]['message']['content']
        
        # Cleanup citations and Markdown
        import re
        bot_response = re.sub(r'\[\d+\]', '', raw_response) # Remove citations
        bot_response = bot_response.replace('**', '').replace('__', '').replace('###', '') # Remove Markdown
        bot_response = bot_response.strip()
        
        if '[JSON_LEAD]' in bot_response:
            print(f"DEBUG: JSON detected in: {bot_response}")
            try:
                # Extract JSON content between tags
                json_str = bot_response.split('[JSON_LEAD]')[1].split('[/JSON_LEAD]')[0].strip()
                data = json.loads(json_str)
                print(f"DEBUG: Parsed JSON: {data}")

                if lead_id:
                    lead = Lead.query.get(lead_id)
                    if lead:
                        lead.full_name = data.get('name')
                        lead.phone = data.get('phone')
                        lead.service = data.get('service')
                        lead.preferred_time = data.get('time', '5-10 минут')
                        lead.status = 'confirmed'
                        
                        db.session.commit()
                        send_telegram_notification(lead)
                        print("DEBUG: Lead confirmed and saved.")
            except Exception as e:
                print(f"JSON Parsing Error: {e}")

            # Clean tags from response to hide from user
            bot_response = re.sub(r'\[JSON_LEAD\].*?\[/JSON_LEAD\]', '', bot_response, flags=re.DOTALL)
            bot_response = re.sub(r'\[ACTION:.*?\]', '', bot_response) # Safety cleanup for old tags
            bot_response = bot_response.strip()
            action = 'save_lead'

    except Exception as e:
        print(f"AI Error: {e}")
        bot_response = "Извините, сейчас связь нестабильна. Повторите, пожалуйста?"

    # Save Log
    if lead_id:
        chat_msg = ChatMessage(lead_id=lead_id, user_message=message, bot_response=bot_response)
        db.session.add(chat_msg)
        db.session.commit()

    return jsonify({
        'success': True,
        'bot_response': bot_response,
        'action': action,
        'lead_id': lead_id  # Send ID back to frontend
    })

@main_bp.route('/api/leads', methods=['POST'])
def create_lead():
    # ... (rest is same)
    data = request.json
    try:
        lead = Lead.query.get(data.get('id')) if data.get('id') else Lead()
        
        if 'full_name' in data: lead.full_name = data['full_name']
        if 'phone' in data: lead.phone = data['phone']
        if 'service' in data: lead.service = data['service']
        
        db.session.add(lead)
        db.session.commit()
        
        # Notification (Stub)
        send_telegram_notification(lead)
        
        return jsonify({'success': True, 'lead_id': lead.id})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def send_telegram_notification(lead):
    token = os.getenv('TELEGRAM_BOT_TOKEN')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')
    if not token or not chat_id:
        print("Telegram keys missing")
        return

    text = f"🔥 Новый лид!\nИмя: {lead.full_name}\nТел: {lead.phone}\nУслуга: {lead.service}"
    requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={'chat_id': chat_id, 'text': text})
