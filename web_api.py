"""
FastAPI web API for RAGKit with message history and chat functionality.
"""

import os
import json
import time
import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

# RAG components
from commands.search import _embed_query, _generate, _q_prefix
from commands.ingest import ingest
from models import (
    get_session, Conversation, Message, Document,
    MessageCreate, MessageResponse, ConversationCreate, ConversationResponse,
    ChatRequest, ChatResponse
)
from file_watcher import FileWatcherManager

app = FastAPI(
    title="RAGKit API",
    description="A comprehensive RAG system with message history and file watching",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files for web interface
app.mount("/static", StaticFiles(directory="static"), name="static")

# Global file watcher manager
file_watcher = FileWatcherManager()

# Dependency for database sessions
def get_db():
    db = get_session()
    try:
        yield db
    finally:
        db.close()

# Utility functions
def estimate_tokens(text: str) -> int:
    """Estimate token count for text."""
    return max(1, len(text) // 4)

def get_conversation_context(conversation_id: int, limit: int = 10) -> str:
    """Get recent conversation context for RAG."""
    with get_session() as session:
        messages = session.query(Message).filter(
            Message.conversation_id == conversation_id
        ).order_by(Message.timestamp.desc()).limit(limit).all()
        
        # Reverse to get chronological order
        messages = list(reversed(messages))
        
        context = []
        for msg in messages:
            if msg.role == "user":
                context.append(f"User: {msg.content}")
            elif msg.role == "assistant":
                context.append(f"Assistant: {msg.content}")
        
        return "\n".join(context)

# API Endpoints

@app.get("/")
async def root():
    """Serve the main web interface."""
    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>RAGKit - AI Chat Interface</title>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
        <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
        <style>
            .chat-container { height: 70vh; overflow-y: auto; }
            .message { margin: 10px 0; padding: 10px; border-radius: 10px; }
            .user-message { background-color: #007bff; color: white; margin-left: 20%; }
            .assistant-message { background-color: #f8f9fa; border: 1px solid #dee2e6; margin-right: 20%; }
            .source-item { font-size: 0.9em; color: #6c757d; margin: 5px 0; }
        </style>
    </head>
    <body>
        <div class="container-fluid">
            <div class="row">
                <div class="col-md-8">
                    <div class="card mt-3">
                        <div class="card-header">
                            <h4><i class="fas fa-robot"></i> RAGKit Chat Interface</h4>
                        </div>
                        <div class="card-body">
                            <div id="chat-container" class="chat-container border rounded p-3 mb-3">
                                <!-- Messages will appear here -->
                            </div>
                            <div class="input-group">
                                <input type="text" id="message-input" class="form-control" placeholder="Type your message...">
                                <button class="btn btn-primary" onclick="sendMessage()">
                                    <i class="fas fa-paper-plane"></i> Send
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="card mt-3">
                        <div class="card-header">
                            <h5><i class="fas fa-cog"></i> Settings</h5>
                        </div>
                        <div class="card-body">
                            <div class="mb-3">
                                <label class="form-label">Top-K Results:</label>
                                <input type="number" id="top-k" class="form-control" value="5" min="1" max="20">
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Use Conversation History:</label>
                                <input type="checkbox" id="use-history" class="form-check-input" checked>
                            </div>
                            <button class="btn btn-secondary btn-sm" onclick="newConversation()">
                                <i class="fas fa-plus"></i> New Conversation
                            </button>
                        </div>
                    </div>
                    
                    <div class="card mt-3">
                        <div class="card-header">
                            <h5><i class="fas fa-file-upload"></i> Upload Documents</h5>
                        </div>
                        <div class="card-body">
                            <input type="file" id="file-upload" class="form-control mb-2" multiple>
                            <button class="btn btn-success btn-sm" onclick="uploadFiles()">
                                <i class="fas fa-upload"></i> Upload
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        </div>
        
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
        <script>
            let currentConversationId = null;
            let sessionId = 'session_' + Math.random().toString(36).substr(2, 9);
            
            async function sendMessage() {
                const input = document.getElementById('message-input');
                const message = input.value.trim();
                if (!message) return;
                
                // Add user message to chat
                addMessage('user', message);
                input.value = '';
                
                // Show loading
                const loadingId = addMessage('assistant', '<i class="fas fa-spinner fa-spin"></i> Thinking...');
                
                try {
                    const response = await fetch('/api/chat', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            message: message,
                            session_id: sessionId,
                            conversation_id: currentConversationId,
                            use_history: document.getElementById('use-history').checked,
                            top_k: parseInt(document.getElementById('top-k').value)
                        })
                    });
                    
                    const data = await response.json();
                    
                    // Update conversation ID
                    currentConversationId = data.conversation_id;
                    
                    // Replace loading message with response
                    updateMessage(loadingId, 'assistant', data.response);
                    
                    // Add sources if available
                    if (data.sources && data.sources.length > 0) {
                        let sourcesHtml = '<div class="mt-2"><small><strong>Sources:</strong></small>';
                        data.sources.forEach((source, index) => {
                            sourcesHtml += `<div class="source-item">[${index + 1}] ${source.content.substring(0, 100)}...</div>`;
                        });
                        sourcesHtml += '</div>';
                        updateMessage(loadingId, 'assistant', data.response + sourcesHtml);
                    }
                    
                } catch (error) {
                    updateMessage(loadingId, 'assistant', 'Error: ' + error.message);
                }
            }
            
            function addMessage(role, content) {
                const container = document.getElementById('chat-container');
                const messageDiv = document.createElement('div');
                const messageId = 'msg_' + Date.now();
                messageDiv.id = messageId;
                messageDiv.className = `message ${role}-message`;
                messageDiv.innerHTML = content;
                container.appendChild(messageDiv);
                container.scrollTop = container.scrollHeight;
                return messageId;
            }
            
            function updateMessage(messageId, role, content) {
                const messageDiv = document.getElementById(messageId);
                if (messageDiv) {
                    messageDiv.innerHTML = content;
                }
            }
            
            function newConversation() {
                currentConversationId = null;
                document.getElementById('chat-container').innerHTML = '';
                addMessage('assistant', 'Hello! I\'m your RAG assistant. How can I help you today?');
            }
            
            async function uploadFiles() {
                const fileInput = document.getElementById('file-upload');
                const files = fileInput.files;
                
                if (files.length === 0) return;
                
                const formData = new FormData();
                for (let file of files) {
                    formData.append('files', file);
                }
                
                try {
                    const response = await fetch('/api/upload', {
                        method: 'POST',
                        body: formData
                    });
                    
                    const result = await response.json();
                    alert(`Uploaded ${result.uploaded} files successfully!`);
                    fileInput.value = '';
                    
                } catch (error) {
                    alert('Upload failed: ' + error.message);
                }
            }
            
            // Initialize chat
            newConversation();
            
            // Enter key to send
            document.getElementById('message-input').addEventListener('keypress', function(e) {
                if (e.key === 'Enter') {
                    sendMessage();
                }
            });
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

# Chat API
@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db=Depends(get_db)):
    """Process a chat message with RAG and return response."""
    start_time = time.time()
    
    # Get or create conversation
    conversation = None
    if request.conversation_id:
        conversation = db.query(Conversation).filter(
            Conversation.id == request.conversation_id
        ).first()
    
    if not conversation:
        conversation = Conversation(session_id=request.session_id)
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
    
    # Save user message
    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=request.message
    )
    db.add(user_message)
    db.commit()
    
    # Build context for RAG
    context = ""
    if request.use_history:
        context = get_conversation_context(conversation.id, limit=5)
    
    # Get relevant documents
    try:
        qp = _q_prefix(request.message)
        qvec = _embed_query([qp])[0]
        
        import chromadb
        client = chromadb.PersistentClient(path="chromadb_store")
        collection = client.get_or_create_collection("text_embeddings")
        
        results = collection.query(
            query_embeddings=[qvec],
            n_results=request.top_k,
            include=["documents", "distances"]
        )
        
        sources = []
        if results["documents"][0]:
            for i, (doc, dist) in enumerate(zip(results["documents"][0], results["distances"][0])):
                sources.append({
                    "content": doc,
                    "score": 1.0 - dist,
                    "index": i + 1
                })
            
            # Build context from sources
            source_texts = [f"[{i+1}] {doc}" for i, doc in enumerate(results["documents"][0])]
            context += "\n\nRelevant documents:\n" + "\n".join(source_texts)
    
    except Exception as e:
        sources = []
        context += f"\n\nError retrieving documents: {str(e)}"
    
    # Generate response
    try:
        system_prompt = (
            "You are a helpful AI assistant with access to relevant documents. "
            "Answer questions based on the provided context. If you reference documents, "
            "cite them with [1], [2], etc. Be concise but thorough."
        )
        
        user_prompt = f"Context:\n{context}\n\nUser question: {request.message}"
        
        response_text = _generate(user_prompt, system=system_prompt)
        
    except Exception as e:
        response_text = f"I apologize, but I encountered an error: {str(e)}"
    
    # Save assistant message
    response_time_ms = (time.time() - start_time) * 1000
    tokens_used = estimate_tokens(request.message + response_text)
    
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=response_text,
        tokens_used=tokens_used,
        response_time_ms=response_time_ms,
        sources_used=json.dumps(sources) if sources else None
    )
    db.add(assistant_message)
    db.commit()
    
    return ChatResponse(
        response=response_text,
        conversation_id=conversation.id,
        message_id=assistant_message.id,
        sources=sources,
        tokens_used=tokens_used,
        response_time_ms=response_time_ms
    )

