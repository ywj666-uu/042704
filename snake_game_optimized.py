import pygame
import json
import os
import random
from enum import Enum
from collections import deque
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Optional, List, Any, Callable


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


@dataclass
class GameSettings:
    display_width: int = 800
    display_height: int = 600
    block_size: int = 20
    initial_speed: float = 15.0
    min_speed: float = 5.0
    max_speed: float = 30.0
    score_per_food: int = 10
    initial_snake_length: int = 3
    render_fps: int = 60


@dataclass
class Paths:
    sounds_dir: str = "sounds"
    high_score_file: str = "high_score.json"
    config_file: str = "config.json"


@dataclass
class FontConfig:
    message_font_name: str = "bahnschrift"
    message_font_size: int = 25
    score_font_name: str = "comicsansms"
    score_font_size: int = 35


@dataclass
class SoundConfig:
    eat_sound: str = "eat.wav"
    game_over_sound: str = "game_over.wav"
    move_sound: str = "move.wav"


class Config:
    def __init__(self, config_file: Optional[str] = None):
        self.colors = Colors()
        self.settings = GameSettings()
        self.paths = Paths()
        self.fonts = FontConfig()
        self.sounds = SoundConfig()
        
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
            
            if 'fonts' in data:
                for key, value in data['fonts'].items():
                    if hasattr(self.fonts, key):
                        setattr(self.fonts, key, value)
            
            if 'sounds' in data:
                for key, value in data['sounds'].items():
                    if hasattr(self.sounds, key):
                        setattr(self.sounds, key, value)
                        
        except Exception as e:
            print(f"Error loading config file: {e}")
    
    def save_to_file(self, config_file: str):
        try:
            data = {
                'colors': {k: list(v) for k, v in self.colors.__dict__.items()},
                'settings': self.settings.__dict__,
                'paths': self.paths.__dict__,
                'fonts': self.fonts.__dict__,
                'sounds': self.sounds.__dict__
            }
            
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving config file: {e}")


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


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)
    
    def is_opposite(self, other: 'Direction') -> bool:
        return (self.value[0] == -other.value[0] and 
                self.value[1] == -other.value[1])


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    EXITING = "exiting"


class IState(ABC):
    @abstractmethod
    def enter(self):
        pass
    
    @abstractmethod
    def exit(self):
        pass
    
    @abstractmethod
    def handle_input(self, event):
        pass
    
    @abstractmethod
    def update(self, dt: float):
        pass
    
    @abstractmethod
    def render(self):
        pass


class Snake:
    def __init__(self, block_size: int, start_x: int, start_y: int, 
                 initial_length: int = 3):
        self.block_size = block_size
        self.body: List[pygame.Rect] = []
        self.direction = Direction.RIGHT
        self.input_queue = deque(maxlen=2)
        self.grow_pending = 0
        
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
        if not self.body:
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


class Food:
    def __init__(self, block_size: int, display_width: int, display_height: int, 
                 margin: int):
        self.block_size = block_size
        self.display_width = display_width
        self.display_height = display_height
        self.margin = margin
        self.rect = pygame.Rect(0, 0, block_size, block_size)
    
    def respawn(self, snake_body_rects: List[pygame.Rect]):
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
        else:
            self.rect.x = self.margin
            self.rect.y = self.margin
    
    def get_rect(self) -> pygame.Rect:
        return self.rect
    
    def reset(self, snake_body_rects: List[pygame.Rect]):
        self.respawn(snake_body_rects)
    
    def destroy(self):
        pass


class SoundManager:
    def __init__(self, config: Config):
        self.config = config
        self.sounds: Dict[str, pygame.mixer.Sound] = {}
        self.sounds_available = False
        self._load_sounds()
    
    def _load_sounds(self):
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            
            sound_map = {
                "eat": self.config.sounds.eat_sound,
                "game_over": self.config.sounds.game_over_sound,
                "move": self.config.sounds.move_sound
            }
            
            sounds_dir = self.config.paths.sounds_dir
            for sound_name, file_name in sound_map.items():
                sound_path = os.path.join(sounds_dir, file_name)
                if os.path.exists(sound_path):
                    try:
                        self.sounds[sound_name] = pygame.mixer.Sound(sound_path)
                    except:
                        pass
            
            self.sounds_available = len(self.sounds) > 0
        except:
            self.sounds_available = False
    
    def play(self, sound_name: str):
        if self.sounds_available and sound_name in self.sounds:
            try:
                self.sounds[sound_name].play()
            except:
                pass
    
    def stop_all(self):
        for sound in self.sounds.values():
            try:
                sound.stop()
            except:
                pass
    
    def destroy(self):
        self.stop_all()
        self.sounds.clear()


