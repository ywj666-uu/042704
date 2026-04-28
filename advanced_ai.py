import pygame
import random
import math
from typing import List, Dict, Tuple, Optional, Set
from enum import Enum
from collections import deque


class AIStrategy(Enum):
    CHASE = "chase"
    INTERCEPT = "intercept"
    AMBUSH = "ambush"
    DEFENSIVE = "defensive"
    CIRCLE_TRAP = "circle_trap"


class MapTile(Enum):
    EMPTY = 0
    WALL = 1
    ICE = 2
    RAIL_ENTRY = 3
    RAIL_EXIT = 4
    FOOD = 5


class PathFinder:
    def __init__(self, width: int, height: int, block_size: int):
        self.width = width
        self.height = height
        self.block_size = block_size
        self.grid_width = width // block_size
        self.grid_height = height // block_size
    
    def get_neighbors(self, pos: Tuple[int, int], obstacles: Set[Tuple[int, int]]) -> List[Tuple[int, int]]:
        x, y = pos
        neighbors = []
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        for dx, dy in directions:
            nx, ny = x + dx, y + dy
            if 0 < nx < self.grid_width - 1 and 0 < ny < self.grid_height - 1:
                if (nx, ny) not in obstacles:
                    neighbors.append((nx, ny))
        
        return neighbors
    
    def a_star(self, start: Tuple[int, int], goal: Tuple[int, int], 
                obstacles: Set[Tuple[int, int]]) -> Optional[List[Tuple[int, int]]]:
        if start == goal:
            return []
        
        open_set = {start}
        came_from = {}
        
        g_score = {start: 0}
        f_score = {start: self._heuristic(start, goal)}
        
        while open_set:
            current = min(open_set, key=lambda pos: f_score.get(pos, float('inf')))
            
            if current == goal:
                return self._reconstruct_path(came_from, current)
            
            open_set.remove(current)
            
            for neighbor in self.get_neighbors(current, obstacles):
                tentative_g = g_score[current] + 1
                
                if tentative_g < g_score.get(neighbor, float('inf')):
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    f_score[neighbor] = tentative_g + self._heuristic(neighbor, goal)
                    
                    if neighbor not in open_set:
                        open_set.add(neighbor)
        
        return None
    
    def _heuristic(self, a: Tuple[int, int], b: Tuple[int, int]) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])
    
    def _reconstruct_path(self, came_from: Dict, current: Tuple[int, int]) -> List[Tuple[int, int]]:
        path = []
        while current in came_from:
            path.append(current)
            current = came_from[current]
        path.reverse()
        return path
    
    def find_escape_path(self, start: Tuple[int, int], threats: List[Tuple[int, int]],
                         obstacles: Set[Tuple[int, int]]) -> Optional[List[Tuple[int, int]]]:
        max_dist = 0
        best_goal = None
        
        for x in range(1, self.grid_width - 1):
            for y in range(1, self.grid_height - 1):
                if (x, y) not in obstacles:
                    min_dist = min(self._heuristic((x, y), threat) for threat in threats)
                    if min_dist > max_dist:
                        max_dist = min_dist
                        best_goal = (x, y)
        
        if best_goal:
            return self.a_star(start, best_goal, obstacles)
        return None
    
    def find_ambush_point(self, hunter_pos: Tuple[int, int], prey_pos: Tuple[int, int],
                          prey_dir: Tuple[int, int], obstacles: Set[Tuple[int, int]]) -> Optional[Tuple[int, int]]:
        px, py = prey_pos
        dx, dy = prey_dir
        
        ambush_points = []
        for i in range(1, 5):
            point = (px + dx * i, py + dy * i)
            if self._is_valid_point(point, obstacles):
                ambush_points.append(point)
        
        best_point = None
        min_dist = float('inf')
        
        for point in ambush_points:
            path = self.a_star(hunter_pos, point, obstacles)
            if path:
                if len(path) < min_dist:
                    min_dist = len(path)
                    best_point = point
        
        return best_point
    
    def _is_valid_point(self, pos: Tuple[int, int], obstacles: Set[Tuple[int, int]]) -> bool:
        x, y = pos
        return (0 < x < self.grid_width - 1 and 
                0 < y < self.grid_height - 1 and 
                (x, y) not in obstacles)
    
    def get_future_positions(self, start: Tuple[int, int], direction: Tuple[int, int],
                             steps: int) -> List[Tuple[int, int]]:
        positions = []
        x, y = start
        dx, dy = direction
        
        for _ in range(steps):
            x += dx
            y += dy
            positions.append((x, y))
        
        return positions


