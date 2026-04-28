import pygame
import random
import time
import math
import os
import json
from enum import Enum
from typing import List, Dict, Tuple, Optional, Set
from collections import deque
from dataclasses import dataclass, field

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from physics_ai import (
    Direction, PhysicsParams, PhysicsBasedPathFinder,
    AdvancedPhysicsAIController, PathNode, DriftOpportunity,
    IoTController, AREnvironment, Changchun5GNetwork, IntegratedGameSystem
)


class GameMode(Enum):
    CLASSIC = "classic"
    AI_VS_PLAYER = "ai_vs_player"
    CHANGCHUN_SPECIAL = "changchun_special"
    IOT_CONTROL = "iot_control"
    AR_MODE = "ar_mode"


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    EXITING = "exiting"


@dataclass
class UltimateColors:
    white: tuple = (255, 255, 255)
    black: tuple = (0, 0, 0)
    red: tuple = (255, 0, 0)
    green: tuple = (0, 255, 0)
    blue: tuple = (0, 0, 255)
    yellow: tuple = (255, 255, 0)
    orange: tuple = (255, 165, 0)
    cyan: tuple = (0, 255, 255)
    purple: tuple = (128, 0, 128)
    dark_green: tuple = (0, 155, 0)
    gray: tuple = (50, 50, 50)
    light_green: tuple = (0, 200, 0)
    
    ice_zone: tuple = (150, 200, 255, 80)
    ice_border: tuple = (100, 150, 255)
    rail_entry: tuple = (255, 200, 0)
    rail_exit: tuple = (0, 200, 255)
    player_snake: tuple = (0, 255, 0)
    ai_snake: tuple = (255, 100, 0)
    ai_snake_body: tuple = (200, 80, 0)
    drift_effect: tuple = (255, 255, 200, 50)
    
    night_background: tuple = (10, 10, 30)
    night_border: tuple = (100, 100, 150)
    ar_overlay: tuple = (255, 0, 255, 100)
    iot_indicator: tuple = (0, 255, 100)


@dataclass
class UltimateSettings:
    display_width: int = 1200
    display_height: int = 800
    block_size: int = 20
    initial_speed: float = 10.0
    min_speed: float = 5.0
    max_speed: float = 25.0
    score_per_food: int = 10
    initial_snake_length: int = 4
    render_fps: int = 60
    ai_difficulty: float = 0.95
    max_players: int = 4
    
    physics_params: PhysicsParams = field(default_factory=PhysicsParams)
    
    enable_ice_physics: bool = True
    enable_rail_teleport: bool = True
    enable_drift_mode: bool = True
    enable_iot_control: bool = False
    enable_ar_mode: bool = False
    enable_5g_network: bool = False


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
        self._create_ice_zone(5, 5, 12, 10)
        self._create_ice_zone(40, 8, 10, 12)
        self._create_ice_zone(15, 25, 15, 8)
        self._create_ice_zone(45, 30, 8, 10)
        
        self._create_rail_pair((3, 18), (56, 18))
        self._create_rail_pair((28, 3), (28, 36))
        self._create_rail_pair((10, 10), (50, 30))
    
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
        for zone in self.ice_zones:
            x, y, w, h = zone
            rect = pygame.Rect(
                x * self.block_size,
                y * self.block_size,
                w * self.block_size,
                h * self.block_size
            )
            s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            s.fill(colors.ice_zone)
            display.blit(s, rect.topleft)
            pygame.draw.rect(display, colors.ice_border, rect, 2)
    
    def draw_rails(self, display, colors):
        for entry, exit_ in self.rail_pairs:
            entry_rect = pygame.Rect(
                entry[0] * self.block_size,
                entry[1] * self.block_size,
                self.block_size,
                self.block_size
            )
            pygame.draw.rect(display, colors.rail_entry, entry_rect)
            pygame.draw.rect(display, colors.black, entry_rect, 2)
            
            exit_rect = pygame.Rect(
                exit_[0] * self.block_size,
                exit_[1] * self.block_size,
                self.block_size,
                self.block_size
            )
            pygame.draw.rect(display, colors.rail_exit, exit_rect)
            pygame.draw.rect(display, colors.black, exit_rect, 2)


