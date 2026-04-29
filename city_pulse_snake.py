import pygame
import time
import random
import math
import os
import sys
from typing import List, Dict, Tuple, Optional, Set
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from v2x_network import (
    SimulatedV2XInterface, RailTeleportSync, WaterPhysics,
    WaterTileType, GreenerySystem, SpringMeltingSystem,
    ChangchunUrbanPulse, TransportStation, TransportType,
    WaterTile, Ripple
)


class GameMode(Enum):
    V2X_SYNC = "v2x_sync"
    SPRING_MELTING = "spring_melting"
    CITY_PULSE = "city_pulse"


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    EXITING = "exiting"


@dataclass
class CityPulseColors:
    white: tuple = (255, 255, 255)
    black: tuple = (0, 0, 0)
    red: tuple = (255, 0, 0)
    green: tuple = (0, 255, 0)
    blue: tuple = (0, 0, 255)
    yellow: tuple = (255, 255, 0)
    orange: tuple = (255, 165, 0)
    cyan: tuple = (0, 255, 255)
    purple: tuple = (128, 0, 128)
    dark_green: tuple = (0, 100, 0)
    light_blue: tuple = (173, 216, 230)
    deep_blue: tuple = (0, 0, 139)
    ice_blue: tuple = (173, 216, 230)
    water_blue: tuple = (64, 164, 223)
    pine_green: tuple = (34, 139, 34)
    willow_green: tuple = (107, 142, 35)
    jasmine: tuple = (255, 215, 0)
    clivia: tuple = (255, 105, 180)
    
    rail_active: tuple = (0, 255, 100)
    rail_inactive: tuple = (150, 150, 150)
    tram_color: tuple = (255, 100, 0)
    
    night_background: tuple = (10, 10, 30)
    night_border: tuple = (100, 100, 150)


@dataclass
class CityPulseSettings:
    display_width: int = 1200
    display_height: int = 800
    block_size: int = 20
    initial_speed: float = 8.0
    min_speed: float = 4.0
    max_speed: float = 15.0
    score_per_food: int = 10
    score_per_plant: int = 50
    initial_snake_length: int = 4
    render_fps: int = 60
    
    enable_v2x_sync: bool = True
    enable_water_physics: bool = True
    enable_greenery_system: bool = True
    enable_melting: bool = True
    
    water_resistance_multiplier: float = 0.7
    ice_inertia_multiplier: float = 0.3


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)
    
    def is_opposite(self, other: 'Direction') -> bool:
        return (self.value[0] == -other.value[0] and 
                self.value[1] == -other.value[1])


class CityPulseSnake:
    def __init__(self, block_size: int, start_x: int, start_y: int,
                 initial_length: int = 3, color: tuple = (0, 255, 0),
                 is_ai: bool = False, player_id: int = 0,
                 name: str = "玩家"):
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
        
        self.current_tile: WaterTileType = WaterTileType.DRY
        self.movement_resistance: float = 1.0
        self.in_water: bool = False
        self.on_ice: bool = False
        
        self.inertia_direction: Optional[Direction] = None
        self.inertia_remaining: int = 0
        self.max_inertia: int = 3
        
        self.just_teleported: bool = False
        self.water_ripple_timer: float = 0.0
        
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
            
            if self.on_ice and self.inertia_direction:
                if random.random() < 0.3:
                    self.direction = new_dir
                else:
                    if self.inertia_remaining > 0:
                        self.direction = self.inertia_direction
                        self.inertia_remaining -= 1
                    else:
                        self.direction = new_dir
            else:
                self.direction = new_dir
    
    def move(self, water_physics: WaterPhysics = None) -> Optional[pygame.Rect]:
        if not self.body or not self.alive:
            return None
        
        self.update_direction()
        
        head = self.get_head()
        dx, dy = self.direction.value
        
        move_multiplier = 1.0
        if water_physics:
            grid_x = head.x // self.block_size
            grid_y = head.y // self.block_size
            self.movement_resistance = water_physics.get_movement_resistance(grid_x, grid_y)
            
            tile_type = water_physics.get_tile_type(grid_x, grid_y)
            self.current_tile = tile_type
            self.in_water = tile_type in [WaterTileType.SHALLOW_WATER, WaterTileType.DEEP_WATER]
            self.on_ice = tile_type == WaterTileType.SLIPPERY
            
            if self.on_ice and not self.inertia_direction:
                self.inertia_direction = self.direction
                self.inertia_remaining = self.max_inertia
            elif not self.on_ice:
                self.inertia_direction = None
                self.inertia_remaining = 0
        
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
        
        if water_physics and self.in_water:
            water_physics.create_ripple(
                new_head.x / self.block_size,
                new_head.y / self.block_size,
                0.5
            )
        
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
        self.movement_resistance = 1.0
        self.in_water = False
        self.on_ice = False
        self.inertia_direction = None
        self.inertia_remaining = 0
        self.just_teleported = False
        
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


