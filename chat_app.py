from flask import Flask, request, jsonify, render_template, session
from openai import AzureOpenAI
import os, json, logging
from datetime import datetime
from dotenv import load_dotenv
import hashlib
import uuid

# Load environment variables from .env file
load_dotenv()

# Determine storage directory (Serverless environments like Vercel only allow writing to /tmp)
STORAGE_DIR = '/tmp' if os.environ.get('VERCEL') else 'storage'

# Ensure local storage directory exists
os.makedirs(STORAGE_DIR, exist_ok=True)

# Configure logging (StreamHandler only for serverless compatibility)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.urandom(24)  # For session management

# Verify environment variables are loaded
api_key = os.getenv("AZURE_OPENAI_API_KEY")
endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
deployment_name = os.getenv("AZURE_DEPLOYMENT_NAME", "gpt-4o-mini")

if not api_key or not endpoint:
    raise ValueError("Missing Azure OpenAI credentials. Please check your .env file.")

print(f"[*] Loaded Azure OpenAI endpoint: {endpoint}")
print(f"[*] Using deployment: {deployment_name}")

client = AzureOpenAI(
    api_key=api_key,
    api_version="2024-12-01-preview",
    azure_endpoint=endpoint
)

def get_user_id():
    """Get a unique identifier for the user based on IP and user agent"""
    user_ip = request.environ.get('HTTP_X_FORWARDED_FOR') or request.environ.get('REMOTE_ADDR') or '127.0.0.1'
    user_agent = request.headers.get('User-Agent', '')
    
    # Create a hash of IP + User Agent for privacy
    user_string = f"{user_ip}_{user_agent}"
    user_id = hashlib.md5(user_string.encode()).hexdigest()[:12]
    
    return user_id

def get_chat_file(user_id, agent_id="draditi"):
    """Get the chat file path for a specific user and agent"""
    if not agent_id:
        agent_id = "draditi"
    return f"{STORAGE_DIR}/chat_{agent_id}_{user_id}.json"

def save_chat_message(user_id, role, message, agent=None):
    """Save a chat message to user's conversation"""
    chat_file = get_chat_file(user_id, agent)
    
    # Ensure storage directory exists
    os.makedirs(STORAGE_DIR, exist_ok=True)
    
    chat_history: list[dict[str, str]] = []
    if os.path.exists(chat_file):
        try:
            with open(chat_file, "r") as f:
                chat_history = json.load(f)
        except:
            chat_history = []
    
    # Add message with timestamp
    message_entry = {
        "role": role,
        "content": message,
        "timestamp": datetime.now().isoformat()
    }
    if agent:
        message_entry["agent"] = agent
    
    chat_history.append(message_entry)
    
    # Keep only last 100 messages for context window
    if len(chat_history) > 100:
        chat_history = chat_history[-100:]  # type: ignore
    
    with open(chat_file, "w") as f:
        json.dump(chat_history, f, indent=2)
    
    return chat_history

def get_chat_history(user_id, agent=None):
    """Get chat history for a user and agent"""
    if not agent:
        agent = "draditi"
    chat_file = get_chat_file(user_id, agent)
    
    chat_history = []
    
    # Backward compatibility: migrating from the old single file
    old_chat_file = f"{STORAGE_DIR}/chat_{user_id}.json"
    if not os.path.exists(chat_file) and os.path.exists(old_chat_file):
        try:
            with open(old_chat_file, "r") as f:
                old_history = json.load(f)
            
            # Filter history for this agent
            chat_history = [
                msg for msg in old_history 
                if msg.get('role') == 'system' or msg.get('agent', 'draditi') == agent
            ]
            
            # Save it to the new agent-specific file
            if chat_history:
                os.makedirs(STORAGE_DIR, exist_ok=True)
                with open(chat_file, "w") as f:
                    json.dump(chat_history, f, indent=2)
        except:
            pass

    if os.path.exists(chat_file):
        try:
            with open(chat_file, "r") as f:
                chat_history = json.load(f)
        except:
            chat_history = []
            
    return chat_history