class IcePhysics:
    def __init__(self, changchun_map: ChangchunMap, physics_params: PhysicsParams):
        self.map = changchun_map
        self.physics = physics_params
        
        self.inertia_direction: Optional[Direction] = None
        self.inertia_remaining: int = 0
        self.currently_on_ice: bool = False
        self.drift_start_time: float = 0.0
        self.drift_visual_effect: bool = False
    
    def on_enter_ice(self, current_direction: Direction):
        if not self.currently_on_ice:
            self.currently_on_ice = True
            self.inertia_direction = current_direction
            self.inertia_remaining = self.physics.inertia_max_steps
            self.drift_start_time = time.time()
            self.drift_visual_effect = True
    
    def on_leave_ice(self):
        self.currently_on_ice = False
        self.inertia_direction = None
        self.inertia_remaining = 0
        self.drift_visual_effect = False
    
    def update_inertia(self):
        if self.inertia_remaining > 0:
            self.inertia_remaining = int(
                self.inertia_remaining * self.physics.inertia_decay_rate
            )
            if self.inertia_remaining <= 0:
                self.inertia_direction = None
                self.drift_visual_effect = False
    
    def has_inertia(self) -> bool:
        return (self.inertia_direction is not None and 
                self.inertia_remaining > 0)
    
    def get_effective_direction(self, input_direction: Direction) -> Direction:
        if not self.has_inertia():
            return input_direction
        
        if self.currently_on_ice:
            response_rate = self.physics.control_response_rate_ice
        else:
            response_rate = self.physics.control_response_rate_normal
        
        if random.random() < response_rate:
            return input_direction
        else:
            return self.inertia_direction
    
    def get_slip_probability(self, current_dir: Direction, target_dir: Direction) -> float:
        if not self.currently_on_ice:
            return 0.0
        
        angle_diff = abs(current_dir.get_angle() - target_dir.get_angle())
        angle_diff = min(angle_diff, 2 * math.pi - angle_diff)
        
        if angle_diff <= self.physics.slip_angle_threshold:
            return 0.1
        
        slip_prob = 0.8 * (angle_diff / math.pi)
        return min(0.9, slip_prob)
    
    def predict_glide_path(self, start_x: int, start_y: int,
                           initial_direction: Direction,
                           block_size: int) -> List[Tuple[int, int]]:
        path = []
        current_x, current_y = start_x, start_y
        remaining = self.physics.inertia_max_steps
        current_dir = initial_direction
        
        while remaining > 0:
            dx, dy = current_dir.value
            current_x += dx * block_size
            current_y += dy * block_size
            
            path.append((current_x, current_y))
            
            on_ice = self.map.is_ice_pos(current_x, current_y)
            if on_ice:
                remaining = int(remaining * self.physics.inertia_decay_rate)
            else:
                remaining = 0
        
        return path
    
    def reset(self):
        self.inertia_direction = None
        self.inertia_remaining = 0
        self.currently_on_ice = False
        self.drift_visual_effect = False


