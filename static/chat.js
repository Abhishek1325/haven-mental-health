// MindMate Chat - Context-aware chat functionality

let currentAgent = 'draditi';
let messageCount = 0;
let sessionStartTime = Date.now();
let isTyping = false;

const agentGreetings = {
    'draditi': "Hi there! I'm Dr. Aditi, your Chill Therapist. I offer a safe, judgment-free space to discuss sensitive topics, family dynamics, and relationship matters. How are you feeling today?",
    'sushmanani': "Hello beta! I'm Sushma Nani, your Caring Grandmother. I'm here to listen patiently and offer comforting wisdom when you feel overwhelmed. What's on your mind?",
    'vikrambhaiya': "Hey! I'm Vikram Bhaiya, your Gen Z Bhaiya. I'm all about action, discipline, and practical advice to crush your goals. What are we tackling today?",
    'kabir': "Hello. I'm Kabir, your Logical Advisor. I'm here to help you break down emotional overwhelm into logical, strategic steps. What's the situation?",
    'mrsharma': "Beta, I'm Mr. Sharma, your Life Guardian. I care deeply about your well-being, rest, and long-term stability. Tell me, how are things going with you?"
};

// Initialize chat
document.addEventListener('DOMContentLoaded', function() {
    console.log('MindMate Chat initialized');
    
    // Check URL for agent parameter
    const urlParams = new URLSearchParams(window.location.search);
    const agentParam = urlParams.get('agent');
    if (agentParam && agentGreetings[agentParam]) {
        currentAgent = agentParam;
        
        // Update UI to reflect selected agent
        setTimeout(() => {
            document.querySelectorAll('.agent-btn').forEach(btn => {
                btn.classList.remove('active');
            });
            const activeBtn = document.querySelector(`[data-agent="${agentParam}"]`);
            if (activeBtn) activeBtn.classList.add('active');
        }, 100);
    }
    
    // Setup event listeners
    setupEventListeners();
    
    // Update session timer
    updateSessionTimer();
    setInterval(updateSessionTimer, 60000); // Update every minute
    
    // Load existing chat history
    loadChatHistory();
    
    // Focus on input
    document.getElementById('chatInput').focus();
});

function setupEventListeners() {
    const chatInput = document.getElementById('chatInput');
    const sendBtn = document.getElementById('sendBtn');
    
    // Handle Enter key
    chatInput.addEventListener('keydown', function(e) {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });
    
    // Auto-resize textarea
    chatInput.addEventListener('input', function() {
        this.style.height = 'auto';
        this.style.height = Math.min(this.scrollHeight, 120) + 'px';
    });
    
    // Agent selection
    document.querySelectorAll('.agent-btn').forEach(btn => {
        btn.addEventListener('click', function() {
            selectAgent(this.dataset.agent);
        });
    });
}

function selectAgent(agent) {
    if (currentAgent === agent && messageCount > 0) return;
    
    currentAgent = agent;
    
    // Update UI
    document.querySelectorAll('.agent-btn').forEach(btn => {
        btn.classList.remove('active');
    });
    document.querySelector(`[data-agent="${agent}"]`).classList.add('active');
    
    // Show agent change message
    addSystemMessage(`Switched to ${getAgentName(agent)}`);
    
    // Load history for the newly selected agent
    loadChatHistory();
}

function getAgentName(agent) {
    const agentNames = {
        'draditi': 'Dr. Aditi',
        'sushmanani': 'Sushma Nani',
        'vikrambhaiya': 'Vikram Bhaiya',
        'kabir': 'Kabir',
        'mrsharma': 'Mr. Sharma',
        'multi-agent': 'Multi-Agent Team',
        'system': 'System'
    };
    return agentNames[agent] || 'Assistant';
}

function getAgentIcon(agent) {
    const agentIcons = {
        'draditi': 'fas fa-robot',
        'sushmanani': 'fas fa-ear-listen',
        'vikrambhaiya': 'fas fa-user-tie',
        'kabir': 'fas fa-search',
        'mrsharma': 'fas fa-shield-alt',
        'multi-agent': 'fas fa-users',
        'system': 'fas fa-info-circle'
    };
    return agentIcons[agent] || 'fas fa-robot';
}

