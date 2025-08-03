"""
WebSocket Connection Manager and Handlers
"""

from typing import Dict, List, Any
from fastapi import WebSocket, WebSocketDisconnect
import json
import asyncio
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections for real-time communication"""
    
    def __init__(self):
        # Store connections by project ID
        self.active_connections: Dict[int, List[WebSocket]] = {}
        # Store global connections (for system-wide notifications)
        self.global_connections: List[WebSocket] = []
        # Store user connections for user-specific notifications
        self.user_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, project_id: int, user_id: int = None):
        """Accept a WebSocket connection and add it to the appropriate groups"""
        await websocket.accept()
        
        # Add to project-specific connections
        if project_id not in self.active_connections:
            self.active_connections[project_id] = []
        self.active_connections[project_id].append(websocket)
        
        # Add to user-specific connections if user_id provided
        if user_id:
            if user_id not in self.user_connections:
                self.user_connections[user_id] = []
            self.user_connections[user_id].append(websocket)
        
        logger.info(f"WebSocket connected for project {project_id}, user {user_id}")

    def disconnect(self, websocket: WebSocket, project_id: int, user_id: int = None):
        """Remove a WebSocket connection from all groups"""
        # Remove from project connections
        if project_id in self.active_connections:
            if websocket in self.active_connections[project_id]:
                self.active_connections[project_id].remove(websocket)
            
            # Clean up empty project groups
            if not self.active_connections[project_id]:
                del self.active_connections[project_id]
        
        # Remove from user connections
        if user_id and user_id in self.user_connections:
            if websocket in self.user_connections[user_id]:
                self.user_connections[user_id].remove(websocket)
            
            # Clean up empty user groups
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]
        
        # Remove from global connections
        if websocket in self.global_connections:
            self.global_connections.remove(websocket)
        
        logger.info(f"WebSocket disconnected for project {project_id}, user {user_id}")

    async def send_personal_message(self, message: str, websocket: WebSocket):
        """Send message to a specific WebSocket connection"""
        try:
            await websocket.send_text(message)
        except Exception as e:
            logger.error(f"Failed to send personal message: {e}")

    async def send_json_personal_message(self, data: Dict[str, Any], websocket: WebSocket):
        """Send JSON message to a specific WebSocket connection"""
        try:
            await websocket.send_json(data)
        except Exception as e:
            logger.error(f"Failed to send personal JSON message: {e}")

    async def broadcast_to_project(self, message: str, project_id: int):
        """Broadcast message to all connections for a specific project"""
        if project_id in self.active_connections:
            disconnected = []
            for connection in self.active_connections[project_id]:
                try:
                    await connection.send_text(message)
                except Exception as e:
                    logger.error(f"Failed to send message to project {project_id}: {e}")
                    disconnected.append(connection)
            
            # Remove disconnected connections
            for connection in disconnected:
                self.active_connections[project_id].remove(connection)

    async def broadcast_json_to_project(self, data: Dict[str, Any], project_id: int):
        """Broadcast JSON message to all connections for a specific project"""
        if project_id in self.active_connections:
            message = json.dumps(data)
            await self.broadcast_to_project(message, project_id)

    async def broadcast_to_user(self, message: str, user_id: int):
        """Broadcast message to all connections for a specific user"""
        if user_id in self.user_connections:
            disconnected = []
            for connection in self.user_connections[user_id]:
                try:
                    await connection.send_text(message)
                except Exception as e:
                    logger.error(f"Failed to send message to user {user_id}: {e}")
                    disconnected.append(connection)
            
            # Remove disconnected connections
            for connection in disconnected:
                self.user_connections[user_id].remove(connection)

    async def broadcast_json_to_user(self, data: Dict[str, Any], user_id: int):
        """Broadcast JSON message to all connections for a specific user"""
        if user_id in self.user_connections:
            message = json.dumps(data)
            await self.broadcast_to_user(message, user_id)

    async def broadcast_to_all(self, message: str):
        """Broadcast message to all active connections"""
        all_connections = []
        
        # Collect all connections
        for connections in self.active_connections.values():
            all_connections.extend(connections)
        
        all_connections.extend(self.global_connections)
        
        # Remove duplicates
        unique_connections = list(set(all_connections))
        
        disconnected = []
        for connection in unique_connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.error(f"Failed to broadcast message: {e}")
                disconnected.append(connection)
        
        # Clean up disconnected connections
        await self._cleanup_disconnected_connections(disconnected)

    async def broadcast_json_to_all(self, data: Dict[str, Any]):
        """Broadcast JSON message to all active connections"""
        message = json.dumps(data)
        await self.broadcast_to_all(message)

    async def add_global_connection(self, websocket: WebSocket):
        """Add connection to global broadcast group"""
        await websocket.accept()
        self.global_connections.append(websocket)
        logger.info("Global WebSocket connection added")

    def get_connection_stats(self) -> Dict[str, Any]:
        """Get statistics about active connections"""
        total_project_connections = sum(len(connections) for connections in self.active_connections.values())
        total_user_connections = sum(len(connections) for connections in self.user_connections.values())
        
        return {
            "total_project_connections": total_project_connections,
            "total_user_connections": total_user_connections,
            "global_connections": len(self.global_connections),
            "active_projects": len(self.active_connections),
            "active_users": len(self.user_connections)
        }

    async def send_project_notification(self, project_id: int, notification_type: str, data: Dict[str, Any]):
        """Send notification to all connections for a project"""
        notification = {
            "type": "notification",
            "notification_type": notification_type,
            "project_id": project_id,
            "data": data,
            "timestamp": asyncio.get_event_loop().time()
        }
        await self.broadcast_json_to_project(notification, project_id)

    async def send_user_notification(self, user_id: int, notification_type: str, data: Dict[str, Any]):
        """Send notification to all connections for a user"""
        notification = {
            "type": "user_notification",
            "notification_type": notification_type,
            "user_id": user_id,
            "data": data,
            "timestamp": asyncio.get_event_loop().time()
        }
        await self.broadcast_json_to_user(notification, user_id)

    async def send_system_notification(self, notification_type: str, data: Dict[str, Any]):
        """Send system-wide notification"""
        notification = {
            "type": "system_notification",
            "notification_type": notification_type,
            "data": data,
            "timestamp": asyncio.get_event_loop().time()
        }
        await self.broadcast_json_to_all(notification)

    async def _cleanup_disconnected_connections(self, disconnected_connections: List[WebSocket]):
        """Clean up disconnected connections from all groups"""
        for connection in disconnected_connections:
            # Remove from project connections
            for project_id, connections in self.active_connections.items():
                if connection in connections:
                    connections.remove(connection)
            
            # Remove from user connections
            for user_id, connections in self.user_connections.items():
                if connection in connections:
                    connections.remove(connection)
            
            # Remove from global connections
            if connection in self.global_connections:
                self.global_connections.remove(connection)

    async def handle_ping_pong(self, websocket: WebSocket):
        """Handle ping/pong for connection health check"""
        try:
            await websocket.send_json({"type": "ping"})
            response = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
            return response.get("type") == "pong"
        except Exception:
            return False


# Global connection manager instance
manager = ConnectionManager()


class WebSocketHandler:
    """Handles WebSocket message processing"""
    
    def __init__(self, connection_manager: ConnectionManager):
        self.manager = connection_manager

    async def handle_message(self, websocket: WebSocket, project_id: int, message: Dict[str, Any]):
        """Process incoming WebSocket messages"""
        message_type = message.get("type")
        
        if message_type == "terminal_command":
            await self._handle_terminal_command(websocket, project_id, message)
        elif message_type == "get_logs":
            await self._handle_get_logs(websocket, project_id, message)
        elif message_type == "subscribe_status":
            await self._handle_subscribe_status(websocket, project_id, message)
        elif message_type == "ping":
            await self._handle_ping(websocket, message)
        elif message_type == "file_change":
            await self._handle_file_change(websocket, project_id, message)
        else:
            await self._handle_unknown_message(websocket, message)

    async def _handle_terminal_command(self, websocket: WebSocket, project_id: int, message: Dict[str, Any]):
        """Handle terminal command execution"""
        try:
            from app.core.docker_manager import DockerManager
            
            command = message.get("command", "")
            if not command.strip():
                await self.manager.send_json_personal_message({
                    "type": "terminal_output",
                    "error": "Empty command"
                }, websocket)
                return
            
            docker_manager = DockerManager()
            result = await docker_manager.exec_command(f"project_{project_id}", command)
            
            await self.manager.send_json_personal_message({
                "type": "terminal_output",
                "data": result,
                "command": command
            }, websocket)
            
        except Exception as e:
            await self.manager.send_json_personal_message({
                "type": "terminal_output",
                "error": str(e),
                "command": message.get("command", "")
            }, websocket)

    async def _handle_get_logs(self, websocket: WebSocket, project_id: int, message: Dict[str, Any]):
        """Handle log retrieval request"""
        try:
            from app.core.docker_manager import DockerManager
            
            tail = message.get("tail", 100)
            docker_manager = DockerManager()
            logs = await docker_manager.get_logs(f"project_{project_id}", tail)
            
            await self.manager.send_json_personal_message({
                "type": "logs",
                "data": logs,
                "tail": tail
            }, websocket)
            
        except Exception as e:
            await self.manager.send_json_personal_message({
                "type": "logs",
                "error": str(e)
            }, websocket)

    async def _handle_subscribe_status(self, websocket: WebSocket, project_id: int, message: Dict[str, Any]):
        """Handle status subscription request"""
        try:
            from app.core.docker_manager import DockerManager
            
            docker_manager = DockerManager()
            status = await docker_manager.get_container_status(f"project_{project_id}")
            
            await self.manager.send_json_personal_message({
                "type": "status_update",
                "data": status
            }, websocket)
            
        except Exception as e:
            await self.manager.send_json_personal_message({
                "type": "status_update",
                "error": str(e)
            }, websocket)

    async def _handle_ping(self, websocket: WebSocket, message: Dict[str, Any]):
        """Handle ping message"""
        await self.manager.send_json_personal_message({
            "type": "pong",
            "timestamp": asyncio.get_event_loop().time()
        }, websocket)

    async def _handle_file_change(self, websocket: WebSocket, project_id: int, message: Dict[str, Any]):
        """Handle file change notification"""
        # Broadcast file change to other connections for the same project
        await self.manager.broadcast_json_to_project({
            "type": "file_changed",
            "file_path": message.get("file_path"),
            "change_type": message.get("change_type", "modified"),
            "timestamp": asyncio.get_event_loop().time()
        }, project_id)

    async def _handle_unknown_message(self, websocket: WebSocket, message: Dict[str, Any]):
        """Handle unknown message types"""
        await self.manager.send_json_personal_message({
            "type": "error",
            "message": f"Unknown message type: {message.get('type')}"
        }, websocket)


# Global WebSocket handler instance
websocket_handler = WebSocketHandler(manager)