class UltimateSnake:
    def __init__(self, block_size: int, start_x: int, start_y: int,
                 initial_length: int = 3, color: tuple = (0, 255, 0),
                 is_ai: bool = False, player_id: int = 0,
                 name: str = "Player",
                 changchun_map: ChangchunMap = None,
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
        
        self.changchun_map = changchun_map
        self.ice_physics = None
        
        if changchun_map and physics_params:
            self.ice_physics = IcePhysics(changchun_map, physics_params)
        
        self.currently_on_ice = False
        self.just_teleported = False
        self.drift_animation_frame = 0
        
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
    
    def update_direction(self):
        if self.input_queue:
            new_dir = self.input_queue.popleft()
            
            if self.ice_physics and self.currently_on_ice:
                effective_dir = self.ice_physics.get_effective_direction(new_dir)
                self.direction = effective_dir
            else:
                self.direction = new_dir
    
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
        
        if self.ice_physics:
            self.ice_physics.update_inertia()
        
        if self.changchun_map:
            was_on_ice = self.currently_on_ice
            self.currently_on_ice = self.changchun_map.is_ice_pos(
                new_head.x, new_head.y
            )
            
            if self.currently_on_ice and not was_on_ice:
                if self.ice_physics:
                    self.ice_physics.on_enter_ice(self.direction)
                    self.drift_animation_frame = 10
            elif not self.currently_on_ice and was_on_ice:
                if self.ice_physics:
                    self.ice_physics.on_leave_ice()
                    self.drift_animation_frame = 0
        
        if self.drift_animation_frame > 0:
            self.drift_animation_frame -= 1
        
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
        self.currently_on_ice = False
        self.just_teleported = False
        self.drift_animation_frame = 0
        
        if self.ice_physics:
            self.ice_physics.reset()
        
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


class UltimateFood:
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
                changchun_map: ChangchunMap = None,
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
                
                if changchun_map:
                    grid_x = x // self.block_size
                    grid_y = y // self.block_size
                    rail_positions = changchun_map.get_all_rail_positions()
                    if (grid_x, grid_y) in rail_positions:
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


class UltimateUIManager:
    def __init__(self, display: pygame.Surface, colors: UltimateColors,
                 settings: UltimateSettings):
        self.display = display
        self.colors = colors
        self.settings = settings
        self.fonts: Dict[str, pygame.font.Font] = {}
        self._initialize_fonts()
        self.day_night_cycle = DayNightCycle()

    def _initialize_fonts(self):
        try:
            self.fonts['message'] = pygame.font.SysFont("bahnschrift", 25)
            self.fonts['score'] = pygame.font.SysFont("comicsansms", 35)
            self.fonts['large'] = pygame.font.SysFont("comicsansms", 48)
            self.fonts['small'] = pygame.font.SysFont("bahnschrift", 16)
            self.fonts['title'] = pygame.font.SysFont("comicsansms", 64)
        except:
            self.fonts['message'] = pygame.font.Font(None, 25)
            self.fonts['score'] = pygame.font.Font(None, 35)
            self.fonts['large'] = pygame.font.Font(None, 48)
            self.fonts['small'] = pygame.font.Font(None, 16)
            self.fonts['title'] = pygame.font.Font(None, 64)
    
    def update_day_night(self):
        self.day_night_cycle.update()
    
    def get_background_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.colors.night_background
        return self.colors.gray
    
    def get_border_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.colors.night_border
        return self.colors.white
    
    def draw_background(self):
        self.display.fill(self.colors.black)
    
    def draw_game_background(self):
        self.display.fill(self.get_background_color())
    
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
    
    def draw_changchun_features(self, changchun_map: ChangchunMap):
        if changchun_map:
            changchun_map.draw_ice_zones(self.display, self.colors)
            changchun_map.draw_rails(self.display, self.colors)
    
    def draw_snake(self, snake: UltimateSnake):
        body_rects = snake.get_body_rects()
        
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                pygame.draw.rect(self.display, snake.color, rect)
                pygame.draw.rect(self.display, self.colors.black, rect, 2)
                
                eye_positions = self._get_eye_positions(rect, snake.direction)
                for eye in eye_positions:
                    pygame.draw.circle(self.display, self.colors.white, eye, 4)
                    pygame.draw.circle(self.display, self.colors.black, eye, 2)
                
                if snake.drift_animation_frame > 0:
                    self._draw_drift_effect(rect, snake.direction)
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
    
    def _draw_drift_effect(self, rect: pygame.Rect, direction: Direction):
        dx, dy = direction.value
        trail_length = 3
        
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
    
    def draw_food(self, food: UltimateFood, theme: str = "classic"):
        if theme == "changchun":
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
                pygame.draw.rect(self.display, self.colors.food, food.rect)
                pygame.draw.rect(self.display, self.colors.yellow, food.rect, 2)
        else:
            pygame.draw.rect(self.display, self.colors.red, food.rect)
            pygame.draw.rect(self.display, self.colors.yellow, food.rect, 2)
    
    def draw_scores(self, snakes: List[UltimateSnake], current_mode: GameMode,
                    iot_connected: bool = False, ar_enabled: bool = False,
                    network_5g: bool = False):
        y_offset = 10
        for snake in snakes:
            if snake.alive:
                status = " (AI)" if snake.is_ai else ""
                on_ice = " ❄️" if snake.currently_on_ice else ""
                
                score_text = self.fonts['score'].render(
                    f"{snake.name}{status}: {snake.score}{on_ice}", True, snake.color
                )
                self.display.blit(score_text, [10, y_offset])
                y_offset += 30
        
        mode_text = f"模式: {current_mode.value}"
        if current_mode == GameMode.CHANGCHUN_SPECIAL:
            mode_text += " (长春特色)"
        
        mode_label = self.fonts['small'].render(
            mode_text, True, self.colors.white
        )
        self.display.blit(mode_label, [self.settings.display_width - 200, 10])
        
        status_y = 30
        if iot_connected:
            iot_label = self.fonts['small'].render(
                "📱 IoT控制已连接", True, self.colors.iot_indicator
            )
            self.display.blit(iot_label, [self.settings.display_width - 200, status_y])
            status_y += 20
        
        if ar_enabled:
            ar_label = self.fonts['small'].render(
                "🥽 AR模式已启用", True, self.colors.cyan
            )
            self.display.blit(ar_label, [self.settings.display_width - 200, status_y])
            status_y += 20
        
        if network_5g:
            net_label = self.fonts['small'].render(
                "📶 5G网络已连接", True, self.colors.green
            )
            self.display.blit(net_label, [self.settings.display_width - 200, status_y])
        
        if self.day_night_cycle.is_night_time():
            night_label = self.fonts['small'].render(
                "🌙 夜模式", True, self.colors.yellow
            )
            self.display.blit(night_label, [10, y_offset])
    
    def draw_menu(self, iot_available: bool = False):
        self.draw_background()
        
        title_text = self.fonts['title'].render(
            "🐍 贪吃蛇大作战", True, self.colors.green
        )
        title_rect = title_text.get_rect(
            center=(self.settings.display_width/2, 100)
        )
        self.display.blit(title_text, title_rect)
        
        subtitle = self.fonts['message'].render(
            "长春特色 + AI对抗 + 物联网交互 终极版", True, self.colors.yellow
        )
        subtitle_rect = subtitle.get_rect(
            center=(self.settings.display_width/2, 160)
        )
        self.display.blit(subtitle, subtitle_rect)
        
        menu_items = [
            ("1. 经典模式", "单人游玩，无长春特色", self.colors.white),
            ("2. AI对抗模式", "与物理感知AI对战", self.colors.orange),
            ("3. 长春特色模式", "冰雪地图 + 轻轨传送 + 漂移吃豆", self.colors.cyan),
            ("4. IoT控制模式", "手机陀螺仪控制（需安装依赖）", self.colors.green if iot_available else self.colors.gray),
            ("5. 演示模式", "查看AI物理路径规划演示", self.colors.purple),
            ("Q. 退出游戏", "", self.colors.white)
        ]
        
        y_offset = 220
        for item, desc, color in menu_items:
            item_text = self.fonts['message'].render(item, True, color)
            self.display.blit(item_text, [self.settings.display_width/2 - 200, y_offset])
            
            if desc:
                desc_text = self.fonts['small'].render(desc, True, self.colors.gray)
                self.display.blit(desc_text, [self.settings.display_width/2 - 200, y_offset + 28])
                y_offset += 55
            else:
                y_offset += 40
        
        ai_info = [
            "💡 AI物理感知特性:",
            "  - 冰面摩擦力纳入路径规划",
            "  - 预判惯性滑行距离",
            "  - 寻找漂移吃豆机会",
            "  - 动态策略切换（追击/拦截/围堵）"
        ]
        
        y_offset = 450
        for info in ai_info:
            info_text = self.fonts['small'].render(info, True, self.colors.white)
            self.display.blit(info_text, [self.settings.display_width/2 - 200, y_offset])
            y_offset += 22
        
        changchun_info = [
            "❄️ 长春特色玩法:",
            "  - 冰雪地图：惯性滑行，漂移吃豆",
            "  - 轻轨传送：入口→出口瞬间传送",
            "  - 雪饼/锅包肉：特色食物",
            "  - 昼夜循环：根据时间切换背景"
        ]
        
        y_offset = 450
        for info in changchun_info:
            info_text = self.fonts['small'].render(info, True, self.colors.cyan)
            self.display.blit(info_text, [self.settings.display_width/2 + 50, y_offset])
            y_offset += 22
    
    def draw_pause_overlay(self):
        self._draw_message("游戏暂停 - 按空格键继续", self.colors.yellow, y_offset=0)
        self._draw_message("按Q返回菜单", self.colors.gray, y_offset=40)
    
    def draw_game_over(self, winner: Optional[UltimateSnake], mode: GameMode):
        self.draw_background()
        
        if winner:
            message = f"🏆 游戏结束! {winner.name} 获胜! 得分: {winner.score}"
            color = winner.color
        else:
            message = "🤝 游戏结束! 平局!"
            color = self.colors.yellow
        
        self._draw_message(message, color, y_offset=-60)
        
        if mode == GameMode.CHANGCHUN_SPECIAL:
            self._draw_message("❄️ 长春特色模式", self.colors.cyan, y_offset=0)
        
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


class UltimateGame:
    def __init__(self):
        pygame.init()
        
        self.colors = UltimateColors()
        self.settings = UltimateSettings()
        
        self.display = pygame.display.set_mode(
            (self.settings.display_width, self.settings.display_height)
        )
        pygame.display.set_caption('🐍 贪吃蛇大作战 - 长春特色终极版')
        
        self.clock = pygame.time.Clock()
        
        self.snakes: List[UltimateSnake] = []
        self.foods: List[UltimateFood] = []
        self.ai_controllers: Dict[int, AdvancedPhysicsAIController] = {}
        
        self.timer = None
        self.ui_manager = UltimateUIManager(self.display, self.colors, self.settings)
        
        self.path_finder: Optional[PhysicsBasedPathFinder] = None
        self.changchun_map: Optional[ChangchunMap] = None
        
        self.integrated_system = IntegratedGameSystem()
        
        self.running = True
        self.current_state = GameState.MENU
        self.current_mode = GameMode.CLASSIC
        self.theme = "classic"
        
        self._setup_game_objects()
    
    def _setup_game_objects(self):
        self.snakes.clear()
        self.foods.clear()
        self.ai_controllers.clear()
        
        self.path_finder = PhysicsBasedPathFinder(
            self.settings.display_width,
            self.settings.display_height,
            self.settings.block_size,
            self.settings.physics_params
        )
    
    def _create_changchun_map(self):
        self.changchun_map = ChangchunMap(
            self.settings.display_width,
            self.settings.display_height,
            self.settings.block_size
        )
        
        if self.path_finder:
            self.path_finder.set_map_features(
                self.changchun_map.ice_zones,
                self.changchun_map.rail_pairs
            )
    
    def _spawn_player(self, player_id: int, x: int, y: int, name: str = "玩家",
                      color: tuple = None, is_ai: bool = False,
                      difficulty: float = 0.95):
        if color is None:
            color = self.colors.player_snake if not is_ai else self.colors.ai_snake
        
        snake = UltimateSnake(
            block_size=self.settings.block_size,
            start_x=x,
            start_y=y,
            initial_length=self.settings.initial_snake_length,
            color=color,
            is_ai=is_ai,
            player_id=player_id,
            name=name,
            changchun_map=self.changchun_map,
            physics_params=self.settings.physics_params
        )
        
        self.snakes.append(snake)
        
        if is_ai:
            ai_controller = AdvancedPhysicsAIController(
                difficulty=difficulty,
                path_finder=self.path_finder
            )
            
            if self.changchun_map:
                ai_controller.set_map_features(
                    self.changchun_map.ice_zones,
                    self.changchun_map.rail_pairs
                )
            
            self.ai_controllers[player_id] = ai_controller
        
        return snake
    
    def _spawn_food(self, count: int = 12):
        all_body_rects = []
        for snake in self.snakes:
            all_body_rects.extend(snake.get_body_rects())
        
        food_types = ["default"]
        if self.theme == "changchun":
            food_types = ["snowcake", "guobaorou"]
        
        for _ in range(count):
            food = UltimateFood(
                block_size=self.settings.block_size,
                display_width=self.settings.display_width,
                display_height=self.settings.display_height,
                margin=self.settings.block_size
            )
            food.respawn(all_body_rects, self.changchun_map, food_types)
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
                    if self.theme == "changchun":
                        food_types = ["snowcake", "guobaorou"]
                    
                    new_food = UltimateFood(
                        block_size=self.settings.block_size,
                        display_width=self.settings.display_width,
                        display_height=self.settings.display_height,
                        margin=self.settings.block_size
                    )
                    new_food.respawn(new_body_rects, self.changchun_map, food_types)
                    self.foods.append(new_food)
                    break
            
            if self.changchun_map and self.settings.enable_rail_teleport:
                teleport_pos = self.changchun_map.get_rail_teleport_pos(
                    head.x, head.y
                )
                if teleport_pos and not snake.just_teleported:
                    head.x = teleport_pos[0]
                    head.y = teleport_pos[1]
                    snake.just_teleported = True
                else:
                    snake.just_teleported = False
    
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
            
            new_dir = controller.evaluate_move(
                snake,
                player_snake,
                self.snakes,
                self.settings.display_width,
                self.settings.display_height,
                self.settings.block_size,
                self.foods,
                self.changchun_map
            )
            
            if new_dir and not snake.direction.is_opposite(new_dir):
                snake.add_direction_input(new_dir)
    
    def _check_game_end(self) -> bool:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) <= 1:
            return True
        
        return False
    
    def _get_winner(self) -> Optional[UltimateSnake]:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) == 1:
            return alive_snakes[0]
        
        return None
    
    def _update_iot_control(self):
        if self.settings.enable_iot_control and self.integrated_system.iot_controller.connected:
            direction = self.integrated_system.get_gyro_direction()
            
            if direction:
                for snake in self.snakes:
                    if not snake.is_ai and snake.alive:
                        snake.add_direction_input(direction)
    
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            if event.type == pygame.KEYDOWN:
                self._handle_key_press(event.key)
        
        self._update_iot_control()
    
    def _handle_key_press(self, key):
        if self.current_state == GameState.MENU:
            if key == pygame.K_1:
                self.start_classic_mode()
            elif key == pygame.K_2:
                self.start_ai_mode()
            elif key == pygame.K_3:
                self.start_changchun_mode()
            elif key == pygame.K_4:
                self.start_iot_mode()
            elif key == pygame.K_5:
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
                if self.current_mode == GameMode.AI_VS_PLAYER:
                    self.start_ai_mode()
                elif self.current_mode == GameMode.CHANGCHUN_SPECIAL:
                    self.start_changchun_mode()
                elif self.current_mode == GameMode.IOT_CONTROL:
                    self.start_iot_mode()
                else:
                    self.start_classic_mode()
            elif key == pygame.K_q:
                self.current_state = GameState.MENU
    
    def start_classic_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.CLASSIC
        self.theme = "classic"
        self.changchun_map = None
        
        center_x = self.settings.display_width // 2
        center_y = self.settings.display_height // 2
        
        self._spawn_player(0, center_x, center_y, "玩家", 
                          self.colors.player_snake, False)
        
        self._spawn_food(10)
        
        self.timer = None
        self.current_state = GameState.PLAYING
    
    def start_ai_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.AI_VS_PLAYER
        self.theme = "classic"
        self.changchun_map = None
        
        settings = self.settings
        
        player_x = settings.display_width // 3
        player_y = settings.display_height // 2
        
        ai_x = settings.display_width * 2 // 3
        ai_y = settings.display_height // 2
        
        self._spawn_player(0, player_x, player_y, "玩家", 
                          self.colors.player_snake, False)
        self._spawn_player(1, ai_x, ai_y, "AI猎人", 
                          self.colors.ai_snake, True, 
                          self.settings.ai_difficulty)
        
        self._spawn_food(15)
        
        self.timer = None
        self.current_state = GameState.PLAYING
    
    def start_changchun_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.CHANGCHUN_SPECIAL
        self.theme = "changchun"
        
        self._create_changchun_map()
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 4, settings.display_height // 4),
            (settings.display_width * 3 // 4, settings.display_height // 4),
        ]
        
        colors = [self.colors.player_snake, self.colors.ai_snake]
        names = ["玩家", "AI猎人"]
        is_ai_list = [False, True]
        
        for i in range(2):
            self._spawn_player(
                i, positions[i][0], positions[i][1],
                names[i], colors[i], is_ai_list[i],
                self.settings.ai_difficulty
            )
        
        self._spawn_food(12)
        
        self.timer = None
        self.current_state = GameState.PLAYING
    
    def start_iot_mode(self):
        try:
            self.integrated_system.setup_iot_control("phone")
            self.settings.enable_iot_control = True
        except:
            print("IoT控制不可用，使用键盘控制")
            self.settings.enable_iot_control = False
        
        self._setup_game_objects()
        self.current_mode = GameMode.IOT_CONTROL
        self.theme = "changchun"
        
        self._create_changchun_map()
        
        center_x = self.settings.display_width // 2
        center_y = self.settings.display_height // 2
        
        self._spawn_player(0, center_x, center_y, "玩家",
                          self.colors.player_snake, False)
        
        self._spawn_food(10)
        
        self.timer = None
        self.current_state = GameState.PLAYING
    
    def start_demo_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.CHANGCHUN_SPECIAL
        self.theme = "changchun"
        
        self._create_changchun_map()
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 4, settings.display_height // 2),
            (settings.display_width * 3 // 4, settings.display_height // 2),
        ]
        
        colors = [self.colors.green, self.colors.orange]
        names = ["AI_1", "AI_2"]
        
        for i in range(2):
            self._spawn_player(
                i, positions[i][0], positions[i][1],
                names[i], colors[i], True,
                0.95
            )
        
        self._spawn_food(15)
        
        self.timer = None
        self.current_state = GameState.PLAYING
    
    def update(self):
        if self.current_state != GameState.PLAYING:
            return
        
        self.ui_manager.update_day_night()
        
        if self.timer is None:
            self.timer = type('obj', (object,), {'should_update': lambda: True})()
        
        if hasattr(self.timer, 'should_update') and self.timer.should_update():
            self._update_ai()
            
            for snake in self.snakes:
                if snake.alive:
                    snake.move()
            
            self._check_collisions()
            
            if self._check_game_end():
                self.current_state = GameState.GAME_OVER
        
        if not hasattr(self.timer, 'should_update'):
            self._update_ai()
            
            for snake in self.snakes:
                if snake.alive:
                    snake.move()
            
            self._check_collisions()
            
            if self._check_game_end():
                self.current_state = GameState.GAME_OVER
    
    def render(self):
        if self.current_state == GameState.MENU:
            iot_available = hasattr(self.integrated_system, 'iot_controller')
            self.ui_manager.draw_menu(iot_available=iot_available)
        
        elif self.current_state == GameState.PLAYING or self.current_state == GameState.PAUSED:
            self.ui_manager.draw_game_background()
            self.ui_manager.draw_border()
            
            if self.changchun_map:
                self.ui_manager.draw_changchun_features(self.changchun_map)
            
            for food in self.foods:
                self.ui_manager.draw_food(food, self.theme)
            
            for snake in self.snakes:
                if snake.alive:
                    self.ui_manager.draw_snake(snake)
            
            self.ui_manager.draw_scores(
                self.snakes, self.current_mode,
                self.settings.enable_iot_control,
                self.settings.enable_ar_mode,
                self.settings.enable_5g_network
            )
            
            if self.current_state == GameState.PAUSED:
                self.ui_manager.draw_pause_overlay()
        
        elif self.current_state == GameState.GAME_OVER:
            winner = self._get_winner()
            self.ui_manager.draw_game_over(winner, self.current_mode)
        
        pygame.display.update()
    
    def run(self):
        try:
            while self.running:
                self.handle_events()
                self.update()
                self.render()
                self.clock.tick(self.settings.render_fps)
        finally:
            self.integrated_system.shutdown()
            pygame.quit()


def main():
    game = UltimateGame()
    game.run()


if __name__ == "__main__":
    main()
