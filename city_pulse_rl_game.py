import pygame
import time
import random
import math
import os
import sys
from typing import List, Dict, Tuple, Optional, Set, Callable
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from env_aware_ai import (
    PhysicsParams, WeatherData, WeatherCondition, WaterTileType,
    EnvironmentManager
)
from rl_ai_agent import (
    PerceptionActionLoop, ChangchunAprilEnvironment,
    ClosedLoopPathFinder, TacticalMode, TileState,
    QValueNetwork, TransitionBuffer, RLAgentSnakeController
)


class GameMode(Enum):
    RL_DEMO = "rl_demo"
    WEATHER_RL = "weather_rl"
    FULL_RL = "full_rl"
    TRAINING = "training"


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    EXITING = "exiting"


@dataclass
class RLColors:
    white: tuple = (255, 255, 255)
    black: tuple = (0, 0, 0)
    red: tuple = (255, 0, 0)
    green: tuple = (0, 255, 0)
    blue: tuple = (0, 0, 255)
    yellow: tuple = (255, 255, 0)
    orange: tuple = (255, 165, 0)
    cyan: tuple = (0, 255, 255)
    purple: tuple = (128, 0, 128)
    gray: tuple = (100, 100, 100)
    
    ice_blue: tuple = (173, 216, 230)
    water_blue: tuple = (64, 164, 223)
    deep_water: tuple = (0, 64, 128)
    dry_ground: tuple = (139, 119, 101)
    
    day_tint: tuple = (255, 240, 220)
    night_tint: tuple = (30, 30, 80)
    
    frozen_color: tuple = (180, 200, 255)
    partial_melt_color: tuple = (140, 180, 240)
    slushy_color: tuple = (100, 140, 200)
    open_water_color: tuple = (64, 100, 180)


@dataclass
class RLSettings:
    display_width: int = 1400
    display_height: int = 900
    block_size: int = 20
    initial_speed: float = 8.0
    score_per_food: int = 10
    initial_snake_length: int = 5
    render_fps: int = 60
    
    use_real_weather: bool = False
    enable_rl_learning: bool = True
    show_tactical_overlay: bool = True
    
    base_melt_rate: float = 0.0005
    temperature_variation: float = 3.0


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)
    
    def is_opposite(self, other: 'Direction') -> bool:
        return (self.value[0] == -other.value[0] and 
                self.value[1] == -other.value[1])


class RLSnake:
    def __init__(self, block_size: int, start_x: int, start_y: int,
                 initial_length: int = 3, color: tuple = (0, 255, 0),
                 is_ai: bool = False, is_rl: bool = False,
                 player_id: int = 0, name: str = "Player"):
        self.block_size = block_size
        self.body: List[pygame.Rect] = []
        self.direction = Direction.RIGHT
        self.input_queue = deque(maxlen=2)
        self.grow_pending = 0
        self.color = color
        self.is_ai = is_ai
        self.is_rl = is_rl
        self.player_id = player_id
        self.name = name
        self.score = 0
        self.alive = True
        
        for i in range(initial_length):
            self.body.append(pygame.Rect(
                start_x - i * block_size,
                start_y,
                block_size,
                block_size
            ))
        
        self.rl_controller: Optional[RLAgentSnakeController] = None
        self.last_grid_pos: Tuple[int, int] = (0, 0)
        self.last_distance_to_food: float = float('inf')
    
    def get_head(self) -> pygame.Rect:
        return self.body[-1] if self.body else None
    
    def add_direction_input(self, new_direction: Direction):
        if not self.direction.is_opposite(new_direction) and new_direction != self.direction:
            if len(self.input_queue) == 0 or new_direction != self.input_queue[-1]:
                self.input_queue.append(new_direction)
    
    def update_direction(self):
        if self.input_queue:
            self.direction = self.input_queue.popleft()
    
    def move(self) -> Optional[pygame.Rect]:
        if not self.body or not self.alive:
            return None
        
        self.update_direction()
        
        head = self.get_head()
        dx, dy = self.direction.value
        
        new_head = pygame.Rect(
            head.x + dx * self.block_size,
            head.y + dy * self.block_size,
            self.block_size,
            self.block_size
        )
        
        self.body.append(new_head)
        
        if self.grow_pending > 0:
            self.grow_pending -= 1
        else:
            if len(self.body) > 1:
                self.body.pop(0)
        
        return new_head
    
    def grow(self, segments: int = 1):
        self.grow_pending += segments
    
    def check_self_collision(self) -> bool:
        head = self.get_head()
        if not head:
            return False
        
        for segment in self.body[:-1]:
            if head.colliderect(segment):
                return True
        return False
    
    def get_body_rects(self) -> List[pygame.Rect]:
        return self.body
    
    def reset(self, start_x: int, start_y: int, initial_length: int = 3):
        self.body = []
        self.direction = Direction.RIGHT
        self.input_queue.clear()
        self.grow_pending = 0
        self.score = 0
        self.alive = True
        
        for i in range(initial_length):
            self.body.append(pygame.Rect(
                start_x - i * self.block_size,
                start_y,
                self.block_size,
                self.block_size
            ))
    
    def destroy(self):
        self.body.clear()
        self.input_queue.clear()