class ScoreManager:
    def __init__(self, config: Config):
        self.config = config
        self.current_score = 0
        self.high_score = 0
        self._load_high_score()
    
    def _load_high_score(self):
        try:
            high_score_file = self.config.paths.high_score_file
            if os.path.exists(high_score_file):
                with open(high_score_file, 'r') as f:
                    data = json.load(f)
                    self.high_score = data.get('high_score', 0)
        except:
            self.high_score = 0
    
    def add_score(self, points: int):
        self.current_score += points
        if self.current_score > self.high_score:
            self.high_score = self.current_score
            self._save_high_score()
    
    def _save_high_score(self):
        try:
            with open(self.config.paths.high_score_file, 'w') as f:
                json.dump({'high_score': self.high_score}, f)
        except:
            pass
    
    def reset(self):
        self.current_score = 0
    
    def get_current_score(self) -> int:
        return self.current_score
    
    def get_high_score(self) -> int:
        return self.high_score
    
    def is_new_high_score(self) -> bool:
        return self.current_score == self.high_score and self.current_score > 0
    
    def destroy(self):
        pass


class UIManager:
    def __init__(self, display: pygame.Surface, config: Config):
        self.display = display
        self.config = config
        self.fonts: Dict[str, pygame.font.Font] = {}
        self._initialize_fonts()
    
    def _initialize_fonts(self):
        try:
            self.fonts['message'] = pygame.font.SysFont(
                self.config.fonts.message_font_name,
                self.config.fonts.message_font_size
            )
            self.fonts['score'] = pygame.font.SysFont(
                self.config.fonts.score_font_name,
                self.config.fonts.score_font_size
            )
        except:
            self.fonts['message'] = pygame.font.Font(None, 25)
            self.fonts['score'] = pygame.font.Font(None, 35)
    
    def get_font(self, name: str) -> pygame.font.Font:
        return self.fonts.get(name, self.fonts['message'])
    
    def draw_background(self):
        self.display.fill(self.config.colors.background)
    
    def draw_game_background(self):
        self.display.fill(self.config.colors.gray)
    
    def draw_border(self):
        block_size = self.config.settings.block_size
        width = self.config.settings.display_width
        height = self.config.settings.display_height
        
        pygame.draw.rect(self.display, self.config.colors.border, 
                        [0, 0, width, block_size])
        pygame.draw.rect(self.display, self.config.colors.border, 
                        [0, height - block_size, width, block_size])
        pygame.draw.rect(self.display, self.config.colors.border, 
                        [0, 0, block_size, height])
        pygame.draw.rect(self.display, self.config.colors.border, 
                        [width - block_size, 0, block_size, height])
    
    def draw_snake(self, snake: Snake):
        body_rects = snake.get_body_rects()
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                pygame.draw.rect(self.display, self.config.colors.snake_head, rect)
                pygame.draw.rect(self.display, self.config.colors.snake_border, rect, 2)
            else:
                pygame.draw.rect(self.display, self.config.colors.snake_body, rect)
                pygame.draw.rect(self.display, self.config.colors.snake_border, rect, 1)
    
    def draw_food(self, food: Food):
        pygame.draw.rect(self.display, self.config.colors.food, food.get_rect())
        pygame.draw.rect(self.display, self.config.colors.food_border, food.get_rect(), 2)
    
    def draw_scores(self, current_score: int, high_score: int):
        score_text = self.fonts['score'].render(
            f"得分: {current_score}", True, self.config.colors.highlight
        )
        self.display.blit(score_text, [10, 10])
        
        high_score_text = self.fonts['score'].render(
            f"最高分: {high_score}", True, self.config.colors.highlight
        )
        self.display.blit(high_score_text, [self.display.get_width() - 200, 10])
    
    def draw_menu(self, high_score: int):
        self.draw_background()
        
        self._draw_message("欢迎来到贪吃蛇游戏!", self.config.colors.success, y_offset=-100)
        self._draw_message("使用方向键或WASD控制蛇的移动", self.config.colors.text, y_offset=-50)
        self._draw_message("按空格键开始游戏或暂停", self.config.colors.text, y_offset=0)
        self._draw_message("按Q退出游戏", self.config.colors.text, y_offset=50)
        
        if high_score > 0:
            high_msg = self.fonts['score'].render(
                f"当前最高分: {high_score}", True, self.config.colors.highlight
            )
            msg_rect = high_msg.get_rect(
                center=(self.display.get_width()/2, self.display.get_height()/2 + 100)
            )
            self.display.blit(high_msg, msg_rect)
    
    def draw_pause_overlay(self):
        self._draw_message("游戏暂停", self.config.colors.highlight)
    
    def draw_game_over(self, current_score: int, high_score: int, is_new_high: bool):
        self.draw_background()
        
        self._draw_message("游戏结束!", self.config.colors.error, y_offset=-50)
        self._draw_message(f"你的得分: {current_score}", self.config.colors.highlight, y_offset=0)
        
        if is_new_high:
            self._draw_message("新纪录!", self.config.colors.success, y_offset=50)
        else:
            self._draw_message(f"最高分: {high_score}", self.config.colors.text, y_offset=50)
        
        self._draw_message("按空格键再玩一次或Q退出", self.config.colors.text, y_offset=100)
    
    def _draw_message(self, msg: str, color: tuple, y_offset: int = 0):
        mesg = self.fonts['message'].render(msg, True, color)
        mesg_rect = mesg.get_rect(
            center=(self.display.get_width()/2, self.display.get_height()/2 + y_offset)
        )
        self.display.blit(mesg, mesg_rect)
    
    def destroy(self):
        self.fonts.clear()


