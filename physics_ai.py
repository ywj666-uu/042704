import pygame
import math
import random
from typing import List, Dict, Tuple, Optional, Set
from enum import Enum
from collections import deque
from dataclasses import dataclass, field


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)
    
    def is_opposite(self, other: 'Direction') -> bool:
        return (self.value[0] == -other.value[0] and 
                self.value[1] == -other.value[1])
    
    def get_angle(self) -> float:
        dx, dy = self.value
        return math.atan2(dy, dx)
    
    @staticmethod
    def from_angle(angle: float) -> 'Direction':
        normalized = angle % (2 * math.pi)
        if normalized < math.pi / 4 or normalized >= 7 * math.pi / 4:
            return Direction.RIGHT
        elif normalized < 3 * math.pi / 4:
            return Direction.DOWN
        elif normalized < 5 * math.pi / 4:
            return Direction.LEFT
        else:
            return Direction.UP


@dataclass
class PhysicsParams:
    friction_ice: float = 0.3
    friction_normal: float = 0.9
    inertia_max_steps: int = 3
    inertia_decay_rate: float = 0.7
    control_response_rate_ice: float = 0.3
    control_response_rate_normal: float = 1.0
    slip_angle_threshold: float = math.pi / 6


@dataclass
class PathNode:
    x: int
    y: int
    g: float = float('inf')
    h: float = 0.0
    f: float = float('inf')
    parent: Optional['PathNode'] = None
    direction: Optional[Direction] = None
    on_ice: bool = False
    inertia_remaining: int = 0
    current_direction: Optional[Direction] = None
    
    def __eq__(self, other):
        if isinstance(other, PathNode):
            return self.x == other.x and self.y == other.y
        return False
    
    def __hash__(self):
        return hash((self.x, self.y))


@dataclass
class DriftOpportunity:
    target_position: Tuple[int, int]
    entry_direction: Direction
    exit_direction: Direction
    drift_distance: int
    success_probability: float
    reward: float
    risk: float


