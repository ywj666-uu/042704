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
    PathNode, DriftOpportunity, AIStrategy,
    WeatherAPI, SimulatedWeatherAPI, RealWeatherAPI,
    EnvironmentManager, PhysicsAwarePathFinder,
    AdvancedEnvironmentAIController
)


class GameMode(Enum):
    WEATHER_SYNC = "weather_sync"
    ENVIRONMENT_AWARE = "environment_aware"
    FULL_EXPERIENCE = "full_experience"
    DEMO_MODE = "demo"


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    EXITING = "exiting"


@dataclass
class PulseColors:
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
    wet_ground: tuple = (100, 80, 70)
    
    sunny_tint: tuple = (255, 255, 200)
    cloudy_tint: tuple = (200, 200, 220)
    rain_tint: tuple = (150, 150, 180)
    snow_tint: tuple = (220, 240, 255)
    
    night_background: tuple = (10, 10, 30)
    night_border: tuple = (100, 100, 150)


@dataclass
class PulseSettings:
    display_width: int = 1400
    display_height: int = 900
    block_size: int = 20
    initial_speed: float = 7.0
    min_speed: float = 3.0
    max_speed: float = 12.0
    score_per_food: int = 10
    score_per_plant: int = 50
    initial_snake_length: int = 5
    render_fps: int = 60
    
    ai_difficulty: float = 0.95
    use_real_weather_api: bool = False
    weather_api_key: str = ""
    
    enable_weather_sync: bool = True
    enable_physics_ai: bool = True
    enable_drift_detection: bool = True
    
    base_melt_rate: float = 0.0005
    melt_temp_threshold: float = 2.0


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)
    
    def is_opposite(self, other: 'Direction') -> bool:
        return (self.value[0] == -other.value[0] and 
                self.value[1] == -other.value[1])


class PulseSnake:
    def __init__(self, block_size: int, start_x: int, start_y: int,
                 initial_length: int = 3, color: tuple = (0, 255, 0),
                 is_ai: bool = False, player_id: int = 0,
                 name: str = "玩家",
                 physics_params: PhysicsParams = None):
        self.block_size = block_size
        self.body: List[pygame.Rect] = []
        self.direction = Direction.RIGHT
        self.input_queue = deque(maxlen=2)
        self.grow_pending = 0
        self.color = color
        self.is_ai = is_ai
        self.player_id = player_id
        self.name = name
        self.score = 0
        self.alive = True
        
        self.physics = physics_params or PhysicsParams()
        self.current_tile: WaterTileType = WaterTileType.DRY
        self.movement_resistance: float = 1.0
        
        self.on_ice: bool = False
        self.in_water: bool = False
        
        self.inertia_direction: Optional[Direction] = None
        self.inertia_remaining: int = 0
        self.max_inertia: int = self.physics.inertia_max_steps
        
        self.just_teleported: bool = False
        self.drift_animation_frame: int = 0
        
        for i in range(initial_length):
            self.body.append(pygame.Rect(
                start_x - i * block_size,
                start_y,
                block_size,
                block_size
            ))
    
    def get_head(self) -> pygame.Rect:
        return self.body[-1] if self.body else None
    
    def add_direction_input(self, new_direction: Direction):
        if not self.direction.is_opposite(new_direction) and new_direction != self.direction:
            if len(self.input_queue) == 0 or new_direction != self.input_queue[-1]:
                self.input_queue.append(new_direction)
    
    def update_direction(self, env_manager: EnvironmentManager = None):
        if self.input_queue:
            new_dir = self.input_queue.popleft()
            
            if self.on_ice and self.inertia_direction:
                if env_manager:
                    tile_type = self.current_tile
                    response = env_manager.get_control_response(tile_type)
                else:
                    response = 0.25
                
                if random.random() < response:
                    self.direction = new_dir
                else:
                    if self.inertia_remaining > 0:
                        self.direction = self.inertia_direction
                        self.inertia_remaining -= 1
                    else:
                        self.direction = new_dir
            else:
                self.direction = new_dir
    
    def move(self, env_manager: EnvironmentManager = None,
             grid_x: int = None, grid_y: int = None) -> Optional[pygame.Rect]:
        if not self.body or not self.alive:
            return None
        
        self.update_direction(env_manager)
        
        head = self.get_head()
        dx, dy = self.direction.value
        
        move_multiplier = 1.0
        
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
        self.current_tile = WaterTileType.DRY
        self.on_ice = False
        self.in_water = False
        self.inertia_direction = None
        self.inertia_remaining = 0
        self.just_teleported = False
        self.drift_animation_frame = 0
        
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


