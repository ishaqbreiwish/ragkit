"""
File watcher for automatic document processing in RAGKit.
Supports local directories, AWS S3, Google Cloud Storage, and Azure Blob Storage.
"""

import os
import time
import json
import threading
from pathlib import Path
from typing import Callable, Optional, Dict, Any
from datetime import datetime
import logging

# Local file watching
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Cloud storage
import boto3
# from google.cloud import storage
# from azure.storage.blob import BlobServiceClient

# RAG processing
from commands.ingest import ingest
from models import get_session, Document

logger = logging.getLogger(__name__)

class FileProcessor:
    """Handles file processing for different file types."""
    
    SUPPORTED_EXTENSIONS = {
        '.pdf', '.txt', '.md', '.docx', '.doc', '.rtf', '.csv', '.json', '.xml'
    }
    
    def __init__(self, output_dir: str = "processed_docs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
    
    def should_process(self, file_path: str) -> bool:
        """Check if file should be processed."""
        return Path(file_path).suffix.lower() in self.SUPPORTED_EXTENSIONS
    
    def process_file(self, file_path: str, source_type: str = "local") -> Dict[str, Any]:
        """Process a single file and return metadata."""
        path = Path(file_path)
        
        if not self.should_process(str(path)):
            return {"error": f"Unsupported file type: {path.suffix}"}
        
        try:
            # Get file stats
            stat = path.stat()
            
            # Process with existing ingest logic
            # This will add to ChromaDB and update metrics
            ingest(str(path), chunk_size=5, batch_size=32)
            
            # Record in database
            with get_session() as session:
                doc = Document(
                    filename=path.name,
                    file_path=str(path),
                    file_size=stat.st_size,
                    file_type=path.suffix.lower(),
                    uploaded_at=datetime.fromtimestamp(stat.st_mtime),
                    last_processed=datetime.utcnow(),
                    is_processed=True,
                    embedding_model=os.getenv("EMBED_BACKEND", "fast")
                )
                session.add(doc)
                session.commit()
                
                return {
                    "success": True,
                    "document_id": doc.id,
                    "filename": doc.filename,
                    "file_size": doc.file_size,
                    "processed_at": doc.last_processed.isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error processing {file_path}: {e}")
            return {"error": str(e)}

class LocalFileWatcher(FileSystemEventHandler):
    """Watches local directories for file changes."""
    
    def __init__(self, processor: FileProcessor, watch_dirs: list):
        self.processor = processor
        self.watch_dirs = [Path(d) for d in watch_dirs]
        self.processed_files = set()
        
    def on_created(self, event):
        if not event.is_directory and self.processor.should_process(event.src_path):
            self._handle_new_file(event.src_path)
    
    def on_moved(self, event):
        if not event.is_directory and self.processor.should_process(event.dest_path):
            self._handle_new_file(event.dest_path)
    
    def _handle_new_file(self, file_path: str):
        """Handle a new file being added."""
        if file_path in self.processed_files:
            return
            
        logger.info(f"New file detected: {file_path}")
        result = self.processor.process_file(file_path, "local")
        
        if result.get("success"):
            self.processed_files.add(file_path)
            logger.info(f"Successfully processed: {file_path}")
        else:
            logger.error(f"Failed to process {file_path}: {result.get('error')}")

class CloudStorageWatcher:
    """Base class for cloud storage watchers."""
    
    def __init__(self, processor: FileProcessor, config: Dict[str, Any]):
        self.processor = processor
        self.config = config
        self.last_check = datetime.utcnow()
        self.processed_files = set()
    
    def check_for_new_files(self):
        """Check for new files in cloud storage."""
        raise NotImplementedError
    
    def download_and_process(self, file_key: str, bucket_name: str):
        """Download and process a file from cloud storage."""
        raise NotImplementedError

class S3Watcher(CloudStorageWatcher):
    """Watches AWS S3 buckets for new files."""
    
    def __init__(self, processor: FileProcessor, config: Dict[str, Any]):
        super().__init__(processor, config)
        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=config.get('access_key_id'),
            aws_secret_access_key=config.get('secret_access_key'),
            region_name=config.get('region', 'us-east-1')
        )
        self.bucket_name = config['bucket_name']
        self.prefix = config.get('prefix', '')
    
    def check_for_new_files(self):
        """Check S3 for new files since last check."""
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=self.prefix,
                StartAfter=self.last_check.isoformat()
            )
            
            for obj in response.get('Contents', []):
                if obj['Key'] not in self.processed_files:
                    self.download_and_process(obj['Key'], self.bucket_name)
            
            self.last_check = datetime.utcnow()
            
        except Exception as e:
            logger.error(f"Error checking S3: {e}")
    
    def download_and_process(self, file_key: str, bucket_name: str):
        """Download and process a file from S3."""
        try:
            # Download to temp location
            temp_path = Path(f"/tmp/{Path(file_key).name}")
            self.s3_client.download_file(bucket_name, file_key, str(temp_path))
            
            # Process the file
            result = self.processor.process_file(str(temp_path), "s3")
            
            if result.get("success"):
                self.processed_files.add(file_key)
                logger.info(f"Successfully processed S3 file: {file_key}")
            
            # Clean up temp file
            temp_path.unlink(missing_ok=True)
            
        except Exception as e:
            logger.error(f"Error processing S3 file {file_key}: {e}")