class PhysicsBasedPathFinder:
    def __init__(self, width: int, height: int, block_size: int,
                 physics_params: PhysicsParams = None):
        self.width = width
        self.height = height
        self.block_size = block_size
        self.grid_width = width // block_size
        self.grid_height = height // block_size
        self.physics = physics_params or PhysicsParams()
        
        self.ice_tiles: Set[Tuple[int, int]] = set()
        self.rail_tiles: Dict[Tuple[int, int], Tuple[int, int]] = {}
    
    def set_map_features(self, ice_zones: List[Tuple[int, int, int, int]],
                          rail_pairs: List[Tuple[Tuple[int, int], Tuple[int, int]]]):
        self.ice_tiles.clear()
        for zone in ice_zones:
            x, y, w, h = zone
            for i in range(w):
                for j in range(h):
                    self.ice_tiles.add((x + i, y + j))
        
        self.rail_tiles.clear()
        for entry, exit_ in rail_pairs:
            self.rail_tiles[entry] = exit_
            self.rail_tiles[exit_] = entry
    
    def is_ice_tile(self, x: int, y: int) -> bool:
        return (x, y) in self.ice_tiles
    
    def get_slip_probability(self, current_dir: Direction, target_dir: Direction,
                              on_ice: bool) -> float:
        if not on_ice:
            return 0.0
        
        angle_diff = abs(current_dir.get_angle() - target_dir.get_angle())
        angle_diff = min(angle_diff, 2 * math.pi - angle_diff)
        
        if angle_diff <= self.physics.slip_angle_threshold:
            return 0.1
        
        slip_prob = 0.8 * (angle_diff / math.pi)
        return min(0.9, slip_prob)
    
    def predict_glide_path(self, start_x: int, start_y: int,
                           initial_direction: Direction,
                           start_on_ice: bool) -> List[Tuple[int, int]]:
        path = []
        current_x, current_y = start_x, start_y
        remaining_inertia = self.physics.inertia_max_steps if start_on_ice else 0
        current_direction = initial_direction
        
        while remaining_inertia > 0:
            dx, dy = current_direction.value
            current_x += dx
            current_y += dy
            
            if not self._is_valid_position(current_x, current_y):
                break
            
            path.append((current_x, current_y))
            
            on_ice = self.is_ice_tile(current_x, current_y)
            if on_ice:
                remaining_inertia = int(remaining_inertia * self.physics.inertia_decay_rate)
            else:
                remaining_inertia = 0
        
        return path
    
    def _is_valid_position(self, x: int, y: int) -> bool:
        return (0 < x < self.grid_width - 1 and 
                0 < y < self.grid_height - 1)
    
    def calculate_reward(self, node: PathNode, target: Tuple[int, int],
                         obstacles: Set[Tuple[int, int]]) -> float:
        distance = abs(node.x - target[0]) + abs(node.y - target[1])
        
        base_reward = 100.0 - distance * 2.0
        
        if node.on_ice:
            if distance < 3:
                base_reward += 20.0
            else:
                base_reward -= 5.0
        
        if node.direction:
            target_dx = target[0] - node.x
            target_dy = target[1] - node.y
            if abs(target_dx) > abs(target_dy):
                ideal_dir = Direction.RIGHT if target_dx > 0 else Direction.LEFT
            else:
                ideal_dir = Direction.DOWN if target_dy > 0 else Direction.UP
            
            if node.direction == ideal_dir:
                base_reward += 10.0
        
        if (node.x, node.y) in self.rail_tiles:
            exit_pos = self.rail_tiles[(node.x, node.y)]
            exit_distance = abs(exit_pos[0] - target[0]) + abs(exit_pos[1] - target[1])
            if exit_distance < distance:
                base_reward += 50.0
        
        return max(-100.0, base_reward)
    
    def physics_aware_a_star(self, start: Tuple[int, int],
                              target: Tuple[int, int],
                              obstacles: Set[Tuple[int, int]],
                              start_direction: Direction = None) -> Optional[List[Tuple[int, int]]]:
        if start == target:
            return []
        
        start_on_ice = self.is_ice_tile(start[0], start[1])
        
        start_node = PathNode(
            x=start[0],
            y=start[1],
            g=0.0,
            h=abs(start[0] - target[0]) + abs(start[1] - target[1]),
            on_ice=start_on_ice,
            current_direction=start_direction
        )
        start_node.f = start_node.h
        
        open_set = {start_node}
        closed_set = set()
        
        came_from: Dict[PathNode, PathNode] = {}
        
        while open_set:
            current = min(open_set, key=lambda n: n.f)
            
            if (current.x, current.y) == target:
                path = []
                while current in came_from:
                    path.append((current.x, current.y))
                    current = came_from[current]
                path.reverse()
                return path
            
            open_set.remove(current)
            closed_set.add(current)
            
            for direction in [Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT]:
                if current.current_direction and direction.is_opposite(current.current_direction):
                    continue
                
                dx, dy = direction.value
                new_x = current.x + dx
                new_y = current.y + dy
                
                if not self._is_valid_position(new_x, new_y):
                    continue
                
                if (new_x, new_y) in obstacles:
                    continue
                
                move_cost = self._calculate_move_cost(
                    current, direction, (new_x, new_y)
                )
                
                new_on_ice = self.is_ice_tile(new_x, new_y)
                
                tentative_g = current.g + move_cost
                
                if (new_x, new_y) in self.rail_tiles:
                    exit_pos = self.rail_tiles[(new_x, new_y)]
                    new_x, new_y = exit_pos
                    tentative_g += 2.0
                    new_on_ice = self.is_ice_tile(new_x, new_y)
                
                neighbor = PathNode(
                    x=new_x,
                    y=new_y,
                    on_ice=new_on_ice,
                    current_direction=direction
                )
                
                if neighbor in closed_set:
                    continue
                
                if tentative_g < neighbor.g:
                    came_from[neighbor] = current
                    neighbor.g = tentative_g
                    neighbor.h = abs(new_x - target[0]) + abs(new_y - target[1])
                    neighbor.f = neighbor.g + neighbor.h
                    
                    if neighbor not in open_set:
                        open_set.add(neighbor)
        
        return None
    
    def _calculate_move_cost(self, current: PathNode, direction: Direction,
                              new_pos: Tuple[int, int]) -> float:
        base_cost = 1.0
        
        new_on_ice = self.is_ice_tile(new_pos[0], new_pos[1])
        
        if new_on_ice:
            if current.current_direction and direction != current.current_direction:
                slip_prob = self.get_slip_probability(
                    current.current_direction, direction, new_on_ice
                )
                base_cost += slip_prob * 5.0
        
        if (new_pos[0], new_pos[1]) in self.rail_tiles:
            base_cost -= 0.5
        
        return base_cost
    
    def find_drift_opportunities(self, snake_pos: Tuple[int, int],
                                  snake_direction: Direction,
                                  foods: List[Tuple[int, int]],
                                  obstacles: Set[Tuple[int, int]]) -> List[DriftOpportunity]:
        opportunities = []
        
        for food in foods:
            path_to_food = self.physics_aware_a_star(
                snake_pos, food, obstacles, snake_direction
            )
            
            if not path_to_food:
                continue
            
            ice_count = sum(1 for pos in path_to_food if self.is_ice_tile(pos[0], pos[1]))
            
            if ice_count >= 2:
                entry_idx = next(
                    (i for i, pos in enumerate(path_to_food) 
                     if self.is_ice_tile(pos[0], pos[1])),
                    None
                )
                
                if entry_idx is not None and entry_idx < len(path_to_food) - 1:
                    entry_pos = path_to_food[entry_idx]
                    
                    before_idx = max(0, entry_idx - 1)
                    after_idx = min(len(path_to_food) - 1, entry_idx + 1)
                    
                    before_pos = path_to_food[before_idx]
                    after_pos = path_to_food[after_idx]
                    
                    entry_dir = self._get_direction(before_pos, entry_pos)
                    exit_dir = self._get_direction(entry_pos, after_pos)
                    
                    if entry_dir and exit_dir and entry_dir != exit_dir:
                        success_prob = 1.0 - self.get_slip_probability(
                            entry_dir, exit_dir, True
                        )
                        
                        distance_to_food = len(path_to_food) - entry_idx
                        drift_distance = min(3, distance_to_food)
                        
                        reward = 100.0 + (drift_distance * 20.0)
                        risk = (1.0 - success_prob) * 50.0
                        
                        opportunity = DriftOpportunity(
                            target_position=food,
                            entry_direction=entry_dir,
                            exit_direction=exit_dir,
                            drift_distance=drift_distance,
                            success_probability=success_prob,
                            reward=reward,
                            risk=risk
                        )
                        
                        opportunities.append(opportunity)
        
        opportunities.sort(key=lambda o: o.reward - o.risk, reverse=True)
        return opportunities
    
    def _get_direction(self, from_pos: Tuple[int, int], 
                       to_pos: Tuple[int, int]) -> Optional[Direction]:
        dx = to_pos[0] - from_pos[0]
        dy = to_pos[1] - from_pos[1]
        
        if dx > 0:
            return Direction.RIGHT
        elif dx < 0:
            return Direction.LEFT
        elif dy > 0:
            return Direction.DOWN
        elif dy < 0:
            return Direction.UP
        
        return None