class RLFood:
    def __init__(self, block_size: int, display_width: int, display_height: int,
                 margin: int):
        self.block_size = block_size
        self.display_width = display_width
        self.display_height = display_height
        self.margin = margin
        self.rect = pygame.Rect(0, 0, block_size, block_size)
        self.spawn_time = time.time()
    
    def respawn(self, snake_body_rects: List[pygame.Rect],
                tile_types: Dict = None,
                obstacles: Set = None):
        valid_positions = []
        
        for x in range(self.margin, self.display_width - self.margin, self.block_size):
            for y in range(self.margin, self.display_height - self.margin, self.block_size):
                pos_rect = pygame.Rect(x, y, self.block_size, self.block_size)
                collision = False
                
                for snake_rect in snake_body_rects:
                    if pos_rect.colliderect(snake_rect):
                        collision = True
                        break
                
                if obstacles:
                    grid_x = x // self.block_size
                    grid_y = y // self.block_size
                    if (grid_x, grid_y) in obstacles:
                        collision = True
                
                if tile_types:
                    grid_x = x // self.block_size
                    grid_y = y // self.block_size
                    tile_type = tile_types.get((grid_x, grid_y), 'DRY')
                    if tile_type == 'DEEP_WATER':
                        collision = True
                
                if not collision:
                    valid_positions.append((x, y))
        
        if valid_positions:
            x, y = random.choice(valid_positions)
            self.rect.x = x
            self.rect.y = y
            self.spawn_time = time.time()
    
    def get_rect(self) -> pygame.Rect:
        return self.rect
    
    def destroy(self):
        pass


