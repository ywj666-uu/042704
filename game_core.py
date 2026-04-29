import pygame
import random
import json
import os
import time
from enum import Enum
from collections import deque
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Optional, List, Any, Callable, Tuple


class GameMode(Enum):
    SINGLE_PLAYER = "single_player"
    AI_VS_PLAYER = "ai_vs_player"
    LOCAL_MULTIPLAYER = "local_multiplayer"
    LAN_BATTLE = "lan_battle"


class Theme(Enum):
    CLASSIC = "classic"
    CHANGCHUN = "changchun"


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    EXITING = "exiting"
    WAITING_FOR_PLAYERS = "waiting"


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)

    def is_opposite(self, other: 'Direction') -> bool:
        return (self.value[0] == -other.value[0] and
                self.value[1] == -other.value[1])


@dataclass
class Colors:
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
    
    night_background: tuple = (10, 10, 30)
    night_border: tuple = (100, 100, 150)


@dataclass
class GameSettings:
    display_width: int = 1000
    display_height: int = 700
    block_size: int = 20
    initial_speed: float = 12.0
    min_speed: float = 5.0
    max_speed: float = 30.0
    score_per_food: int = 10
    initial_snake_length: int = 3
    render_fps: int = 60
    ai_difficulty: float = 0.8
    max_players: int = 4


@dataclass
class Paths:
    sounds_dir: str = "sounds"
    high_score_file: str = "high_score.json"
    config_file: str = "config.json"
    assets_dir: str = "assets"


class Config:
    def __init__(self, config_file: Optional[str] = None):
        self.colors = Colors()
        self.settings = GameSettings()
        self.paths = Paths()
        self.current_theme = Theme.CLASSIC
        self.current_mode = GameMode.SINGLE_PLAYER
        
        if config_file and os.path.exists(config_file):
            self._load_from_file(config_file)

    def _load_from_file(self, config_file: str):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if 'colors' in data:
                for key, value in data['colors'].items():
                    if hasattr(self.colors, key):
                        setattr(self.colors, key, tuple(value))
            
            if 'settings' in data:
                for key, value in data['settings'].items():
                    if hasattr(self.settings, key):
                        setattr(self.settings, key, value)
            
            if 'paths' in data:
                for key, value in data['paths'].items():
                    if hasattr(self.paths, key):
                        setattr(self.paths, key, value)
                        
        except Exception as e:
            print(f"Error loading config: {e}")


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


class Snake:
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
                block_size,
                block_size
            ))

    def destroy(self):
        self.body.clear()
        self.input_queue.clear()


class Food:
    def __init__(self, block_size: int, display_width: int, display_height: int,
                 margin: int, food_type: str = "default"):
        self.block_size = block_size
        self.display_width = display_width
        self.display_height = display_height
        self.margin = margin
        self.food_type = food_type
        self.rect = pygame.Rect(0, 0, block_size, block_size)

    def respawn(self, snake_body_rects: List[pygame.Rect], food_types: List[str] = None):
        valid_positions = []
        
        for x in range(self.margin, self.display_width - self.margin, self.block_size):
            for y in range(self.margin, self.display_height - self.margin, self.block_size):
                pos_rect = pygame.Rect(x, y, self.block_size, self.block_size)
                collision = False
                
                for snake_rect in snake_body_rects:
                    if pos_rect.colliderect(snake_rect):
                        collision = True
                        break
                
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


