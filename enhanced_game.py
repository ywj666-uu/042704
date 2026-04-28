import pygame
import random
import time
import os
import json
from enum import Enum
from typing import List, Dict, Tuple, Optional, Set
from collections import deque
from dataclasses import dataclass, field

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from advanced_ai import (
    AdvancedAIController, PathFinder, AIStrategy, 
    ChangchunMap, IcePhysics, Direction
)
from game_core import Config


class GameMode(Enum):
    CLASSIC = "classic"
    AI_VS_PLAYER = "ai_vs_player"
    CHANGCHUN_SPECIAL = "changchun_special"


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    EXITING = "exiting"


@dataclass
class EnhancedColors:
    white: tuple = (255, 255, 255)
    black: tuple = (0, 0, 0)
    red: tuple = (255, 0, 0)
    green: tuple = (0, 255, 0)
    blue: tuple = (0, 0, 255)
    yellow: tuple = (255, 255, 0)
    dark_green: tuple = (0, 155, 0)
    gray: tuple = (50, 50, 50)
    light_green: tuple = (0, 200, 0)
    background: tuple = (0, 0, 0)
    snake_head: tuple = (0, 255, 0)
    snake_body: tuple = (0, 200, 0)
    snake_border: tuple = (0, 155, 0)
    food: tuple = (255, 0, 0)
    food_border: tuple = (255, 255, 0)
    text: tuple = (255, 255, 255)
    highlight: tuple = (255, 255, 0)
    success: tuple = (0, 255, 0)
    error: tuple = (255, 0, 0)
    border: tuple = (255, 255, 255)
    
    ice_zone: tuple = (150, 200, 255)
    ice_zone_alpha: tuple = (150, 200, 255, 80)
    rail_entry: tuple = (255, 200, 0)
    rail_exit: tuple = (0, 200, 255)
    ai_snake: tuple = (255, 100, 0)
    ai_snake_body: tuple = (200, 80, 0)
    
    night_background: tuple = (10, 10, 30)
    night_border: tuple = (100, 100, 150)


@dataclass
class EnhancedSettings:
    display_width: int = 1000
    display_height: int = 700
    block_size: int = 20
    initial_speed: float = 12.0
    min_speed: float = 5.0
    max_speed: float = 30.0
    score_per_food: int = 10
    initial_snake_length: int = 3
    render_fps: int = 60
    ai_difficulty: float = 0.9
    max_players: int = 4
    inertia_strength: int = 3
    enable_ice_physics: bool = True
    enable_rail_teleport: bool = True


class EnhancedSnake:
    def __init__(self, block_size: int, start_x: int, start_y: int,
                 initial_length: int = 3, color: tuple = (0, 255, 0),
                 is_ai: bool = False, player_id: int = 0,
                 name: str = "Player"):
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
        
        self.on_ice = False
        self.ice_physics = None
        
        for i in range(initial_length):
            self.body.append(pygame.Rect(
                start_x - i * block_size,
                start_y,
                block_size,
                block_size
            ))
    
    def set_ice_physics(self, ice_physics: IcePhysics):
        self.ice_physics = ice_physics
    
    def get_head(self) -> pygame.Rect:
        return self.body[-1] if self.body else None
    
    def add_direction_input(self, new_direction: Direction):
        if not self.direction.is_opposite(new_direction) and new_direction != self.direction:
            if len(self.input_queue) == 0 or new_direction != self.input_queue[-1]:
                self.input_queue.append(new_direction)
    
    def update_direction(self):
        if self.input_queue:
            new_dir = self.input_queue.popleft()
            
            if self.ice_physics and self.on_ice:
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
        self.on_ice = False
        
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


class EnhancedFood:
    def __init__(self, block_size: int, display_width: int, display_height: int,
                 margin: int, food_type: str = "default"):
        self.block_size = block_size
        self.display_width = display_width
        self.display_height = display_height
        self.margin = margin
        self.food_type = food_type
        self.rect = pygame.Rect(0, 0, block_size, block_size)
    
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
                    if changchun_map.is_ice_tile(grid_x, grid_y):
                        pass
                    rail_positions = changchun_map.get_all_rail_positions()
                    if (grid_x, grid_y) in rail_positions:
                        collision = True
                
                if not collision:
                    valid_positions.append((x, y))
        
        if valid_positions:
            x, y = random.choice(valid_positions)
            self.rect.x = x
            self.rect.y = y
            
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


