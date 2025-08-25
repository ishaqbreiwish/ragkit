# main.py
# ─────────────────────────────────────────────
# Entry point for the CLI application.
# Registers subcommands and launches Typer app.
# ─────────────────────────────────────────────

import typer
import uvicorn
from pathlib import Path
from commands.config import config_app
from commands.ingest import ingest
from commands.search import search_app
from component_generator import ComponentGenerator
from file_watcher import FileWatcherManager

app = typer.Typer(help="RAGKit - Comprehensive RAG system with message history, web components, and file watching")

# Sub-apps
app.add_typer(config_app, name="config")
app.add_typer(search_app, name="search")

# Main commands
app.command()(ingest)

@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", "--host", "-h", help="Host to bind to"),
    port: int = typer.Option(8000, "--port", "-p", help="Port to bind to"),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload"),
):
    """Start the RAGKit web server with chat interface."""
    typer.echo(f"Starting RAGKit web server on {host}:{port}")
    typer.echo("Access the chat interface at: http://localhost:8000")
    typer.echo("API documentation at: http://localhost:8000/docs")
    
    try:
        from web_api import app as fastapi_app
        uvicorn.run(fastapi_app, host=host, port=port, reload=reload)
    except ImportError as e:
        typer.echo(f"Error: {e}")
        typer.echo("Make sure all dependencies are installed: pip install -r requirements.txt")
        raise typer.Exit(1)

@app.command()
def generate(
    framework: str = typer.Option("react", "--framework", "-f", help="Framework (react/django)"),
    api_url: str = typer.Option("http://localhost:8000", "--api-url", help="API URL for the component"),
    output_dir: str = typer.Option("generated_components", "--output", "-o", help="Output directory"),
    component_name: str = typer.Option("RAGChat", "--name", "-n", help="Component name (React only)"),
):
    """Generate web components for RAGKit integration."""
    typer.echo(f"Generating {framework} component...")
    
    generator = ComponentGenerator(output_dir)
    
    try:
        if framework.lower() == "react":
            path = generator.generate_react_component(api_url, component_name)
            typer.echo(f"✅ React component generated: {path}")
        elif framework.lower() == "django":
            path = generator.generate_django_component(api_url)
            typer.echo(f"✅ Django component generated: {path}")
        elif framework.lower() == "all":
            results = generator.generate_all(api_url)
            typer.echo("✅ All components generated:")
            for key, path in results.items():
                typer.echo(f"  - {key}: {path}")
        else:
            typer.echo(f"❌ Unknown framework: {framework}")
            typer.echo("Supported frameworks: react, django, all")
            raise typer.Exit(1)
        
        # Generate examples
        examples = generator.generate_usage_examples()
        typer.echo(f"✅ Usage examples generated: {list(examples.keys())}")
        
    except Exception as e:
        typer.echo(f"❌ Error generating components: {e}")
        raise typer.Exit(1)

@app.command()
def watch(
    start: bool = typer.Option(True, "--start/--stop", help="Start or stop file watching"),
    local_dir: str = typer.Option(None, "--local", help="Local directory to watch"),
    s3_bucket: str = typer.Option(None, "--s3-bucket", help="S3 bucket to watch"),
    s3_access_key: str = typer.Option(None, "--s3-access-key", help="S3 access key"),
    s3_secret_key: str = typer.Option(None, "--s3-secret-key", help="S3 secret key"),
    s3_region: str = typer.Option("us-east-1", "--s3-region", help="S3 region"),
    s3_prefix: str = typer.Option("", "--s3-prefix", help="S3 prefix"),
    gcs_bucket: str = typer.Option(None, "--gcs-bucket", help="GCS bucket to watch"),
    gcs_prefix: str = typer.Option(None, "--gcs-prefix", help="GCS prefix"),
    check_interval: int = typer.Option(30, "--interval", help="Check interval in seconds"),
):
    """Manage file watchers for automatic document processing."""
    watcher = FileWatcherManager()
    
    if start:
        # Add watchers based on parameters
        if local_dir:
            watcher.add_local_watcher(local_dir)
            typer.echo(f"✅ Added local directory watcher: {local_dir}")
        
        if s3_bucket and s3_access_key and s3_secret_key:
            watcher.add_s3_watcher(s3_bucket, s3_access_key, s3_secret_key, s3_region, s3_prefix)
            typer.echo(f"✅ Added S3 bucket watcher: {s3_bucket}")
        
        if gcs_bucket:
            watcher.add_gcs_watcher(gcs_bucket, gcs_prefix or "")
            typer.echo(f"✅ Added GCS bucket watcher: {gcs_bucket}")
        
        # Start watchers
        watcher.start()
        typer.echo("🚀 File watchers started successfully")
        typer.echo("Press Ctrl+C to stop")
        
        try:
            import time
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            typer.echo("\n🛑 Stopping file watchers...")
            watcher.stop()
            typer.echo("✅ File watchers stopped")
    else:
        watcher.stop()
        typer.echo("✅ File watchers stopped")

