"""
Metrics tracking system for RAGKit - provides comprehensive analytics and performance monitoring.
"""

import json
import time
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path
import statistics
from dataclasses import dataclass, asdict
import logging

logger = logging.getLogger(__name__)

@dataclass
class SystemMetrics:
    """System-level performance metrics."""
    total_documents: int = 0
    total_conversations: int = 0
    total_messages: int = 0
    total_vectors: int = 0
    avg_response_time_ms: float = 0.0
    avg_embedding_time_ms: float = 0.0
    total_tokens_processed: int = 0
    error_rate: float = 0.0
    uptime_hours: float = 0.0
    memory_usage_mb: float = 0.0
    cpu_usage_percent: float = 0.0

@dataclass
class UserMetrics:
    """User engagement metrics."""
    active_users_24h: int = 0
    total_sessions: int = 0
    avg_session_duration_minutes: float = 0.0
    avg_messages_per_session: float = 0.0
    user_retention_rate: float = 0.0
    peak_concurrent_users: int = 0

@dataclass
class QualityMetrics:
    """Response quality and relevance metrics."""
    avg_source_relevance_score: float = 0.0
    citation_accuracy_rate: float = 0.0
    user_satisfaction_score: float = 0.0
    query_success_rate: float = 0.0
    avg_response_length: int = 0
    context_utilization_rate: float = 0.0