class GameObjectFactory:
    @staticmethod
    def create_snake(config: Config) -> Snake:
        start_x = config.settings.display_width // 2
        start_y = config.settings.display_height // 2
        
        return Snake(
            block_size=config.settings.block_size,
            start_x=start_x,
            start_y=start_y,
            initial_length=config.settings.initial_snake_length
        )
    
    @staticmethod
    def create_food(config: Config, snake: Optional[Snake] = None) -> Food:
        food = Food(
            block_size=config.settings.block_size,
            display_width=config.settings.display_width,
            display_height=config.settings.display_height,
            margin=config.settings.block_size
        )
        
        if snake:
            food.respawn(snake.get_body_rects())
        
        return food
    
    @staticmethod
    def create_sound_manager(config: Config) -> SoundManager:
        return SoundManager(config)
    
    @staticmethod
    def create_score_manager(config: Config) -> ScoreManager:
        return ScoreManager(config)
    
    @staticmethod
    def create_ui_manager(display: pygame.Surface, config: Config) -> UIManager:
        return UIManager(display, config)
    
    @staticmethod
    def create_game_timer(config: Config) -> GameTimer:
        return GameTimer(config.settings.initial_speed)


class BaseState(IState):
    def __init__(self, game: 'Game'):
        self.game = game
        self.name = "base"
    
    def enter(self):
        pass
    
    def exit(self):
        pass
    
    def handle_input(self, event):
        if event.type == pygame.QUIT:
            self.game.change_state(GameState.EXITING)
            return True
        return False
    
    def update(self, dt: float):
        pass
    
    def render(self):
        pass


class MenuState(BaseState):
    def __init__(self, game: 'Game'):
        super().__init__(game)
        self.name = "menu"
    
    def enter(self):
        pass
    
    def exit(self):
        pass
    
    def handle_input(self, event):
        if super().handle_input(event):
            return True
        
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self.game.change_state(GameState.PLAYING)
                return True
            elif event.key == pygame.K_q:
                self.game.change_state(GameState.EXITING)
                return True
        
        return False
    
    def render(self):
        self.game.ui_manager.draw_menu(self.game.score_manager.get_high_score())


