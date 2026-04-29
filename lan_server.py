import socket
import threading
import json
import pickle
import struct
from enum import Enum
from typing import Dict, List, Tuple, Optional
import time


class NetworkCommand(Enum):
    JOIN = "join"
    LEAVE = "leave"
    MOVE = "move"
    GAME_STATE = "game_state"
    START_GAME = "start_game"
    END_GAME = "end_game"
    PING = "ping"


class PlayerData:
    def __init__(self, player_id: int, name: str, color: tuple):
        self.player_id = player_id
        self.name = name
        self.color = color
        self.score = 0
        self.alive = True


class ServerGameState:
    def __init__(self):
        self.players: Dict[int, PlayerData] = {}
        self.food_positions: List[Tuple[int, int]] = []
        self.snake_bodies: Dict[int, List[Tuple[int, int]]] = {}
        self.directions: Dict[int, Tuple[int, int]] = {}
        self.game_running = False
        self.game_time = 0


class LANServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 12345):
        self.host = host
        self.port = port
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        
        self.clients: Dict[int, socket.socket] = {}
        self.client_addresses: Dict[int, Tuple[str, int]] = {}
        
        self.game_state = ServerGameState()
        self.next_player_id = 0
        
        self.running = False
        self.lock = threading.Lock()
        
        self.game_thread = None
    
    def start(self):
        try:
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(5)
            self.running = True
            
            print(f"Server started on {self.host}:{self.port}")
            
            accept_thread = threading.Thread(target=self._accept_clients, daemon=True)
            accept_thread.start()
            
            self.game_thread = threading.Thread(target=self._game_loop, daemon=True)
            self.game_thread.start()
            
            return True
        except Exception as e:
            print(f"Failed to start server: {e}")
            return False
    
    def stop(self):
        self.running = False
        
        with self.lock:
            for client in self.clients.values():
                try:
                    client.close()
                except:
                    pass
            
            self.clients.clear()
        
        self.server_socket.close()
        print("Server stopped")
    
    def _accept_clients(self):
        while self.running:
            try:
                self.server_socket.settimeout(1.0)
                client_socket, addr = self.server_socket.accept()
                
                with self.lock:
                    player_id = self.next_player_id
                    self.next_player_id += 1
                    
                    self.clients[player_id] = client_socket
                    self.client_addresses[player_id] = addr
                    
                    self.game_state.players[player_id] = PlayerData(
                        player_id=player_id,
                        name=f"Player {player_id}",
                        color=self._get_player_color(player_id)
                    )
                    self.game_state.snake_bodies[player_id] = []
                    self.game_state.directions[player_id] = (1, 0)
                
                print(f"Player {player_id} joined from {addr}")
                
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(player_id, client_socket),
                    daemon=True
                )
                client_thread.start()
            
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"Error accepting client: {e}")
    
    def _handle_client(self, player_id: int, client_socket: socket.socket):
        buffer = b""
        
        while self.running:
            try:
                client_socket.settimeout(1.0)
                data = client_socket.recv(4096)
                
                if not data:
                    break
                
                buffer += data
                
                while len(buffer) >= 4:
                    length = struct.unpack("<I", buffer[:4])[0]
                    
                    if len(buffer) >= 4 + length:
                        message = buffer[4:4 + length]
                        buffer = buffer[4 + length:]
                        
                        self._process_message(player_id, message)
                    else:
                        break
            
            except socket.timeout:
                continue
            except Exception as e:
                print(f"Error handling client {player_id}: {e}")
                break
        
        self._remove_player(player_id)
    
    def _process_message(self, player_id: int, message: bytes):
        try:
            data = json.loads(message.decode('utf-8'))
            command = data.get('command')
            
            if command == NetworkCommand.JOIN.value:
                name = data.get('name', f"Player {player_id}")
                with self.lock:
                    if player_id in self.game_state.players:
                        self.game_state.players[player_id].name = name
            
            elif command == NetworkCommand.MOVE.value:
                direction = data.get('direction')
                if direction:
                    with self.lock:
                        self.game_state.directions[player_id] = direction
            
            elif command == NetworkCommand.PING.value:
                self._send_pong(player_id)
            
            elif command == NetworkCommand.LEAVE.value:
                self._remove_player(player_id)
        
        except Exception as e:
            print(f"Error processing message: {e}")
    
    def _remove_player(self, player_id: int):
        with self.lock:
            if player_id in self.clients:
                try:
                    self.clients[player_id].close()
                except:
                    pass
                
                del self.clients[player_id]
                del self.client_addresses[player_id]
                
                if player_id in self.game_state.players:
                    del self.game_state.players[player_id]
                if player_id in self.game_state.snake_bodies:
                    del self.game_state.snake_bodies[player_id]
                if player_id in self.game_state.directions:
                    del self.game_state.directions[player_id]
            
            print(f"Player {player_id} left")
    
    def _send_pong(self, player_id: int):
        message = json.dumps({'command': 'pong'})
        self._send_message(player_id, message)
    
    def _send_message(self, player_id: int, message: str):
        try:
            with self.lock:
                if player_id in self.clients:
                    data = message.encode('utf-8')
                    length = struct.pack("<I", len(data))
                    self.clients[player_id].sendall(length + data)
        except Exception as e:
            print(f"Error sending message to {player_id}: {e}")
    
    def _broadcast(self, message: str):
        with self.lock:
            for player_id in list(self.clients.keys()):
                self._send_message(player_id, message)
    
    def _game_loop(self):
        while self.running:
            if self.game_state.game_running:
                self._update_game()
                self._broadcast_game_state()
            
            time.sleep(0.05)
    
    def _update_game(self):
        with self.lock:
            for player_id in self.game_state.players:
                if not self.game_state.players[player_id].alive:
                    continue
                
                dx, dy = self.game_state.directions.get(player_id, (1, 0))
                
                if self.game_state.snake_bodies[player_id]:
                    head = self.game_state.snake_bodies[player_id][-1]
                    new_head = (head[0] + dx * 20, head[1] + dy * 20)
                    self.game_state.snake_bodies[player_id].append(new_head)
                    
                    if len(self.game_state.snake_bodies[player_id]) > 3:
                        self.game_state.snake_bodies[player_id].pop(0)
    
    def _broadcast_game_state(self):
        with self.lock:
            state = {
                'players': {
                    pid: {
                        'name': p.name,
                        'color': p.color,
                        'score': p.score,
                        'alive': p.alive
                    }
                    for pid, p in self.game_state.players.items()
                },
                'snake_bodies': self.game_state.snake_bodies,
                'food_positions': self.game_state.food_positions,
                'game_time': self.game_state.game_time
            }
        
        message = json.dumps(state)
        self._broadcast(message)
    
    def _get_player_color(self, player_id: int) -> tuple:
        colors = [
            (0, 255, 0),
            (255, 0, 0),
            (0, 0, 255),
            (255, 255, 0),
            (255, 0, 255),
            (0, 255, 255)
        ]
        return colors[player_id % len(colors)]


