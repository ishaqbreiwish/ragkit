"""
Component generator for RAGKit - creates React and Django components for easy integration.
"""

import os
import json
from pathlib import Path
from typing import Dict, Any, Optional

class ComponentGenerator:
    """Generates React and Django components for RAGKit integration."""
    
    def __init__(self, output_dir: str = "generated_components"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
    
    def generate_react_component(self, api_url: str = "http://localhost:8000", 
                               component_name: str = "RAGChat") -> str:
        """Generate a React component for RAG chat integration."""
        
        react_component = '''
import React, {{ useState, useEffect, useRef }} from 'react';
import './{component_name}.css';

interface Message {{
    id: string;
    role: 'user' | 'assistant';
    content: string;
    timestamp: string;
    sources?: Array<{{
        content: string;
        score: number;
        index: number;
    }}>;
}}

interface ChatResponse {{
    response: string;
    conversation_id: number;
    message_id: number;
    sources: Array<{{
        content: string;
        score: number;
        index: number;
    }}>;
    tokens_used: number;
    response_time_ms: number;
}}

interface {component_name}Props {{
    apiUrl?: string;
    sessionId?: string;
    onMessageSend?: (message: string) => void;
    onResponseReceived?: (response: ChatResponse) => void;
    className?: string;
    placeholder?: string;
    maxHeight?: string;
}}

export const {component_name}: React.FC<{component_name}Props> = ({{
    apiUrl = '{api_url}',
    sessionId,
    onMessageSend,
    onResponseReceived,
    className = '',
    placeholder = 'Type your message...',
    maxHeight = '500px'
}}) => {{
    const [messages, setMessages] = useState<Message[]>([]);
    const [inputValue, setInputValue] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [conversationId, setConversationId] = useState<number | null>(null);
    const [topK, setTopK] = useState(5);
    const [useHistory, setUseHistory] = useState(true);
    
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const currentSessionId = sessionId || `session_${{Math.random().toString(36).substr(2, 9)}}`;
    
    const scrollToBottom = () => {{
        messagesEndRef.current?.scrollIntoView({{ behavior: 'smooth' }});
    }};
    
    useEffect(() => {{
        scrollToBottom();
    }}, [messages]);
    
    const sendMessage = async () => {{
        if (!inputValue.trim() || isLoading) return;
        
        const userMessage: Message = {{
            id: Date.now().toString(),
            role: 'user',
            content: inputValue,
            timestamp: new Date().toISOString()
        }};
        
        setMessages(prev => [...prev, userMessage]);
        setInputValue('');
        setIsLoading(true);
        
        if (onMessageSend) {{
            onMessageSend(inputValue);
        }}
        
        try {{
            const response = await fetch(`${{apiUrl}}/api/chat`, {{
                method: 'POST',
                headers: {{
                    'Content-Type': 'application/json',
                }},
                body: JSON.stringify({{
                    message: userMessage.content,
                    session_id: currentSessionId,
                    conversation_id: conversationId,
                    use_history: useHistory,
                    top_k: topK
                }})
            }});
            
            if (!response.ok) {{
                throw new Error(`HTTP error! status: ${{response.status}}`);
            }}
            
            const data: ChatResponse = await response.json();
            
            const assistantMessage: Message = {{
                id: data.message_id.toString(),
                role: 'assistant',
                content: data.response,
                timestamp: new Date().toISOString(),
                sources: data.sources
            }};
            
            setMessages(prev => [...prev, assistantMessage]);
            setConversationId(data.conversation_id);
            
            if (onResponseReceived) {{
                onResponseReceived(data);
            }}
            
        }} catch (error) {{
            console.error('Error sending message:', error);
            const errorMessage: Message = {{
                id: Date.now().toString(),
                role: 'assistant',
                content: 'Sorry, I encountered an error. Please try again.',
                timestamp: new Date().toISOString()
            }};
            setMessages(prev => [...prev, errorMessage]);
        }} finally {{
            setIsLoading(false);
        }}
    }};
    
    const handleKeyPress = (e: React.KeyboardEvent) => {{
        if (e.key === 'Enter' && !e.shiftKey) {{
            e.preventDefault();
            sendMessage();
        }}
    }};
    
    const newConversation = () => {{
        setMessages([]);
        setConversationId(null);
    }};
    
    return (
        <div className={`rag-chat-container ${{className}}`}}>
            <div className="rag-chat-header">
                <h3>RAGKit Chat</h3>
                <div className="rag-chat-controls">
                    <label>
                        Top-K: 
                        <input
                            type="number"
                            value={{topK}}
                            onChange={(e) => setTopK(parseInt(e.target.value))}
                            min="1"
                            max="20"
                            className="rag-control-input"
                        />
                    </label>
                    <label>
                        <input
                            type="checkbox"
                            checked={{useHistory}}
                            onChange={(e) => setUseHistory(e.target.checked)}
                        />
                        Use History
                    </label>
                    <button onClick={{newConversation}} className="rag-btn rag-btn-secondary">
                        New Chat
                    </button>
                </div>
            </div>
            
            <div className="rag-chat-messages" style={{maxHeight}}>
                {{messages.map((message) => (
                    <div key={{message.id}} className={`rag-message rag-message-${{message.role}}`}}>
                        <div className="rag-message-content">
                            {{message.content}}
                        </div>
                        {{message.sources && message.sources.length > 0 && (
                            <div className="rag-message-sources">
                                <strong>Sources:</strong>
                                {{message.sources.map((source, index) => (
                                    <div key={{index}} className="rag-source-item">
                                        [{{source.index}}] {{source.content.substring(0, 100)}}...
                                    </div>
                                ))}}
                            </div>
                        )}}
                        <div className="rag-message-timestamp">
                            {{new Date(message.timestamp).toLocaleTimeString()}}
                        </div>
                    </div>
                ))}}
                {{isLoading && (
                    <div className="rag-message rag-message-assistant">
                        <div className="rag-message-content">
                            <div className="rag-loading">
                                <div className="rag-spinner"></div>
                                Thinking...
                            </div>
                        </div>
                    </div>
                )}}
                <div ref={{messagesEndRef}} />
            </div>
            
            <div className="rag-chat-input">
                <textarea
                    value={{inputValue}}
                    onChange={(e) => setInputValue(e.target.value)}
                    onKeyPress={{handleKeyPress}}
                    placeholder={{placeholder}}
                    className="rag-input-field"
                    rows={3}
                />
                <button
                    onClick={{sendMessage}}
                    disabled={{isLoading || !inputValue.trim()}}
                    className="rag-btn rag-btn-primary"
                >
                    {{isLoading ? 'Sending...' : 'Send'}}
                </button>
            </div>
        </div>
    );
}};

export default {component_name};
'''
        
        # Write React component
        component_path = self.output_dir / f"{component_name}.tsx"
        component_path.write_text(react_component, encoding='utf-8')
        
        # Generate CSS
        css_content = self._generate_react_css()
        css_path = self.output_dir / f"{component_name}.css"
        css_path.write_text(css_content, encoding='utf-8')
        
        return str(component_path)
    
    def _generate_react_css(self) -> str:
        """Generate CSS for the React component."""
        return '''
.rag-chat-container {
    display: flex;
    flex-direction: column;
    height: 100%;
    border: 1px solid #e0e0e0;
    border-radius: 8px;
    background: #ffffff;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

.rag-chat-header {
    padding: 16px;
    border-bottom: 1px solid #e0e0e0;
    background: #f8f9fa;
    border-radius: 8px 8px 0 0;
}

.rag-chat-header h3 {
    margin: 0 0 12px 0;
    color: #333;
    font-size: 18px;
    font-weight: 600;
}

.rag-chat-controls {
    display: flex;
    gap: 16px;
    align-items: center;
    flex-wrap: wrap;
}

.rag-chat-controls label {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 14px;
    color: #666;
}

.rag-control-input {
    width: 60px;
    padding: 4px 8px;
    border: 1px solid #ddd;
    border-radius: 4px;
    font-size: 14px;
}

.rag-chat-messages {
    flex: 1;
    overflow-y: auto;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.rag-message {
    max-width: 80%;
    padding: 12px 16px;
    border-radius: 12px;
    word-wrap: break-word;
}

.rag-message-user {
    align-self: flex-end;
    background: #007bff;
    color: white;
    margin-left: 20%;
}

.rag-message-assistant {
    align-self: flex-start;
    background: #f8f9fa;
    border: 1px solid #e9ecef;
    margin-right: 20%;
}

.rag-message-content {
    margin-bottom: 8px;
    line-height: 1.4;
}

.rag-message-sources {
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid #e9ecef;
    font-size: 12px;
    color: #6c757d;
}

.rag-source-item {
    margin: 2px 0;
    padding: 2px 0;
}

.rag-message-timestamp {
    font-size: 11px;
    color: #999;
    text-align: right;
    margin-top: 4px;
}

.rag-loading {
    display: flex;
    align-items: center;
    gap: 8px;
    color: #666;
}

.rag-spinner {
    width: 16px;
    height: 16px;
    border: 2px solid #f3f3f3;
    border-top: 2px solid #007bff;
    border-radius: 50%;
    animation: spin 1s linear infinite;
}

@keyframes spin {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
}

.rag-chat-input {
    padding: 16px;
    border-top: 1px solid #e0e0e0;
    display: flex;
    gap: 12px;
    align-items: flex-end;
}

.rag-input-field {
    flex: 1;
    padding: 12px;
    border: 1px solid #ddd;
    border-radius: 6px;
    resize: vertical;
    font-family: inherit;
    font-size: 14px;
    line-height: 1.4;
}

.rag-input-field:focus {
    outline: none;
    border-color: #007bff;
    box-shadow: 0 0 0 2px rgba(0, 123, 255, 0.25);
}

.rag-btn {
    padding: 12px 20px;
    border: none;
    border-radius: 6px;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s ease;
}

.rag-btn:disabled {
    opacity: 0.6;
    cursor: not-allowed;
}

.rag-btn-primary {
    background: #007bff;
    color: white;
}

.rag-btn-primary:hover:not(:disabled) {
    background: #0056b3;
}

.rag-btn-secondary {
    background: #6c757d;
    color: white;
    padding: 8px 16px;
    font-size: 12px;
}

.rag-btn-secondary:hover {
    background: #545b62;
}

@media (max-width: 768px) {
    .rag-chat-controls {
        flex-direction: column;
        align-items: flex-start;
        gap: 8px;
    }
    
    .rag-message {
        max-width: 90%;
    }
    
    .rag-chat-input {
        flex-direction: column;
        align-items: stretch;
    }
    
    .rag-btn {
        width: 100%;
    }
}
'''
    
    def generate_django_component(self, api_url: str = "http://localhost:8000") -> str:
        """Generate a Django template component for RAG chat integration."""
        
        django_template = f'''
{{% load static %}}

<div id="rag-chat-container" class="rag-chat-container">
    <div class="rag-chat-header">
        <h3>RAGKit Chat</h3>
        <div class="rag-chat-controls">
            <label>
                Top-K: 
                <input type="number" id="top-k" value="5" min="1" max="20" class="rag-control-input">
            </label>
            <label>
                <input type="checkbox" id="use-history" checked>
                Use History
            </label>
            <button onclick="newConversation()" class="rag-btn rag-btn-secondary">New Chat</button>
        </div>
    </div>
    
    <div id="rag-chat-messages" class="rag-chat-messages">
        <!-- Messages will appear here -->
    </div>
    
    <div class="rag-chat-input">
        <textarea id="message-input" class="rag-input-field" placeholder="Type your message..." rows="3"></textarea>
        <button onclick="sendMessage()" class="rag-btn rag-btn-primary">Send</button>
    </div>
</div>

<style>
.rag-chat-container {{
    display: flex;
    flex-direction: column;
    height: 500px;
    border: 1px solid #e0e0e0;
    border-radius: 8px;
    background: #ffffff;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}}

.rag-chat-header {{
    padding: 16px;
    border-bottom: 1px solid #e0e0e0;
    background: #f8f9fa;
    border-radius: 8px 8px 0 0;
}}

.rag-chat-header h3 {{
    margin: 0 0 12px 0;
    color: #333;
    font-size: 18px;
    font-weight: 600;
}}

.rag-chat-controls {{
    display: flex;
    gap: 16px;
    align-items: center;
    flex-wrap: wrap;
}}

.rag-chat-controls label {{
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 14px;
    color: #666;
}}

.rag-control-input {{
    width: 60px;
    padding: 4px 8px;
    border: 1px solid #ddd;
    border-radius: 4px;
    font-size: 14px;
}}

.rag-chat-messages {{
    flex: 1;
    overflow-y: auto;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
}}

.rag-message {{
    max-width: 80%;
    padding: 12px 16px;
    border-radius: 12px;
    word-wrap: break-word;
}}

.rag-message-user {{
    align-self: flex-end;
    background: #007bff;
    color: white;
    margin-left: 20%;
}}

.rag-message-assistant {{
    align-self: flex-start;
    background: #f8f9fa;
    border: 1px solid #e9ecef;
    margin-right: 20%;
}}

.rag-message-content {{
    margin-bottom: 8px;
    line-height: 1.4;
}}

.rag-message-sources {{
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid #e9ecef;
    font-size: 12px;
    color: #6c757d;
}}

.rag-source-item {{
    margin: 2px 0;
    padding: 2px 0;
}}

.rag-message-timestamp {{
    font-size: 11px;
    color: #999;
    text-align: right;
    margin-top: 4px;
}}

.rag-loading {{
    display: flex;
    align-items: center;
    gap: 8px;
    color: #666;
}}

.rag-spinner {{
    width: 16px;
    height: 16px;
    border: 2px solid #f3f3f3;
    border-top: 2px solid #007bff;
    border-radius: 50%;
    animation: spin 1s linear infinite;
}}

@keyframes spin {{
    0% {{ transform: rotate(0deg); }}
    100% {{ transform: rotate(360deg); }}
}}

.rag-chat-input {{
    padding: 16px;
    border-top: 1px solid #e0e0e0;
    display: flex;
    gap: 12px;
    align-items: flex-end;
}}

.rag-input-field {{
    flex: 1;
    padding: 12px;
    border: 1px solid #ddd;
    border-radius: 6px;
    resize: vertical;
    font-family: inherit;
    font-size: 14px;
    line-height: 1.4;
}}

.rag-input-field:focus {{
    outline: none;
    border-color: #007bff;
    box-shadow: 0 0 0 2px rgba(0, 123, 255, 0.25);
}}

.rag-btn {{
    padding: 12px 20px;
    border: none;
    border-radius: 6px;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s ease;
}}

.rag-btn:disabled {{
    opacity: 0.6;
    cursor: not-allowed;
}}

.rag-btn-primary {{
    background: #007bff;
    color: white;
}}

.rag-btn-primary:hover:not(:disabled) {{
    background: #0056b3;
}}

.rag-btn-secondary {{
    background: #6c757d;
    color: white;
    padding: 8px 16px;
    font-size: 12px;
}}

.rag-btn-secondary:hover {{
    background: #545b62;
}}

@media (max-width: 768px) {{
    .rag-chat-controls {{
        flex-direction: column;
        align-items: flex-start;
        gap: 8px;
    }}
    
    .rag-message {{
        max-width: 90%;
    }}
    
    .rag-chat-input {{
        flex-direction: column;
        align-items: stretch;
    }}
    
    .rag-btn {{
        width: 100%;
    }}
}}
</style>

<script>
let currentConversationId = null;
let sessionId = 'session_' + Math.random().toString(36).substr(2, 9);
const API_URL = '{api_url}';

function addMessage(role, content, sources = null) {{
    const container = document.getElementById('rag-chat-messages');
    const messageDiv = document.createElement('div');
    const messageId = 'msg_' + Date.now();
    messageDiv.id = messageId;
    messageDiv.className = `rag-message rag-message-${{role}}`;
    
    let contentHtml = `<div class="rag-message-content">${{content}}</div>`;
    
    if (sources && sources.length > 0) {{
        contentHtml += '<div class="rag-message-sources"><strong>Sources:</strong>';
        sources.forEach((source, index) => {{
            contentHtml += `<div class="rag-source-item">[${{source.index}}] ${{source.content.substring(0, 100)}}...</div>`;
        }});
        contentHtml += '</div>';
    }}
    
    contentHtml += '<div class="rag-message-timestamp">' + 'new Date().toLocaleTimeString()' + '</div>';
    messageDiv.innerHTML = contentHtml;
    
    container.appendChild(messageDiv);
    container.scrollTop = container.scrollHeight;
    return messageId;
}}

function updateMessage(messageId, role, content) {{
    const messageDiv = document.getElementById(messageId);
    if (messageDiv) {{
        messageDiv.innerHTML = content;
    }}
}}

async function sendMessage() {{
    const input = document.getElementById('message-input');
    const message = input.value.trim();
    if (!message) return;
    
    // Add user message
    addMessage('user', message);
    input.value = '';
    
    // Show loading
    const loadingId = addMessage('assistant', '<div class="rag-loading"><div class="rag-spinner"></div>Thinking...</div>');
    
    try {{
        const response = await fetch(`${{API_URL}}/api/chat`, {{
            method: 'POST',
            headers: {{
                'Content-Type': 'application/json',
            }},
            body: JSON.stringify({{
                message: message,
                session_id: sessionId,
                conversation_id: currentConversationId,
                use_history: document.getElementById('use-history').checked,
                top_k: parseInt(document.getElementById('top-k').value)
            }})
        }});
        
        if (!response.ok) {{
            throw new Error(`HTTP error! status: ${{response.status}}`);
        }}
        
        const data = await response.json();
        
        // Update conversation ID
        currentConversationId = data.conversation_id;
        
        // Replace loading message with response
        let responseHtml = `<div class="rag-message-content">${{data.response}}</div>`;
        
        if (data.sources && data.sources.length > 0) {{
            responseHtml += '<div class="rag-message-sources"><strong>Sources:</strong>';
            data.sources.forEach((source, index) => {{
                responseHtml += `<div class="rag-source-item">[${{source.index}}] ${{source.content.substring(0, 100)}}...</div>`;
            }});
            responseHtml += '</div>';
        }}
        
        responseHtml += `<div class="rag-message-timestamp">${{new Date().toLocaleTimeString()}}</div>`;
        updateMessage(loadingId, 'assistant', responseHtml);
        
    }} catch (error) {{
        console.error('Error sending message:', error);
        updateMessage(loadingId, 'assistant', '<div class="rag-message-content">Sorry, I encountered an error. Please try again.</div>');
    }}
}}

function newConversation() {{
    currentConversationId = null;
    document.getElementById('rag-chat-messages').innerHTML = '';
    addMessage('assistant', 'Hello! I\'m your RAG assistant. How can I help you today?');
}}

// Enter key to send
document.getElementById('message-input').addEventListener('keypress', function(e) {{
    if (e.key === 'Enter' && !e.shiftKey) {{
        e.preventDefault();
        sendMessage();
    }}
}});

// Initialize chat
newConversation();
</script>
'''
        
        # Write Django template
        template_path = self.output_dir / "rag_chat_component.html"
        template_path.write_text(django_template, encoding='utf-8')
        
        return str(template_path)
    
    def generate_usage_examples(self) -> Dict[str, str]:
        """Generate usage examples for different frameworks."""
        
        react_example = '''
// React Usage Example
import React from 'react';
import { RAGChat } from './generated_components/RAGChat';

function App() {
    const handleMessageSend = (message) => {
        console.log('User sent:', message);
    };
    
    const handleResponseReceived = (response) => {
        console.log('AI responded:', response);
    };
    
    return (
        <div className="App">
            <h1>My RAG Application</h1>
            <RAGChat
                apiUrl="http://localhost:8000"
                onMessageSend={handleMessageSend}
                onResponseReceived={handleResponseReceived}
                maxHeight="600px"
            />
        </div>
    );
}

export default App;
'''
        
        django_example = '''
# Django Usage Example
# views.py
from django.shortcuts import render

def chat_page(request):
    return render(request, 'chat_page.html')

# urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('chat/', views.chat_page, name='chat'),
]

# chat_page.html
{% extends 'base.html' %}
{% block content %}
<div class="container">
    <h1>My RAG Application</h1>
    {% include 'generated_components/rag_chat_component.html' %}
</div>
{% endblock %}
'''
        
        flask_example = '''
# Flask Usage Example
from flask import Flask, render_template

app = Flask(__name__)

@app.route('/chat')
def chat_page():
    return render_template('chat_page.html')

if __name__ == '__main__':
    app.run(debug=True)

# templates/chat_page.html
<!DOCTYPE html>
<html>
<head>
    <title>RAG Chat</title>
</head>
<body>
    <h1>My RAG Application</h1>
    {% include 'generated_components/rag_chat_component.html' %}
</body>
</html>
'''
        
        # Write examples
        examples = {
            'react_example.jsx': react_example,
            'django_example.py': django_example,
            'flask_example.py': flask_example
        }
        
        for filename, content in examples.items():
            example_path = self.output_dir / filename
            example_path.write_text(content, encoding='utf-8')
        
        return examples
    
    def generate_all(self, api_url: str = "http://localhost:8000") -> Dict[str, str]:
        """Generate all components and examples."""
        results = {}
        
        # Generate React component
        react_path = self.generate_react_component(api_url)
        results['react_component'] = react_path
        
        # Generate Django component
        django_path = self.generate_django_component(api_url)
        results['django_component'] = django_path
        
        # Generate usage examples
        examples = self.generate_usage_examples()
        results['examples'] = list(examples.keys())
        
        # Generate README
        readme_content = self._generate_readme(api_url)
        readme_path = self.output_dir / "README.md"
        readme_path.write_text(readme_content, encoding='utf-8')
        results['readme'] = str(readme_path)
        
        return results
    
    def _generate_readme(self, api_url: str) -> str:
        """Generate a README file for the components."""
        return f'''
# RAGKit Components

This directory contains generated components for integrating RAGKit into your applications.

## Components

### React Component
- **File**: `RAGChat.tsx`
- **CSS**: `RAGChat.css`
- **Usage**: Import and use as a React component

### Django Component
- **File**: `rag_chat_component.html`
- **Usage**: Include in Django templates

## API Configuration

Make sure your RAGKit API is running at: `{api_url}`

## Quick Start

### React
```jsx
import {{ RAGChat }} from './RAGChat';

<RAGChat apiUrl="{api_url}" />
```

### Django
```html
{{% include 'rag_chat_component.html' %}}
```

## Features

- Real-time chat with message history
- Source citation with document references
- Configurable top-K results
- Conversation management
- Responsive design
- Loading states and error handling

## Customization

You can customize the appearance by modifying the CSS files or component props.

## Examples

See the example files for complete integration examples:
- `react_example.jsx` - React integration
- `django_example.py` - Django integration
- `flask_example.py` - Flask integration
''' 