class GCSWatcher(CloudStorageWatcher):
    """Watches Google Cloud Storage buckets for new files."""
    
    def __init__(self, processor: FileProcessor, config: Dict[str, Any]):
        super().__init__(processor, config)
        self.storage_client = storage.Client()
        self.bucket_name = config['bucket_name']
        self.prefix = config.get('prefix', '')
    
    def check_for_new_files(self):
        """Check GCS for new files since last check."""
        try:
            bucket = self.storage_client.bucket(self.bucket_name)
            blobs = bucket.list_blobs(prefix=self.prefix)
            
            for blob in blobs:
                if blob.name not in self.processed_files and blob.updated > self.last_check:
                    self.download_and_process(blob.name, self.bucket_name)
            
            self.last_check = datetime.utcnow()
            
        except Exception as e:
            logger.error(f"Error checking GCS: {e}")
    
    def download_and_process(self, file_key: str, bucket_name: str):
        """Download and process a file from GCS."""
        try:
            bucket = self.storage_client.bucket(bucket_name)
            blob = bucket.blob(file_key)
            
            # Download to temp location
            temp_path = Path(f"/tmp/{Path(file_key).name}")
            blob.download_to_filename(str(temp_path))
            
            # Process the file
            result = self.processor.process_file(str(temp_path), "gcs")
            
            if result.get("success"):
                self.processed_files.add(file_key)
                logger.info(f"Successfully processed GCS file: {file_key}")
            
            # Clean up temp file
            temp_path.unlink(missing_ok=True)
            
        except Exception as e:
            logger.error(f"Error processing GCS file {file_key}: {e}")

class FileWatcherManager:
    """Manages multiple file watchers."""
    
    def __init__(self, config_path: str = "watcher_config.json"):
        self.config_path = Path(config_path)
        self.processor = FileProcessor()
        self.watchers = []
        self.observer = None
        self.running = False
        
        # Load configuration
        self.load_config()
    
    def load_config(self):
        """Load watcher configuration from file."""
        if self.config_path.exists():
            with open(self.config_path) as f:
                self.config = json.load(f)
        else:
            self.config = {
                "local_dirs": [],
                "s3_buckets": [],
                "gcs_buckets": [],
                "check_interval": 30
            }
            self.save_config()
    
    def save_config(self):
        """Save current configuration to file."""
        with open(self.config_path, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def add_local_watcher(self, directory: str):
        """Add a local directory to watch."""
        self.config["local_dirs"].append(directory)
        self.save_config()
        
        if self.running:
            self._setup_local_watchers()
    
    def add_s3_watcher(self, bucket_name: str, access_key_id: str, 
                      secret_access_key: str, region: str = "us-east-1", prefix: str = ""):
        """Add an S3 bucket to watch."""
        s3_config = {
            "bucket_name": bucket_name,
            "access_key_id": access_key_id,
            "secret_access_key": secret_access_key,
            "region": region,
            "prefix": prefix
        }
        self.config["s3_buckets"].append(s3_config)
        self.save_config()
    
    def add_gcs_watcher(self, bucket_name: str, prefix: str = ""):
        """Add a GCS bucket to watch."""
        gcs_config = {
            "bucket_name": bucket_name,
            "prefix": prefix
        }
        self.config["gcs_buckets"].append(gcs_config)
        self.save_config()
    
    def _setup_local_watchers(self):
        """Setup local file watchers."""
        if self.observer:
            self.observer.stop()
            self.observer.join()
        
        self.observer = Observer()
        
        for directory in self.config["local_dirs"]:
            if Path(directory).exists():
                watcher = LocalFileWatcher(self.processor, [directory])
                self.observer.schedule(watcher, directory, recursive=True)
                self.watchers.append(watcher)
        
        self.observer.start()
    
    def _setup_cloud_watchers(self):
        """Setup cloud storage watchers."""
        # S3 watchers
        for s3_config in self.config["s3_buckets"]:
            watcher = S3Watcher(self.processor, s3_config)
            self.watchers.append(watcher)
        
        # GCS watchers
        for gcs_config in self.config["gcs_buckets"]:
            watcher = GCSWatcher(self.processor, gcs_config)
            self.watchers.append(watcher)
    
    def start(self):
        """Start all file watchers."""
        logger.info("Starting file watchers...")
        
        # Setup local watchers
        self._setup_local_watchers()
        
        # Setup cloud watchers
        self._setup_cloud_watchers()
        
        self.running = True
        
        # Start cloud checking thread
        def cloud_checker():
            while self.running:
                for watcher in self.watchers:
                    if isinstance(watcher, CloudStorageWatcher):
                        watcher.check_for_new_files()
                time.sleep(self.config.get("check_interval", 30))
        
        self.cloud_thread = threading.Thread(target=cloud_checker, daemon=True)
        self.cloud_thread.start()
        
        logger.info("File watchers started successfully")
    
    def stop(self):
        """Stop all file watchers."""
        logger.info("Stopping file watchers...")
        self.running = False
        
        if self.observer:
            self.observer.stop()
            self.observer.join()
        
        logger.info("File watchers stopped")
    
    def get_status(self) -> Dict[str, Any]:
        """Get status of all watchers."""
        return {
            "running": self.running,
            "local_dirs": len(self.config["local_dirs"]),
            "s3_buckets": len(self.config["s3_buckets"]),
            "gcs_buckets": len(self.config["gcs_buckets"]),
            "total_watchers": len(self.watchers)
        } 