async function sendMessage() {
    const chatInput = document.getElementById('chatInput');
    const sendBtn = document.getElementById('sendBtn');
    const message = chatInput.value.trim();
    
    if (!message || isTyping) return;
    
    // Clear input and disable send button
    chatInput.value = '';
    chatInput.style.height = 'auto';
    sendBtn.disabled = true;
    isTyping = true;
    
    // Add user message to chat
    addMessage('user', message);
    
    // Show typing indicator
    showTypingIndicator();
    
    try {
        const response = await fetch('/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                message: message,
                agent: currentAgent,
                mood: window.currentMood || null
            })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.error) {
            throw new Error(data.error);
        }
        
        // Add assistant response
        addMessage('assistant', data.response, currentAgent, data.timestamp);
        
    } catch (error) {
        console.error('Error sending message:', error);
        addMessage('assistant', 'I encountered an error. Please try again.', 'assistant');
    } finally {
        // Hide typing indicator and re-enable input
        hideTypingIndicator();
        sendBtn.disabled = false;
        isTyping = false;
        chatInput.focus();
    }
}

function addMessage(role, content, agent = null, timestamp = null) {
    const messagesContainer = document.getElementById('chatMessages');
    const messageDiv = document.createElement('div');
    
    // Format content to handle markdown-style bold text
    const formattedContent = formatMessageContent(content);
    
    const timeString = timestamp ? formatTimestamp(timestamp) : new Date().toLocaleTimeString();
    
    if (role === 'system') {
        messageDiv.className = 'message message-system';
        messageDiv.innerHTML = `
            <div class="message-content" style="display: flex; align-items: center;">
                <i class="${getAgentIcon('system')} me-2" style="color: var(--accent-gold); font-size: 1.5rem;"></i>
                <div>${formattedContent}</div>
            </div>
        `;
    } else {
        messageDiv.className = `message message-${role}`;
        
        let avatarUrl = '';
        if (role === 'user') {
            avatarUrl = "https://api.dicebear.com/7.x/micah/svg?seed=User&backgroundColor=transparent";
        } else {
            const shortName = agent ? getAgentName(agent).split(' ')[0] : 'AI';
            avatarUrl = `https://api.dicebear.com/7.x/micah/svg?seed=${shortName}&backgroundColor=transparent`;
        }

        const avatarHTML = `<img src="${avatarUrl}" alt="Avatar" style="width: 40px; height: 40px; border-radius: 50%; border: 1px solid var(--accent-gold); background: rgba(253, 251, 247, 0.05); object-fit: cover; flex-shrink: 0; ${role === 'user' ? 'margin-left: 10px;' : 'margin-right: 10px;'}">`;
        
        let agentIndicator = '';
        if (role === 'assistant' && agent) {
            agentIndicator = `<div class="agent-indicator agent-${agent}">
                ${getAgentName(agent)}
            </div>`;
        }
        
        if (role === 'user') {
            messageDiv.innerHTML = `
                <div class="message-content">
                    <div>${formattedContent}</div>
                    <div class="message-timestamp">${timeString}</div>
                </div>
                ${avatarHTML}
            `;
        } else {
            messageDiv.innerHTML = `
                ${avatarHTML}
                <div class="message-content">
                    ${agentIndicator}
                    <div>${formattedContent}</div>
                    <div class="message-timestamp">${timeString}</div>
                </div>
            `;
        }
    }
    
    messagesContainer.appendChild(messageDiv);
    scrollToBottom();
    
    // Update message count
    if (role !== 'system') {
        messageCount++;
        updateMessageCount();
    }
}

function addSystemMessage(content) {
    addMessage('system', content);
}

function formatMessageContent(content) {
    // Convert **text** to <strong>text</strong>
    // Handle numbered lists and line breaks
    let formatted = content
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>')
        .replace(/(\d+)\.\s/g, '<br><strong>$1.</strong> ');
    
    // Clean up any double <br> tags at the beginning
    formatted = formatted.replace(/^<br>/, '');
    
    return formatted;
}