class AIController:
    def __init__(self, difficulty: float = 0.8):
        self.difficulty = difficulty
        self.target_pos = None
        self.last_evaluation_time = 0

    def evaluate_move(self, snake: Snake, target_head: pygame.Rect,
                      all_snakes: List[Snake], display_width: int,
                      display_height: int, block_size: int) -> Direction:
        head = snake.get_head()
        if not head or not target_head:
            return snake.direction
        
        current_time = pygame.time.get_ticks()
        if self.target_pos is None or current_time - self.last_evaluation_time > 500:
            self.target_pos = (target_head.x, target_head.y)
            self.last_evaluation_time = current_time
        
        dx = self.target_pos[0] - head.x
        dy = self.target_pos[1] - head.y
        
        preferred_directions = []
        
        if abs(dx) > abs(dy):
            if dx > 0:
                preferred_directions.append(Direction.RIGHT)
                preferred_directions.append(Direction.UP if dy < 0 else Direction.DOWN)
                preferred_directions.append(Direction.LEFT)
            else:
                preferred_directions.append(Direction.LEFT)
                preferred_directions.append(Direction.UP if dy < 0 else Direction.DOWN)
                preferred_directions.append(Direction.RIGHT)
        else:
            if dy > 0:
                preferred_directions.append(Direction.DOWN)
                preferred_directions.append(Direction.RIGHT if dx > 0 else Direction.LEFT)
                preferred_directions.append(Direction.UP)
            else:
                preferred_directions.append(Direction.UP)
                preferred_directions.append(Direction.RIGHT if dx > 0 else Direction.LEFT)
                preferred_directions.append(Direction.DOWN)
        
        safe_directions = []
        for dir_candidate in preferred_directions:
            if dir_candidate.is_opposite(snake.direction):
                continue
            
            test_head = pygame.Rect(
                head.x + dir_candidate.value[0] * block_size,
                head.y + dir_candidate.value[1] * block_size,
                block_size,
                block_size
            )
            
            if self._is_safe(test_head, all_snakes, display_width, display_height, block_size):
                safe_directions.append(dir_candidate)
        
        if safe_directions:
            if random.random() < self.difficulty:
                return safe_directions[0]
            else:
                return random.choice(safe_directions)
        
        return snake.direction

    def _is_safe(self, head: pygame.Rect, all_snakes: List[Snake],
                 display_width: int, display_height: int, block_size: int) -> bool:
        if head.x < block_size or head.x >= display_width - block_size:
            return False
        if head.y < block_size or head.y >= display_height - block_size:
            return False
        
        for snake in all_snakes:
            for segment in snake.get_body_rects():
                if head.colliderect(segment):
                    return False
        
        return True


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