class RLUIManager:
    def __init__(self, display: pygame.Surface, colors: RLColors,
                 settings: RLSettings):
        self.display = display
        self.colors = colors
        self.settings = settings
        self.fonts: Dict[str, pygame.font.Font] = {}
        self._initialize_fonts()
        
        self.is_daytime = True
    
    def _initialize_fonts(self):
        try:
            self.fonts['message'] = pygame.font.SysFont("bahnschrift", 25)
            self.fonts['score'] = pygame.font.SysFont("comicsansms", 35)
            self.fonts['large'] = pygame.font.SysFont("comicsansms", 48)
            self.fonts['small'] = pygame.font.SysFont("bahnschrift", 16)
            self.fonts['title'] = pygame.font.SysFont("comicsansms", 64)
            self.fonts['tiny'] = pygame.font.SysFont("bahnschrift", 12)
        except:
            self.fonts['message'] = pygame.font.Font(None, 25)
            self.fonts['score'] = pygame.font.Font(None, 35)
            self.fonts['large'] = pygame.font.Font(None, 48)
            self.fonts['small'] = pygame.font.Font(None, 16)
            self.fonts['title'] = pygame.font.Font(None, 64)
            self.fonts['tiny'] = pygame.font.Font(None, 12)
    
    def update_day_night(self, is_day: bool):
        self.is_daytime = is_day
    
    def draw_background(self):
        if self.is_daytime:
            self.display.fill((40, 40, 50))
            s = pygame.Surface((self.settings.display_width, self.settings.display_height), pygame.SRCALPHA)
            s.fill((*self.colors.day_tint[:3], 40))
            self.display.blit(s, (0, 0))
        else:
            self.display.fill(self.colors.night_tint)
    
    def draw_border(self):
        block_size = self.settings.block_size
        width = self.settings.display_width
        height = self.settings.display_height
        
        border_color = self.colors.white if self.is_daytime else (100, 100, 150)
        
        pygame.draw.rect(self.display, border_color,
                        [0, 0, width, block_size])
        pygame.draw.rect(self.display, border_color,
                        [0, height - block_size, width, block_size])
        pygame.draw.rect(self.display, border_color,
                        [0, 0, block_size, height])
        pygame.draw.rect(self.display, border_color,
                        [width - block_size, 0, block_size, height])
    
    def draw_tiles(self, tile_types: Dict[Tuple[int, int], str],
                   tile_states: Dict[Tuple[int, int], TileState] = None):
        for (grid_x, grid_y), tile_type in tile_types.items():
            x = grid_x * self.settings.block_size
            y = grid_y * self.settings.block_size
            rect = pygame.Rect(x, y, self.settings.block_size, self.settings.block_size)
            
            if tile_type == 'DRY':
                pygame.draw.rect(self.display, (80, 80, 90), rect)
            
            elif tile_type == 'SLIPPERY':
                state = tile_states.get((grid_x, grid_y), TileState.PARTIALLY_MELTED) if tile_states else TileState.PARTIALLY_MELTED
                
                if state == TileState.FROZEN_SOLID:
                    color = self.colors.frozen_color
                elif state == TileState.PARTIALLY_MELTED:
                    color = self.colors.partial_melt_color
                elif state == TileState.SLUSHY_WET:
                    color = self.colors.slushy_color
                elif state == TileState.OPEN_WATER:
                    color = self.colors.open_water_color
                else:
                    color = self.colors.dry_ground
                
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((*color[:3], 100))
                self.display.blit(s, rect.topleft)
                pygame.draw.rect(self.display, (80, 120, 180), rect, 1)
                
                if state in [TileState.FROZEN_SOLID, TileState.PARTIALLY_MELTED]:
                    pygame.draw.line(self.display, (200, 220, 255),
                                    (rect.left + 3, rect.top + 3),
                                    (rect.right - 3, rect.bottom - 3), 1)
            
            elif tile_type in ['SHALLOW_WATER', 'DEEP_WATER']:
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((*self.colors.water_blue[:3], 140))
                self.display.blit(s, rect.topleft)
                pygame.draw.rect(self.display, (32, 128, 192), rect, 1)
                
                wave_offset = math.sin(time.time() * 3 + grid_x + grid_y) * 2
                pygame.draw.arc(self.display, (100, 180, 255),
                               (rect.x + 2, rect.y + 2 + wave_offset, rect.width - 4, 8),
                               0, math.pi, 1)
    
    def draw_snake(self, snake: RLSnake, is_rl: bool = False):
        body_rects = snake.get_body_rects()
        
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                pygame.draw.rect(self.display, snake.color, rect)
                pygame.draw.rect(self.display, self.colors.black, rect, 2)
                
                if is_rl and snake.rl_controller:
                    tactic_info = snake.rl_controller.get_tactical_info()
                    mode_enum = tactic_info.get('mode_enum', TacticalMode.BALANCED_PROBE)
                    
                    indicator_colors = {
                        TacticalMode.DEFENSIVE_CIRCUIT: self.colors.blue,
                        TacticalMode.AGGRESSIVE_DRIFT: self.colors.red,
                        TacticalMode.BALANCED_PROBE: self.colors.yellow,
                        TacticalMode.OPPORTUNISTIC_HUNT: self.colors.orange,
                        TacticalMode.RETREAT_RECOVER: self.colors.purple,
                    }
                    
                    indicator_color = indicator_colors.get(mode_enum, self.colors.white)
                    pygame.draw.rect(self.display, indicator_color,
                                    (rect.x - 2, rect.y - 2, rect.width + 4, rect.height + 4), 3)
                
                eye_positions = self._get_eye_positions(rect, snake.direction)
                for eye in eye_positions:
                    pygame.draw.circle(self.display, self.colors.white, eye, 4)
                    pygame.draw.circle(self.display, self.colors.black, eye, 2)
            else:
                pygame.draw.rect(self.display, snake.color, rect)
                pygame.draw.rect(self.display, self.colors.black, rect, 1)
    
    def _get_eye_positions(self, rect: pygame.Rect, direction: Direction) -> List[Tuple[int, int]]:
        cx, cy = rect.centerx, rect.centery
        offset = 6
        
        if direction == Direction.UP:
            return [(cx - offset, cy - 4), (cx + offset, cy - 4)]
        elif direction == Direction.DOWN:
            return [(cx - offset, cy + 4), (cx + offset, cy + 4)]
        elif direction == Direction.LEFT:
            return [(cx - 4, cy - offset), (cx - 4, cy + offset)]
        else:
            return [(cx + 4, cy - offset), (cx + 4, cy + offset)]
    
    def draw_food(self, food: RLFood):
        pygame.draw.rect(self.display, self.colors.red, food.rect)
        pygame.draw.rect(self.display, self.colors.yellow, food.rect, 2)
    
    def draw_scores(self, snakes: List[RLSnake]):
        y_offset = 10
        for snake in snakes:
            if snake.alive:
                status = " (RL AI)" if snake.is_rl else (" (AI)" if snake.is_ai else "")
                score_text = self.fonts['score'].render(
                    f"{snake.name}{status}: {snake.score}", True, snake.color
                )
                self.display.blit(score_text, [10, y_offset])
                y_offset += 35
    
    def draw_tactical_panel(self, snake: RLSnake, is_day: bool, temperature: float):
        if not snake.rl_controller:
            return
        
        tactic_info = snake.rl_controller.get_tactical_info()
        
        panel_x = self.settings.display_width - 200
        panel_y = 10
        panel_width = 190
        panel_height = 180
        
        s = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
        s.fill((0, 0, 0, 160))
        self.display.blit(s, (panel_x, panel_y))
        pygame.draw.rect(self.display, (100, 150, 200),
                        (panel_x, panel_y, panel_width, panel_height), 2)
        
        title = self.fonts['small'].render("RL Agent Status", True, self.colors.yellow)
        self.display.blit(title, (panel_x + 10, panel_y + 8))
        
        day_text = "Day" if is_day else "Night"
        day_color = self.colors.yellow if is_day else self.colors.blue
        time_text = self.fonts['small'].render(f"Time: {day_text}", True, day_color)
        self.display.blit(time_text, (panel_x + 10, panel_y + 28))
        
        temp_text = self.fonts['small'].render(f"Temp: {temperature:.1f}C", True, self.colors.white)
        self.display.blit(temp_text, (panel_x + 10, panel_y + 48))
        
        mode_name = tactic_info.get('current_mode', 'Unknown')
        mode_text = self.fonts['small'].render(f"Tactic: {mode_name}", True, self.colors.cyan)
        self.display.blit(mode_text, (panel_x + 10, panel_y + 68))
        
        friction = tactic_info.get('friction', 0.5)
        fric_text = self.fonts['small'].render(f"Friction: {friction:.2f}", True, self.colors.white)
        self.display.blit(fric_text, (panel_x + 10, panel_y + 88))
        
        melt = tactic_info.get('melt_progress', 0.0)
        melt_text = self.fonts['small'].render(f"Melt: {melt*100:.0f}%", True, self.colors.white)
        self.display.blit(melt_text, (panel_x + 10, panel_y + 108))
        
        epsilon = tactic_info.get('epsilon', 1.0)
        eps_text = self.fonts['tiny'].render(f"Explore: {epsilon:.2f}", True, self.colors.gray)
        self.display.blit(eps_text, (panel_x + 10, panel_y + 128))
        
        drifts = tactic_info.get('consecutive_drifts', 0)
        drift_text = self.fonts['tiny'].render(f"Drifts: {drifts}", True, self.colors.orange)
        self.display.blit(drift_text, (panel_x + 100, panel_y + 128))
        
        reward = tactic_info.get('total_reward', 0.0)
        rew_text = self.fonts['tiny'].render(f"Reward: {reward:.0f}", True, self.colors.green)
        self.display.blit(rew_text, (panel_x + 10, panel_y + 145))
    
    def draw_menu(self):
        self.display.fill((30, 30, 40))
        
        title_text = self.fonts['title'].render(
            "City Pulse RL Snake", True, self.colors.cyan
        )
        title_rect = title_text.get_rect(
            center=(self.settings.display_width/2, 70)
        )
        self.display.blit(title_text, title_rect)
        
        subtitle = self.fonts['message'].render(
            "Changchun April + Perception-Action Loop + RL Agent", True, self.colors.yellow
        )
        subtitle_rect = subtitle.get_rect(
            center=(self.settings.display_width/2, 120)
        )
        self.display.blit(subtitle, subtitle_rect)
        
        menu_items = [
            ("1. RL Demo", "AI vs AI with closed-loop learning", self.colors.orange),
            ("2. Weather RL", "Real weather + RL adaptation", self.colors.light_blue),
            ("3. Full Experience", "All features enabled", self.colors.green),
            ("4. Training Mode", "Fast-paced training", self.colors.purple),
            ("Q. Quit", "", self.colors.white)
        ]
        
        y_offset = 180
        for item, desc, color in menu_items:
            item_text = self.fonts['message'].render(item, True, color)
            self.display.blit(item_text, [self.settings.display_width/2 - 250, y_offset])
            
            if desc:
                desc_text = self.fonts['small'].render(desc, True, self.colors.gray)
                self.display.blit(desc_text, [self.settings.display_width/2 - 250, y_offset + 28])
                y_offset += 55
            else:
                y_offset += 40
        
        feature_info = [
            "Perception-Action Closed Loop:",
            "  - Changchun April day-night cycle",
            "  - Temperature -> road state mapping",
            "  - Real-time environment state vector",
            "",
            "RL Agent Features:",
            "  - Q-value neural network (64 hidden)",
            "  - Tactical mode auto-selection",
            "  - Inertia drift prediction",
            "  - Experience replay buffer",
            "",
            "Tactical Modes:",
            "  [Blue] Defensive Circuit  - Safe route finding",
            "  [Red]  Aggressive Drift   - High-risk high-reward",
            "  [Yellow] Balanced Probe   - Adaptive exploration",
            "  [Orange] Opportunistic    - Hunt for openings",
            "  [Purple] Retreat Recovery - Avoid danger"
        ]
        
        y_offset = 350
        for info in feature_info:
            info_text = self.fonts['tiny'].render(info, True, self.colors.white)
            self.display.blit(info_text, [self.settings.display_width/2 - 250, y_offset])
            y_offset += 16
    
    def draw_pause_overlay(self):
        self._draw_message("Paused - Press SPACE to continue", self.colors.yellow, y_offset=0)
        self._draw_message("Press Q to return to menu", self.colors.gray, y_offset=40)
    
    def draw_game_over(self, winner: Optional[RLSnake]):
        self.display.fill((30, 30, 40))
        
        if winner:
            message = f"Game Over! {winner.name} Wins! Score: {winner.score}"
            color = winner.color
        else:
            message = "Game Over! Draw!"
            color = self.colors.yellow
        
        self._draw_message(message, color, y_offset=-60)
        
        self._draw_message(
            "Press SPACE to restart | Press Q to menu", 
            self.colors.white, y_offset=60
        )
    
    def _draw_message(self, msg: str, color: tuple, y_offset: int = 0):
        mesg = self.fonts['message'].render(msg, True, color)
        mesg_rect = mesg.get_rect(
            center=(self.settings.display_width/2, 
                    self.settings.display_height/2 + y_offset)
        )
        self.display.blit(mesg, mesg_rect)