class AdvancedAIController:
    def __init__(self, difficulty: float = 0.9, path_finder: PathFinder = None):
        self.difficulty = difficulty
        self.path_finder = path_finder
        self.current_strategy = AIStrategy.CHASE
        self.predicted_prey_path = []
        self.ambush_target = None
        self.trap_circle_positions = []
        self.consecutive_chases = 0
        self.memory = deque(maxlen=100)
        
        self.strategy_weights = {
            AIStrategy.CHASE: 0.3,
            AIStrategy.INTERCEPT: 0.3,
            AIStrategy.AMBUSH: 0.2,
            AIStrategy.DEFENSIVE: 0.1,
            AIStrategy.CIRCLE_TRAP: 0.1
        }
    
    def evaluate_move(self, hunter_snake, prey_snake, all_snakes, 
                      display_width, display_height, block_size, foods):
        if not prey_snake or not hunter_snake:
            return hunter_snake.direction
        
        if self.path_finder is None:
            self.path_finder = PathFinder(display_width, display_height, block_size)
        
        hunter_head = hunter_snake.get_head()
        prey_head = prey_snake.get_head()
        
        if not hunter_head or not prey_head:
            return hunter_snake.direction
        
        hunter_grid = (hunter_head.x // block_size, hunter_head.y // block_size)
        prey_grid = (prey_head.x // block_size, prey_head.y // block_size)
        prey_dir = prey_snake.direction.value
        
        obstacles = self._collect_obstacles(all_snakes, block_size)
        
        self._update_strategy(hunter_grid, prey_grid, prey_dir, obstacles)
        
        target_pos = self._determine_target(hunter_grid, prey_grid, prey_dir, obstacles, foods, block_size)
        
        if target_pos is None:
            return self._random_safe_direction(hunter_snake, obstacles, block_size)
        
        path = self.path_finder.a_star(hunter_grid, target_pos, obstacles)
        
        if not path:
            return self._flee_or_random(hunter_snake, prey_grid, obstacles, block_size)
        
        next_grid = path[0] if path else hunter_grid
        
        new_direction = self._get_direction(hunter_grid, next_grid)
        
        if new_direction and not hunter_snake.direction.is_opposite(new_direction):
            if random.random() < self.difficulty:
                return new_direction
            else:
                return self._random_safe_direction(hunter_snake, obstacles, block_size)
        
        return hunter_snake.direction
    
    def _update_strategy(self, hunter_grid, prey_grid, prey_dir, obstacles):
        distance = abs(hunter_grid[0] - prey_grid[0]) + abs(hunter_grid[1] - prey_grid[1])
        
        new_weights = self.strategy_weights.copy()
        
        if distance < 5:
            self.consecutive_chases += 1
            if self.consecutive_chases > 10:
                new_weights[AIStrategy.CIRCLE_TRAP] = 0.4
                new_weights[AIStrategy.INTERCEPT] = 0.3
                new_weights[AIStrategy.CHASE] = 0.2
            else:
                new_weights[AIStrategy.CHASE] = 0.5
                new_weights[AIStrategy.INTERCEPT] = 0.3
        elif distance < 10:
            self.consecutive_chases = 0
            new_weights[AIStrategy.AMBUSH] = 0.4
            new_weights[AIStrategy.INTERCEPT] = 0.3
        else:
            self.consecutive_chases = 0
            new_weights[AIStrategy.DEFENSIVE] = 0.3
            new_weights[AIStrategy.CHASE] = 0.4
        
        self.strategy_weights = new_weights
        
        strategies = list(self.strategy_weights.keys())
        weights = list(self.strategy_weights.values())
        
        self.current_strategy = random.choices(strategies, weights=weights)[0]
        
        self.memory.append({
            'strategy': self.current_strategy,
            'hunter_pos': hunter_grid,
            'prey_pos': prey_grid
        })
    
    def _determine_target(self, hunter_grid, prey_grid, prey_dir, obstacles, foods, block_size):
        if self.current_strategy == AIStrategy.CHASE:
            return prey_grid
        
        elif self.current_strategy == AIStrategy.INTERCEPT:
            return self._calculate_interception(hunter_grid, prey_grid, prey_dir)
        
        elif self.current_strategy == AIStrategy.AMBUSH:
            ambush_point = self.path_finder.find_ambush_point(
                hunter_grid, prey_grid, prey_dir, obstacles
            )
            return ambush_point if ambush_point else prey_grid
        
        elif self.current_strategy == AIStrategy.DEFENSIVE:
            food_target = self._find_closest_food(hunter_grid, foods, block_size)
            return food_target if food_target else prey_grid
        
        elif self.current_strategy == AIStrategy.CIRCLE_TRAP:
            trap_point = self._plan_circle_trap(hunter_grid, prey_grid, prey_dir, obstacles)
            return trap_point if trap_point else prey_grid
        
        return prey_grid
    
    def _calculate_interception(self, hunter_grid, prey_grid, prey_dir):
        dx, dy = prey_dir
        steps = 3
        predicted_pos = (prey_grid[0] + dx * steps, prey_grid[1] + dy * steps)
        
        hunter_path_len = abs(predicted_pos[0] - hunter_grid[0]) + abs(predicted_pos[1] - hunter_grid[1])
        
        if hunter_path_len <= steps + 1:
            return predicted_pos
        
        return prey_grid
    
    def _plan_circle_trap(self, hunter_grid, prey_grid, prey_dir, obstacles):
        escape_directions = self._find_escape_directions(prey_grid, obstacles)
        
        if not escape_directions:
            return None
        
        best_block_point = None
        max_escape_blocked = 0
        
        for direction in escape_directions:
            block_point = (
                prey_grid[0] + direction[0] * 2,
                prey_grid[1] + direction[1] * 2
            )
            
            if self._is_valid_block_point(block_point, hunter_grid, obstacles):
                escaped_blocked = self._count_blocked_escapes(block_point, prey_grid, obstacles)
                if escaped_blocked > max_escape_blocked:
                    max_escape_blocked = escaped_blocked
                    best_block_point = block_point
        
        return best_block_point
    
    def _find_escape_directions(self, pos, obstacles):
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        valid = []
        
        for dx, dy in directions:
            nx, ny = pos[0] + dx, pos[1] + dy
            if self._is_valid_point((nx, ny), obstacles):
                valid.append((dx, dy))
        
        return valid
    
    def _is_valid_block_point(self, point, hunter_grid, obstacles):
        if point in obstacles:
            return False
        if point == hunter_grid:
            return False
        
        path = self.path_finder.a_star(hunter_grid, point, obstacles)
        return path is not None and len(path) <= 10
    
    def _count_blocked_escapes(self, block_point, prey_grid, obstacles):
        blocked = 0
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        test_obstacles = obstacles.copy()
        test_obstacles.add(block_point)
        
        for dx, dy in directions:
            path_start = (prey_grid[0] + dx, prey_grid[1] + dy)
            if not self._is_valid_point(path_start, test_obstacles):
                blocked += 1
        
        return blocked
    
    def _find_closest_food(self, hunter_grid, foods, block_size):
        if not foods:
            return None
        
        min_dist = float('inf')
        closest_food_grid = None
        
        for food in foods:
            food_grid = (food.get_rect().x // block_size, food.get_rect().y // block_size)
            dist = abs(hunter_grid[0] - food_grid[0]) + abs(hunter_grid[1] - food_grid[1])
            
            if dist < min_dist:
                min_dist = dist
                closest_food_grid = food_grid
        
        return closest_food_grid
    
    def _collect_obstacles(self, all_snakes, block_size):
        obstacles = set()
        
        for snake in all_snakes:
            for segment in snake.get_body_rects():
                grid_pos = (segment.x // block_size, segment.y // block_size)
                obstacles.add(grid_pos)
        
        return obstacles
    
    def _get_direction(self, from_pos, to_pos):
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
    
    def _random_safe_direction(self, snake, obstacles, block_size):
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
                safe_directions.append(direction)
        
        if safe_directions:
            return random.choice(safe_directions)
        
        return snake.direction
    
    def _flee_or_random(self, snake, threat_pos, obstacles, block_size):
        head = snake.get_head()
        if not head:
            return snake.direction
        
        head_grid = (head.x // block_size, head.y // block_size)
        
        flee_directions = []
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
                    flee_directions.append(direction)
        
        if flee_directions:
            return random.choice(flee_directions)
        
        return self._random_safe_direction(snake, obstacles, block_size)
    
    def _is_valid_point(self, pos, obstacles):
        if pos in obstacles:
            return False
        
        grid_width = self.path_finder.grid_width if self.path_finder else 40
        grid_height = self.path_finder.grid_height if self.path_finder else 30
        
        return 0 < pos[0] < grid_width - 1 and 0 < pos[1] < grid_height - 1


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)
    
    def is_opposite(self, other):
        return (self.value[0] == -other.value[0] and 
                self.value[1] == -other.value[1])


class ChangchunMap:
    def __init__(self, width: int, height: int, block_size: int):
        self.width = width
        self.height = height
        self.block_size = block_size
        self.grid_width = width // block_size
        self.grid_height = height // block_size
        
        self.ice_zones: List[Tuple[int, int, int, int]] = []
        self.rail_pairs: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []
        
        self._generate_changchun_map()
    
    def _generate_changchun_map(self):
        self._create_ice_zone(5, 5, 10, 8)
        self._create_ice_zone(30, 15, 8, 10)
        self._create_ice_zone(10, 20, 12, 6)
        
        self._create_rail_pair((3, 15), (40, 15))
        self._create_rail_pair((15, 3), (25, 28))
    
    def _create_ice_zone(self, start_x: int, start_y: int, width: int, height: int):
        self.ice_zones.append((start_x, start_y, width, height))
    
    def _create_rail_pair(self, entry: Tuple[int, int], exit_: Tuple[int, int]):
        self.rail_pairs.append((entry, exit_))
    
    def is_ice_tile(self, grid_x: int, grid_y: int) -> bool:
        for zone in self.ice_zones:
            x, y, w, h = zone
            if x <= grid_x < x + w and y <= grid_y < y + h:
                return True
        return False
    
    def is_ice_pos(self, x: int, y: int) -> bool:
        grid_x = x // self.block_size
        grid_y = y // self.block_size
        return self.is_ice_tile(grid_x, grid_y)
    
    def get_rail_teleport(self, grid_x: int, grid_y: int) -> Optional[Tuple[int, int]]:
        for entry, exit_ in self.rail_pairs:
            if (grid_x, grid_y) == entry:
                return exit_
            elif (grid_x, grid_y) == exit_:
                return entry
        return None
    
    def get_rail_teleport_pos(self, x: int, y: int) -> Optional[Tuple[int, int]]:
        grid_x = x // self.block_size
        grid_y = y // self.block_size
        
        teleport_grid = self.get_rail_teleport(grid_x, grid_y)
        if teleport_grid:
            return (teleport_grid[0] * self.block_size, teleport_grid[1] * self.block_size)
        return None
    
    def get_all_rail_positions(self) -> List[Tuple[int, int]]:
        positions = []
        for entry, exit_ in self.rail_pairs:
            positions.append(entry)
            positions.append(exit_)
        return positions
    
    def draw_ice_zones(self, display, colors):
        ice_color = (150, 200, 255, 100)
        for zone in self.ice_zones:
            x, y, w, h = zone
            rect = pygame.Rect(
                x * self.block_size,
                y * self.block_size,
                w * self.block_size,
                h * self.block_size
            )
            s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            s.fill((150, 200, 255, 80))
            display.blit(s, rect.topleft)
            pygame.draw.rect(display, (100, 150, 255), rect, 2)
    
    def draw_rails(self, display, colors):
        rail_color = (100, 100, 100)
        entry_color = (255, 200, 0)
        exit_color = (0, 200, 255)
        
        for i, (entry, exit_) in enumerate(self.rail_pairs):
            entry_rect = pygame.Rect(
                entry[0] * self.block_size,
                entry[1] * self.block_size,
                self.block_size,
                self.block_size
            )
            pygame.draw.rect(display, entry_color, entry_rect)
            pygame.draw.rect(display, (0, 0, 0), entry_rect, 2)
            
            exit_rect = pygame.Rect(
                exit_[0] * self.block_size,
                exit_[1] * self.block_size,
                self.block_size,
                self.block_size
            )
            pygame.draw.rect(display, exit_color, exit_rect)
            pygame.draw.rect(display, (0, 0, 0), exit_rect, 2)


class IcePhysics:
    def __init__(self, changchun_map: ChangchunMap):
        self.map = changchun_map
        self.inertia_direction = None
        self.inertia_remaining = 0
        self.max_inertia = 3
    
    def on_enter_ice(self, current_direction: Direction):
        self.inertia_direction = current_direction
        self.inertia_remaining = self.max_inertia
    
    def update_inertia(self):
        if self.inertia_remaining > 0:
            self.inertia_remaining -= 1
        else:
            self.inertia_direction = None
    
    def has_inertia(self) -> bool:
        return self.inertia_direction is not None and self.inertia_remaining > 0
    
    def get_effective_direction(self, input_direction: Direction) -> Direction:
        if self.has_inertia():
            if random.random() < 0.7:
                return self.inertia_direction
            else:
                return input_direction
        return input_direction
    
    def reset(self):
        self.inertia_direction = None
        self.inertia_remaining = 0