class LANClient:
    def __init__(self, name: str = "Player"):
        self.name = name
        self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.player_id = -1
        self.connected = False
        
        self.game_state = {}
        self.lock = threading.Lock()
        
        self.listener_thread = None
    
    def connect(self, host: str, port: int) -> bool:
        try:
            self.client_socket.connect((host, port))
            self.connected = True
            
            self.listener_thread = threading.Thread(
                target=self._listen_loop,
                daemon=True
            )
            self.listener_thread.start()
            
            self.send_command(NetworkCommand.JOIN, {'name': self.name})
            
            return True
        except Exception as e:
            print(f"Failed to connect: {e}")
            return False
    
    def disconnect(self):
        self.send_command(NetworkCommand.LEAVE)
        self.connected = False
        
        if self.listener_thread:
            self.listener_thread.join(timeout=1)
        
        self.client_socket.close()
    
    def _listen_loop(self):
        buffer = b""
        
        while self.connected:
            try:
                self.client_socket.settimeout(1.0)
                data = self.client_socket.recv(4096)
                
                if not data:
                    break
                
                buffer += data
                
                while len(buffer) >= 4:
                    length = struct.unpack("<I", buffer[:4])[0]
                    
                    if len(buffer) >= 4 + length:
                        message = buffer[4:4 + length]
                        buffer = buffer[4 + length:]
                        
                        self._process_message(message)
                    else:
                        break
            
            except socket.timeout:
                continue
            except Exception as e:
                print(f"Error receiving data: {e}")
                break
        
        self.connected = False
    
    def _process_message(self, message: bytes):
        try:
            data = json.loads(message.decode('utf-8'))
            
            if 'players' in data:
                with self.lock:
                    self.game_state = data
            
            elif data.get('command') == 'pong':
                pass
        
        except Exception as e:
            print(f"Error processing message: {e}")
    
    def send_command(self, command: NetworkCommand, data: dict = None):
        if not self.connected:
            return
        
        message = {'command': command.value}
        if data:
            message.update(data)
        
        try:
            json_str = json.dumps(message)
            data = json_str.encode('utf-8')
            length = struct.pack("<I", len(data))
            self.client_socket.sendall(length + data)
        except Exception as e:
            print(f"Error sending command: {e}")
    
    def send_move(self, direction: Tuple[int, int]):
        self.send_command(NetworkCommand.MOVE, {'direction': direction})
    
    def get_game_state(self) -> dict:
        with self.lock:
            return self.game_state.copy()


def start_server():
    server = LANServer()
    if server.start():
        try:
            input("Press Enter to stop server...\n")
        finally:
            server.stop()


def test_client():
    client = LANClient("TestPlayer")
    if client.connect("127.0.0.1", 12345):
        print("Connected to server")
        
        try:
            while client.connected:
                direction = input("Enter direction (up/down/left/right): ").strip()
                dir_map = {
                    'up': (0, -1),
                    'down': (0, 1),
                    'left': (-1, 0),
                    'right': (1, 0)
                }
                
                if direction in dir_map:
                    client.send_move(dir_map[direction])
                elif direction == 'exit':
                    break
        finally:
            client.disconnect()


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "server":
        start_server()
    else:
        test_client()