@app.command()
def status():
    """Show RAGKit system status."""
    typer.echo("🔍 RAGKit System Status")
    typer.echo("=" * 40)
    
    # Check database
    try:
        from models import get_session, Conversation, Message, Document
        db = get_session()
        conv_count = db.query(Conversation).count()
        msg_count = db.query(Message).count()
        doc_count = db.query(Document).count()
        db.close()
        
        typer.echo(f"📊 Database:")
        typer.echo(f"  - Conversations: {conv_count}")
        typer.echo(f"  - Messages: {msg_count}")
        typer.echo(f"  - Documents: {doc_count}")
    except Exception as e:
        typer.echo(f"❌ Database error: {e}")
    
    # Check ChromaDB
    try:
        import chromadb
        client = chromadb.PersistentClient(path="chromadb_store")
        collection = client.get_or_create_collection("text_embeddings")
        vector_count = collection.count()
        typer.echo(f"🗄️  ChromaDB:")
        typer.echo(f"  - Vectors: {vector_count}")
    except Exception as e:
        typer.echo(f"❌ ChromaDB error: {e}")
    
    # Check file watcher status
    try:
        watcher = FileWatcherManager()
        status = watcher.get_status()
        typer.echo(f"👀 File Watchers:")
        typer.echo(f"  - Running: {status['running']}")
        typer.echo(f"  - Local dirs: {status['local_dirs']}")
        typer.echo(f"  - S3 buckets: {status['s3_buckets']}")
        typer.echo(f"  - GCS buckets: {status['gcs_buckets']}")
    except Exception as e:
        typer.echo(f"❌ File watcher error: {e}")
    
    # Check configuration
    try:
        config_path = Path("storage/config.json")
        if config_path.exists():
            import json
            config = json.loads(config_path.read_text())
            typer.echo(f"⚙️  Configuration:")
            typer.echo(f"  - Provider: {config.get('provider', 'Not set')}")
            typer.echo(f"  - Max tokens: {config.get('max_chunk_tokens', 'Not set')}")
            typer.echo(f"  - Top-K: {config.get('top_k', 'Not set')}")
        else:
            typer.echo("❌ Configuration file not found")
    except Exception as e:
        typer.echo(f"❌ Configuration error: {e}")

@app.command()
def demo():
    """Run a quick demo of RAGKit capabilities."""
    typer.echo("🎯 RAGKit Demo")
    typer.echo("=" * 40)
    
    # Create demo document
    demo_content = """
    RAGKit is a comprehensive RAG (Retrieval-Augmented Generation) system that provides:
    
    1. Document Processing: Supports PDF, TXT, MD, DOCX, and more
    2. Multiple Embedding Backends: OpenAI, Hugging Face, FastEmbed
    3. Message History: Persistent conversation storage
    4. Web Interface: Modern chat UI with FastAPI
    5. File Watching: Automatic processing of new documents
    6. Cloud Storage: AWS S3, Google Cloud Storage support
    7. Component Generation: React and Django components
    
    Key Features:
    - Real-time chat with context-aware responses
    - Source citation and document references
    - Configurable retrieval parameters
    - RESTful API for integration
    - File watchers for automatic updates
    - Cross-platform compatibility
    
    This demo document will be processed and can be used to test the RAG system.
    """
    
    demo_file = Path("demo_document.txt")
    demo_file.write_text(demo_content)
    
    typer.echo("📄 Created demo document")
    
    # Process the document
    try:
        ingest(str(demo_file), chunk_size=3, batch_size=16)
        typer.echo("✅ Document processed successfully")
    except Exception as e:
        typer.echo(f"❌ Error processing document: {e}")
        return
    
    # Generate components
    try:
        generator = ComponentGenerator("demo_components")
        generator.generate_all()
        typer.echo("✅ Components generated")
    except Exception as e:
        typer.echo(f"❌ Error generating components: {e}")
    
    typer.echo("\n🎉 Demo setup complete!")
    typer.echo("Next steps:")
    typer.echo("1. Run: ragkit serve")
    typer.echo("2. Open: http://localhost:8000")
    typer.echo("3. Ask questions about RAGKit")
    typer.echo("4. Try: ragkit search 'What is RAGKit?'")

def main():
    app()

if __name__ == "__main__":
    main()