class MetricsTracker:
    """Comprehensive metrics tracking for RAGKit."""
    
    def __init__(self, db_path: str = "storage/metrics.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """Initialize metrics database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # System events table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS system_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                data TEXT,
                metadata TEXT
            )
        ''')
        
        # Performance metrics table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS performance_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_name TEXT NOT NULL,
                value REAL NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                context TEXT
            )
        ''')
        
        # User interactions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                user_id TEXT,
                action_type TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                duration_ms INTEGER,
                success BOOLEAN,
                data TEXT
            )
        ''')
        
        # Error tracking table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS error_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                error_type TEXT NOT NULL,
                error_message TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                context TEXT,
                stack_trace TEXT
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def track_event(self, event_type: str, data: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None):
        """Track a system event."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO system_events (event_type, data, metadata)
                VALUES (?, ?, ?)
            ''', (
                event_type,
                json.dumps(data),
                json.dumps(metadata) if metadata else None
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Error tracking event: {e}")
    
    def track_performance(self, metric_name: str, value: float, context: Optional[str] = None):
        """Track a performance metric."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO performance_metrics (metric_name, value, context)
                VALUES (?, ?, ?)
            ''', (metric_name, value, context))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Error tracking performance: {e}")
    
    def track_user_interaction(self, session_id: str, action_type: str, 
                             user_id: Optional[str] = None, duration_ms: Optional[int] = None,
                             success: bool = True, data: Optional[Dict[str, Any]] = None):
        """Track user interaction."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO user_interactions (session_id, user_id, action_type, duration_ms, success, data)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                session_id,
                user_id,
                action_type,
                duration_ms,
                success,
                json.dumps(data) if data else None
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Error tracking user interaction: {e}")
    
    def track_error(self, error_type: str, error_message: str, context: Optional[str] = None, 
                   stack_trace: Optional[str] = None):
        """Track an error."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO error_logs (error_type, error_message, context, stack_trace)
                VALUES (?, ?, ?, ?)
            ''', (error_type, error_message, context, stack_trace))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Error tracking error: {e}")
    
    def get_system_metrics(self, hours: int = 24) -> SystemMetrics:
        """Get system metrics for the specified time period."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Get time range
            since = datetime.now() - timedelta(hours=hours)
            
            # Document processing metrics
            cursor.execute('''
                SELECT COUNT(*) FROM system_events 
                WHERE event_type = 'document_processed' 
                AND timestamp >= ?
            ''', (since,))
            total_documents = cursor.fetchone()[0]
            
            # Conversation metrics
            cursor.execute('''
                SELECT COUNT(*) FROM system_events 
                WHERE event_type = 'conversation_created' 
                AND timestamp >= ?
            ''', (since,))
            total_conversations = cursor.fetchone()[0]
            
            # Message metrics
            cursor.execute('''
                SELECT COUNT(*) FROM system_events 
                WHERE event_type = 'message_sent' 
                AND timestamp >= ?
            ''', (since,))
            total_messages = cursor.fetchone()[0]
            
            # Response time metrics
            cursor.execute('''
                SELECT AVG(value) FROM performance_metrics 
                WHERE metric_name = 'response_time_ms' 
                AND timestamp >= ?
            ''', (since,))
            avg_response_time = cursor.fetchone()[0] or 0.0
            
            # Embedding time metrics
            cursor.execute('''
                SELECT AVG(value) FROM performance_metrics 
                WHERE metric_name = 'embedding_time_ms' 
                AND timestamp >= ?
            ''', (since,))
            avg_embedding_time = cursor.fetchone()[0] or 0.0
            
            # Token metrics
            cursor.execute('''
                SELECT SUM(value) FROM performance_metrics 
                WHERE metric_name = 'tokens_processed' 
                AND timestamp >= ?
            ''', (since,))
            total_tokens = cursor.fetchone()[0] or 0
            
            # Error rate
            cursor.execute('''
                SELECT COUNT(*) FROM error_logs 
                WHERE timestamp >= ?
            ''', (since,))
            error_count = cursor.fetchone()[0]
            
            total_events = total_messages + total_documents
            error_rate = (error_count / total_events * 100) if total_events > 0 else 0.0
            
            conn.close()
            
            return SystemMetrics(
                total_documents=total_documents,
                total_conversations=total_conversations,
                total_messages=total_messages,
                avg_response_time_ms=avg_response_time,
                avg_embedding_time_ms=avg_embedding_time,
                total_tokens_processed=total_tokens,
                error_rate=error_rate,
                uptime_hours=hours
            )
            
        except Exception as e:
            logger.error(f"Error getting system metrics: {e}")
            return SystemMetrics()
    
    def get_user_metrics(self, hours: int = 24) -> UserMetrics:
        """Get user engagement metrics."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            since = datetime.now() - timedelta(hours=hours)
            
            # Active users in last 24h
            cursor.execute('''
                SELECT COUNT(DISTINCT session_id) FROM user_interactions 
                WHERE timestamp >= ?
            ''', (since,))
            active_users = cursor.fetchone()[0]
            
            # Total sessions
            cursor.execute('''
                SELECT COUNT(DISTINCT session_id) FROM user_interactions
            ''')
            total_sessions = cursor.fetchone()[0]
            
            # Average session duration
            cursor.execute('''
                SELECT AVG(duration_ms) FROM user_interactions 
                WHERE action_type = 'session_end' AND duration_ms IS NOT NULL
            ''')
            avg_duration = cursor.fetchone()[0] or 0.0
            avg_duration_minutes = avg_duration / 60000  # Convert to minutes
            
            # Average messages per session
            cursor.execute('''
                SELECT AVG(message_count) FROM (
                    SELECT session_id, COUNT(*) as message_count 
                    FROM user_interactions 
                    WHERE action_type = 'message_sent' 
                    GROUP BY session_id
                )
            ''')
            avg_messages = cursor.fetchone()[0] or 0.0
            
            conn.close()
            
            return UserMetrics(
                active_users_24h=active_users,
                total_sessions=total_sessions,
                avg_session_duration_minutes=avg_duration_minutes,
                avg_messages_per_session=avg_messages
            )
            
        except Exception as e:
            logger.error(f"Error getting user metrics: {e}")
            return UserMetrics()
    
    def get_quality_metrics(self, hours: int = 24) -> QualityMetrics:
        """Get response quality metrics."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            since = datetime.now() - timedelta(hours=hours)
            
            # Source relevance scores
            cursor.execute('''
                SELECT AVG(value) FROM performance_metrics 
                WHERE metric_name = 'source_relevance_score' 
                AND timestamp >= ?
            ''', (since,))
            avg_relevance = cursor.fetchone()[0] or 0.0
            
            # Query success rate
            cursor.execute('''
                SELECT 
                    (COUNT(CASE WHEN success = 1 THEN 1 END) * 100.0 / COUNT(*)) as success_rate
                FROM user_interactions 
                WHERE action_type = 'query_sent' AND timestamp >= ?
            ''', (since,))
            success_rate = cursor.fetchone()[0] or 0.0
            
            # Average response length
            cursor.execute('''
                SELECT AVG(value) FROM performance_metrics 
                WHERE metric_name = 'response_length' 
                AND timestamp >= ?
            ''', (since,))
            avg_length = cursor.fetchone()[0] or 0
            
            conn.close()
            
            return QualityMetrics(
                avg_source_relevance_score=avg_relevance,
                query_success_rate=success_rate,
                avg_response_length=int(avg_length)
            )
            
        except Exception as e:
            logger.error(f"Error getting quality metrics: {e}")
            return QualityMetrics()
    
    def generate_report(self, hours: int = 24) -> Dict[str, Any]:
        """Generate a comprehensive metrics report."""
        system_metrics = self.get_system_metrics(hours)
        user_metrics = self.get_user_metrics(hours)
        quality_metrics = self.get_quality_metrics(hours)
        
        report = {
            "timestamp": datetime.now().isoformat(),
            "period_hours": hours,
            "system": asdict(system_metrics),
            "user": asdict(user_metrics),
            "quality": asdict(quality_metrics),
            "summary": {
                "total_activity": system_metrics.total_messages + system_metrics.total_documents,
                "user_engagement": user_metrics.active_users_24h,
                "system_performance": f"{system_metrics.avg_response_time_ms:.1f}ms avg response",
                "quality_score": f"{quality_metrics.avg_source_relevance_score:.2f} avg relevance"
            }
        }
        
        return report
    
    def export_metrics(self, output_path: str = "storage/metrics_report.json"):
        """Export metrics to JSON file."""
        report = self.generate_report()
        
        output_file = Path(output_path)
        output_file.parent.mkdir(exist_ok=True)
        
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        return str(output_file)
    
    def get_performance_trends(self, metric_name: str, hours: int = 24, interval_minutes: int = 60) -> List[Dict[str, Any]]:
        """Get performance trends for a specific metric."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            since = datetime.now() - timedelta(hours=hours)
            
            cursor.execute('''
                SELECT 
                    strftime('%Y-%m-%d %H:00:00', timestamp) as hour,
                    AVG(value) as avg_value,
                    COUNT(*) as count
                FROM performance_metrics 
                WHERE metric_name = ? AND timestamp >= ?
                GROUP BY hour
                ORDER BY hour
            ''', (metric_name, since))
            
            trends = []
            for row in cursor.fetchall():
                trends.append({
                    "timestamp": row[0],
                    "avg_value": row[1],
                    "count": row[2]
                })
            
            conn.close()
            return trends
            
        except Exception as e:
            logger.error(f"Error getting performance trends: {e}")
            return []

# Convenience functions for common tracking
def track_document_processed(filename: str, file_size: int, processing_time_ms: float, 
                           chunk_count: int, embedding_model: str):
    """Track document processing event."""
    tracker = MetricsTracker()
    tracker.track_event("document_processed", {
        "filename": filename,
        "file_size": file_size,
        "processing_time_ms": processing_time_ms,
        "chunk_count": chunk_count,
        "embedding_model": embedding_model
    })
    tracker.track_performance("document_processing_time_ms", processing_time_ms)

def track_chat_message(session_id: str, message_length: int, response_time_ms: float, 
                      tokens_used: int, sources_count: int, success: bool = True):
    """Track chat message event."""
    tracker = MetricsTracker()
    tracker.track_event("message_sent", {
        "message_length": message_length,
        "response_time_ms": response_time_ms,
        "tokens_used": tokens_used,
        "sources_count": sources_count
    })
    tracker.track_performance("response_time_ms", response_time_ms)
    tracker.track_performance("tokens_processed", tokens_used)
    tracker.track_user_interaction(session_id, "message_sent", 
                                 duration_ms=response_time_ms, success=success)

def track_embedding_time(embedding_time_ms: float, backend: str, model: str):
    """Track embedding performance."""
    tracker = MetricsTracker()
    tracker.track_performance("embedding_time_ms", embedding_time_ms, f"{backend}:{model}")

def track_source_relevance(score: float, query_length: int, sources_used: int):
    """Track source relevance metrics."""
    tracker = MetricsTracker()
    tracker.track_performance("source_relevance_score", score)
    tracker.track_performance("query_length", query_length)
    tracker.track_performance("sources_used", sources_used)

def track_error(error_type: str, error_message: str, context: str = None):
    """Track error occurrence."""
    tracker = MetricsTracker()
    tracker.track_error(error_type, error_message, context)

def get_impact_metrics() -> Dict[str, Any]:
    """Get impact metrics for resume/portfolio."""
    tracker = MetricsTracker()
    
    # Get 30-day metrics
    system_30d = tracker.get_system_metrics(24 * 30)
    user_30d = tracker.get_user_metrics(24 * 30)
    quality_30d = tracker.get_quality_metrics(24 * 30)
    
    impact_metrics = {
        "performance_impact": {
            "documents_processed": system_30d.total_documents,
            "conversations_handled": system_30d.total_conversations,
            "messages_processed": system_30d.total_messages,
            "avg_response_time_ms": system_30d.avg_response_time_ms,
            "error_rate_percent": system_30d.error_rate,
            "total_tokens_processed": system_30d.total_tokens_processed
        },
        "user_impact": {
            "active_users_30d": user_30d.active_users_24h,
            "total_sessions": user_30d.total_sessions,
            "avg_session_duration_minutes": user_30d.avg_session_duration_minutes,
            "avg_messages_per_session": user_30d.avg_messages_per_session
        },
        "quality_impact": {
            "avg_source_relevance": quality_30d.avg_source_relevance_score,
            "query_success_rate": quality_30d.query_success_rate,
            "avg_response_length": quality_30d.avg_response_length
        },
        "technical_achievements": [
            f"Built comprehensive RAG system processing {system_30d.total_documents} documents",
            f"Handled {system_30d.total_conversations} conversations with {system_30d.avg_response_time_ms:.1f}ms avg response time",
            f"Achieved {quality_30d.query_success_rate:.1f}% query success rate",
            f"Processed {system_30d.total_tokens_processed:,} tokens with {system_30d.error_rate:.2f}% error rate",
            f"Supported {user_30d.active_users_24h} active users with {user_30d.avg_session_duration_minutes:.1f}min avg session duration"
        ]
    }
    
    return impact_metrics 