class SkinRenderer:
    def __init__(self, config: Config):
        self.config = config
        self.theme = config.current_theme
        
        self.tram_texture = None
        self.snowcake_texture = None
        self.guobaorou_texture = None
        self._load_textures()
    
    def _load_textures(self):
        assets_dir = self.config.paths.assets_dir
        try:
            if os.path.exists(assets_dir):
                tram_path = os.path.join(assets_dir, "tram.png")
                snowcake_path = os.path.join(assets_dir, "snowcake.png")
                guobaorou_path = os.path.join(assets_dir, "guobaorou.png")
                
                if os.path.exists(tram_path):
                    self.tram_texture = pygame.image.load(tram_path).convert_alpha()
                if os.path.exists(snowcake_path):
                    self.snowcake_texture = pygame.image.load(snowcake_path).convert_alpha()
                if os.path.exists(guobaorou_path):
                    self.guobaorou_texture = pygame.image.load(guobaorou_path).convert_alpha()
        except Exception as e:
            print(f"Error loading textures: {e}")
    
    def set_theme(self, theme: Theme):
        self.theme = theme
    
    def draw_snake(self, display: pygame.Surface, snake: Snake):
        if self.theme == Theme.CHANGCHUN:
            self._draw_tram_snake(display, snake)
        else:
            self._draw_classic_snake(display, snake)
    
    def _draw_classic_snake(self, display: pygame.Surface, snake: Snake):
        body_rects = snake.get_body_rects()
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                pygame.draw.rect(display, snake.color, rect)
                pygame.draw.rect(display, self.config.colors.snake_border, rect, 2)
            else:
                pygame.draw.rect(display, snake.color, rect)
                pygame.draw.rect(display, self.config.colors.snake_border, rect, 1)
    
    def _draw_tram_snake(self, display: pygame.Surface, snake: Snake):
        body_rects = snake.get_body_rects()
        block_size = self.config.settings.block_size
        
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                pygame.draw.rect(display, (255, 100, 0), rect)
                pygame.draw.circle(display, (0, 0, 0),
                                  (rect.left + 5, rect.bottom - 5), 3)
                pygame.draw.circle(display, (0, 0, 0),
                                  (rect.right - 5, rect.bottom - 5), 3)
                pygame.draw.rect(display, (255, 255, 0),
                                (rect.centerx - 8, rect.top + 3, 16, 8))
            else:
                pygame.draw.rect(display, (200, 80, 0), rect)
                pygame.draw.rect(display, (150, 60, 0), rect, 1)
    
    def draw_food(self, display: pygame.Surface, food: Food):
        if self.theme == Theme.CHANGCHUN:
            self._draw_changchun_food(display, food)
        else:
            self._draw_classic_food(display, food)
    
    def _draw_classic_food(self, display: pygame.Surface, food: Food):
        pygame.draw.rect(display, self.config.colors.food, food.get_rect())
        pygame.draw.rect(display, self.config.colors.food_border, food.get_rect(), 2)
    
    def _draw_changchun_food(self, display: pygame.Surface, food: Food):
        rect = food.get_rect()
        if food.food_type == "snowcake":
            pygame.draw.circle(display, (255, 255, 255),
                              (rect.centerx, rect.centery), rect.width // 2)
            pygame.draw.circle(display, (200, 200, 200),
                              (rect.centerx, rect.centery), rect.width // 2 - 2)
            pygame.draw.circle(display, (150, 150, 150),
                              (rect.centerx, rect.centery), 3)
        else:
            pygame.draw.ellipse(display, (255, 150, 100), rect)
            pygame.draw.rect(display, (255, 200, 150),
                            (rect.left + 2, rect.top + 4, rect.width - 4, 6))


class UIManager:
    def __init__(self, display: pygame.Surface, config: Config):
        self.display = display
        self.config = config
        self.fonts: Dict[str, pygame.font.Font] = {}
        self._initialize_fonts()
        self.day_night_cycle = DayNightCycle()

    def _initialize_fonts(self):
        try:
            self.fonts['message'] = pygame.font.SysFont("bahnschrift", 25)
            self.fonts['score'] = pygame.font.SysFont("comicsansms", 35)
            self.fonts['large'] = pygame.font.SysFont("comicsansms", 48)
        except:
            self.fonts['message'] = pygame.font.Font(None, 25)
            self.fonts['score'] = pygame.font.Font(None, 35)
            self.fonts['large'] = pygame.font.Font(None, 48)

    def update_day_night(self):
        self.day_night_cycle.update()

    def get_background_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.config.colors.night_background
        return self.config.colors.gray

    def get_border_color(self) -> tuple:
        if self.day_night_cycle.is_night_time():
            return self.config.colors.night_border
        return self.config.colors.border

    def draw_background(self):
        self.display.fill(self.config.colors.background)

    def draw_game_background(self):
        self.display.fill(self.get_background_color())

    def draw_border(self):
        block_size = self.config.settings.block_size
        width = self.config.settings.display_width
        height = self.config.settings.display_height
        
        pygame.draw.rect(self.display, self.get_border_color(),
                        [0, 0, width, block_size])
        pygame.draw.rect(self.display, self.get_border_color(),
                        [0, height - block_size, width, block_size])
        pygame.draw.rect(self.display, self.get_border_color(),
                        [0, 0, block_size, height])
        pygame.draw.rect(self.display, self.get_border_color(),
                        [width - block_size, 0, block_size, height])

    def draw_scores(self, snakes: List[Snake]):
        y_offset = 10
        for snake in snakes:
            if snake.alive:
                score_text = self.fonts['score'].render(
                    f"{snake.name}: {snake.score}", True, self.config.colors.highlight
                )
                self.display.blit(score_text, [10, y_offset])
                y_offset += 30
        
        high_score_text = self.fonts['score'].render(
            f"夜模式: {'开启' if self.day_night_cycle.is_night_time() else '关闭'}",
            True, self.config.colors.text
        )
        self.display.blit(high_score_text, [self.display.get_width() - 250, 10])

    def draw_menu(self):
        self.draw_background()
        
        title_text = self.fonts['large'].render("贪吃蛇大作战", True, self.config.colors.success)
        title_rect = title_text.get_rect(center=(self.display.get_width()/2, 150))
        self.display.blit(title_text, title_rect)
        
        menu_items = [
            ("1. 单人模式", "使用方向键控制"),
            ("2. AI对抗模式", "与AI猎人对战"),
            ("3. 局域网对战", "多人竞技"),
            ("4. 设置主题", "切换皮肤"),
            ("Q. 退出游戏", "")
        ]
        
        y_offset = 250
        for item, desc in menu_items:
            item_text = self.fonts['message'].render(item, True, self.config.colors.text)
            self.display.blit(item_text, [self.display.get_width()/2 - 150, y_offset])
            
            if desc:
                desc_text = self.fonts['message'].render(desc, True, self.config.colors.gray)
                self.display.blit(desc_text, [self.display.get_width()/2 - 150, y_offset + 25])
                y_offset += 50
            else:
                y_offset += 35

    def draw_pause_overlay(self):
        self._draw_message("游戏暂停", self.config.colors.highlight)

    def draw_game_over(self, winner: Optional[Snake]):
        self.draw_background()
        
        if winner:
            message = f"游戏结束! {winner.name} 获胜!"
            color = self.config.colors.success
        else:
            message = "游戏结束! 平局!"
            color = self.config.colors.error
        
        self._draw_message(message, color, y_offset=-50)
        self._draw_message("按空格键重新开始或Q退出", self.config.colors.text, y_offset=50)

    def _draw_message(self, msg: str, color: tuple, y_offset: int = 0):
        mesg = self.fonts['message'].render(msg, True, color)
        mesg_rect = mesg.get_rect(
            center=(self.display.get_width()/2, self.display.get_height()/2 + y_offset)
        )
        self.display.blit(mesg, mesg_rect)


class Game:
    def __init__(self, config: Optional[Config] = None):
        pygame.init()
        
        self.config = config if config else Config()
        
        self.display = pygame.display.set_mode(
            (self.config.settings.display_width, self.config.settings.display_height)
        )
        pygame.display.set_caption('贪吃蛇大作战')
        
        self.clock = pygame.time.Clock()
        
        self.snakes: List[Snake] = []
        self.foods: List[Food] = []
        self.ai_controllers: Dict[int, AIController] = {}
        
        self.timer = GameTimer(self.config.settings.initial_speed)
        self.ui_manager = UIManager(self.display, self.config)
        self.skin_renderer = SkinRenderer(self.config)
        
        self.running = True
        self.current_state = GameState.MENU
        self.game_mode = GameMode.SINGLE_PLAYER
        
        self._setup_game_objects()

    def _setup_game_objects(self):
        self.snakes.clear()
        self.foods.clear()
        self.ai_controllers.clear()

    def _spawn_player(self, player_id: int, x: int, y: int, name: str = "Player",
                      color: tuple = (0, 255, 0), is_ai: bool = False):
        snake = Snake(
            block_size=self.config.settings.block_size,
            start_x=x,
            start_y=y,
            initial_length=self.config.settings.initial_snake_length,
            color=color,
            is_ai=is_ai,
            player_id=player_id,
            name=name
        )
        self.snakes.append(snake)
        
        if is_ai:
            self.ai_controllers[player_id] = AIController(self.config.settings.ai_difficulty)
        
        return snake

    def _spawn_food(self, count: int = 5):
        all_body_rects = []
        for snake in self.snakes:
            all_body_rects.extend(snake.get_body_rects())
        
        food_types = ["default"]
        if self.config.current_theme == Theme.CHANGCHUN:
            food_types = ["snowcake", "guobaorou"]
        
        for _ in range(count):
            food = Food(
                block_size=self.config.settings.block_size,
                display_width=self.config.settings.display_width,
                display_height=self.config.settings.display_height,
                margin=self.config.settings.block_size
            )
            food.respawn(all_body_rects, food_types)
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
                    snake.score += self.config.settings.score_per_food
                    snake.grow(1)
                    self.foods.remove(food)
                    
                    new_body_rects = []
                    for s in self.snakes:
                        if s.alive:
                            new_body_rects.extend(s.get_body_rects())
                    
                    new_food = Food(
                        block_size=self.config.settings.block_size,
                        display_width=self.config.settings.display_width,
                        display_height=self.config.settings.display_height,
                        margin=self.config.settings.block_size
                    )
                    food_types = ["default"]
                    if self.config.current_theme == Theme.CHANGCHUN:
                        food_types = ["snowcake", "guobaorou"]
                    new_food.respawn(new_body_rects, food_types)
                    self.foods.append(new_food)
                    break

    def _check_boundary_collision(self, rect: pygame.Rect) -> bool:
        if not rect:
            return False
        
        block_size = self.config.settings.block_size
        width = self.config.settings.display_width
        height = self.config.settings.display_height
        
        return (rect.x < block_size or
                rect.x >= width - block_size or
                rect.y < block_size or
                rect.y >= height - block_size)

    def _update_ai(self):
        for snake in self.snakes:
            if not snake.is_ai or not snake.alive:
                continue
            
            controller = self.ai_controllers.get(snake.player_id)
            if not controller:
                continue
            
            player_snake = None
            for s in self.snakes:
                if not s.is_ai and s.alive:
                    player_snake = s
                    break
            
            if player_snake:
                new_dir = controller.evaluate_move(
                    snake,
                    player_snake.get_head(),
                    self.snakes,
                    self.config.settings.display_width,
                    self.config.settings.display_height,
                    self.config.settings.block_size
                )
                snake.add_direction_input(new_dir)

    def _check_game_end(self) -> bool:
        alive_snakes = [s for s in self.snakes if s.alive]
        
        if len(alive_snakes) <= 1:
            return True
        
        return False

    def _get_winner(self) -> Optional[Snake]:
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
                self.start_single_player()
            elif key == pygame.K_2:
                self.start_ai_mode()
            elif key == pygame.K_3:
                self.start_lan_battle()
            elif key == pygame.K_4:
                self._toggle_theme()
            elif key == pygame.K_q:
                self.running = False
        
        elif self.current_state == GameState.PLAYING:
            if key == pygame.K_SPACE:
                self.current_state = GameState.PAUSED
            elif key == pygame.K_q:
                self.current_state = GameState.GAME_OVER
            
            player_snake = None
            for snake in self.snakes:
                if not snake.is_ai and snake.alive:
                    player_snake = snake
                    break
            
            if player_snake:
                if key in [pygame.K_UP, pygame.K_w]:
                    player_snake.add_direction_input(Direction.UP)
                elif key in [pygame.K_DOWN, pygame.K_s]:
                    player_snake.add_direction_input(Direction.DOWN)
                elif key in [pygame.K_LEFT, pygame.K_a]:
                    player_snake.add_direction_input(Direction.LEFT)
                elif key in [pygame.K_RIGHT, pygame.K_d]:
                    player_snake.add_direction_input(Direction.RIGHT)
        
        elif self.current_state == GameState.PAUSED:
            if key == pygame.K_SPACE:
                self.current_state = GameState.PLAYING
            elif key == pygame.K_q:
                self.current_state = GameState.GAME_OVER
        
        elif self.current_state == GameState.GAME_OVER:
            if key == pygame.K_SPACE:
                if self.game_mode == GameMode.AI_VS_PLAYER:
                    self.start_ai_mode()
                else:
                    self.start_single_player()
            elif key == pygame.K_q:
                self.current_state = GameState.MENU

    def _toggle_theme(self):
        if self.config.current_theme == Theme.CLASSIC:
            self.config.current_theme = Theme.CHANGCHUN
            self.skin_renderer.set_theme(Theme.CHANGCHUN)
        else:
            self.config.current_theme = Theme.CLASSIC
            self.skin_renderer.set_theme(Theme.CLASSIC)

    def start_single_player(self):
        self._setup_game_objects()
        
        center_x = self.config.settings.display_width // 2
        center_y = self.config.settings.display_height // 2
        
        self._spawn_player(0, center_x, center_y, "玩家", (0, 255, 0), False)
        
        self._spawn_food(10)
        
        self.timer.reset()
        self.current_state = GameState.PLAYING

    def start_ai_mode(self):
        self._setup_game_objects()
        
        settings = self.config.settings
        
        player_x = settings.display_width // 3
        player_y = settings.display_height // 2
        
        ai_x = settings.display_width * 2 // 3
        ai_y = settings.display_height // 2
        
        self._spawn_player(0, player_x, player_y, "玩家", (0, 255, 0), False)
        self._spawn_player(1, ai_x, ai_y, "猎人", (255, 0, 0), True)
        
        self._spawn_food(15)
        
        self.game_mode = GameMode.AI_VS_PLAYER
        self.timer.reset()
        self.current_state = GameState.PLAYING

    def start_lan_battle(self):
        self._setup_game_objects()
        
        settings = self.config.settings
        
        positions = [
            (settings.display_width // 4, settings.display_height // 4),
            (settings.display_width * 3 // 4, settings.display_height // 4),
            (settings.display_width // 4, settings.display_height * 3 // 4),
            (settings.display_width * 3 // 4, settings.display_height * 3 // 4)
        ]
        
        colors = [(0, 255, 0), (255, 0, 0), (0, 0, 255), (255, 255, 0)]
        names = ["玩家1", "玩家2", "玩家3", "玩家4"]
        
        for i in range(min(4, settings.max_players)):
            self._spawn_player(i, positions[i][0], positions[i][1], names[i], colors[i], False)
        
        self._spawn_food(20)
        
        self.game_mode = GameMode.LOCAL_MULTIPLAYER
        self.timer.reset()
        self.current_state = GameState.PLAYING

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
            
            for food in self.foods:
                self.skin_renderer.draw_food(self.display, food)
            
            for snake in self.snakes:
                if snake.alive:
                    self.skin_renderer.draw_snake(self.display, snake)
            
            self.ui_manager.draw_scores(self.snakes)
            
            if self.current_state == GameState.PAUSED:
                self.ui_manager.draw_pause_overlay()
        
        elif self.current_state == GameState.GAME_OVER:
            winner = self._get_winner()
            self.ui_manager.draw_game_over(winner)
        
        pygame.display.update()

    def run(self):
        while self.running:
            self.handle_events()
            self.update()
            self.render()
            self.clock.tick(self.config.settings.render_fps)
        
        pygame.quit()


def main():
    config = Config()
    game = Game(config)
    game.run()


if __name__ == "__main__":
    main()
