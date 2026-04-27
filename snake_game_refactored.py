import pygame
import random
import os
import json
from enum import Enum
from collections import deque


class Direction(Enum):
    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)
    
    def is_opposite(self, other):
        return (self.value[0] == -other.value[0] and 
                self.value[1] == -other.value[1])


class GameState(Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"


class Snake:
    def __init__(self, block_size, start_x, start_y):
        self.block_size = block_size
        self.body = []
        self.direction = Direction.RIGHT
        self.input_queue = deque(maxlen=2)
        
        initial_length = 3
        for i in range(initial_length):
            self.body.append(pygame.Rect(
                start_x - i * block_size, 
                start_y, 
                block_size, 
                block_size
            ))
    
    def get_head(self):
        return self.body[-1]
    
    def add_direction_input(self, new_direction):
        if not self.direction.is_opposite(new_direction) and new_direction != self.direction:
            if len(self.input_queue) == 0 or new_direction != self.input_queue[-1]:
                self.input_queue.append(new_direction)
    
    def update_direction(self):
        if self.input_queue:
            self.direction = self.input_queue.popleft()
    
    def move(self):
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
        return new_head
    
    def grow(self):
        pass
    
    def shrink(self):
        if len(self.body) > 1:
            self.body.pop(0)
    
    def check_self_collision(self):
        head = self.get_head()
        for segment in self.body[:-1]:
            if head.colliderect(segment):
                return True
        return False
    
    def get_body_rects(self):
        return self.body
    
    def reset(self, start_x, start_y):
        self.body = []
        self.direction = Direction.RIGHT
        self.input_queue.clear()
        
        initial_length = 3
        for i in range(initial_length):
            self.body.append(pygame.Rect(
                start_x - i * self.block_size, 
                start_y, 
                self.block_size, 
                self.block_size
            ))


class Food:
    def __init__(self, block_size, display_width, display_height, margin):
        self.block_size = block_size
        self.display_width = display_width
        self.display_height = display_height
        self.margin = margin
        self.rect = pygame.Rect(0, 0, block_size, block_size)
        self.respawn([])
    
    def respawn(self, snake_body_rects):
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
    
    def get_rect(self):
        return self.rect


class SoundManager:
    def __init__(self, sounds_dir="sounds"):
        self.sounds_dir = sounds_dir
        self.sounds = {}
        self.sounds_available = False
        self._load_sounds()
    
    def _load_sounds(self):
        try:
            pygame.mixer.init()
            
            sound_files = {
                "eat": "eat.wav",
                "game_over": "game_over.wav",
                "move": "move.wav"
            }
            
            for sound_name, file_name in sound_files.items():
                sound_path = os.path.join(self.sounds_dir, file_name)
                if os.path.exists(sound_path):
                    self.sounds[sound_name] = pygame.mixer.Sound(sound_path)
            
            self.sounds_available = len(self.sounds) > 0
        except:
            self.sounds_available = False
    
    def play(self, sound_name):
        if self.sounds_available and sound_name in self.sounds:
            try:
                self.sounds[sound_name].play()
            except:
                pass


class ScoreManager:
    def __init__(self, high_score_file="high_score.json"):
        self.current_score = 0
        self.high_score = 0
        self.high_score_file = high_score_file
        self._load_high_score()
    
    def _load_high_score(self):
        try:
            if os.path.exists(self.high_score_file):
                with open(self.high_score_file, 'r') as f:
                    data = json.load(f)
                    self.high_score = data.get('high_score', 0)
        except:
            self.high_score = 0
    
    def add_score(self, points):
        self.current_score += points
        if self.current_score > self.high_score:
            self.high_score = self.current_score
            self._save_high_score()
    
    def _save_high_score(self):
        try:
            with open(self.high_score_file, 'w') as f:
                json.dump({'high_score': self.high_score}, f)
        except:
            pass
    
    def reset(self):
        self.current_score = 0
    
    def get_current_score(self):
        return self.current_score
    
    def get_high_score(self):
        return self.high_score


class UIManager:
    def __init__(self, display, colors, fonts):
        self.display = display
        self.colors = colors
        self.fonts = fonts
    
    def draw_background(self, color):
        self.display.fill(color)
    
    def draw_border(self, display_width, display_height, block_size, color):
        pygame.draw.rect(self.display, color, [0, 0, display_width, block_size])
        pygame.draw.rect(self.display, color, [0, display_height - block_size, display_width, block_size])
        pygame.draw.rect(self.display, color, [0, 0, block_size, display_height])
        pygame.draw.rect(self.display, color, [display_width - block_size, 0, block_size, display_height])
    
    def draw_snake(self, snake):
        body_rects = snake.get_body_rects()
        for i, rect in enumerate(body_rects):
            if i == len(body_rects) - 1:
                pygame.draw.rect(self.display, self.colors['snake_head'], rect)
                pygame.draw.rect(self.display, self.colors['snake_border'], rect, 2)
            else:
                pygame.draw.rect(self.display, self.colors['snake_body'], rect)
                pygame.draw.rect(self.display, self.colors['snake_border'], rect, 1)
    
    def draw_food(self, food):
        pygame.draw.rect(self.display, self.colors['food'], food.get_rect())
        pygame.draw.rect(self.display, self.colors['food_border'], food.get_rect(), 2)
    
    def draw_scores(self, current_score, high_score):
        score_text = self.fonts['score'].render(
            f"得分: {current_score}", True, self.colors['text']
        )
        self.display.blit(score_text, [10, 10])
        
        high_score_text = self.fonts['score'].render(
            f"最高分: {high_score}", True, self.colors['text']
        )
        self.display.blit(high_score_text, [self.display.get_width() - 200, 10])
    
    def draw_menu(self, high_score):
        self.display.fill(self.colors['background'])
        
        self._draw_message("欢迎来到贪吃蛇游戏!", self.colors['success'], y_offset=-100)
        self._draw_message("使用方向键或WASD控制蛇的移动", self.colors['text'], y_offset=-50)
        self._draw_message("按空格键开始游戏或暂停", self.colors['text'], y_offset=0)
        self._draw_message("按Q退出游戏", self.colors['text'], y_offset=50)
        
        if high_score > 0:
            high_msg = self.fonts['score'].render(
                f"当前最高分: {high_score}", True, self.colors['highlight']
            )
            msg_rect = high_msg.get_rect(
                center=(self.display.get_width()/2, self.display.get_height()/2 + 100)
            )
            self.display.blit(high_msg, msg_rect)
    
    def draw_pause(self):
        self._draw_message("游戏暂停", self.colors['highlight'])
    
    def draw_game_over(self, current_score, high_score, is_new_high_score):
        self.display.fill(self.colors['background'])
        
        self._draw_message("游戏结束!", self.colors['error'], y_offset=-50)
        self._draw_message(f"你的得分: {current_score}", self.colors['highlight'], y_offset=0)
        
        if is_new_high_score:
            self._draw_message("新纪录!", self.colors['success'], y_offset=50)
        else:
            self._draw_message(f"最高分: {high_score}", self.colors['text'], y_offset=50)
        
        self._draw_message("按空格键再玩一次或Q退出", self.colors['text'], y_offset=100)
    
    def _draw_message(self, msg, color, y_offset=0):
        mesg = self.fonts['message'].render(msg, True, color)
        mesg_rect = mesg.get_rect(
            center=(self.display.get_width()/2, self.display.get_height()/2 + y_offset)
        )
        self.display.blit(mesg, mesg_rect)


class Game:
    def __init__(self):
        pygame.init()
        
        self.colors = {
            'white': (255, 255, 255),
            'black': (0, 0, 0),
            'red': (255, 0, 0),
            'green': (0, 255, 0),
            'blue': (0, 0, 255),
            'yellow': (255, 255, 0),
            'dark_green': (0, 155, 0),
            'gray': (50, 50, 50),
            'light_green': (0, 200, 0),
            'background': (0, 0, 0),
            'snake_head': (0, 255, 0),
            'snake_body': (0, 200, 0),
            'snake_border': (0, 155, 0),
            'food': (255, 0, 0),
            'food_border': (255, 255, 0),
            'text': (255, 255, 255),
            'highlight': (255, 255, 0),
            'success': (0, 255, 0),
            'error': (255, 0, 0),
            'border': (255, 255, 255)
        }
        
        self.display_width = 800
        self.display_height = 600
        self.block_size = 20
        self.speed = 15
        self.score_per_food = 10
        
        self.display = pygame.display.set_mode((self.display_width, self.display_height))
        pygame.display.set_caption('贪吃蛇游戏')
        
        self.clock = pygame.time.Clock()
        
        self.fonts = {
            'message': pygame.font.SysFont("bahnschrift", 25),
            'score': pygame.font.SysFont("comicsansms", 35)
        }
        
        self.sound_manager = SoundManager()
        self.score_manager = ScoreManager()
        self.ui_manager = UIManager(self.display, self.colors, self.fonts)
        
        self.state = GameState.MENU
        self.running = True
        
        start_x = self.display_width // 2
        start_y = self.display_height // 2
        self.snake = Snake(self.block_size, start_x, start_y)
        
        self.food = Food(
            self.block_size, 
            self.display_width, 
            self.display_height, 
            self.block_size
        )
        
        self.powerups = []
    
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            if event.type == pygame.KEYDOWN:
                self._handle_key_press(event.key)
    
    def _handle_key_press(self, key):
        if key == pygame.K_q:
            if self.state == GameState.MENU or self.state == GameState.GAME_OVER:
                self.running = False
            elif self.state == GameState.PLAYING or self.state == GameState.PAUSED:
                self.state = GameState.GAME_OVER
                self.sound_manager.play('game_over')
        
        elif key == pygame.K_SPACE:
            if self.state == GameState.MENU:
                self._start_new_game()
            elif self.state == GameState.PLAYING:
                self.state = GameState.PAUSED
            elif self.state == GameState.PAUSED:
                self.state = GameState.PLAYING
            elif self.state == GameState.GAME_OVER:
                self._start_new_game()
        
        elif self.state == GameState.PLAYING:
            if key in [pygame.K_UP, pygame.K_w]:
                self.snake.add_direction_input(Direction.UP)
                self.sound_manager.play('move')
            elif key in [pygame.K_DOWN, pygame.K_s]:
                self.snake.add_direction_input(Direction.DOWN)
                self.sound_manager.play('move')
            elif key in [pygame.K_LEFT, pygame.K_a]:
                self.snake.add_direction_input(Direction.LEFT)
                self.sound_manager.play('move')
            elif key in [pygame.K_RIGHT, pygame.K_d]:
                self.snake.add_direction_input(Direction.RIGHT)
                self.sound_manager.play('move')
    
    def _start_new_game(self):
        start_x = self.display_width // 2
        start_y = self.display_height // 2
        self.snake.reset(start_x, start_y)
        self.food.respawn(self.snake.get_body_rects())
        self.score_manager.reset()
        self.powerups = []
        self.state = GameState.PLAYING
    
    def update(self):
        if self.state != GameState.PLAYING:
            return
        
        new_head = self.snake.move()
        should_grow = False
        
        if self._check_boundary_collision(new_head):
            self.state = GameState.GAME_OVER
            self.sound_manager.play('game_over')
            return
        
        if self.snake.check_self_collision():
            self.state = GameState.GAME_OVER
            self.sound_manager.play('game_over')
            return
        
        if new_head.colliderect(self.food.get_rect()):
            self.score_manager.add_score(self.score_per_food)
            self.food.respawn(self.snake.get_body_rects())
            self.sound_manager.play('eat')
            should_grow = True
        
        if not should_grow:
            self.snake.shrink()
    
    def _check_boundary_collision(self, rect):
        return (rect.x < self.block_size or 
                rect.x >= self.display_width - self.block_size or 
                rect.y < self.block_size or 
                rect.y >= self.display_height - self.block_size)
    
    def render(self):
        if self.state == GameState.MENU:
            self.ui_manager.draw_menu(self.score_manager.get_high_score())
        
        elif self.state == GameState.PLAYING or self.state == GameState.PAUSED:
            self.ui_manager.draw_background(self.colors['gray'])
            self.ui_manager.draw_border(
                self.display_width, self.display_height, 
                self.block_size, self.colors['border']
            )
            self.ui_manager.draw_food(self.food)
            self.ui_manager.draw_snake(self.snake)
            self.ui_manager.draw_scores(
                self.score_manager.get_current_score(),
                self.score_manager.get_high_score()
            )
            
            if self.state == GameState.PAUSED:
                self.ui_manager.draw_pause()
        
        elif self.state == GameState.GAME_OVER:
            is_new_high = (self.score_manager.get_current_score() == 
                          self.score_manager.get_high_score() and 
                          self.score_manager.get_current_score() > 0)
            self.ui_manager.draw_game_over(
                self.score_manager.get_current_score(),
                self.score_manager.get_high_score(),
                is_new_high
            )
        
        pygame.display.update()
    
    def run(self):
        while self.running:
            self.handle_events()
            self.update()
            self.render()
            self.clock.tick(self.speed)
        
        pygame.quit()


def main():
    sounds_dir = "sounds"
    if not os.path.exists(sounds_dir):
        os.makedirs(sounds_dir)
    
    game = Game()
    game.run()


if __name__ == "__main__":
    main()