function formatTimestamp(timestamp) {
    try {
        const date = new Date(timestamp);
        return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch (e) {
        return new Date().toLocaleTimeString();
    }
}

function showTypingIndicator() {
    document.getElementById('typingIndicator').style.display = 'block';
    scrollToBottom();
}

function hideTypingIndicator() {
    document.getElementById('typingIndicator').style.display = 'none';
}

function scrollToBottom() {
    const messagesContainer = document.getElementById('chatMessages');
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

function updateMessageCount() {
    document.getElementById('messageCount').textContent = messageCount;
}

function updateSessionTimer() {
    const elapsed = Math.floor((Date.now() - sessionStartTime) / 1000 / 60);
    document.getElementById('sessionTime').textContent = `${elapsed}m`;
}

async function loadChatHistory() {
    try {
        const response = await fetch(`/chat/history?agent=${currentAgent}`);
        const data = await response.json();
        
        if (data.error) {
            console.error('Error loading history:', data.error);
            return;
        }
        
        // Clear existing messages except context info
        const messagesContainer = document.getElementById('chatMessages');
        const contextInfo = messagesContainer.querySelector('.context-info');
        messagesContainer.innerHTML = '';
        if (contextInfo) messagesContainer.appendChild(contextInfo);
        
        // Add chat history
        if (data.history && data.history.length > 0) {
            data.history.forEach(msg => {
                if (msg.role === 'user') {
                    addMessage('user', msg.content, null, msg.timestamp);
                } else if (msg.role === 'assistant') {
                    // Try to extract agent from message if available, else default to currentAgent
                    addMessage('assistant', msg.content, msg.agent || currentAgent, msg.timestamp);
                }
            });
            
            addSystemMessage(`Loaded ${data.history.length} previous messages`);
            messageCount = data.history.length;
            updateMessageCount();
        } else {
            // New conversation, show initial greeting
            if (agentGreetings[currentAgent]) {
                addMessage('assistant', agentGreetings[currentAgent], currentAgent);
            }
        }
        
    } catch (error) {
        console.error('Error loading chat history:', error);
        addSystemMessage('Could not load previous conversations');
    }
}

async function clearChat() {
    if (!confirm('Are you sure you want to clear the chat history with this agent? This cannot be undone.')) {
        return;
    }
    
    try {
        const response = await fetch('/chat/clear', { 
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                agent: currentAgent
            })
        });
        const data = await response.json();
        
        if (data.error) {
            throw new Error(data.error);
        }
        
        // Clear UI
        const messagesContainer = document.getElementById('chatMessages');
        messagesContainer.innerHTML = `
            <div class="context-info">
                <i class="fas fa-brain me-2"></i>
                <strong>Your MindMate AI:</strong> I'm here to listen, remember our conversations, and support you completely. I have different companions available, each ready to help in their own special way.
            </div>
        `;
        
        messageCount = 0;
        updateMessageCount();
        sessionStartTime = Date.now();
        
        addSystemMessage('Chat history cleared');
        
        if (agentGreetings[currentAgent]) {
            addMessage('assistant', agentGreetings[currentAgent], currentAgent);
        }
        
    } catch (error) {
        console.error('Error clearing chat:', error);
        addSystemMessage('Failed to clear chat history');
    }
}

async function collaborateAgents() {
    const chatInput = document.getElementById('chatInput');
    const message = chatInput.value.trim();
    
    if (!message) {
        addSystemMessage('Please enter a message first before asking all agents');
        return;
    }
    
    if (isTyping) return;
    
    // Clear input
    chatInput.value = '';
    chatInput.style.height = 'auto';
    isTyping = true;
    
    // Add user message
    addMessage('user', message);
    addSystemMessage('Consulting all therapeutic agents for comprehensive guidance...');
    
    // Show typing indicator
    showTypingIndicator();
    
    try {
        const response = await fetch('/agents/collaborate', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                message: message,
                mood: window.currentMood || null,
                agent: currentAgent
            })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.error) {
            throw new Error(data.error);
        }
        
        // Handle new consolidated response format
        if (data.collaboration && data.response) {
            // Add the consolidated response from the multi-agent team
            addMessage('assistant', data.response, 'multi-agent', data.timestamp);
            addSystemMessage('Multi-agent therapeutic team has provided integrated guidance');
        } else if (data.responses) {
            // Fallback to old format if needed
            const agents = ['sushmanani', 'kabir', 'vikrambhaiya', 'mrsharma'];
            agents.forEach(agent => {
                if (data.responses[agent]) {
                    addMessage('assistant', data.responses[agent], agent, data.timestamp);
                }
            });
            addSystemMessage('All agents have provided their perspectives');
        }
        
    } catch (error) {
        console.error('Error in agent collaboration:', error);
        addSystemMessage('Failed to get comprehensive response. Please try again.');
        addMessage('assistant', 'I\'m having trouble accessing all therapeutic perspectives right now. Please try your question again, or select a specific agent from the sidebar.');
    } finally {
        hideTypingIndicator();
        isTyping = false;
        chatInput.focus();
    }
}