class GameTimer:
    def __init__(self, initial_tick_rate: float):
        self.tick_rate = initial_tick_rate
        self.accumulated_time = 0.0
        self.last_time = pygame.time.get_ticks()
        self.is_paused = False
        self.pause_start_time = 0
        self.total_paused_time = 0
    
    def set_tick_rate(self, rate: float):
        self.tick_rate = max(1.0, rate)
    
    def get_tick_interval(self) -> float:
        return 1000.0 / self.tick_rate if self.tick_rate > 0 else float('inf')
    
    def pause(self):
        if not self.is_paused:
            self.is_paused = True
            self.pause_start_time = pygame.time.get_ticks()
    
    def resume(self):
        if self.is_paused:
            self.is_paused = False
            paused_duration = pygame.time.get_ticks() - self.pause_start_time
            self.total_paused_time += paused_duration
    
    def reset(self):
        self.accumulated_time = 0.0
        self.last_time = pygame.time.get_ticks()
        self.total_paused_time = 0
        self.is_paused = False
    
    def should_update(self) -> bool:
        if self.is_paused:
            return False
        
        current_time = pygame.time.get_ticks()
        delta_time = current_time - self.last_time
        self.last_time = current_time
        
        self.accumulated_time += delta_time
        
        tick_interval = self.get_tick_interval()
        if self.accumulated_time >= tick_interval:
            self.accumulated_time -= tick_interval
            return True
        
        return False


class EnhancedUIManager:
    def __init__(self, display: pygame.Surface, colors: EnhancedColors, settings: EnhancedSettings):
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
            self.fonts['small'] = pygame.font.SysFont("bahnschrift", 18)
        except:
            self.fonts['message'] = pygame.font.Font(None, 25)
            self.fonts['score'] = pygame.font.Font(None, 35)
            self.fonts['large'] = pygame.font.Font(None, 48)
            self.fonts['small'] = pygame.font.Font(None, 18)
    
    def update_day_night(self):
        self.day_night_cycle.update()
    
    def get_background_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.colors.night_background
        return self.colors.gray
    
    def get_border_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.colors.night_border
        return self.colors.border
    
    def draw_background(self):
        self.display.fill(self.colors.background)
    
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
    
    def draw_snake(self, snake: EnhancedSnake):
        body_rects = snake.get_body_rects()
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                pygame.draw.rect(self.display, snake.color, rect)
                pygame.draw.rect(self.display, self.colors.snake_border, rect, 2)
                
                eye_positions = self._get_eye_positions(rect, snake.direction)
                for eye in eye_positions:
                    pygame.draw.circle(self.display, self.colors.black, eye, 3)
            else:
                pygame.draw.rect(self.display, snake.color, rect)
                pygame.draw.rect(self.display, self.colors.snake_border, rect, 1)
    
    def _get_eye_positions(self, rect: pygame.Rect, direction: Direction) -> List[Tuple[int, int]]:
        cx, cy = rect.centerx, rect.centery
        offset = 5
        
        if direction == Direction.UP:
            return [(cx - offset, cy - 3), (cx + offset, cy - 3)]
        elif direction == Direction.DOWN:
            return [(cx - offset, cy + 3), (cx + offset, cy + 3)]
        elif direction == Direction.LEFT:
            return [(cx - 3, cy - offset), (cx - 3, cy + offset)]
        else:
            return [(cx + 3, cy - offset), (cx + 3, cy + offset)]
    
    def draw_food(self, food: EnhancedFood, theme: str = "classic"):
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
                pygame.draw.rect(self.display, self.colors.food_border, food.rect, 2)
        else:
            pygame.draw.rect(self.display, self.colors.food, food.rect)
            pygame.draw.rect(self.display, self.colors.food_border, food.rect, 2)
    
    def draw_scores(self, snakes: List[EnhancedSnake], current_mode: GameMode):
        y_offset = 10
        for snake in snakes:
            if snake.alive:
                status = " (AI)" if snake.is_ai else ""
                score_text = self.fonts['score'].render(
                    f"{snake.name}{status}: {snake.score}", True, snake.color
                )
                self.display.blit(score_text, [10, y_offset])
                y_offset += 30
        
        mode_text = f"模式: {current_mode.value}"
        if current_mode == GameMode.CHANGCHUN_SPECIAL:
            mode_text += " (长春特色)"
        
        mode_label = self.fonts['small'].render(
            mode_text, True, self.colors.text
        )
        self.display.blit(mode_label, [self.settings.display_width - 200, 10])
        
        if self.day_night_cycle.is_night_time():
            night_label = self.fonts['small'].render(
                "夜模式", True, self.colors.highlight
            )
            self.display.blit(night_label, [self.settings.display_width - 200, 35])
    
    def draw_menu(self):
        self.draw_background()
        
        title_text = self.fonts['large'].render(
            "贪吃蛇大作战", True, self.colors.success
        )
        title_rect = title_text.get_rect(
            center=(self.settings.display_width/2, 100)
        )
        self.display.blit(title_text, title_rect)
        
        subtitle = self.fonts['message'].render(
            "长春特色增强版", True, self.colors.highlight
        )
        subtitle_rect = subtitle.get_rect(
            center=(self.settings.display_width/2, 150)
        )
        self.display.blit(subtitle, subtitle_rect)
        
        menu_items = [
            ("1. 经典模式", "单人游玩", self.colors.text),
            ("2. AI对抗模式", "与强化学习AI对战", self.colors.text),
            ("3. 长春特色模式", "冰雪地图+轻轨传送", self.colors.highlight),
            ("4. AI策略演示", "查看AI决策模式", self.colors.text),
            ("Q. 退出游戏", "", self.colors.text)
        ]
        
        y_offset = 200
        for item, desc, color in menu_items:
            item_text = self.fonts['message'].render(item, True, color)
            self.display.blit(item_text, [self.settings.display_width/2 - 150, y_offset])
            
            if desc:
                desc_text = self.fonts['small'].render(desc, True, self.colors.gray)
                self.display.blit(desc_text, [self.settings.display_width/2 - 150, y_offset + 25])
                y_offset += 50
            else:
                y_offset += 35
        
        ai_info = [
            "AI策略说明:",
            "  - CHASE: 直接追击",
            "  - INTERCEPT: 预判拦截",
            "  - AMBUSH: 埋伏等待",
            "  - CIRCLE_TRAP: 包围堵截"
        ]
        
        y_offset = 400
        for info in ai_info:
            info_text = self.fonts['small'].render(info, True, self.colors.text)
            self.display.blit(info_text, [self.settings.display_width/2 - 200, y_offset])
            y_offset += 25
    
    def draw_pause_overlay(self):
        self._draw_message("游戏暂停", self.colors.highlight)
    
    def draw_game_over(self, winner: Optional[EnhancedSnake], mode: GameMode):
        self.draw_background()
        
        if winner:
            message = f"游戏结束! {winner.name} 获胜!"
            color = self.colors.success
        else:
            message = "游戏结束! 平局!"
            color = self.colors.error
        
        self._draw_message(message, color, y_offset=-50)
        
        if mode == GameMode.CHANGCHUN_SPECIAL:
            self._draw_message("长春特色模式", self.colors.highlight, y_offset=0)
        
        self._draw_message(
            "按空格键重新开始或Q返回菜单", 
            self.colors.text, y_offset=50
        )
    
    def _draw_message(self, msg: str, color: tuple, y_offset: int = 0):
        mesg = self.fonts['message'].render(msg, True, color)
        mesg_rect = mesg.get_rect(
            center=(self.settings.display_width/2, 
                    self.settings.display_height/2 + y_offset)
        )
        self.display.blit(mesg, mesg_rect)