# Conversation management
@app.get("/api/conversations", response_model=List[ConversationResponse])
async def get_conversations(session_id: str, db=Depends(get_db)):
    """Get all conversations for a session."""
    conversations = db.query(Conversation).filter(
        Conversation.session_id == session_id,
        Conversation.is_active == True
    ).order_by(Conversation.updated_at.desc()).all()
    
    result = []
    for conv in conversations:
        message_count = db.query(Message).filter(
            Message.conversation_id == conv.id
        ).count()
        
        result.append(ConversationResponse(
            id=conv.id,
            session_id=conv.session_id,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=message_count
        ))
    
    return result

@app.get("/api/conversations/{conversation_id}/messages", response_model=List[MessageResponse])
async def get_messages(conversation_id: int, db=Depends(get_db)):
    """Get all messages in a conversation."""
    messages = db.query(Message).filter(
        Message.conversation_id == conversation_id
    ).order_by(Message.timestamp).all()
    
    return [
        MessageResponse(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            timestamp=msg.timestamp,
            tokens_used=msg.tokens_used,
            response_time_ms=msg.response_time_ms,
            sources_used=msg.sources_used
        )
        for msg in messages
    ]

@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(conversation_id: int, db=Depends(get_db)):
    """Delete a conversation."""
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()
    
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    conversation.is_active = False
    db.commit()
    
    return {"message": "Conversation deleted"}