class CityPulseRLGame:
    def __init__(self):
        pygame.init()
        
        self.colors = RLColors()
        self.settings = RLSettings()
        
        self.display = pygame.display.set_mode(
            (self.settings.display_width, self.settings.display_height)
        )
        pygame.display.set_caption('City Pulse RL Snake - Changchun April Edition')
        
        self.clock = pygame.time.Clock()
        
        self.snakes: List[RLSnake] = []
        self.foods: List[RLFood] = []
        
        self.env_manager: Optional[EnvironmentManager] = None
        self.changchun_env = ChangchunAprilEnvironment()
        
        self.tile_types: Dict[Tuple[int, int], str] = {}
        self.tile_states: Dict[Tuple[int, int], TileState] = {}
        self.obstacles: Set[Tuple[int, int]] = set()
        
        self.melt_progress: float = 0.0
        self.current_temperature: float = 8.0
        self.is_daytime: bool = True
        
        self.ui_manager = RLUIManager(self.display, self.colors, self.settings)
        
        self.running = True
        self.current_state = GameState.MENU
        self.current_mode = GameMode.FULL_RL
        
        self.last_update_time = time.time()
        self.game_start_time = 0.0
        
        self.episodes_completed = 0
        self.total_training_steps = 0
        
        self._setup_game_objects()
    
    def _setup_game_objects(self):
        self.snakes.clear()
        self.foods.clear()
        self.tile_types.clear()
        self.tile_states.clear()
        self.obstacles.clear()
        self.melt_progress = 0.0
    
    def _generate_map(self, current_temp: float):
        grid_width = self.settings.display_width // self.settings.block_size
        grid_height = self.settings.display_height // self.settings.block_size
        
        for x in range(grid_width):
            for y in range(grid_height):
                self.tile_types[(x, y)] = 'DRY'
                self.tile_states[(x, y)] = TileState.DRY_GROUND
        
        ice_zones = [
            (5, 5, 12, 8),
            (50, 8, 10, 10),
            (20, 30, 15, 6),
            (45, 28, 12, 10),
        ]
        
        for zone in ice_zones:
            x, y, w, h = zone
            for i in range(w):
                for j in range(h):
                    tile_pos = (x + i, y + j)
                    if (0 < tile_pos[0] < grid_width - 1 and 
                        0 < tile_pos[1] < grid_height - 1):
                        self.tile_types[tile_pos] = 'SLIPPERY'
                        
                        tile_state = self.changchun_env.get_tile_state(
                            current_temp, self.melt_progress
                        )
                        self.tile_states[tile_pos] = tile_state
    
    def _update_tile_states(self):
        for pos, tile_type in self.tile_types.items():
            if tile_type == 'SLIPPERY':
                self.tile_states[pos] = self.changchun_env.get_tile_state(
                    self.current_temperature, self.melt_progress
                )
    
    def _spawn_snake(self, player_id: int, x: int, y: int, name: str = "Player",
                      color: tuple = None, is_ai: bool = False, is_rl: bool = False):
        if color is None:
            color = self.colors.green if not is_ai else self.colors.orange
        
        snake = RLSnake(
            block_size=self.settings.block_size,
            start_x=x,
            start_y=y,
            initial_length=self.settings.initial_snake_length,
            color=color,
            is_ai=is_ai,
            is_rl=is_rl,
            player_id=player_id,
            name=name
        )
        
        self.snakes.append(snake)
        
        if is_rl:
            grid_width = self.settings.display_width // self.settings.block_size
            grid_height = self.settings.display_height // self.settings.block_size
            
            snake.rl_controller = RLAgentSnakeController(
                grid_width=grid_width,
                grid_height=grid_height,
                block_size=self.settings.block_size,
                environment_manager=self.env_manager
            )
            
            snake.rl_controller.set_map_features(self.tile_types, self.obstacles)
        
        return snake
    
    def _spawn_foods(self, count: int = 15):
        all_body_rects = []
        for snake in self.snakes:
            all_body_rects.extend(snake.get_body_rects())
        
        for _ in range(count):
            food = RLFood(
                block_size=self.settings.block_size,
                display_width=self.settings.display_width,
                display_height=self.settings.display_height,
                margin=self.settings.block_size
            )
            food.respawn(all_body_rects, self.tile_types, self.obstacles)
            self.foods.append(food)
            all_body_rects.append(food.get_rect())
    
    def _check_collisions(self):
        all_body_rects = []
        for snake in self.snakes:
            if snake.alive:
                all_body_rects.extend(snake.get_body_rects())
        
        for snake in self.snakes:
            if not snake.alive:
                continue
            
            head = snake.get_head()
            if not head:
                continue
            
            grid_x = head.x // self.settings.block_size
            grid_y = head.y // self.settings.block_size
            
            if self._check_boundary_collision(head):
                snake.alive = False
                self._report_outcome(snake, collision=True)
                continue
            
            if snake.check_self_collision():
                snake.alive = False
                self._report_outcome(snake, collision=True)
                continue
            
            for other_snake in self.snakes:
                if other_snake == snake or not other_snake.alive:
                    continue
                
                for segment in other_snake.get_body_rects():
                    if head.colliderect(segment):
                        snake.alive = False
                        other_snake.score += 50
                        self._report_outcome(snake, collision=True)
                        break
            
            for food in self.foods[:]:
                if head.colliderect(food.get_rect()):
                    snake.score += self.settings.score_per_food
                    snake.grow(1)
                    self.foods.remove(food)
                    
                    self._report_outcome(snake, food_eaten=True, score_gained=self.settings.score_per_food)
                    
                    new_body_rects = []
                    for s in self.snakes:
                        if s.alive:
                            new_body_rects.extend(s.get_body_rects())
                    
                    new_food = RLFood(
                        block_size=self.settings.block_size,
                        display_width=self.settings.display_width,
                        display_height=self.settings.display_height,
                        margin=self.settings.block_size
                    )
                    new_food.respawn(new_body_rects, self.tile_types, self.obstacles)
                    self.foods.append(new_food)
                    break
    
    def _report_outcome(self, snake: RLSnake, 
                        food_eaten: bool = False,
                        collision: bool = False,
                        drift_success: bool = None,
                        score_gained: float = 0.0):
        
        if snake.rl_controller:
            head = snake.get_head()
            if head:
                distance_to_nearest = float('inf')
                for food in self.foods:
                    food_grid = (
                        food.get_rect().x // self.settings.block_size,
                        food.get_rect().y // self.settings.block_size
                    )
                    snake_grid = (
                        head.x // self.settings.block_size,
                        head.y // self.settings.block_size
                    )
                    distance = abs(food_grid[0] - snake_grid[0]) + abs(food_grid[1] - snake_grid[1])
                    distance_to_nearest = min(distance_to_nearest, distance)
                
                snake.rl_controller.report_outcome(
                    food_eaten=food_eaten,
                    collision=collision,
                    drift_success=drift_success,
                    distance_to_target=distance_to_nearest,
                    score_gained=score_gained
                )
    
    def _check_boundary_collision(self, rect: pygame.Rect) -> bool:
        if not rect:
            return False
        
        block_size = self.settings.block_size
        width = self.settings.display_width
        height = self.settings.display_height
        
        return (rect.x < block_size or
                rect.x >= width - block_size or
                rect.y < block_size or
                rect.y >= height - block_size)
    
    def _update_ai_decisions(self):
        player_snake = None
        for snake in self.snakes:
            if not snake.is_ai and snake.alive:
                player_snake = snake
                break
        
        for snake in self.snakes:
            if not snake.is_ai or not snake.alive:
                continue
            
            head = snake.get_head()
            if not head:
                continue
            
            grid_x = head.x // self.settings.block_size
            grid_y = head.y // self.settings.block_size
            current_dir = (snake.direction.value[0], snake.direction.value[1])
            
            if snake.rl_controller:
                prey_head = player_snake.get_head() if player_snake and player_snake.alive else head
                
                prey_grid = (
                    prey_head.x // self.settings.block_size,
                    prey_head.y // self.settings.block_size
                ) if prey_head else (grid_x, grid_y)
                
                food_grids = [
                    (food.get_rect().x // self.settings.block_size,
                     food.get_rect().y // self.settings.block_size)
                    for food in self.foods
                ]
                
                opponent_score = player_snake.score if player_snake else 0
                
                snake.rl_controller.update_environment(
                    current_grid=(grid_x, grid_y),
                    current_dir=current_dir,
                    tile_types=self.tile_types,
                    obstacles=self.obstacles,
                    agent_score=snake.score,
                    opponent_score=opponent_score
                )
                
                new_dir_tuple = snake.rl_controller.decide_next_move(
                    hunter_head_grid=(grid_x, grid_y),
                    prey_head_grid=prey_grid,
                    hunter_direction=current_dir,
                    food_grids=food_grids,
                    obstacles=self.obstacles
                )
                
                if new_dir_tuple:
                    new_direction = None
                    for d in Direction:
                        if d.value == new_dir_tuple:
                            new_direction = d
                            break
                    
                    if new_direction and not snake.direction.is_opposite(new_direction):
                        snake.add_direction_input(new_direction)
    
    def _update_environment(self, delta_time: float):
        self.changchun_env.advance_time(delta_time)
        
        self.current_temperature = self.changchun_env.get_current_temperature()
        self.is_daytime = self.changchun_env.is_daytime()
        
        self.ui_manager.update_day_night(self.is_daytime)
        
        base_melt_rate = self.settings.base_melt_rate
        
        temp_factor = max(0.0, (self.current_temperature - 2.0) / 15.0)
        melt_rate_multiplier = 1.0 + temp_factor
        
        self.melt_progress += base_melt_rate * melt_rate_multiplier * delta_time * 10
        self.melt_progress = min(1.0, self.melt_progress)
        
        self._update_tile_states()
        
        for snake in self.snakes:
            if snake.rl_controller:
                snake.rl_controller.advance_time(delta_time)
    
    def _check_game_end(self) -> bool:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) <= 1:
            return True
        
        return False
    
    def _get_winner(self) -> Optional[RLSnake]:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) == 1:
            return alive_snakes[0]
        
        return None
    
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            if event.type == pygame.KEYDOWN:
                self._handle_key_press(event.key)
    
    def _handle_key_press(self, key):
        if self.current_state == GameState.MENU:
            if key == pygame.K_1:
                self.start_rl_demo()
            elif key == pygame.K_2:
                self.start_weather_rl()
            elif key == pygame.K_3:
                self.start_full_experience()
            elif key == pygame.K_4:
                self.start_training_mode()
            elif key == pygame.K_q:
                self.running = False
        
        elif self.current_state == GameState.PLAYING:
            if key == pygame.K_SPACE:
                self.current_state = GameState.PAUSED
            elif key == pygame.K_q:
                self.current_state = GameState.GAME_OVER
            
            for snake in self.snakes:
                if not snake.is_ai and snake.alive:
                    if key in [pygame.K_UP, pygame.K_w]:
                        snake.add_direction_input(Direction.UP)
                    elif key in [pygame.K_DOWN, pygame.K_s]:
                        snake.add_direction_input(Direction.DOWN)
                    elif key in [pygame.K_LEFT, pygame.K_a]:
                        snake.add_direction_input(Direction.LEFT)
                    elif key in [pygame.K_RIGHT, pygame.K_d]:
                        snake.add_direction_input(Direction.RIGHT)
        
        elif self.current_state == GameState.PAUSED:
            if key == pygame.K_SPACE:
                self.current_state = GameState.PLAYING
            elif key == pygame.K_q:
                self.current_state = GameState.GAME_OVER
        
        elif self.current_state == GameState.GAME_OVER:
            if key == pygame.K_SPACE:
                if self.current_mode == GameMode.RL_DEMO:
                    self.start_rl_demo()
                elif self.current_mode == GameMode.WEATHER_RL:
                    self.start_weather_rl()
                elif self.current_mode == GameMode.TRAINING:
                    self.start_training_mode()
                else:
                    self.start_full_experience()
            elif key == pygame.K_q:
                self.current_state = GameState.MENU
    
    def start_rl_demo(self):
        self._setup_game_objects()
        self.current_mode = GameMode.RL_DEMO
        
        self.current_temperature = self.changchun_env.get_current_temperature()
        self._generate_map(self.current_temperature)
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 3, settings.display_height // 2),
            (settings.display_width * 2 // 3, settings.display_height // 2),
        ]
        
        colors = [self.colors.cyan, self.colors.orange]
        names = ["RL_Agent_1", "RL_Agent_2"]
        
        for i in range(2):
            self._spawn_snake(
                player_id=i,
                x=positions[i][0],
                y=positions[i][1],
                name=names[i],
                color=colors[i],
                is_ai=True,
                is_rl=True
            )
        
        self._spawn_foods(18)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_weather_rl(self):
        self._setup_game_objects()
        self.current_mode = GameMode.WEATHER_RL
        
        if self.settings.use_real_weather:
            self.env_manager = EnvironmentManager(use_real_api=True)
        else:
            self.env_manager = EnvironmentManager(use_real_api=False)
        
        self.env_manager.update()
        
        self.current_temperature = self.env_manager.current_weather.temperature if self.env_manager.current_weather else 8.0
        self._generate_map(self.current_temperature)
        
        settings = self.settings
        
        self._spawn_snake(
            player_id=0,
            x=settings.display_width // 3,
            y=settings.display_height // 2,
            name="Player",
            color=self.colors.green,
            is_ai=False,
            is_rl=False
        )
        
        self._spawn_snake(
            player_id=1,
            x=settings.display_width * 2 // 3,
            y=settings.display_height // 2,
            name="RL_Hunter",
            color=self.colors.orange,
            is_ai=True,
            is_rl=True
        )
        
        self._spawn_foods(18)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_full_experience(self):
        self._setup_game_objects()
        self.current_mode = GameMode.FULL_RL
        
        self.env_manager = EnvironmentManager(
            use_real_api=self.settings.use_real_weather
        )
        self.env_manager.update()
        
        self.current_temperature = self.env_manager.current_weather.temperature if self.env_manager.current_weather else 8.0
        self._generate_map(self.current_temperature)
        
        settings = self.settings
        
        self._spawn_snake(
            player_id=0,
            x=settings.display_width // 4,
            y=settings.display_height // 2,
            name="Player",
            color=self.colors.green,
            is_ai=False,
            is_rl=False
        )
        
        self._spawn_snake(
            player_id=1,
            x=settings.display_width * 3 // 4,
            y=settings.display_height // 2,
            name="RL_Hunter",
            color=self.colors.orange,
            is_ai=True,
            is_rl=True
        )
        
        self._spawn_foods(20)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_training_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.TRAINING
        
        self.current_temperature = self.changchun_env.get_current_temperature()
        self._generate_map(self.current_temperature)
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 3, settings.display_height // 3),
            (settings.display_width * 2 // 3, settings.display_height // 3),
            (settings.display_width // 3, settings.display_height * 2 // 3),
            (settings.display_width * 2 // 3, settings.display_height * 2 // 3),
        ]
        
        colors = [self.colors.cyan, self.colors.orange, self.colors.purple, self.colors.light_blue]
        names = ["RL_1", "RL_2", "RL_3", "RL_4"]
        
        for i in range(4):
            self._spawn_snake(
                player_id=i,
                x=positions[i][0],
                y=positions[i][1],
                name=names[i],
                color=colors[i],
                is_ai=True,
                is_rl=True
            )
        
        self._spawn_foods(25)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def update(self):
        if self.current_state != GameState.PLAYING:
            return
        
        current_time = time.time()
        delta_time = current_time - self.last_update_time
        self.last_update_time = current_time
        
        self._update_environment(delta_time)
        
        for snake in self.snakes:
            if snake.alive:
                snake.move()
        
        self._update_ai_decisions()
        
        self._check_collisions()
        
        self.total_training_steps += 1
        
        if self._check_game_end():
            self.episodes_completed += 1
            self.current_state = GameState.GAME_OVER
    
    def render(self):
        if self.current_state == GameState.MENU:
            self.ui_manager.draw_menu()
        
        elif self.current_state in [GameState.PLAYING, GameState.PAUSED]:
            self.ui_manager.draw_background()
            self.ui_manager.draw_border()
            
            self.ui_manager.draw_tiles(self.tile_types, self.tile_states)
            
            for food in self.foods:
                self.ui_manager.draw_food(food)
            
            for snake in self.snakes:
                if snake.alive:
                    self.ui_manager.draw_snake(snake, snake.is_rl)
            
            self.ui_manager.draw_scores(self.snakes)
            
            if self.settings.show_tactical_overlay:
                for snake in self.snakes:
                    if snake.is_rl and snake.rl_controller:
                        self.ui_manager.draw_tactical_panel(
                            snake, self.is_daytime, self.current_temperature
                        )
                        break
            
            if self.current_state == GameState.PAUSED:
                self.ui_manager.draw_pause_overlay()
        
        elif self.current_state == GameState.GAME_OVER:
            winner = self._get_winner()
            self.ui_manager.draw_game_over(winner)
        
        pygame.display.update()
    
    def run(self):
        try:
            while self.running:
                self.handle_events()
                self.update()
                self.render()
                self.clock.tick(self.settings.render_fps)
        finally:
            for snake in self.snakes:
                if snake.rl_controller:
                    snake.rl_controller.save_agent()
            pygame.quit()


def main():
    game = CityPulseRLGame()
    game.run()


if __name__ == "__main__":
    main()