class CityPulseFood:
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
                water_physics: WaterPhysics = None,
                rail_stations: List[TransportStation] = None,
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
                
                if water_physics:
                    grid_x = x // self.block_size
                    grid_y = y // self.block_size
                    tile_type = water_physics.get_tile_type(grid_x, grid_y)
                    if tile_type == WaterTileType.DEEP_WATER:
                        collision = True
                
                if rail_stations:
                    grid_x = x // self.block_size
                    grid_y = y // self.block_size
                    for station in rail_stations:
                        if station.grid_x == grid_x and station.grid_y == grid_y:
                            collision = True
                            break
                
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


class CityPulseUIManager:
    def __init__(self, display: pygame.Surface, colors: CityPulseColors,
                 settings: CityPulseSettings):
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
        return (50, 50, 50)
    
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
    
    def draw_water_tiles(self, water_physics: WaterPhysics):
        if not water_physics:
            return
        
        for (grid_x, grid_y), tile in water_physics.tiles.items():
            if tile.tile_type == WaterTileType.DRY:
                continue
            
            x = grid_x * self.settings.block_size
            y = grid_y * self.settings.block_size
            rect = pygame.Rect(x, y, self.settings.block_size, self.settings.block_size)
            
            if tile.tile_type == WaterTileType.SLIPPERY:
                ice_alpha = int(80 + tile.frozen_ratio * 175)
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((173, 216, 230, ice_alpha))
                self.display.blit(s, rect.topleft)
                pygame.draw.rect(self.display, (100, 150, 200), rect, 1)
            
            elif tile.tile_type == WaterTileType.SHALLOW_WATER:
                wave_offset = math.sin(tile.wave_phase) * 2
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((64, 164, 223, 120))
                self.display.blit(s, (rect.x, rect.y + wave_offset))
                pygame.draw.rect(self.display, (32, 128, 192), rect, 1)
            
            elif tile.tile_type == WaterTileType.DEEP_WATER:
                wave_offset = math.sin(tile.wave_phase) * 3
                s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                s.fill((0, 64, 128, 180))
                self.display.blit(s, (rect.x, rect.y + wave_offset))
                pygame.draw.rect(self.display, (0, 32, 64), rect, 1)
            
            elif tile.tile_type == WaterTileType.GREEN_PLANT:
                pygame.draw.rect(self.display, self.colors.pine_green, rect)
                
                if tile.plant_type == "柳树":
                    color = self.colors.willow_green
                elif tile.plant_type == "迎春花":
                    color = self.colors.jasmine
                elif tile.plant_type == "君子兰":
                    color = self.colors.clivia
                else:
                    color = self.colors.pine_green
                
                pygame.draw.rect(self.display, color, 
                                (rect.x + 4, rect.y + 4, rect.width - 8, rect.height - 8))
        
        for ripple in water_physics.ripples:
            grid_to_pixel = self.settings.block_size
            center_x = int(ripple.center_x * grid_to_pixel + grid_to_pixel // 2)
            center_y = int(ripple.center_y * grid_to_pixel + grid_to_pixel // 2)
            
            progress = ripple.radius / ripple.max_radius
            alpha = int(ripple.color[3] * (1 - progress))
            
            s = pygame.Surface((self.settings.display_width, self.settings.display_height), pygame.SRCALPHA)
            pygame.draw.circle(s, (ripple.color[0], ripple.color[1], ripple.color[2], alpha),
                              (center_x, center_y), int(ripple.radius), 2)
            self.display.blit(s, (0, 0))
    
    def draw_rail_stations(self, rail_sync: RailTeleportSync, 
                           v2x_interface: SimulatedV2XInterface = None):
        if not rail_sync:
            return
        
        for entry, exit_, is_active in [
            (t[0], t[1], rail_sync.active_teleports.get(f"{t[0].station_id}_{t[1].station_id}", False))
            for t in rail_sync.teleport_pairs
        ]:
            entry_rect = pygame.Rect(
                entry.grid_x * self.settings.block_size,
                entry.grid_y * self.settings.block_size,
                self.settings.block_size,
                self.settings.block_size
            )
            
            color = self.colors.rail_active if is_active else self.colors.rail_inactive
            pygame.draw.rect(self.display, color, entry_rect)
            pygame.draw.rect(self.display, self.colors.black, entry_rect, 2)
            
            name_text = self.fonts['tiny'].render(entry.name[:4], True, self.colors.white)
            self.display.blit(name_text, (entry_rect.x - 5, entry_rect.y - 15))
            
            exit_rect = pygame.Rect(
                exit_.grid_x * self.settings.block_size,
                exit_.grid_y * self.settings.block_size,
                self.settings.block_size,
                self.settings.block_size
            )
            pygame.draw.rect(self.display, (100, 200, 255), exit_rect)
            pygame.draw.rect(self.display, self.colors.black, exit_rect, 2)
        
        if v2x_interface:
            data = v2x_interface.get_realtime_data()
            if data:
                for vehicle in data.vehicles:
                    if vehicle.grid_x > 0 and vehicle.grid_y > 0:
                        vehicle_rect = pygame.Rect(
                            vehicle.grid_x * self.settings.block_size,
                            vehicle.grid_y * self.settings.block_size,
                            self.settings.block_size,
                            self.settings.block_size
                        )
                        pygame.draw.rect(self.display, self.colors.tram_color, vehicle_rect)
                        pygame.draw.rect(self.display, self.colors.white, vehicle_rect, 2)
    
    def draw_greenery_items(self, greenery_system: GreenerySystem):
        if not greenery_system:
            return
        
        for item in greenery_system.get_collectable_items():
            item_rect = pygame.Rect(
                item.grid_x * self.settings.block_size,
                item.grid_y * self.settings.block_size,
                self.settings.block_size,
                self.settings.block_size
            )
            pygame.draw.rect(self.display, item.get_color(), item_rect)
            pygame.draw.rect(self.display, self.colors.white, item_rect, 2)
            
            pygame.draw.circle(self.display, self.colors.white,
                              (item_rect.centerx, item_rect.centery), 4)
    
    def draw_snake(self, snake: CityPulseSnake):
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
                
                if snake.on_ice and snake.inertia_remaining > 0:
                    self._draw_ice_trail(rect, snake.direction, snake.inertia_remaining)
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
    
    def _draw_ice_trail(self, rect: pygame.Rect, direction: Direction, steps_remaining: int):
        dx, dy = direction.value
        trail_length = min(steps_remaining, 3)
        
        for i in range(1, trail_length + 1):
            alpha = max(0, 80 - i * 20)
            trail_rect = pygame.Rect(
                rect.x - dx * i * self.settings.block_size // 2,
                rect.y - dy * i * self.settings.block_size // 2,
                rect.width,
                rect.height
            )
            
            s = pygame.Surface((trail_rect.width, trail_rect.height), pygame.SRCALPHA)
            s.fill((200, 230, 255, alpha))
            self.display.blit(s, trail_rect.topleft)
    
    def draw_food(self, food: CityPulseFood):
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
    
    def draw_scores(self, snakes: List[CityPulseSnake], 
                    urban_pulse: ChangchunUrbanPulse = None,
                    greenery_inventory: List[str] = None):
        y_offset = 10
        for snake in snakes:
            if snake.alive:
                status = " (AI)" if snake.is_ai else ""
                tile_info = ""
                if snake.in_water:
                    tile_info = " 🌊"
                elif snake.on_ice:
                    tile_info = " ❄️"
                
                score_text = self.fonts['score'].render(
                    f"{snake.name}{status}: {snake.score}{tile_info}", True, snake.color
                )
                self.display.blit(score_text, [10, y_offset])
                y_offset += 30
        
        if urban_pulse:
            status_y = 10
            
            if urban_pulse.water_physics and urban_pulse.melting_system:
                stage_info = urban_pulse.get_melting_stage()
                if stage_info:
                    stage_name, progress = stage_info
                    stage_text = self.fonts['small'].render(
                        f"融雪阶段: {stage_name}", True, self.colors.cyan
                    )
                    self.display.blit(stage_text, 
                                     [self.settings.display_width - 200, status_y])
                    status_y += 20
                    
                    progress_bar = pygame.Rect(
                        self.settings.display_width - 200, status_y,
                        150, 10
                    )
                    pygame.draw.rect(self.display, self.colors.gray, progress_bar)
                    progress_fill = pygame.Rect(
                        self.settings.display_width - 200, status_y,
                        int(150 * progress), 10
                    )
                    pygame.draw.rect(self.display, self.colors.light_blue, progress_fill)
                    status_y += 25
            
            if urban_pulse.connected:
                v2x_text = self.fonts['small'].render(
                    "📡 V2X已连接", True, self.colors.green
                )
                self.display.blit(v2x_text, [self.settings.display_width - 200, status_y])
                status_y += 20
        
        if greenery_inventory:
            inv_text = self.fonts['small'].render(
                f"植物背包: {len(greenery_inventory)}/5", True, self.colors.willow_green
            )
            self.display.blit(inv_text, [10, y_offset])
            
            for i, plant in enumerate(greenery_inventory):
                plant_rect = pygame.Rect(10 + i * 30, y_offset + 25, 25, 25)
                plant_colors = {
                    "松树": self.colors.pine_green,
                    "柳树": self.colors.willow_green,
                    "迎春花": self.colors.jasmine,
                    "君子兰": self.colors.clivia,
                    "红松": self.colors.pine_green,
                }
                pygame.draw.rect(self.display, plant_colors.get(plant, self.colors.green), plant_rect)
                pygame.draw.rect(self.display, self.colors.white, plant_rect, 1)
    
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
            "长春智能网联汽车 + V2X车联网 + 春季消融主题", True, self.colors.yellow
        )
        subtitle_rect = subtitle.get_rect(
            center=(self.settings.display_width/2, 130)
        )
        self.display.blit(subtitle, subtitle_rect)
        
        menu_items = [
            ("1. V2X同步模式", "轻轨传送与真实车辆进站同步", self.colors.orange),
            ("2. 春季消融模式", "冰雪→湿滑→水路 动态演变", self.colors.light_blue),
            ("3. 城市脉搏模式", "完整体验所有功能", self.colors.green),
            ("4. 演示模式", "观看AI在城市脉搏中的表现", self.colors.purple),
            ("Q. 退出游戏", "", self.colors.white)
        ]
        
        y_offset = 180
        for item, desc, color in menu_items:
            item_text = self.fonts['message'].render(item, True, color)
            self.display.blit(item_text, [self.settings.display_width/2 - 220, y_offset])
            
            if desc:
                desc_text = self.fonts['small'].render(desc, True, self.colors.gray)
                self.display.blit(desc_text, [self.settings.display_width/2 - 220, y_offset + 28])
                y_offset += 55
            else:
                y_offset += 40
        
        feature_info = [
            "🚊 V2X车联网特性:",
            "   - 轻轨GPS数据同步",
            "   - 车辆进站时激活传送",
            "   - 实时轻轨位置显示",
            "",
            "🌊 水痕动力学:",
            "   - 冰雪→湿滑→水路 多阶段",
            "   - 流体力学波纹效果",
            "   - 水面阻力计算",
            "",
            "🌳 春城绿植:",
            "   - 收集植物道具",
            "   - 种植虚拟绿化带",
            "   - 5种长春特色植物"
        ]
        
        y_offset = 400
        for info in feature_info:
            info_text = self.fonts['small'].render(info, True, self.colors.white)
            self.display.blit(info_text, [self.settings.display_width/2 - 220, y_offset])
            y_offset += 18
    
    def draw_pause_overlay(self):
        self._draw_message("游戏暂停 - 按空格键继续", self.colors.yellow, y_offset=0)
        self._draw_message("按Q返回菜单", self.colors.gray, y_offset=40)
    
    def draw_game_over(self, winner: Optional[CityPulseSnake]):
        self.draw_background()
        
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


class CityPulseGame:
    def __init__(self):
        pygame.init()
        
        self.colors = CityPulseColors()
        self.settings = CityPulseSettings()
        
        self.display = pygame.display.set_mode(
            (self.settings.display_width, self.settings.display_height)
        )
        pygame.display.set_caption('🐍 城市脉搏贪吃蛇 - 长春V2X版')
        
        self.clock = pygame.time.Clock()
        
        self.snakes: List[CityPulseSnake] = []
        self.foods: List[CityPulseFood] = []
        
        self.urban_pulse = ChangchunUrbanPulse()
        
        self.ui_manager = CityPulseUIManager(self.display, self.colors, self.settings)
        
        self.running = True
        self.current_state = GameState.MENU
        self.current_mode = GameMode.CITY_PULSE
        
        self.last_update_time = time.time()
        self.game_start_time = 0.0
        
        self._setup_game_objects()
    
    def _setup_game_objects(self):
        self.snakes.clear()
        self.foods.clear()
    
    def _initialize_urban_pulse(self, mode: GameMode):
        ice_zones = [
            (5, 5, 12, 10),
            (40, 8, 10, 12),
            (15, 25, 15, 8),
            (45, 30, 8, 10),
        ]
        
        grid_width = self.settings.display_width // self.settings.block_size
        grid_height = self.settings.display_height // self.settings.block_size
        
        self.urban_pulse.initialize_maps(
            grid_width, grid_height, self.settings.block_size,
            ice_zones
        )
        
        if self.settings.enable_v2x_sync:
            self.urban_pulse.connect()
        
        if self.settings.enable_melting and mode in [GameMode.SPRING_MELTING, GameMode.CITY_PULSE]:
            self.urban_pulse.start_spring_melting()
    
    def _spawn_player(self, player_id: int, x: int, y: int, name: str = "玩家",
                      color: tuple = None, is_ai: bool = False):
        if color is None:
            color = self.colors.green if not is_ai else self.colors.orange
        
        snake = CityPulseSnake(
            block_size=self.settings.block_size,
            start_x=x,
            start_y=y,
            initial_length=self.settings.initial_snake_length,
            color=color,
            is_ai=is_ai,
            player_id=player_id,
            name=name
        )
        
        self.snakes.append(snake)
        return snake
    
    def _spawn_food(self, count: int = 12):
        all_body_rects = []
        for snake in self.snakes:
            all_body_rects.extend(snake.get_body_rects())
        
        rail_stations = []
        if self.urban_pulse.rail_sync:
            for entry, exit_ in self.urban_pulse.rail_sync.teleport_pairs:
                rail_stations.append(entry)
                rail_stations.append(exit_)
        
        food_types = ["default"]
        if self.current_mode in [GameMode.SPRING_MELTING, GameMode.CITY_PULSE]:
            food_types = ["snowcake", "guobaorou"]
        
        for _ in range(count):
            food = CityPulseFood(
                block_size=self.settings.block_size,
                display_width=self.settings.display_width,
                display_height=self.settings.display_height,
                margin=self.settings.block_size
            )
            food.respawn(
                all_body_rects,
                self.urban_pulse.water_physics,
                rail_stations,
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
                    if self.current_mode in [GameMode.SPRING_MELTING, GameMode.CITY_PULSE]:
                        food_types = ["snowcake", "guobaorou"]
                    
                    rail_stations = []
                    if self.urban_pulse.rail_sync:
                        for entry, exit_ in self.urban_pulse.rail_sync.teleport_pairs:
                            rail_stations.append(entry)
                            rail_stations.append(exit_)
                    
                    new_food = CityPulseFood(
                        block_size=self.settings.block_size,
                        display_width=self.settings.display_width,
                        display_height=self.settings.display_height,
                        margin=self.settings.block_size
                    )
                    new_food.respawn(
                        new_body_rects,
                        self.urban_pulse.water_physics,
                        rail_stations,
                        food_types
                    )
                    self.foods.append(new_food)
                    break
            
            if self.urban_pulse.water_physics and self.urban_pulse.greenery_system:
                grid_x = head.x // self.settings.block_size
                grid_y = head.y // self.settings.block_size
                
                collected = self.urban_pulse.greenery_system.collect_item(grid_x, grid_y)
                if collected:
                    snake.score += self.settings.score_per_plant
            
            if self.settings.enable_v2x_sync and self.urban_pulse.rail_sync:
                grid_x = head.x // self.settings.block_size
                grid_y = head.y // self.settings.block_size
                
                teleport_info = self.urban_pulse.rail_sync.get_teleport_for_position(
                    grid_x, grid_y
                )
                
                if teleport_info and not snake.just_teleported:
                    entry, exit_, is_active = teleport_info
                    
                    if is_active:
                        head.x = exit_.grid_x * self.settings.block_size
                        head.y = exit_.grid_y * self.settings.block_size
                        snake.just_teleported = True
                        snake.score += 25
                    else:
                        snake.just_teleported = False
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
    
    def _check_game_end(self) -> bool:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) <= 1:
            return True
        
        return False
    
    def _get_winner(self) -> Optional[CityPulseSnake]:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) == 1:
            return alive_snakes[0]
        
        return None
    
    def _spawn_greenery_items(self):
        if not self.urban_pulse.greenery_system:
            return
        
        for _ in range(3):
            grid_x = random.randint(
                2, (self.settings.display_width // self.settings.block_size) - 2
            )
            grid_y = random.randint(
                2, (self.settings.display_height // self.settings.block_size) - 2
            )
            
            if self.urban_pulse.water_physics:
                if self.urban_pulse.water_physics.can_plant_here(grid_x, grid_y):
                    self.urban_pulse.greenery_system.spawn_item(grid_x, grid_y)
    
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            if event.type == pygame.KEYDOWN:
                self._handle_key_press(event.key)
    
    def _handle_key_press(self, key):
        if self.current_state == GameState.MENU:
            if key == pygame.K_1:
                self.start_v2x_mode()
            elif key == pygame.K_2:
                self.start_spring_melting_mode()
            elif key == pygame.K_3:
                self.start_city_pulse_mode()
            elif key == pygame.K_4:
                self.start_demo_mode()
            elif key == pygame.K_q:
                self.running = False
        
        elif self.current_state == GameState.PLAYING:
            if key == pygame.K_SPACE:
                self.current_state = GameState.PAUSED
            elif key == pygame.K_q:
                self.current_state = GameState.GAME_OVER
            elif key == pygame.K_p:
                self._try_plant_greenery()
            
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
                if self.current_mode == GameMode.V2X_SYNC:
                    self.start_v2x_mode()
                elif self.current_mode == GameMode.SPRING_MELTING:
                    self.start_spring_melting_mode()
                else:
                    self.start_city_pulse_mode()
            elif key == pygame.K_q:
                self.current_state = GameState.MENU
    
    def _try_plant_greenery(self):
        if not self.urban_pulse.greenery_system:
            return
        
        if not self.urban_pulse.greenery_system.player_inventory:
            return
        
        player_snake = None
        for snake in self.snakes:
            if not snake.is_ai and snake.alive:
                player_snake = snake
                break
        
        if player_snake:
            head = player_snake.get_head()
            if head:
                grid_x = head.x // self.settings.block_size
                grid_y = head.y // self.settings.block_size
                
                if self.urban_pulse.greenery_system.use_item(grid_x, grid_y):
                    player_snake.score += 10
    
    def start_v2x_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.V2X_SYNC
        
        self.settings.enable_v2x_sync = True
        self.settings.enable_water_physics = False
        self.settings.enable_greenery_system = False
        self.settings.enable_melting = False
        
        self._initialize_urban_pulse(self.current_mode)
        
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
        
        self._spawn_food(12)
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_spring_melting_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.SPRING_MELTING
        
        self.settings.enable_v2x_sync = False
        self.settings.enable_water_physics = True
        self.settings.enable_greenery_system = True
        self.settings.enable_melting = True
        
        self._initialize_urban_pulse(self.current_mode)
        
        settings = self.settings
        
        positions = [
            (settings.display_width // 4, settings.display_height // 4),
        ]
        
        self._spawn_player(
            0, positions[0][0], positions[0][1],
            "玩家", self.colors.green, False
        )
        
        self._spawn_food(15)
        self._spawn_greenery_items()
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_city_pulse_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.CITY_PULSE
        
        self.settings.enable_v2x_sync = True
        self.settings.enable_water_physics = True
        self.settings.enable_greenery_system = True
        self.settings.enable_melting = True
        
        self._initialize_urban_pulse(self.current_mode)
        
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
        
        self._spawn_food(18)
        self._spawn_greenery_items()
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def start_demo_mode(self):
        self._setup_game_objects()
        self.current_mode = GameMode.CITY_PULSE
        
        self.settings.enable_v2x_sync = True
        self.settings.enable_water_physics = True
        self.settings.enable_greenery_system = True
        self.settings.enable_melting = True
        
        self._initialize_urban_pulse(self.current_mode)
        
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
        self._spawn_greenery_items()
        
        self.game_start_time = time.time()
        self.current_state = GameState.PLAYING
    
    def update(self):
        if self.current_state != GameState.PLAYING:
            return
        
        current_time = time.time()
        delta_time = current_time - self.last_update_time
        self.last_update_time = current_time
        
        self.urban_pulse.update(delta_time)
        
        for snake in self.snakes:
            if snake.alive:
                snake.move(self.urban_pulse.water_physics)
        
        self._check_collisions()
        
        if self._check_game_end():
            self.current_state = GameState.GAME_OVER
    
    def render(self):
        if self.current_state == GameState.MENU:
            self.ui_manager.draw_menu()
        
        elif self.current_state == GameState.PLAYING or self.current_state == GameState.PAUSED:
            self.ui_manager.draw_game_background()
            self.ui_manager.draw_border()
            
            if self.urban_pulse.water_physics:
                self.ui_manager.draw_water_tiles(self.urban_pulse.water_physics)
            
            if self.urban_pulse.rail_sync:
                self.ui_manager.draw_rail_stations(
                    self.urban_pulse.rail_sync,
                    self.urban_pulse.v2x_interface
                )
            
            if self.urban_pulse.greenery_system:
                self.ui_manager.draw_greenery_items(self.urban_pulse.greenery_system)
            
            for food in self.foods:
                self.ui_manager.draw_food(food)
            
            for snake in self.snakes:
                if snake.alive:
                    self.ui_manager.draw_snake(snake)
            
            inventory = None
            if self.urban_pulse.greenery_system:
                inventory = self.urban_pulse.greenery_system.player_inventory
            
            self.ui_manager.draw_scores(
                self.snakes, self.urban_pulse, inventory
            )
            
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
            self.urban_pulse.disconnect()
            pygame.quit()


def main():
    game = CityPulseGame()
    game.run()


if __name__ == "__main__":
    main()