# File upload and management
@app.post("/api/upload")
async def upload_files(files: List[UploadFile] = File(...), db=Depends(get_db)):
    """Upload and process files for RAG."""
    uploaded_count = 0
    
    for file in files:
        try:
            # Save file temporarily
            temp_path = Path(f"temp_uploads/{file.filename}")
            temp_path.parent.mkdir(exist_ok=True)
            
            with open(temp_path, "wb") as buffer:
                content = await file.read()
                buffer.write(content)
            
            # Process with ingest
            ingest(str(temp_path), chunk_size=5, batch_size=32)
            
            # Record in database
            doc = Document(
                filename=file.filename,
                file_path=str(temp_path),
                file_size=len(content),
                file_type=Path(file.filename).suffix.lower(),
                uploaded_at=datetime.utcnow(),
                last_processed=datetime.utcnow(),
                is_processed=True,
                embedding_model=os.getenv("EMBED_BACKEND", "fast")
            )
            db.add(doc)
            uploaded_count += 1
            
            # Clean up temp file
            temp_path.unlink(missing_ok=True)
            
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Error processing {file.filename}: {str(e)}")
    
    db.commit()
    
    return {"uploaded": uploaded_count, "message": f"Successfully uploaded {uploaded_count} files"}

@app.get("/api/documents")
async def get_documents(db=Depends(get_db)):
    """Get all processed documents."""
    documents = db.query(Document).filter(
        Document.is_processed == True
    ).order_by(Document.uploaded_at.desc()).all()
    
    return [
        {
            "id": doc.id,
            "filename": doc.filename,
            "file_size": doc.file_size,
            "file_type": doc.file_type,
            "uploaded_at": doc.uploaded_at.isoformat(),
            "last_processed": doc.last_processed.isoformat() if doc.last_processed else None,
            "chunk_count": doc.chunk_count,
            "embedding_model": doc.embedding_model
        }
        for doc in documents
    ]

# File watcher management
@app.post("/api/watcher/start")
async def start_file_watcher():
    """Start the file watcher."""
    try:
        file_watcher.start()
        return {"message": "File watcher started successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error starting watcher: {str(e)}")

@app.post("/api/watcher/stop")
async def stop_file_watcher():
    """Stop the file watcher."""
    try:
        file_watcher.stop()
        return {"message": "File watcher stopped successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error stopping watcher: {str(e)}")

@app.get("/api/watcher/status")
async def get_watcher_status():
    """Get file watcher status."""
    return file_watcher.get_status()

@app.post("/api/watcher/local")
async def add_local_watcher(directory: str):
    """Add a local directory to watch."""
    try:
        file_watcher.add_local_watcher(directory)
        return {"message": f"Added local directory: {directory}"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error adding local watcher: {str(e)}")

@app.post("/api/watcher/s3")
async def add_s3_watcher(bucket_name: str, access_key_id: str, 
                        secret_access_key: str, region: str = "us-east-1", prefix: str = ""):
    """Add an S3 bucket to watch."""
    try:
        file_watcher.add_s3_watcher(bucket_name, access_key_id, secret_access_key, region, prefix)
        return {"message": f"Added S3 bucket: {bucket_name}"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error adding S3 watcher: {str(e)}")

# Health check
@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000) 