class EnhancedGame:
    def __init__(self):
        pygame.init()
        
        self.colors = EnhancedColors()
        self.settings = EnhancedSettings()
        
        self.display = pygame.display.set_mode(
            (self.settings.display_width, self.settings.display_height)
        )
        pygame.display.set_caption('贪吃蛇大作战 - 长春增强版')
        
        self.clock = pygame.time.Clock()
        
        self.snakes: List[EnhancedSnake] = []
        self.foods: List[EnhancedFood] = []
        self.ai_controllers: Dict[int, AdvancedAIController] = {}
        
        self.timer = GameTimer(self.settings.initial_speed)
        self.ui_manager = EnhancedUIManager(self.display, self.colors, self.settings)
        
        self.path_finder = PathFinder(
            self.settings.display_width,
            self.settings.display_height,
            self.settings.block_size
        )
        
        self.changchun_map: Optional[ChangchunMap] = None
        self.ice_physics: Dict[int, IcePhysics] = {}
        
        self.running = True
        self.current_state = GameState.MENU
        self.current_mode = GameMode.CLASSIC
        self.theme = "classic"
        
        self._setup_game_objects()
    
    def _setup_game_objects(self):
        self.snakes.clear()
        self.foods.clear()
        self.ai_controllers.clear()
        self.ice_physics.clear()
    
    def _create_changchun_map(self):
        self.changchun_map = ChangchunMap(
            self.settings.display_width,
            self.settings.display_height,
            self.settings.block_size
        )
    
    def _spawn_player(self, player_id: int, x: int, y: int, name: str = "Player",
                      color: tuple = None, is_ai: bool = False,
                      difficulty: float = 0.9):
        if color is None:
            color = self.colors.green if not is_ai else self.colors.ai_snake
        
        snake = EnhancedSnake(
            block_size=self.settings.block_size,
            start_x=x,
            start_y=y,
            initial_length=self.settings.initial_snake_length,
            color=color,
            is_ai=is_ai,
            player_id=player_id,
            name=name
        )
        
        if self.settings.enable_ice_physics and self.changchun_map:
            ice_physics = IcePhysics(self.changchun_map)
            snake.set_ice_physics(ice_physics)
            self.ice_physics[player_id] = ice_physics
        
        self.snakes.append(snake)
        
        if is_ai:
            ai_controller = AdvancedAIController(
                difficulty=difficulty,
                path_finder=self.path_finder
            )
            self.ai_controllers[player_id] = ai_controller
        
        return snake
    
    def _spawn_food(self, count: int = 8):
        all_body_rects = []
        for snake in self.snakes:
            all_body_rects.extend(snake.get_body_rects())
        
        food_types = ["default"]
        if self.theme == "changchun":
            food_types = ["snowcake", "guobaorou"]
        
        for _ in range(count):
            food = EnhancedFood(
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
                    
                    new_food = EnhancedFood(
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
                if teleport_pos:
                    head.x = teleport_pos[0]
                    head.y = teleport_pos[1]
            
            if self.changchun_map and self.settings.enable_ice_physics:
                grid_x = head.x // self.settings.block_size
                grid_y = head.y // self.settings.block_size
                
                if self.changchun_map.is_ice_tile(grid_x, grid_y):
                    if not snake.on_ice:
                        snake.on_ice = True
                        if snake.ice_physics:
                            snake.ice_physics.on_enter_ice(snake.direction)
                else:
                    snake.on_ice = False
    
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
                self.foods
            )
            
            if new_dir and not snake.direction.is_opposite(new_dir):
                snake.add_direction_input(new_dir)
    
    def _check_game_end(self) -> bool:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) <= 1:
            return True
        
        return False
    
    def _get_winner(self) -> Optional[EnhancedSnake]:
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
                self.start_classic_mode()
            elif key == pygame.K_2:
                self.start_ai_mode()
            elif key == pygame.K_3:
                self.start_changchun_mode()
            elif key == pygame.K_4:
                self.start_ai_demo()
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
        
        self._spawn_player(0, center_x, center_y, "玩家", self.colors.green, False)
        
        self._spawn_food(10)
        
        self.timer.reset()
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
        
        self._spawn_player(0, player_x, player_y, "玩家", self.colors.green, False)
        self._spawn_player(1, ai_x, ai_y, "猎人", self.colors.ai_snake, True, 
                          self.settings.ai_difficulty)
        
        self._spawn_food(15)
        
        self.timer.reset()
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
        
        colors = [self.colors.green, self.colors.ai_snake]
        names = ["玩家", "AI猎人"]
        is_ai_list = [False, True]
        
        for i in range(2):
            self._spawn_player(
                i, positions[i][0], positions[i][1],
                names[i], colors[i], is_ai_list[i],
                self.settings.ai_difficulty
            )
        
        self._spawn_food(12)
        
        self.timer.reset()
        self.current_state = GameState.PLAYING
    
    def start_ai_demo(self):
        self.start_ai_mode()
    
    def update(self):
        if self.current_state != GameState.PLAYING:
            return
        
        self.ui_manager.update_day_night()
        
        if self.timer.should_update():
            self._update_ai()
            
            for snake in self.snakes:
                if snake.alive:
                    snake.move()
            
            self._check_collisions()
            
            if self._check_game_end():
                self.current_state = GameState.GAME_OVER
    
    def render(self):
        if self.current_state == GameState.MENU:
            self.ui_manager.draw_menu()
        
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
            
            self.ui_manager.draw_scores(self.snakes, self.current_mode)
            
            if self.current_state == GameState.PAUSED:
                self.ui_manager.draw_pause_overlay()
        
        elif self.current_state == GameState.GAME_OVER:
            winner = self._get_winner()
            self.ui_manager.draw_game_over(winner, self.current_mode)
        
        pygame.display.update()
    
    def run(self):
        while self.running:
            self.handle_events()
            self.update()
            self.render()
            self.clock.tick(self.settings.render_fps)
        
        pygame.quit()


def main():
    game = EnhancedGame()
    game.run()


if __name__ == "__main__":
    main()