class PulseFood:
    def __init__(self, block_size: int, display_width: int, display_height: int,
                 margin: int, food_type: str = "default"):
        self.block_size = block_size
        self.display_width = display_width
        self.display_height = display_height
        self.margin = margin
        self.food_type = food_type
        self.rect = pygame.Rect(0, 0, block_size, block_size)
        self.spawn_time = time.time()
    
    def respawn(self, snake_body_rects: List[pygame.Rect],
                tile_types: Dict[Tuple[int, int], WaterTileType] = None,
                obstacles: Set[Tuple[int, int]] = None,
                food_types: List[str] = None):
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
                    tile_type = tile_types.get((grid_x, grid_y), WaterTileType.DRY)
                    if tile_type == WaterTileType.DEEP_WATER:
                        collision = True
                
                if not collision:
                    valid_positions.append((x, y))
        
        if valid_positions:
            x, y = random.choice(valid_positions)
            self.rect.x = x
            self.rect.y = y
            self.spawn_time = time.time()
            
            if food_types:
                self.food_type = random.choice(food_types)
    
    def get_rect(self) -> pygame.Rect:
        return self.rect
    
    def destroy(self):
        pass


class DayNightCycle:
    def __init__(self):
        self.is_night = False
        self.update_interval = 60000
        self.last_update_time = pygame.time.get_ticks()
    
    def update(self):
        current_time = pygame.time.get_ticks()
        if current_time - self.last_update_time >= self.update_interval:
            self.last_update_time = current_time
            hour = time.localtime().tm_hour
            self.is_night = hour < 6 or hour >= 19
    
    def is_night_time(self) -> bool:
        return self.is_night