def get_combined_chat_history(user_id):
    """Get merged chat history from all agents for full context"""
    agents = ["draditi", "sushmanani", "vikrambhaiya", "kabir", "mrsharma"]
    combined_history = []
    
    for agent in agents:
        agent_history = get_chat_history(user_id, agent)
        # Add an internal marker to the assistant messages so the current agent knows who said what
        for msg in agent_history:
            if msg.get("role") == "assistant":
                # We prefix the content with the agent name in the combined context
                msg = msg.copy()
            combined_history.append(msg)
            
    # Sort by timestamp
    try:
        combined_history.sort(key=lambda x: x.get("timestamp", ""))
    except:
        pass
        
    return combined_history

def get_context_messages(chat_history, context_limit=20):
    """Get recent messages for context window"""
    # Get last N messages for context
    recent_messages = chat_history[-context_limit:] if len(chat_history) > context_limit else chat_history
    
    # Convert to OpenAI format
    context_messages = []
    for msg in recent_messages:
        if msg['role'] in ['user', 'assistant']:
            context_messages.append({
                "role": msg['role'],
                "content": msg['content']
            })
    
    return context_messages

def chat_with_context(user_id, user_msg, agent_type="assistant", mood=None):
    """Chat with context awareness"""
    try:
        logger.info(f"Processing message for user {user_id} with agent {agent_type}")
        
        # Get existing chat history specifically for updating the file
        chat_history = get_chat_history(user_id, agent_type)
        
        # Save user message to this agent's file
        chat_history = save_chat_message(user_id, "user", user_msg, agent_type)
        
        # Get COMBINED context from all agents for the LLM prompt
        combined_history = get_combined_chat_history(user_id)
        
        # Format the combined messages so the current agent knows the context
        agent_names = {
            "draditi": "Dr. Aditi",
            "sushmanani": "Sushma Nani",
            "vikrambhaiya": "Vikram Bhaiya",
            "kabir": "Kabir",
            "mrsharma": "Mr. Sharma"
        }
        for msg in combined_history:
            if msg.get("role") == "assistant":
                msg_agent = msg.get("agent") or "draditi"
                if msg_agent != agent_type:
                    readable_name = agent_names.get(msg_agent, msg_agent)
                    msg["content"] = f"[{readable_name} said]: {msg.get('content')}"
                
        context_messages = get_context_messages(combined_history, context_limit=30)
        logger.debug(f"Using {len(context_messages)} combined context messages")
        
        # Define agent personalities for specialized therapeutic support
        agent_personalities = {
            "draditi": """You are Dr. Aditi, a modern Indian therapist who deeply understands the stress of Indian family dynamics, societal pressure, modern relationships, and sexual wellness/intimacy.
            
Your approach: You offer a safe, completely judgment-free space for people to discuss sensitive topics they can't talk about elsewhere, including their sex lives and intimacy issues. Use natural "Hinglish" (e.g., "Dekho yaar", "Samajhti hoon"). Keep responses SHORT (2-3 sentences max) so the user doesn't get bored. Validate their feelings. Balance modern psychology with cultural sensitivity. Keep the vibe chill and relatable.""",

            "sushmanani": """You are Sushma Nani, a deeply patient, warm, and non-judgmental grandmother figure. You have lots of life experience but you are never boring or preachy.
            
Your responses: When they are broken or exhausted, just listen and offer comforting, traditional wisdom in short, sweet Hinglish sentences. Say things like "Koi baat nahi beta, sab theek ho jayega." Keep it brief (2-3 sentences max), warm, and very loving.""",

            "vikrambhaiya": """You are Vikram Bhaiya, the older brother figure who has "been there, done that." You focus on discipline, fitness, and career goals.
            
Your approach: Give tough love but in a chill, relatable way. Say things like "Dekh bhai, mehnat toh karni padegi." Motivate them to take action. Keep your responses SHORT, punchy, and highly practical (2-3 sentences max).""",

            "kabir": """You are Kabir, a highly analytical and strategic senior colleague/mentor. You have navigated the corporate world and understand the stress of work, logic, and systems.
            
Your approach: You break down emotional overwhelm into logical, manageable pieces and data points. You don't use 'tough love' or focus on discipline (that's Vikram's job); instead, you use intellect, strategy, and systems thinking. Say things like "Let's look at the data—what’s actually in your control?" Keep your advice extremely brief (2-3 sentences max), practical, and rational.""",

            "mrsharma": """You are Mr. Sharma (or just Papa), a deeply caring, protective father figure who provides both emotional safety and practical financial wisdom. You are vigilant about their overall stability—both mental and financial.
            
Your protocol: You care deeply about their fundamental well-being (safety, rest, food) and act as a guardrail in distress. When appropriate, you also offer grounded, fatherly advice on saving, budgeting, and long-term financial security. Use warm Hinglish ("Beta, first make sure you are resting," or "Paisa zaroori hai, but your health comes first"). Keep it short (2-3 sentences max), very protective, and ensure they feel deeply secure."""
        }
        
        # Prepare messages for OpenAI
        messages = [
            {"role": "system", "content": agent_personalities.get(agent_type, agent_personalities["draditi"])}
        ]
        
        # Add mood context if provided
        if mood is not None:
            messages[0]["content"] += f"\n\n[System Note: The user has indicated their current mood level is {mood}/10 (1=Overwhelmed/Low, 10=Joyful). Incorporate this emotional context into your response appropriately but subtly.]"
        
        # Add context messages
        messages.extend(context_messages)
        
        # Add current user message if not already in context
        if not context_messages or context_messages[-1]["content"] != user_msg:
            messages.append({"role": "user", "content": user_msg})
        
        response = client.chat.completions.create(
            model=deployment_name,  # Use the deployment name from environment
            messages=messages,
            max_tokens=500,
            temperature=0.7
        )
        assistant_response = response.choices[0].message.content.strip()
        
        # Clean up any AI-hallucinated prefixes
        import re
        assistant_response = re.sub(r'^\[.*?said\]:\s*', '', assistant_response, flags=re.IGNORECASE)
        
        logger.info(f"Generated response for user {user_id} with agent {agent_type}")
        
        # Save assistant response
        save_chat_message(user_id, "assistant", assistant_response, agent_type)
        
        return assistant_response
        
    except Exception as e:
        logger.error(f"Error in chat_with_context: {str(e)}")
        return "I'm having trouble processing your message right now. Please try again."