class PlayingState(BaseState):
    def __init__(self, game: 'Game'):
        super().__init__(game)
        self.name = "playing"
    
    def enter(self):
        self.game.timer.resume()
    
    def exit(self):
        self.game.timer.pause()
    
    def handle_input(self, event):
        if super().handle_input(event):
            return True
        
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self.game.change_state(GameState.PAUSED)
                return True
            elif event.key == pygame.K_q:
                self.game.change_state(GameState.GAME_OVER)
                return True
            elif self.game.snake:
                if event.key in [pygame.K_UP, pygame.K_w]:
                    self.game.snake.add_direction_input(Direction.UP)
                    self.game.sound_manager.play('move')
                elif event.key in [pygame.K_DOWN, pygame.K_s]:
                    self.game.snake.add_direction_input(Direction.DOWN)
                    self.game.sound_manager.play('move')
                elif event.key in [pygame.K_LEFT, pygame.K_a]:
                    self.game.snake.add_direction_input(Direction.LEFT)
                    self.game.sound_manager.play('move')
                elif event.key in [pygame.K_RIGHT, pygame.K_d]:
                    self.game.snake.add_direction_input(Direction.RIGHT)
                    self.game.sound_manager.play('move')
        
        return False
    
    def update(self, dt: float):
        if self.game.timer.should_update():
            self._perform_game_update()
    
    def _perform_game_update(self):
        if not self.game.snake:
            return
        
        new_head = self.game.snake.move()
        
        if self._check_boundary_collision(new_head):
            self.game.change_state(GameState.GAME_OVER)
            return
        
        if self.game.snake.check_self_collision():
            self.game.change_state(GameState.GAME_OVER)
            return
        
        if self.game.food and new_head.colliderect(self.game.food.get_rect()):
            self.game.score_manager.add_score(self.game.config.settings.score_per_food)
            self.game.snake.grow(1)
            self.game.food.respawn(self.game.snake.get_body_rects())
            self.game.sound_manager.play('eat')
    
    def _check_boundary_collision(self, rect: pygame.Rect) -> bool:
        if not rect:
            return False
        
        block_size = self.game.config.settings.block_size
        width = self.game.config.settings.display_width
        height = self.game.config.settings.display_height
        
        return (rect.x < block_size or 
                rect.x >= width - block_size or 
                rect.y < block_size or 
                rect.y >= height - block_size)
    
    def render(self):
        self.game.ui_manager.draw_game_background()
        self.game.ui_manager.draw_border()
        
        if self.game.food:
            self.game.ui_manager.draw_food(self.game.food)
        
        if self.game.snake:
            self.game.ui_manager.draw_snake(self.game.snake)
        
        self.game.ui_manager.draw_scores(
            self.game.score_manager.get_current_score(),
            self.game.score_manager.get_high_score()
        )


class PausedState(BaseState):
    def __init__(self, game: 'Game'):
        super().__init__(game)
        self.name = "paused"
    
    def enter(self):
        self.game.timer.pause()
    
    def exit(self):
        self.game.timer.resume()
    
    def handle_input(self, event):
        if super().handle_input(event):
            return True
        
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self.game.change_state(GameState.PLAYING)
                return True
            elif event.key == pygame.K_q:
                self.game.change_state(GameState.GAME_OVER)
                return True
        
        return False
    
    def render(self):
        self.game.ui_manager.draw_game_background()
        self.game.ui_manager.draw_border()
        
        if self.game.food:
            self.game.ui_manager.draw_food(self.game.food)
        
        if self.game.snake:
            self.game.ui_manager.draw_snake(self.game.snake)
        
        self.game.ui_manager.draw_scores(
            self.game.score_manager.get_current_score(),
            self.game.score_manager.get_high_score()
        )
        
        self.game.ui_manager.draw_pause_overlay()


class GameOverState(BaseState):
    def __init__(self, game: 'Game'):
        super().__init__(game)
        self.name = "game_over"
    
    def enter(self):
        self.game.timer.pause()
        self.game.sound_manager.play('game_over')
    
    def exit(self):
        self._cleanup_game_objects()
    
    def _cleanup_game_objects(self):
        if self.game.snake:
            self.game.snake.destroy()
            self.game.snake = None
        
        if self.game.food:
            self.game.food.destroy()
            self.game.food = None
        
        self.game.timer.reset()
    
    def handle_input(self, event):
        if super().handle_input(event):
            return True
        
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self.game.change_state(GameState.PLAYING)
                return True
            elif event.key == pygame.K_q:
                self.game.change_state(GameState.EXITING)
                return True
        
        return False
    
    def render(self):
        is_new_high = self.game.score_manager.is_new_high_score()
        self.game.ui_manager.draw_game_over(
            self.game.score_manager.get_current_score(),
            self.game.score_manager.get_high_score(),
            is_new_high
        )


