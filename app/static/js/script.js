async function sendMessage() {
    const userInput = document.getElementById('user-input');
    const chatBox = document.getElementById('chat-box');
    const typingIndicator = document.getElementById('typing-indicator');
    const message = userInput.value.trim();

    if (message === "") return;

    // Add user message
    const userMsgDiv = document.createElement('div');
    userMsgDiv.className = 'message user-message';
    userMsgDiv.textContent = message;

    // Insert before typing indicator
    chatBox.insertBefore(userMsgDiv, typingIndicator);

    userInput.value = '';
    chatBox.scrollTop = chatBox.scrollHeight;

    // Show Typing
    typingIndicator.classList.remove('hidden');

    // Get lead_id from storage or null
    let lead_id = localStorage.getItem('chat_lead_id');

    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                message: message,
                lead_id: lead_id // Send session ID
            })
        });

        const data = await response.json();

        // Save lead_id if new
        if (data.lead_id) {
            localStorage.setItem('chat_lead_id', data.lead_id);
        }

        // Handle Action
        if (data.action === 'save_lead') {
            // Clear session so next time it is a new user/lead
            localStorage.removeItem('chat_lead_id');
        }

        // Hide Typing
        typingIndicator.classList.add('hidden');

        // Add bot message
        const botMsgDiv = document.createElement('div');
        botMsgDiv.className = 'message bot-message';
        // Replace newlines with <br> for clean formatting
        botMsgDiv.innerHTML = (data.bot_response || data.response).replace(/\n/g, '<br>');

        chatBox.insertBefore(botMsgDiv, typingIndicator);

        // Handle buttons
        if (data.buttons && data.buttons.length > 0) {
            const buttonsDiv = document.createElement('div');
            buttonsDiv.className = 'message bot-message buttons-container';
            data.buttons.forEach(btnText => {
                const btn = document.createElement('button');
                btn.textContent = btnText;
                btn.onclick = () => {
                    document.getElementById('user-input').value = btnText;
                    sendMessage();
                };
                buttonsDiv.appendChild(btn);
            });
            chatBox.insertBefore(buttonsDiv, typingIndicator);
        }

        chatBox.scrollTop = chatBox.scrollHeight;
    } catch (error) {
        console.error('Error:', error);
        typingIndicator.classList.add('hidden');
        
        // Show error to user
        const errorDiv = document.createElement('div');
        errorDiv.className = 'message bot-message';
        errorDiv.style.color = 'red';
        errorDiv.textContent = 'Ошибка соединения. Пожалуйста, обновите страницу.';
        chatBox.insertBefore(errorDiv, typingIndicator);
    }
}

// Allow pressing Enter to send
document.getElementById('user-input').addEventListener('keypress', function (e) {
    if (e.key === 'Enter') {
        sendMessage();
    }
});