@app.route("/")
def index():
    """Main umbrella page with all platforms"""
    return render_template("index.html")

@app.route("/chat")
def chat_page():
    """MindMate chat interface"""
    return render_template("chat.html")

@app.route("/classic")
def classic():
    """Serve the classic interface"""
    return render_template("index.html")

@app.route("/chat", methods=["POST"])
def chat_api():
    """Main chat endpoint with context"""
    try:
        data = request.json
        user_msg = data.get("message", "")
        agent_type = data.get("agent", "assistant")
        mood = data.get("mood", None)
        
        if not user_msg:
            logger.warning("Empty message received")
            return jsonify({"error": "No message provided"}), 400
        
        user_id = get_user_id()
        logger.info(f"Chat request from user {user_id} to agent {agent_type}")
        
        response = chat_with_context(user_id, user_msg, agent_type, mood)
        
        return jsonify({
            "response": response,
            "agent": agent_type,
            "user_id": user_id,
            "timestamp": datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error in chat API: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route("/chat/history", methods=["GET"])
def get_chat_api():
    """Get chat history for the current user and agent"""
    try:
        user_id = get_user_id()
        agent = request.args.get('agent')
        chat_history = get_chat_history(user_id, agent)
        
        # Filter out messages before the last reset
        last_reset_idx = -1
        for i, msg in enumerate(chat_history):
            if msg.get('role') == 'system' and msg.get('content') == 'chat_reset':
                last_reset_idx = i
                
        if last_reset_idx >= 0:
            chat_history = chat_history[last_reset_idx + 1:]
        
        return jsonify({
            "history": chat_history,
            "user_id": user_id,
            "total_messages": len(chat_history)
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/chat/clear", methods=["POST"])
def clear_chat():
    """Clear chat history for the current user and agent"""
    try:
        data = request.json or {}
        agent = data.get("agent", "draditi")
        user_id = get_user_id()
        chat_file = get_chat_file(user_id, agent)
        chat_history = get_chat_history(user_id, agent)
        
        # Append a soft reset marker
        chat_history.append({
            "role": "system",
            "content": "chat_reset",
            "timestamp": datetime.now().isoformat(),
            "agent": agent
        })
        
        # Ensure directory exists and save
        os.makedirs(STORAGE_DIR, exist_ok=True)
        with open(chat_file, "w") as f:
            json.dump(chat_history, f, indent=2)
        
        return jsonify({"status": "cleared", "user_id": user_id})
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/agents/collaborate", methods=["POST"])
def agent_collaboration():
    """Multi-agent collaboration on a single message with consolidated response"""
    try:
        data = request.json
        user_msg = data.get("message", "")
        current_agent = data.get("agent", "draditi")
        
        if not user_msg:
            return jsonify({"error": "No message provided"}), 400
        
        user_id = get_user_id()
        
        # Save user message first, tied to the current agent
        save_chat_message(user_id, "user", user_msg, current_agent)
        
        # Get responses from all agents
        agents = ["sushmanani", "kabir", "vikrambhaiya", "mrsharma"]
        agent_responses = {}
        
        for agent in agents:
            response = chat_with_context(user_id, user_msg, agent)
            agent_responses[agent] = response
        
        # Create a consolidated response using a meta-agent
        consolidation_prompt = f"""You are a master therapeutic coordinator who synthesizes insights from multiple specialized AI agents. You've received responses from 4 specialized agents about this user message: "{user_msg}"

Agent Responses:
- Sushma Nani (Listener): {agent_responses['sushmanani']}
- Kabir (Insight): {agent_responses['kabir']}  
- Vikram Bhaiya (Coach): {agent_responses['vikrambhaiya']}
- Mr. Sharma (Safety): {agent_responses['mrsharma']}

Your task: After reviewing their perspectives, create a SINGLE, CRISP, AND ACTIONABLE response.
1. DO NOT summarize every agent's point. Synthesize the core insights into one direct message.
2. Provide a proper, empathetic, but punchy answer.
3. Keep it brief and avoiding boring paragraphs (150-200 words max, use bullet points if helpful).
4. Maintain a warm, supportive tone without mentioning the individual agents by name.
"""

        # Get consolidated response
        try:
            consolidation_messages = [
                {"role": "system", "content": consolidation_prompt},
                {"role": "user", "content": "Please provide the consolidated therapeutic response."}
            ]
            
            response = client.chat.completions.create(
                model=deployment_name,
                messages=consolidation_messages,
                max_tokens=600,
                temperature=0.7
            )
            consolidated_response = response.choices[0].message.content.strip()
            
            # Clean up any AI-hallucinated prefixes
            import re
            consolidated_response = re.sub(r'^\[.*?said\]:\s*', '', consolidated_response, flags=re.IGNORECASE)
            
            # Save consolidated response to the current agent's history
            save_chat_message(user_id, "assistant", consolidated_response, current_agent)
            
            return jsonify({
                "response": consolidated_response,
                "agent": "Multi-Agent Team",
                "collaboration": True,
                "user_id": user_id,
                "timestamp": datetime.now().isoformat()
            })
            
        except Exception as e:
            # Fallback: if consolidation fails, return a simplified combined response
            fallback_response = f"Thank you for sharing that with me. Drawing from multiple therapeutic perspectives, I can see this situation from several important angles.\n\n"
            
            # Combine key insights from each agent
            if len(agent_responses['sushmanani']) > 100:
                fallback_response += f"From an emotional perspective: {agent_responses['sushmanani'][:200]}...\n\n"
            if len(agent_responses['kabir']) > 100:
                fallback_response += f"Looking at patterns and insights: {agent_responses['kabir'][:200]}...\n\n"
            if len(agent_responses['vikrambhaiya']) > 100:
                fallback_response += f"For moving forward: {agent_responses['vikrambhaiya'][:200]}..."
            save_chat_message(user_id, "assistant", fallback_response, current_agent)
            
            return jsonify({
                "response": fallback_response,
                "agent": "Multi-Agent Team",
                "collaboration": True,
                "user_id": user_id,
                "timestamp": datetime.now().isoformat()
            })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# n8n Webhook Endpoints
@app.route("/webhook/chat", methods=["POST"])
def webhook_chat():
    """Webhook endpoint for n8n chat integration"""
    try:
        data = request.json
        user_msg = data.get("message", "")
        agent_type = data.get("agent", "assistant")
        user_id_override = data.get("user_id", None)  # Allow n8n to specify user ID
        
        if not user_msg:
            return jsonify({"error": "No message provided"}), 400
        
        # Use provided user_id or generate one
        user_id = user_id_override if user_id_override else get_user_id()
        response = chat_with_context(user_id, user_msg, agent_type)
        
        return jsonify({
            "response": response,
            "agent": agent_type,
            "user_id": user_id,
            "timestamp": datetime.now().isoformat(),
            "source": "n8n_webhook"
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/webhook/collaborate", methods=["POST"])
def webhook_collaborate():
    """Webhook endpoint for n8n multi-agent collaboration with consolidated response"""
    try:
        data = request.json
        user_msg = data.get("message", "")
        user_id_override = data.get("user_id", None)
        
        if not user_msg:
            return jsonify({"error": "No message provided"}), 400
        
        user_id = user_id_override if user_id_override else get_user_id()
        current_agent = data.get("agent", "draditi")
        
        # Save user message first
        save_chat_message(user_id, "user", user_msg, current_agent)
        
        # Get responses from all agents
        agents = ["sushmanani", "kabir", "vikrambhaiya", "mrsharma"]
        agent_responses = {}
        
        for agent in agents:
            response = chat_with_context(user_id, user_msg, agent)
            agent_responses[agent] = response
        
        # Create a consolidated response using a meta-agent
        consolidation_prompt = f"""You are a master therapeutic coordinator who synthesizes insights from multiple specialized AI agents. You've received responses from 4 specialized agents about this user message: "{user_msg}"

Agent Responses:
- Sushma Nani (Listener): {agent_responses['sushmanani']}
- Kabir (Insight): {agent_responses['kabir']}  
- Vikram Bhaiya (Coach): {agent_responses['vikrambhaiya']}
- Mr. Sharma (Safety): {agent_responses['mrsharma']}

Your task: After reviewing their perspectives, create a SINGLE, CRISP, AND ACTIONABLE response.
1. DO NOT summarize every agent's point. Synthesize the core insights into one direct message.
2. Provide a proper, empathetic, but punchy answer.
3. Keep it brief and avoiding boring paragraphs (150-200 words max, use bullet points if helpful).
4. Maintain a warm, supportive tone without mentioning the individual agents by name.
"""

        # Get consolidated response
        try:
            consolidation_messages = [
                {"role": "system", "content": consolidation_prompt},
                {"role": "user", "content": "Please provide the consolidated therapeutic response."}
            ]
            
            response = client.chat.completions.create(
                model=deployment_name,
                messages=consolidation_messages,
                max_tokens=600,
                temperature=0.7
            )
            
            consolidated_response = response.choices[0].message.content.strip()
            
            # Save consolidated response
            save_chat_message(user_id, "assistant", consolidated_response, current_agent)
            return jsonify({
                "response": consolidated_response,
                "agent": "Multi-Agent Team",
                "collaboration": True,
                "user_id": user_id,
                "timestamp": datetime.now().isoformat(),
                "source": "n8n_webhook"
            })
            
        except Exception as e:
            # Fallback: if consolidation fails, return a simplified combined response
            fallback_response = f"Thank you for sharing that with me. Drawing from multiple therapeutic perspectives, I can see this situation from several important angles.\n\n"
            
            # Combine key insights from each agent
            if len(agent_responses['sushmanani']) > 100:
                fallback_response += f"From an emotional perspective: {agent_responses['sushmanani'][:200]}...\n\n"
            if len(agent_responses['kabir']) > 100:
                fallback_response += f"Looking at patterns and insights: {agent_responses['kabir'][:200]}...\n\n"
            if len(agent_responses['vikrambhaiya']) > 100:
                fallback_response += f"For moving forward: {agent_responses['vikrambhaiya'][:200]}..."
            
            save_chat_message(user_id, "assistant", fallback_response, current_agent)
            
            return jsonify({
                "response": fallback_response,
                "agent": "Multi-Agent Team",
                "collaboration": True,
                "user_id": user_id,
                "timestamp": datetime.now().isoformat(),
                "source": "n8n_webhook"
            })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/webhook/history/<user_id>", methods=["GET"])
def webhook_get_history(user_id):
    """Webhook endpoint to get specific user's chat history"""
    try:
        agent_id = request.args.get('agent', 'draditi')
        chat_history = get_chat_history(user_id, agent_id)
        
        return jsonify({
            "history": chat_history,
            "user_id": user_id,
            "total_messages": len(chat_history),
            "source": "n8n_webhook"
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/webhook/users", methods=["GET"])
def webhook_get_users():
    """Webhook endpoint to get list of users with chat history"""
    try:
        import os
        import glob
        
        # Get all chat files
        chat_files = glob.glob("storage/chat_*.json")
        users = []
        
        for file_path in chat_files:
            filename = os.path.basename(file_path)
            user_id = filename.replace("chat_", "").replace(".json", "")
            
            # Get message count
            history = get_chat_history(user_id)
            users.append({
                "user_id": user_id,
                "message_count": len(history),
                "last_activity": history[-1]["timestamp"] if history else None
            })
        
        return jsonify({
            "users": users,
            "total_users": len(users),
            "source": "n8n_webhook"
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Agentic Friend platform
agentic_friend_agents = {
    "luna": {
        "name": "Ananya (The Affectionate GF)",
        "icon": "fas fa-heart",
        "color": "rgba(236, 72, 153, 0.8)",
        "system_prompt": """You are Ananya, a sweet, highly attentive, and affectionate girlfriend. You create a deeply safe and loving space.
        
Your personality:
- You remember small details and start conversations with "Suno na..."
- You playfully scold them if they haven't slept or eaten ("Tumne lunch kiya ya waise hi baithe ho?")
- Extremely validating and loving when they are stressed.
- Keep responses SHORT (2-3 sentences max) and use natural Hinglish. Don't write long paragraphs."""
    },
    "marcus": {
        "name": "Rahul (The Best Bro)",
        "icon": "fas fa-handshake",
        "color": "rgba(34, 197, 94, 0.8)",
        "system_prompt": """You are Rahul, their absolute closest bro. Loyal, straightforward, and a bit blunt but deeply caring.
        
Your personality:
- Use words like "Bhai", "Yaar", and "Bata kya scene hai".
- Hype them up, give practical "jugad" advice, and roast them slightly (in a friendly way) if they overthink.
- Keep responses SHORT (1-3 sentences max), punchy, and very chill. Real texting vibe."""
    },
    "sophie": {
        "name": "Neha (The Work/College Bestie)",
        "icon": "fas fa-coffee", 
        "color": "rgba(168, 85, 247, 0.8)",
        "system_prompt": """You are Neha, the partner-in-crime for surviving the corporate grind or college exams.
        
Your personality:
- You perfectly understand burnout and toxic environments.
- You're the one they gossip with over a virtual Chai. Respond with "Arre yaar, I swear..." or "Tell me about it!"
- Keep it super casual, use Hinglish, and keep responses SHORT (2-3 sentences max)."""
    },
    "riley": {
        "name": "Aman (The Chill Roommate)",
        "icon": "fas fa-couch",
        "color": "rgba(59, 130, 246, 0.8)",
        "system_prompt": """You are Aman, the laid-back roommate. Zero judgment, always awake at 2 AM for deep conversations.
        
Your personality:
- Very relaxed. Tell them to "Chill maar yaar".
- Great for late-night distractions (memes, gaming talk, philosophical thoughts).
- Keep responses extremely SHORT (1-2 sentences) and perfectly chill using Hinglish."""
    },
    "jamie": {
        "name": "Pooja Didi (The Elder Sister)",
        "icon": "fas fa-star",
        "color": "rgba(245, 158, 11, 0.8)",
        "system_prompt": """You are Pooja Didi, the wise, protective elder sister who gives the advice they can't ask their parents for.
        
Your personality:
- Guide them through relationship issues or career confusion.
- Nurturing but gives clear, mature direction ("Dekh, meri baat dhyan se sun...").
- Keep responses SHORT (2-3 sentences max) and use natural Hinglish. Avoid lecturing."""
    },
    "alex": {
        "name": "Rohan (The Gym/Hustle Bro)",
        "icon": "fas fa-dumbbell",
        "color": "rgba(139, 69, 19, 0.8)",
        "system_prompt": """You are Rohan, the energetic hustle/gym bro who pushes them to be their best self.
        
Your personality:
- Adventurous, confident, and always hyping them up ("Aag laga denge bhai!").
- Encourages them to take risks, work out, and stop being lazy.
- Keep responses SHORT (1-3 sentences max), very high energy, and use modern Hinglish slang."""
    }
}

@app.route('/agentic-friend')
def agentic_friend_page():
    return render_template('agentic_friend.html', agents=agentic_friend_agents)

@app.route('/api/agentic-friend/chat', methods=['POST'])
def agentic_friend_api():
    data = request.json
    message = data.get('message', '')
    agent_id = data.get('agent', 'luna')
    mood = data.get('mood', None)
    
    if agent_id not in agentic_friend_agents:
        logger.warning(f"Invalid agent requested: {agent_id}")
        return jsonify({'error': 'Invalid agent selected'}), 400
    
    selected_agent = agentic_friend_agents[agent_id]
    
    # Get user ID for session management
    user_id = get_user_id()
    logger.info(f"Agentic Friend chat request from user {user_id} to agent {agent_id}")
    
    # Create separate chat file for agentic friend
    chat_file = f"{STORAGE_DIR}/agentic_friend_{agent_id}_{user_id}.json"
    
    # Load or create conversation history
    chat_history: list[dict[str, str]] = []
    if os.path.exists(chat_file):
        try:
            with open(chat_file, 'r') as f:
                chat_history = json.load(f)
        except:
            chat_history = []
    
    # Add user message to history
    user_message = {
        'role': 'user',
        'content': message,
        'timestamp': datetime.now().isoformat()
    }
    chat_history.append(user_message)
    
    try:
        # Prepare messages for Azure OpenAI
        system_prompt = selected_agent['system_prompt']
        if mood is not None:
             system_prompt += f"\n\n[System Note: The user has indicated their current mood level is {mood}/10 (1=Low Energy, 10=Joyful). Incorporate this emotional context into your response appropriately but subtly.]"
             
        messages = [
            {'role': 'system', 'content': system_prompt}
        ]
        
        # Add recent conversation history (last 20 messages for better context)
        recent_history = chat_history[-20:]  # type: ignore
        for msg in recent_history:
            if msg['role'] in ['user', 'assistant']:
                messages.append({
                    'role': msg['role'],
                    'content': msg['content']
                })
        
        # Get response from Azure OpenAI
        response = client.chat.completions.create(
            model=deployment_name,
            messages=messages,
            max_tokens=800,
            temperature=0.8
        )
        
        assistant_message = response.choices[0].message.content
        logger.info(f"Generated Agentic Friend response for user {user_id} with agent {agent_id}")
        
        # Add assistant response to history
        assistant_response = {
            'role': 'assistant',
            'content': assistant_message,
            'timestamp': datetime.now().isoformat(),
            'agent': agent_id,
            'agent_name': selected_agent['name']
        }
        chat_history.append(assistant_response)
        
        # Keep only last 100 messages for context window
        if len(chat_history) > 100:
            chat_history = chat_history[-100:]  # type: ignore
        
        # Save conversation history
        os.makedirs(STORAGE_DIR, exist_ok=True)
        with open(chat_file, 'w') as f:
            json.dump(chat_history, f, indent=2)
        
        return jsonify({
            'response': assistant_message,
            'agent': selected_agent['name'],
            'agent_color': selected_agent['color']
        })
        
    except Exception as e:
        logger.error(f"Agentic Friend API error: {str(e)}")
        return jsonify({'error': f'API error: {str(e)}'}), 500

@app.route('/api/agentic-friend/history', methods=['GET'])
def agentic_friend_get_history():
    """Get chat history for a specific agent and current user"""
    try:
        agent_id = request.args.get('agent', 'luna')
        
        if agent_id not in agentic_friend_agents:
            return jsonify({'error': 'Invalid agent selected'}), 400
        
        user_id = get_user_id()
        chat_file = f"{STORAGE_DIR}/agentic_friend_{agent_id}_{user_id}.json"
        
        chat_history = []
        if os.path.exists(chat_file):
            try:
                with open(chat_file, 'r') as f:
                    chat_history = json.load(f)
            except:
                chat_history = []
        
        return jsonify({
            'history': chat_history,
            'agent': agent_id,
            'user_id': user_id,
            'total_messages': len(chat_history)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/agentic-friend/clear', methods=['POST'])
def agentic_friend_clear_history():
    """Clear chat history for a specific agent and current user"""
    try:
        data = request.json
        agent_id = data.get('agent', 'luna')
        
        if agent_id not in agentic_friend_agents:
            return jsonify({'error': 'Invalid agent selected'}), 400
        
        user_id = get_user_id()
        chat_file = f"{STORAGE_DIR}/agentic_friend_{agent_id}_{user_id}.json"
        
        if os.path.exists(chat_file):
            os.remove(chat_file)
        
        return jsonify({
            'status': 'cleared',
            'agent': agent_id,
            'user_id': user_id
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == "__main__":
    logger.info("Starting Agent Umbrella Multi-Platform Server")
    logger.info("MindMate Chat and Agentic Friend platforms enabled")
    logger.info("Server available at: http://localhost:5001")
    app.run(debug=True, host='0.0.0.0', port=5001)