class ExitingState(BaseState):
    def __init__(self, game: 'Game'):
        super().__init__(game)
        self.name = "exiting"
    
    def enter(self):
        self._cleanup_all()
        self.game.running = False
    
    def exit(self):
        pass
    
    def _cleanup_all(self):
        if self.game.snake:
            self.game.snake.destroy()
        
        if self.game.food:
            self.game.food.destroy()
        
        if self.game.sound_manager:
            self.game.sound_manager.destroy()
        
        if self.game.score_manager:
            self.game.score_manager.destroy()
        
        if self.game.ui_manager:
            self.game.ui_manager.destroy()
    
    def handle_input(self, event):
        return True
    
    def update(self, dt: float):
        pass
    
    def render(self):
        pass


class Game:
    def __init__(self, config: Optional[Config] = None):
        pygame.init()
        
        self.config = config if config else Config()
        
        self.display = pygame.display.set_mode(
            (self.config.settings.display_width, self.config.settings.display_height)
        )
        pygame.display.set_caption('贪吃蛇游戏')
        
        self.clock = pygame.time.Clock()
        
        self.factory = GameObjectFactory()
        
        self.sound_manager = self.factory.create_sound_manager(self.config)
        self.score_manager = self.factory.create_score_manager(self.config)
        self.ui_manager = self.factory.create_ui_manager(self.display, self.config)
        self.timer = self.factory.create_game_timer(self.config)
        
        self.snake: Optional[Snake] = None
        self.food: Optional[Food] = None
        
        self.running = True
        self.current_state: Optional[IState] = None
        self.previous_state: GameState = GameState.MENU
        
        self.states: Dict[GameState, IState] = {
            GameState.MENU: MenuState(self),
            GameState.PLAYING: PlayingState(self),
            GameState.PAUSED: PausedState(self),
            GameState.GAME_OVER: GameOverState(self),
            GameState.EXITING: ExitingState(self)
        }
        
        self.change_state(GameState.MENU)
    
    def _ensure_directories(self):
        sounds_dir = self.config.paths.sounds_dir
        if not os.path.exists(sounds_dir):
            os.makedirs(sounds_dir)
    
    def change_state(self, new_state: GameState):
        if self.current_state:
            self.current_state.exit()
        
        if new_state == GameState.PLAYING and self.previous_state != GameState.PAUSED:
            self._initialize_game_objects()
        
        self.previous_state = self._get_current_state_enum() if self.current_state else GameState.MENU
        self.current_state = self.states.get(new_state)
        
        if self.current_state:
            self.current_state.enter()
    
    def _get_current_state_enum(self) -> GameState:
        for state_enum, state_obj in self.states.items():
            if state_obj == self.current_state:
                return state_enum
        return GameState.MENU
    
    def _initialize_game_objects(self):
        if self.snake:
            self.snake.destroy()
        
        if self.food:
            self.food.destroy()
        
        self.snake = self.factory.create_snake(self.config)
        self.food = self.factory.create_food(self.config, self.snake)
        
        self.score_manager.reset()
        self.timer.reset()
        self.timer.set_tick_rate(self.config.settings.initial_speed)
    
    def handle_events(self):
        for event in pygame.event.get():
            if self.current_state:
                self.current_state.handle_input(event)
    
    def update(self):
        dt = self.clock.get_time()
        
        if self.current_state:
            self.current_state.update(dt)
    
    def render(self):
        if self.current_state:
            self.current_state.render()
        
        pygame.display.update()
    
    def run(self):
        self._ensure_directories()
        
        while self.running:
            self.handle_events()
            self.update()
            self.render()
            self.clock.tick(self.config.settings.render_fps)
        
        pygame.quit()


def main():
    config_file = "config.json"
    config = Config(config_file) if os.path.exists(config_file) else Config()
    
    game = Game(config)
    game.run()


if __name__ == "__main__":
    main()