class AdvancedPhysicsAIController:
    def __init__(self, difficulty: float = 0.95,
                 path_finder: PhysicsBasedPathFinder = None):
        self.difficulty = difficulty
        self.path_finder = path_finder
        self.physics = PhysicsParams()
        
        self.current_strategy = "chase"
        self.consecutive_drifts = 0
        self.memory = deque(maxlen=200)
        
        self.drift_mode_enabled = True
        self.rail_usage_enabled = True
        
        self.last_decision_time = 0
        self.decision_cooldown = 100
    
    def set_map_features(self, ice_zones: List[Tuple[int, int, int, int]],
                          rail_pairs: List[Tuple[Tuple[int, int], Tuple[int, int]]]):
        if self.path_finder:
            self.path_finder.set_map_features(ice_zones, rail_pairs)
    
    def evaluate_move(self, hunter_snake, prey_snake, all_snakes,
                      display_width, display_height, block_size,
                      foods, changchun_map=None) -> Direction:
        if not prey_snake or not hunter_snake:
            return hunter_snake.direction
        
        current_time = pygame.time.get_ticks()
        if current_time - self.last_decision_time < self.decision_cooldown:
            return hunter_snake.direction
        
        self.last_decision_time = current_time
        
        if not self.path_finder:
            self.path_finder = PhysicsBasedPathFinder(
                display_width, display_height, block_size, self.physics
            )
            
            if changchun_map:
                self.path_finder.set_map_features(
                    changchun_map.ice_zones,
                    changchun_map.rail_pairs
                )
        
        hunter_head = hunter_snake.get_head()
        prey_head = prey_snake.get_head()
        
        if not hunter_head or not prey_head:
            return hunter_snake.direction
        
        hunter_grid = (hunter_head.x // block_size, hunter_head.y // block_size)
        prey_grid = (prey_head.x // block_size, prey_head.y // block_size)
        
        obstacles = self._collect_obstacles(all_snakes, block_size)
        
        food_positions = [
            (food.get_rect().x // block_size, food.get_rect().y // block_size)
            for food in foods
        ]
        
        self._update_strategy(hunter_grid, prey_grid, food_positions, obstacles)
        
        if self.drift_mode_enabled and self.current_strategy == "drift":
            drift_opportunity = self._evaluate_drift_opportunity(
                hunter_grid, hunter_snake.direction, food_positions, obstacles
            )
            
            if drift_opportunity:
                return drift_opportunity.entry_direction
        
        target = self._determine_target(hunter_grid, prey_grid, food_positions, obstacles)
        
        path = self.path_finder.physics_aware_a_star(
            hunter_grid, target, obstacles, hunter_snake.direction
        )
        
        if not path or len(path) == 0:
            return self._flee_or_random(hunter_snake, prey_grid, obstacles, block_size)
        
        next_grid = path[0]
        
        new_direction = self._get_direction(hunter_grid, next_grid)
        
        if new_direction and not hunter_snake.direction.is_opposite(new_direction):
            if random.random() < self.difficulty:
                self._record_decision(hunter_grid, new_direction, target)
                return new_direction
        
        return hunter_snake.direction
    
    def _update_strategy(self, hunter_grid, prey_grid, food_positions, obstacles):
        distance_to_prey = abs(hunter_grid[0] - prey_grid[0]) + abs(hunter_grid[1] - prey_grid[1])
        
        if self.path_finder:
            hunter_on_ice = self.path_finder.is_ice_tile(hunter_grid[0], hunter_grid[1])
            prey_on_ice = self.path_finder.is_ice_tile(prey_grid[0], prey_grid[1])
            
            if food_positions:
                for food in food_positions:
                    path_to_food = self.path_finder.physics_aware_a_star(
                        hunter_grid, food, obstacles
                    )
                    
                    if path_to_food:
                        ice_count = sum(
                            1 for pos in path_to_food 
                            if self.path_finder.is_ice_tile(pos[0], pos[1])
                        )
                        
                        if ice_count >= 2 and distance_to_prey > 5:
                            self.current_strategy = "drift"
                            return
        
        if distance_to_prey < 3:
            self.current_strategy = "aggressive_chase"
        elif distance_to_prey < 8:
            self.current_strategy = "intercept"
        else:
            self.current_strategy = "opportunistic"
    
    def _evaluate_drift_opportunity(self, hunter_grid, hunter_direction,
                                     food_positions, obstacles) -> Optional[DriftOpportunity]:
        if not self.path_finder:
            return None
        
        opportunities = self.path_finder.find_drift_opportunities(
            hunter_grid, hunter_direction, food_positions, obstacles
        )
        
        if opportunities:
            best = opportunities[0]
            
            if best.success_probability > 0.5 and best.reward > best.risk:
                self.consecutive_drifts += 1
                return best
        
        return None
    
    def _determine_target(self, hunter_grid, prey_grid, food_positions, obstacles):
        if self.current_strategy == "aggressive_chase":
            return prey_grid
        
        elif self.current_strategy == "intercept":
            return self._predict_prey_position(prey_grid, (0, 0), 3)
        
        elif self.current_strategy == "opportunistic":
            if food_positions:
                nearest_food = min(
                    food_positions,
                    key=lambda f: abs(hunter_grid[0] - f[0]) + abs(hunter_grid[1] - f[1])
                )
                
                prey_distance = abs(hunter_grid[0] - prey_grid[0]) + abs(hunter_grid[1] - prey_grid[1])
                food_distance = abs(hunter_grid[0] - nearest_food[0]) + abs(hunter_grid[1] - nearest_food[1])
                
                if food_distance < prey_distance / 2:
                    return nearest_food
            
            return prey_grid
        
        else:
            return prey_grid
    
    def _predict_prey_position(self, current_pos, direction, steps):
        dx, dy = direction
        return (
            current_pos[0] + dx * steps,
            current_pos[1] + dy * steps
        )
    
    def _collect_obstacles(self, all_snakes, block_size) -> Set[Tuple[int, int]]:
        obstacles = set()
        
        for snake in all_snakes:
            for segment in snake.get_body_rects():
                grid_pos = (segment.x // block_size, segment.y // block_size)
                obstacles.add(grid_pos)
        
        return obstacles
    
    def _get_direction(self, from_pos, to_pos) -> Optional[Direction]:
        dx = to_pos[0] - from_pos[0]
        dy = to_pos[1] - from_pos[1]
        
        if dx > 0:
            return Direction.RIGHT
        elif dx < 0:
            return Direction.LEFT
        elif dy > 0:
            return Direction.DOWN
        elif dy < 0:
            return Direction.UP
        
        return None
    
    def _flee_or_random(self, snake, threat_pos, obstacles, block_size):
        head = snake.get_head()
        if not head:
            return snake.direction
        
        head_grid = (head.x // block_size, head.y // block_size)
        
        safe_directions = []
        all_directions = [Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT]
        
        for direction in all_directions:
            if snake.direction.is_opposite(direction):
                continue
            
            dx, dy = direction.value
            test_grid = (head_grid[0] + dx, head_grid[1] + dy)
            
            if test_grid not in obstacles:
                current_dist = abs(head_grid[0] - threat_pos[0]) + abs(head_grid[1] - threat_pos[1])
                new_dist = abs(test_grid[0] - threat_pos[0]) + abs(test_grid[1] - threat_pos[1])
                
                if new_dist > current_dist:
                    safe_directions.append((direction, new_dist))
        
        if safe_directions:
            safe_directions.sort(key=lambda x: x[1], reverse=True)
            return safe_directions[0][0]
        
        return snake.direction
    
    def _record_decision(self, position, direction, target):
        self.memory.append({
            'position': position,
            'direction': direction,
            'target': target,
            'strategy': self.current_strategy,
            'timestamp': pygame.time.get_ticks()
        })


class IoTController:
    def __init__(self):
        self.connected = False
        self.device_type = None
        
        self.gyro_data = {'x': 0.0, 'y': 0.0, 'z': 0.0}
        self.accel_data = {'x': 0.0, 'y': 0.0, 'z': 0.0}
        
        self.calibration_offset = {'x': 0.0, 'y': 0.0}
        self.sensitivity = 1.0
        
        self.last_update_time = 0
        self.update_interval = 50
    
    def connect(self, device_type: str = "phone") -> bool:
        self.device_type = device_type
        self.connected = True
        self._calibrate()
        return True
    
    def disconnect(self):
        self.connected = False
    
    def _calibrate(self):
        self.calibration_offset = {
            'x': self.gyro_data['x'],
            'y': self.gyro_data['y']
        }
    
    def set_gyro_data(self, x: float, y: float, z: float = 0.0):
        self.gyro_data = {'x': x, 'y': y, 'z': z}
    
    def set_accel_data(self, x: float, y: float, z: float):
        self.accel_data = {'x': x, 'y': y, 'z': z}
    
    def get_direction(self) -> Optional[Direction]:
        if not self.connected:
            return None
        
        current_time = pygame.time.get_ticks()
        if current_time - self.last_update_time < self.update_interval:
            return None
        
        self.last_update_time = current_time
        
        adjusted_x = self.gyro_data['x'] - self.calibration_offset['x']
        adjusted_y = self.gyro_data['y'] - self.calibration_offset['y']
        
        adjusted_x *= self.sensitivity
        adjusted_y *= self.sensitivity
        
        threshold = 0.3
        
        if abs(adjusted_x) > abs(adjusted_y):
            if adjusted_x > threshold:
                return Direction.RIGHT
            elif adjusted_x < -threshold:
                return Direction.LEFT
        else:
            if adjusted_y > threshold:
                return Direction.DOWN
            elif adjusted_y < -threshold:
                return Direction.UP
        
        return None


class AREnvironment:
    def __init__(self):
        self.enabled = False
        self.scene_type = "city"
        self.real_world_positions = {}
        
        self.ar_objects = []
        self.player_position = (0.0, 0.0, 0.0)
        
        self.connection_status = False
        self.network_latency = 0
    
    def connect(self, glasses_type: str = "smart_glasses") -> bool:
        self.enabled = True
        self.connection_status = True
        return True
    
    def disconnect(self):
        self.enabled = False
        self.connection_status = False
    
    def set_real_world_position(self, lat: float, lon: float, alt: float = 0.0):
        self.player_position = (lat, lon, alt)
    
    def map_game_to_real_world(self, game_grid, real_world_center):
        lat_center, lon_center = real_world_center
        
        grid_to_lat = 0.0001
        grid_to_lon = 0.00015
        
        real_lat = lat_center + game_grid[0] * grid_to_lat
        real_lon = lon_center + game_grid[1] * grid_to_lon
        
        return (real_lat, real_lon)
    
    def check_collision_with_real_world(self, game_position) -> bool:
        return False
    
    def get_latency(self) -> int:
        return self.network_latency


class Changchun5GNetwork:
    def __init__(self):
        self.connected = False
        self.network_type = "5G"
        self.base_stations = [
            (43.88, 125.35),
            (43.89, 125.34),
            (43.87, 125.36),
        ]
    
    def connect(self) -> bool:
        self.connected = True
        return True
    
    def disconnect(self):
        self.connected = False
    
    def get_signal_strength(self, position: Tuple[float, float]) -> float:
        if not self.connected:
            return 0.0
        
        lat, lon = position
        
        min_distance = float('inf')
        for station in self.base_stations:
            distance = math.sqrt(
                (lat - station[0])**2 + 
                (lon - station[1])**2
            )
            min_distance = min(min_distance, distance)
        
        signal_strength = max(0.0, 1.0 - min_distance * 100)
        return signal_strength
    
    def transfer_data(self, data) -> bool:
        return self.connected and random.random() < 0.99


class IntegratedGameSystem:
    def __init__(self):
        self.physics_ai = AdvancedPhysicsAIController()
        self.iot_controller = IoTController()
        self.ar_environment = AREnvironment()
        self.network_5g = Changchun5GNetwork()
        
        self.game_mode = "single"
        self.control_mode = "keyboard"
        
        self.changchun_location = (43.8850, 125.3480)
    
    def setup_ai_mode(self, difficulty: float = 0.95):
        self.physics_ai = AdvancedPhysicsAIController(difficulty)
        self.game_mode = "ai_vs_player"
    
    def setup_iot_control(self, device_type: str = "phone"):
        self.iot_controller.connect(device_type)
        self.control_mode = "gyroscope"
    
    def setup_ar_mode(self, glasses_type: str = "smart_glasses"):
        self.ar_environment.connect(glasses_type)
        self.ar_environment.set_real_world_position(
            self.changchun_location[0],
            self.changchun_location[1]
        )
        self.game_mode = "ar"
    
    def setup_5g_connection(self):
        self.network_5g.connect()
    
    def update_gyro_from_phone(self, x: float, y: float, z: float = 0.0):
        if self.control_mode == "gyroscope":
            self.iot_controller.set_gyro_data(x, y, z)
    
    def get_gyro_direction(self) -> Optional[Direction]:
        if self.control_mode == "gyroscope":
            return self.iot_controller.get_direction()
        return None
    
    def update_ar_position(self, lat: float, lon: float):
        if self.ar_environment.enabled:
            self.ar_environment.set_real_world_position(lat, lon)
    
    def process_network_data(self):
        if self.network_5g.connected:
            signal = self.network_5g.get_signal_strength(
                self.changchun_location
            )
            return signal > 0.5
        return False
    
    def shutdown(self):
        self.iot_controller.disconnect()
        self.ar_environment.disconnect()
        self.network_5g.disconnect()