class PulseUIManager:
    def __init__(self, display: pygame.Surface, colors: PulseColors,
                 settings: PulseSettings):
        self.display = display
        self.colors = colors
        self.settings = settings
        self.fonts: Dict[str, pygame.font.Font] = {}
        self._initialize_fonts()
        self.day_night_cycle = DayNightCycle()
        
        self.weather_icons = {
            WeatherCondition.SUNNY: '☀️',
            WeatherCondition.CLOUDY: '⛅',
            WeatherCondition.LIGHT_RAIN: '🌧️',
            WeatherCondition.HEAVY_RAIN: '🌧️',
            WeatherCondition.SNOW: '❄️',
            WeatherCondition.SLEET: '🌨️',
        }
        
        self.condition_names = {
            WeatherCondition.SUNNY: '晴',
            WeatherCondition.CLOUDY: '多云',
            WeatherCondition.LIGHT_RAIN: '小雨',
            WeatherCondition.HEAVY_RAIN: '大雨',
            WeatherCondition.SNOW: '雪',
            WeatherCondition.SLEET: '雨夹雪',
        }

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
    
    def update_day_night(self):
        self.day_night_cycle.update()
    
    def get_background_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.colors.night_background
        return (30, 30, 40)
    
    def get_border_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.colors.night_border
        return self.colors.white
    
    def get_weather_tint(self, condition: WeatherCondition) -> tuple:
        tints = {
            WeatherCondition.SUNNY: self.colors.sunny_tint,
            WeatherCondition.CLOUDY: self.colors.cloudy_tint,
            WeatherCondition.LIGHT_RAIN: self.colors.rain_tint,
            WeatherCondition.HEAVY_RAIN: self.colors.rain_tint,
            WeatherCondition.SNOW: self.colors.snow_tint,
            WeatherCondition.SLEET: self.colors.rain_tint,
        }
        return tints.get(condition, self.colors.white)
    
    def draw_background(self):
        self.display.fill(self.colors.black)
    
    def draw_game_background(self, weather_condition: WeatherCondition = None):
        base_color = self.get_background_color()
        self.display.fill(base_color)
        
        if weather_condition:
            tint = self.get_weather_tint(weather_condition)
            s = pygame.Surface((self.settings.display_width, self.settings.display_height), pygame.SRCALPHA)
            s.fill((*tint[:3], 30))
            self.display.blit(s, (0, 0))
    
    def draw_border(self):
        block_size = self.settings.block_size
        width = self.settings.display_width
        height = self.settings.display_height
        
        pygame.draw.rect(self.display, self.get_border_color(),
                        [0, 0, width, block_size])
        pygame.draw.rect(self.display, self.get_border_color(),
                        [0, height - block_size, width, block_size])
        pygame.draw.rect(self.display, self.get_border_color(),
                        [0, 0, block_size, height])
        pygame.draw.rect(self.display, self.get_border_color(),
                        [width - block_size, 0, block_size, height])
    
    def draw_water_tiles(self, tile_types: Dict[Tuple[int, int], WaterTileType],
                          water_physics_ripples: List = None):
        for (grid_x, grid_y), tile_type in tile_types.items():
            if tile_type == WaterTileType.DRY:
                continue
            
            x = grid_x * self.settings.block_size
            y = grid_y * self.settings.block_size
            rect = pygame.Rect(x, y, self.settings.block_size, self.settings.block_size)
            
            if tile_type == WaterTileType.SLIPPERY:
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((*self.colors.ice_blue[:3], 100))
                self.display.blit(s, rect.topleft)
                pygame.draw.rect(self.display, (100, 150, 200), rect, 1)
                
                pygame.draw.line(self.display, (200, 230, 255),
                                (rect.left + 2, rect.top + 2),
                                (rect.right - 2, rect.bottom - 2), 1)
            
            elif tile_type == WaterTileType.SHALLOW_WATER:
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((*self.colors.water_blue[:3], 120))
                self.display.blit(s, rect.topleft)
                pygame.draw.rect(self.display, (32, 128, 192), rect, 1)
                
                wave_offset = math.sin(time.time() * 3 + grid_x + grid_y) * 2
                pygame.draw.arc(self.display, (100, 180, 255),
                               (rect.x + 2, rect.y + 2 + wave_offset, rect.width - 4, 8),
                               0, math.pi, 1)
            
            elif tile_type == WaterTileType.DEEP_WATER:
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((*self.colors.deep_water[:3], 180))
                self.display.blit(s, rect.topleft)
                pygame.draw.rect(self.display, (0, 32, 64), rect, 1)
            
            elif tile_type == WaterTileType.GREEN_PLANT:
                pygame.draw.rect(self.display, self.colors.green, rect)
                pygame.draw.rect(self.display, (0, 100, 0), rect, 2)
                
                cx, cy = rect.centerx, rect.centery
                pygame.draw.polygon(self.display, (0, 150, 0),
                                   [(cx, cy - 8), (cx - 5, cy + 4), (cx + 5, cy + 4)])
    
    def draw_ripples(self, ripples: List):
        if not ripples:
            return
        
        for ripple in ripples:
            center_x = int(ripple['x'] * self.settings.block_size + self.settings.block_size // 2)
            center_y = int(ripple['y'] * self.settings.block_size + self.settings.block_size // 2)
            
            progress = ripple['radius'] / ripple['max_radius']
            alpha = int(150 * (1 - progress))
            
            s = pygame.Surface((self.settings.display_width, self.settings.display_height), pygame.SRCALPHA)
            pygame.draw.circle(s, (100, 150, 255, alpha),
                              (center_x, center_y), int(ripple['radius']), 2)
            self.display.blit(s, (0, 0))
    
    def draw_snake(self, snake: PulseSnake):
        body_rects = snake.get_body_rects()
        
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                head_color = snake.color
                
                if snake.in_water:
                    s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                    s.fill((*snake.color[:3], 150))
                    self.display.blit(s, rect.topleft)
                elif snake.on_ice:
                    pygame.draw.rect(self.display, self.colors.ice_blue, rect)
                    pygame.draw.rect(self.display, snake.color,
                                    (rect.x + 2, rect.y + 2, rect.width - 4, rect.height - 4))
                else:
                    pygame.draw.rect(self.display, snake.color, rect)
                
                pygame.draw.rect(self.display, self.colors.black, rect, 2)
                
                eye_positions = self._get_eye_positions(rect, snake.direction)
                for eye in eye_positions:
                    pygame.draw.circle(self.display, self.colors.white, eye, 4)
                    pygame.draw.circle(self.display, self.colors.black, eye, 2)
                
                if snake.drift_animation_frame > 0:
                    self._draw_drift_trail(rect, snake.direction, snake.drift_animation_frame)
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
    
    def _draw_drift_trail(self, rect: pygame.Rect, direction: Direction, frames_remaining: int):
        dx, dy = direction.value
        trail_length = min(frames_remaining, 3)
        
        for i in range(1, trail_length + 1):
            alpha = max(0, 100 - i * 30)
            trail_rect = pygame.Rect(
                rect.x - dx * i * self.settings.block_size // 2,
                rect.y - dy * i * self.settings.block_size // 2,
                rect.width,
                rect.height
            )
            
            s = pygame.Surface((trail_rect.width, trail_rect.height), pygame.SRCALPHA)
            s.fill((255, 255, 200, alpha))
            self.display.blit(s, trail_rect.topleft)
    
    def draw_food(self, food: PulseFood):
        if food.food_type == "snowcake":
            pygame.draw.circle(self.display, self.colors.white,
                              (food.rect.centerx, food.rect.centery),
                              food.rect.width // 2)
            pygame.draw.circle(self.display, (150, 150, 150),
                              (food.rect.centerx, food.rect.centery), 3)
        elif food.food_type == "guobaorou":
            pygame.draw.ellipse(self.display, (255, 150, 100), food.rect)
            pygame.draw.rect(self.display, (255, 200, 150),
                            (food.rect.left + 2, food.rect.top + 4,
                             food.rect.width - 4, 6))
        else:
            pygame.draw.rect(self.display, self.colors.red, food.rect)
            pygame.draw.rect(self.display, self.colors.yellow, food.rect, 2)
    
    def draw_weather_panel(self, weather_info: Dict, env_manager: EnvironmentManager):
        panel_x = self.settings.display_width - 180
        panel_y = 10
        panel_width = 170
        panel_height = 130
        
        s = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
        s.fill((0, 0, 0, 150))
        self.display.blit(s, (panel_x, panel_y))
        pygame.draw.rect(self.display, (100, 100, 200),
                        (panel_x, panel_y, panel_width, panel_height), 2)
        
        icon = weather_info.get('icon', '❓')
        condition = weather_info.get('condition', '未知')
        temp = weather_info.get('temp', 0.0)
        
        title = self.fonts['small'].render("🌡️ 长春天气", True, self.colors.yellow)
        self.display.blit(title, (panel_x + 10, panel_y + 8))
        
        icon_text = self.fonts['large'].render(icon, True, self.colors.white)
        self.display.blit(icon_text, (panel_x + 10, panel_y + 25))
        
        condition_text = self.fonts['small'].render(condition, True, self.colors.white)
        self.display.blit(condition_text, (panel_x + 70, panel_y + 35))
        
        temp_text = self.fonts['score'].render(f"{temp:.0f}°C", True, self.colors.white)
        self.display.blit(temp_text, (panel_x + 70, panel_y + 55))
        
        humidity = weather_info.get('humidity', 50.0)
        humidity_text = self.fonts['small'].render(f"湿度: {humidity:.0f}%", True, self.colors.gray)
        self.display.blit(humidity_text, (panel_x + 10, panel_y + 95))
        
        melt_rate = weather_info.get('melt_rate', 1.0)
        melt_text = self.fonts['small'].render(f"消融: {melt_rate:.1f}x", True, 
                                                self.colors.cyan if melt_rate > 1.0 else self.colors.gray)
        self.display.blit(melt_text, (panel_x + 90, panel_y + 95))
        
        visibility = weather_info.get('visibility', 1.0)
        vis_text = self.fonts['tiny'].render(f"能见度: {visibility:.0%}", True, self.colors.gray)
        self.display.blit(vis_text, (panel_x + 10, panel_y + 112))
    
    def draw_scores(self, snakes: List[PulseSnake], 
                     current_strategy: AIStrategy = None,
                     weather_condition: WeatherCondition = None):
        y_offset = 10
        for snake in snakes:
            if snake.alive:
                status = " (AI)" if snake.is_ai else ""
                tile_icon = ""
                if snake.on_ice:
                    tile_icon = " ❄️"
                elif snake.in_water:
                    tile_icon = " 🌊"
                
                score_text = self.fonts['score'].render(
                    f"{snake.name}{status}: {snake.score}{tile_icon}", True, snake.color
                )
                self.display.blit(score_text, [10, y_offset])
                y_offset += 35
        
        if current_strategy:
            strategy_names = {
                AIStrategy.AGGRESSIVE_CHASE: "追击",
                AIStrategy.INTERCEPT: "拦截",
                AIStrategy.DRIFT_OPPORTUNITY: "漂移",
                AIStrategy.DEFENSIVE: "防御",
                AIStrategy.AMBUSH: "埋伏",
                AIStrategy.WAIT_AND_SEE: "观望",
                AIStrategy.CIRCLE_TRAP: "围堵",
            }
            
            strategy_text = self.fonts['small'].render(
                f"AI策略: {strategy_names.get(current_strategy, '未知')}", 
                True, self.colors.orange
            )
            self.display.blit(strategy_text, [10, y_offset])
    
    def draw_melt_progress(self, melt_progress: float, melt_stage: str):
        progress_x = 10
        progress_y = self.settings.display_height - 80
        progress_width = 300
        progress_height = 20
        
        stage_text = self.fonts['small'].render(
            f"融雪阶段: {melt_stage}", True, self.colors.cyan
        )
        self.display.blit(stage_text, (progress_x, progress_y - 22))
        
        pygame.draw.rect(self.display, self.colors.gray,
                        (progress_x, progress_y, progress_width, progress_height))
        
        fill_width = int(progress_width * min(1.0, melt_progress))
        if melt_progress < 0.3:
            fill_color = self.colors.ice_blue
        elif melt_progress < 0.6:
            fill_color = self.colors.water_blue
        else:
            fill_color = self.colors.deep_water
        
        pygame.draw.rect(self.display, fill_color,
                        (progress_x, progress_y, fill_width, progress_height))
        
        pygame.draw.rect(self.display, self.colors.white,
                        (progress_x, progress_y, progress_width, progress_height), 2)
        
        pct_text = self.fonts['tiny'].render(
            f"{melt_progress:.0%}", True, self.colors.white
        )
        self.display.blit(pct_text, (progress_x + progress_width // 2 - 15, progress_y + 2))
    
    def draw_menu(self):
        self.draw_background()
        
        title_text = self.fonts['title'].render(
            "🐍 城市脉搏贪吃蛇", True, self.colors.cyan
        )
        title_rect = title_text.get_rect(
            center=(self.settings.display_width/2, 80)
        )
        self.display.blit(title_text, title_rect)
        
        subtitle = self.fonts['message'].render(
            "长春天气联动 + 环境感知AI + 物理路径规划", True, self.colors.yellow
        )
        subtitle_rect = subtitle.get_rect(
            center=(self.settings.display_width/2, 130)
        )
        self.display.blit(subtitle, subtitle_rect)
        
        menu_items = [
            ("1. 天气同步模式", "消融速度与长春气温同步", self.colors.orange),
            ("2. 环境感知模式", "AI根据路况动态调整策略", self.colors.light_blue),
            ("3. 完整体验模式", "所有功能全开", self.colors.green),
            ("4. 演示模式", "AI vs AI 环境对战演示", self.colors.purple),
            ("Q. 退出游戏", "", self.colors.white)
        ]
        
        y_offset = 190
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
            "🌡️ 天气联动特性:",
            "   - 长春实时/模拟天气数据",
            "   - 消融速度与气温同步",
            "   - 雨雪天气影响地面摩擦力",
            "",
            "🧠 环境感知AI:",
            "   - 物理参数纳入奖励函数",
            "   - 冰面摩擦力影响路径成本",
            "   - 预判滑行距离寻找漂移机会",
            "   - 根据天气动态调整策略",
            "",
            "🌊 水痕动力学:",
            "   - 冰雪→湿滑→浅水→深水 多阶段",
            "   - 流体力学波纹效果",
            "   - 水面阻力影响移动"
        ]
        
        y_offset = 350
        for info in feature_info:
            info_text = self.fonts['tiny'].render(info, True, self.colors.white)
            self.display.blit(info_text, [self.settings.display_width/2 - 250, y_offset])
            y_offset += 18
    
    def draw_pause_overlay(self):
        self._draw_message("游戏暂停 - 按空格键继续", self.colors.yellow, y_offset=0)
        self._draw_message("按Q返回菜单", self.colors.gray, y_offset=40)
    
    def draw_game_over(self, winner: Optional[PulseSnake], 
                       weather_condition: WeatherCondition = None):
        self.draw_background()
        
        if weather_condition:
            tint = self.get_weather_tint(weather_condition)
            s = pygame.Surface((self.settings.display_width, self.settings.display_height), pygame.SRCALPHA)
            s.fill((*tint[:3], 50))
            self.display.blit(s, (0, 0))
        
        if winner:
            message = f"🏆 游戏结束! {winner.name} 获胜! 得分: {winner.score}"
            color = winner.color
        else:
            message = "🤝 游戏结束! 平局!"
            color = self.colors.yellow
        
        self._draw_message(message, color, y_offset=-60)
        
        self._draw_message(
            "按空格键重新开始 | 按Q返回菜单", 
            self.colors.white, y_offset=60
        )
    
    def _draw_message(self, msg: str, color: tuple, y_offset: int = 0):
        mesg = self.fonts['message'].render(msg, True, color)
        mesg_rect = mesg.get_rect(
            center=(self.settings.display_width/2, 
                    self.settings.display_height/2 + y_offset)
        )
        self.display.blit(mesg, mesg_rect)


class WeatherPulseGame:
    def __init__(self):
        pygame.init()
        
        self.colors = PulseColors()
        self.settings = PulseSettings()
        
        self.display = pygame.display.set_mode(
            (self.settings.display_width, self.settings.display_height)
        )
        pygame.display.set_caption('🐍 城市脉搏贪吃蛇 - 长春天气联动版')
        
        self.clock = pygame.time.Clock()
        
        self.snakes: List[PulseSnake] = []
        self.foods: List[PulseFood] = []
        
        self.physics_params = PhysicsParams()
        self.env_manager: Optional[EnvironmentManager] = None
        self.path_finder: Optional[PhysicsAwarePathFinder] = None
        self.ai_controllers: Dict[int, AdvancedEnvironmentAIController] = {}
        
        self.tile_types: Dict[Tuple[int, int], WaterTileType] = {}
        self.obstacles: Set[Tuple[int, int]] = set()
        self.ripples: List[Dict] = []
        
        self.ui_manager = PulseUIManager(self.display, self.colors, self.settings)
        
        self.running = True
        self.current_state = GameState.MENU
        self.current_mode = GameMode.FULL_EXPERIENCE
        
        self.melt_progress: float = 0.0
        self.melt_stage: str = "冻结期"
        self.current_ai_strategy: Optional[AIStrategy] = None
        
        self.last_update_time = time.time()
        self.game_start_time = 0.0
        
        self._setup_game_objects()
    
    def _setup_game_objects(self):
        self.snakes.clear()
        self.foods.clear()
        self.ai_controllers.clear()
        self.tile_types.clear()
        self.obstacles.clear()
        self.ripples.clear()
        self.melt_progress = 0.0
        self.melt_stage = "冻结期"
    
    def _initialize_environment(self, mode: GameMode):
        self.env_manager = EnvironmentManager(
            use_real_api=self.settings.use_real_weather_api,
            api_key=self.settings.weather_api_key
        )
        self.env_manager.update()
        
        self._generate_map()
        
        grid_width = self.settings.display_width // self.settings.block_size
        grid_height = self.settings.display_height // self.settings.block_size
        
        self.path_finder = PhysicsAwarePathFinder(
            grid_width, grid_height,
            self.settings.block_size,
            self.physics_params,
            self.env_manager
        )
        
        self.path_finder.set_map_features(self.tile_types, self.obstacles)
    
    def _generate_map(self):
        grid_width = self.settings.display_width // self.settings.block_size
        grid_height = self.settings.display_height // self.settings.block_size
        
        for x in range(grid_width):
            for y in range(grid_height):
                self.tile_types[(x, y)] = WaterTileType.DRY
        
        ice_zones = [
            (5, 5, 15, 10),
            (45, 8, 12, 12),
            (15, 28, 18, 8),
            (50, 30, 10, 10),
        ]
        
        for zone in ice_zones:
            x, y, w, h = zone
            for i in range(w):
                for j in range(h):
                    tile_pos = (x + i, y + j)
                    if (0 < tile_pos[0] < grid_width - 1 and 
                        0 < tile_pos[1] < grid_height - 1):
                        self.tile_types[tile_pos] = WaterTileType.SLIPPERY
    
    def _update_melting(self, delta_time: float):
        if self.env_manager is None:
            return
        
        melt_rate = self.env_manager.get_melt_rate()
        self.melt_progress += melt_rate * delta_time
        self.melt_progress = min(1.0, self.melt_progress)
        
        if self.melt_progress < 0.2:
            self.melt_stage = "冻结期"
        elif self.melt_progress < 0.4:
            self.melt_stage = "初融期"
        elif self.melt_progress < 0.6:
            self.melt_stage = "融化期"
        elif self.melt_progress < 0.8:
            self.melt_stage = "消融期"
        else:
            self.melt_stage = "春水期"
        
        if self.melt_progress > 0.0:
            self._update_tile_types_from_melting()
    
    def _update_tile_types_from_melting(self):
        for pos, tile_type in list(self.tile_types.items()):
            if tile_type == WaterTileType.SLIPPERY:
                if self.melt_progress > 0.6:
                    if random.random() < 0.01:
                        self.tile_types[pos] = WaterTileType.DEEP_WATER
                elif self.melt_progress > 0.3:
                    if random.random() < 0.005:
                        self.tile_types[pos] = WaterTileType.SHALLOW_WATER
        
        if self.path_finder:
            self.path_finder.set_map_features(self.tile_types, self.obstacles)
    
    def _spawn_player(self, player_id: int, x: int, y: int, name: str = "玩家",
                      color: tuple = None, is_ai: bool = False):
        if color is None:
            color = self.colors.green if not is_ai else self.colors.orange
        
        snake = PulseSnake(
            block_size=self.settings.block_size,
            start_x=x,
            start_y=y,
            initial_length=self.settings.initial_snake_length,
            color=color,
            is_ai=is_ai,
            player_id=player_id,
            name=name,
            physics_params=self.physics_params
        )
        
        self.snakes.append(snake)
        
        if is_ai:
            ai_controller = AdvancedEnvironmentAIController(
                difficulty=self.settings.ai_difficulty,
                path_finder=self.path_finder,
                env_manager=self.env_manager
            )
            
            if self.env_manager:
                self.env_manager.subscribe_to_weather_changes(
                    ai_controller.on_weather_change
                )
            
            self.ai_controllers[player_id] = ai_controller
        
        return snake
    
    def _spawn_food(self, count: int = 12):
        all_body_rects = []
        for snake in self.snakes:
            all_body_rects.extend(snake.get_body_rects())
        
        food_types = ["default"]
        if self.current_mode in [GameMode.WEATHER_SYNC, GameMode.FULL_EXPERIENCE]:
            food_types = ["snowcake", "guobaorou"]
        
        for _ in range(count):
            food = PulseFood(
                block_size=self.settings.block_size,
                display_width=self.settings.display_width,
                display_height=self.settings.display_height,
                margin=self.settings.block_size
            )
            food.respawn(
                all_body_rects,
                self.tile_types,
                self.obstacles,
                food_types
            )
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
            
            tile_type = self.tile_types.get((grid_x, grid_y), WaterTileType.DRY)
            snake.current_tile = tile_type
            snake.on_ice = (tile_type == WaterTileType.SLIPPERY)
            snake.in_water = (tile_type in [WaterTileType.SHALLOW_WATER, WaterTileType.DEEP_WATER])
            
            if tile_type in [WaterTileType.SHALLOW_WATER, WaterTileType.DEEP_WATER]:
                if random.random() < 0.3:
                    self.ripples.append({
                        'x': grid_x,
                        'y': grid_y,
                        'radius': 0.0,
                        'max_radius': 2.0 * self.settings.block_size,
                        'created_time': time.time()
                    })
            
            if self._check_boundary_collision(head):
                snake.alive = False
                continue
            
            if snake.check_self_collision():
                snake.alive = False
                continue
            
            for other_snake in self.snakes:
                if other_snake == snake or not other_snake.alive:
                    continue
                
                for segment in other_snake.get_body_rects():
                    if head.colliderect(segment):
                        snake.alive = False
                        other_snake.score += 50
                        break
            
            for food in self.foods[:]:
                if head.colliderect(food.get_rect()):
                    snake.score += self.settings.score_per_food
                    snake.grow(1)
                    self.foods.remove(food)
                    
                    new_body_rects = []
                    for s in self.snakes:
                        if s.alive:
                            new_body_rects.extend(s.get_body_rects())
                    
                    food_types = ["default"]
                    if self.current_mode in [GameMode.WEATHER_SYNC, GameMode.FULL_EXPERIENCE]:
                        food_types = ["snowcake", "guobaorou"]
                    
                    new_food = PulseFood(
                        block_size=self.settings.block_size,
                        display_width=self.settings.display_width,
                        display_height=self.settings.display_height,
                        margin=self.settings.block_size
                    )
                    new_food.respawn(
                        new_body_rects,
                        self.tile_types,
                        self.obstacles,
                        food_types
                    )
                    self.foods.append(new_food)
                    break
    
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
    
    def _update_ripples(self):
        current_time = time.time()
        
        for ripple in self.ripples[:]:
            age = current_time - ripple['created_time']
            ripple['radius'] = age * 50.0
            
            if ripple['radius'] >= ripple['max_radius']:
                self.ripples.remove(ripple)
    
    def _update_ai(self):
        player_snake = None
        for snake in self.snakes:
            if not snake.is_ai and snake.alive:
                player_snake = snake
                break
        
        for snake in self.snakes:
            if not snake.is_ai or not snake.alive:
                continue
            
            controller = self.ai_controllers.get(snake.player_id)
            if not controller:
                continue
            
            if controller.current_strategy:
                self.current_ai_strategy = controller.current_strategy
            
            hunter_head = snake.get_head()
            prey_head = player_snake.get_head() if player_snake else None
            
            if not hunter_head or not prey_head:
                continue
            
            hunter_grid = (hunter_head.x // self.settings.block_size,
                           hunter_head.y // self.settings.block_size)
            prey_grid = (prey_head.x // self.settings.block_size,
                        prey_head.y // self.settings.block_size)
            
            food_grids = [
                (food.get_rect().x // self.settings.block_size,
                 food.get_rect().y // self.settings.block_size)
                for food in self.foods
            ]
            
            hunter_dir = (snake.direction.value[0], snake.direction.value[1])
            
            new_direction_tuple = controller.evaluate_move(
                snake, player_snake, self.snakes,
                self.settings.display_width,
                self.settings.display_height,
                self.settings.block_size,
                self.foods,
                self.obstacles
            )
            
            if new_direction_tuple:
                new_direction = None
                for d in Direction:
                    if d.value == new_direction_tuple:
                        new_direction = d
                        break
                
                if new_direction and not snake.direction.is_opposite(new_direction):
                    snake.add_direction_input(new_direction)
    
    def _check_game_end(self) -> bool:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) <= 1:
            return True
        
        return False
    
    def _get_winner(self) -> Optional[PulseSnake]:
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
                self.start_weather_sync_mode()
            elif key == pygame.K_2:
                self.start_environment_aware_mode()
            elif key == pygame.K_3:
                self.start_full_experience_mode()
            elif key == pygame.K_4:
                self.start_demo_mode()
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
                if self.current_mode == GameMode.WEATHER_SYNC:
                    self.start_weather_sync_mode()
                elif self.current_mode == GameMode.ENVIRONMENT_AWARE:
                    self.start_environment_aware_mode()
                elif self.current_mode == GameMode.DEMO_MODE:
                    self.start_demo_mode()
                else:
                    self.start_full_experience_mode()
            elif key == pygame.K_q:
                self.current_state = GameState.MENU
    
    def start_weather_sync_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.WEATHER_SYNC
        self.settings.enable_weather_sync = True
        self.settings.enable_physics_ai = False
        self.settings.enable_drift_detection = False
        
        self._initialize_environment(self.current_mode)
        
        settings = self.settings
        
        self._spawn_player(
            0, settings.display_width // 2, settings.display_height // 2,
            "玩家", self.colors.green, False
        )
        
        self._spawn_food(15)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_environment_aware_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.ENVIRONMENT_AWARE
        self.settings.enable_weather_sync = False
        self.settings.enable_physics_ai = True
        self.settings.enable_drift_detection = True
        
        self._initialize_environment(self.current_mode)
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 3, settings.display_height // 2),
            (settings.display_width * 2 // 3, settings.display_height // 2),
        ]
        
        colors = [self.colors.green, self.colors.orange]
        names = ["玩家", "AI猎人"]
        is_ai_list = [False, True]
        
        for i in range(2):
            self._spawn_player(
                i, positions[i][0], positions[i][1],
                names[i], colors[i], is_ai_list[i]
            )
        
        self._spawn_food(18)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_full_experience_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.FULL_EXPERIENCE
        self.settings.enable_weather_sync = True
        self.settings.enable_physics_ai = True
        self.settings.enable_drift_detection = True
        
        self._initialize_environment(self.current_mode)
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 4, settings.display_height // 4),
            (settings.display_width * 3 // 4, settings.display_height // 4),
        ]
        
        colors = [self.colors.green, self.colors.orange]
        names = ["玩家", "AI猎人"]
        is_ai_list = [False, True]
        
        for i in range(2):
            self._spawn_player(
                i, positions[i][0], positions[i][1],
                names[i], colors[i], is_ai_list[i]
            )
        
        self._spawn_food(20)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_demo_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.DEMO_MODE
        self.settings.enable_weather_sync = True
        self.settings.enable_physics_ai = True
        self.settings.enable_drift_detection = True
        
        self._initialize_environment(self.current_mode)
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 4, settings.display_height // 2),
            (settings.display_width * 3 // 4, settings.display_height // 2),
        ]
        
        colors = [self.colors.cyan, self.colors.orange]
        names = ["AI_1", "AI_2"]
        
        for i in range(2):
            self._spawn_player(
                i, positions[i][0], positions[i][1],
                names[i], colors[i], True
            )
        
        self._spawn_food(20)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def update(self):
        if self.current_state != GameState.PLAYING:
            return
        
        current_time = time.time()
        delta_time = current_time - self.last_update_time
        self.last_update_time = current_time
        
        if self.env_manager:
            self.env_manager.update()
        
        if self.settings.enable_weather_sync:
            self._update_melting(delta_time)
        
        self._update_ripples()
        
        for snake in self.snakes:
            if snake.alive:
                snake.move(self.env_manager)
        
        self._update_ai()
        
        self._check_collisions()
        
        if self._check_game_end():
            self.current_state = GameState.GAME_OVER
    
    def render(self):
        if self.current_state == GameState.MENU:
            self.ui_manager.draw_menu()
        
        elif self.current_state == GameState.PLAYING or self.current_state == GameState.PAUSED:
            weather_condition = None
            if self.env_manager and self.env_manager.current_weather:
                weather_condition = self.env_manager.current_weather.condition
            
            self.ui_manager.draw_game_background(weather_condition)
            self.ui_manager.draw_border()
            
            self.ui_manager.draw_water_tiles(self.tile_types)
            self.ui_manager.draw_ripples(self.ripples)
            
            for food in self.foods:
                self.ui_manager.draw_food(food)
            
            for snake in self.snakes:
                if snake.alive:
                    self.ui_manager.draw_snake(snake)
            
            self.ui_manager.draw_scores(self.snakes, self.current_ai_strategy)
            
            if self.env_manager and self.env_manager.current_weather:
                weather_info = self.env_manager.get_weather_display_info()
                self.ui_manager.draw_weather_panel(weather_info, self.env_manager)
            
            if self.settings.enable_weather_sync:
                self.ui_manager.draw_melt_progress(self.melt_progress, self.melt_stage)
            
            if self.current_state == GameState.PAUSED:
                self.ui_manager.draw_pause_overlay()
        
        elif self.current_state == GameState.GAME_OVER:
            weather_condition = None
            if self.env_manager and self.env_manager.current_weather:
                weather_condition = self.env_manager.current_weather.condition
            
            winner = self._get_winner()
            self.ui_manager.draw_game_over(winner, weather_condition)
        
        pygame.display.update()
    
    def run(self):
        try:
            while self.running:
                self.handle_events()
                self.update()
                self.render()
                self.clock.tick(self.settings.render_fps)
        finally:
            pygame.quit()


def main():
    game = WeatherPulseGame()
    game.run()


if __name__ == "__main__":
    main()