// Helper functions for agent information
function getAgentName(agent) {
    const agentNames = {
        'draditi': 'Dr. Aditi',
        'sushmanani': 'Sushma Nani',
        'vikrambhaiya': 'Vikram Bhaiya',
        'kabir': 'Kabir',
        'mrsharma': 'Mr. Sharma',
        'multi-agent': 'Multi-Agent Team',
        'system': 'System'
    };
    return agentNames[agent] || 'Assistant';
}

function getAgentIcon(agent) {
    const agentIcons = {
        'draditi': 'fas fa-robot',
        'sushmanani': 'fas fa-ear-listen',
        'vikrambhaiya': 'fas fa-user-tie',
        'kabir': 'fas fa-search',
        'mrsharma': 'fas fa-shield-alt',
        'multi-agent': 'fas fa-users',
        'system': 'fas fa-info-circle'
    };
    return agentIcons[agent] || 'fas fa-robot';
}

// Helper function to show alerts/notifications
function showNotification(message, type = 'info') {
    // You can implement a toast notification system here
    console.log(`${type.toUpperCase()}: ${message}`);
}

// Export functions for global access
// --- Wellness Features Playholders ---

function submitMood() {
    const slider = document.getElementById('moodSlider');
    if (slider) {
        console.log("Exit mood:", slider.value);
    }
    const overlay = document.getElementById('moodOverlay');
    if (overlay) overlay.classList.remove('active');
    window.location.href = '/';
}

function showExitMood() {
    const overlay = document.getElementById('moodOverlay');
    if (overlay) overlay.classList.add('active');
}

let recognition = null;
if ('webkitSpeechRecognition' in window) {
    recognition = new webkitSpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.lang = 'en-IN';
    
    recognition.onresult = function(event) {
        const transcript = event.results[0][0].transcript;
        const inputField = document.getElementById('chatInput') || document.getElementById('messageInput');
        if (inputField) {
            inputField.value += (inputField.value ? ' ' : '') + transcript;
            inputField.style.height = 'auto'; // trigger resize if needed
        }
        toggleVoiceInput(true);
    };
    
    recognition.onerror = function(event) {
        console.error('Speech recognition error', event.error);
        toggleVoiceInput(true);
    };
    
    recognition.onend = function() {
        toggleVoiceInput(true);
    };
}

function toggleVoiceInput(forceStop = false) {
    const btn = document.getElementById('voiceBtn') || document.getElementById('voiceButton');
    if (!btn) return;

    if (btn.classList.contains('recording') || forceStop === true) {
        btn.classList.remove('recording');
        btn.innerHTML = '<i class="fas fa-microphone"></i>';
        btn.style.background = 'var(--accent-gold)';
        if (recognition) recognition.stop();
    } else {
        if (!recognition) {
            alert("Speech recognition isn't supported in your browser.");
            return;
        }
        btn.classList.add('recording');
        btn.innerHTML = '<i class="fas fa-stop"></i>';
        btn.style.background = '#ef4444'; // Red for recording
        try {
            recognition.start();
        } catch(e) {
            console.error(e);
            toggleVoiceInput(true);
        }
    }
}


// Export functions for global access
window.sendMessage = sendMessage;
window.loadChatHistory = loadChatHistory;
window.clearChat = clearChat;
window.collaborateAgents = collaborateAgents;
window.activateGroundingMode = activateGroundingMode;
window.deactivateGroundingMode = deactivateGroundingMode;
window.submitMood = submitMood;
window.toggleVoiceInput = toggleVoiceInput;
