import pygame
import random
import time
import os
import json

pygame.init()
pygame.mixer.init()

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
YELLOW = (255, 255, 0)
DARK_GREEN = (0, 155, 0)
GRAY = (50, 50, 50)

DISPLAY_WIDTH = 800
DISPLAY_HEIGHT = 600
BLOCK_SIZE = 20
SPEED = 15

game_display = pygame.display.set_mode((DISPLAY_WIDTH, DISPLAY_HEIGHT))
pygame.display.set_caption('贪吃蛇游戏')

clock = pygame.time.Clock()

font_style = pygame.font.SysFont("bahnschrift", 25)
score_font = pygame.font.SysFont("comicsansms", 35)

try:
    eat_sound = pygame.mixer.Sound(os.path.join('sounds', 'eat.wav'))
    game_over_sound = pygame.mixer.Sound(os.path.join('sounds', 'game_over.wav'))
    move_sound = pygame.mixer.Sound(os.path.join('sounds', 'move.wav'))
    SOUNDS_AVAILABLE = True
except:
    SOUNDS_AVAILABLE = False

def save_high_score(score):
    try:
        with open('high_score.json', 'w') as f:
            json.dump({'high_score': score}, f)
    except:
        pass

def load_high_score():
    try:
        if os.path.exists('high_score.json'):
            with open('high_score.json', 'r') as f:
                data = json.load(f)
                return data.get('high_score', 0)
        return 0
    except:
        return 0

def your_score(score, high_score):
    value = score_font.render("得分: " + str(score), True, YELLOW)
    game_display.blit(value, [10, 10])
    
    high_value = score_font.render("最高分: " + str(high_score), True, YELLOW)
    game_display.blit(high_value, [DISPLAY_WIDTH - 200, 10])

def our_snake(block_size, snake_list):
    for i, block in enumerate(snake_list):
        if i == len(snake_list) - 1:
            pygame.draw.rect(game_display, GREEN, [block[0], block[1], block_size, block_size])
            pygame.draw.rect(game_display, DARK_GREEN, [block[0], block[1], block_size, block_size], 2)
        else:
            pygame.draw.rect(game_display, (0, 200, 0), [block[0], block[1], block_size, block_size])
            pygame.draw.rect(game_display, DARK_GREEN, [block[0], block[1], block_size, block_size], 1)

def message(msg, color, y_offset=0):
    mesg = font_style.render(msg, True, color)
    mesg_rect = mesg.get_rect(center=(DISPLAY_WIDTH/2, DISPLAY_HEIGHT/2 + y_offset))
    game_display.blit(mesg, mesg_rect)

def draw_border():
    pygame.draw.rect(game_display, WHITE, [0, 0, DISPLAY_WIDTH, BLOCK_SIZE])
    pygame.draw.rect(game_display, WHITE, [0, DISPLAY_HEIGHT - BLOCK_SIZE, DISPLAY_WIDTH, BLOCK_SIZE])
    pygame.draw.rect(game_display, WHITE, [0, 0, BLOCK_SIZE, DISPLAY_HEIGHT])
    pygame.draw.rect(game_display, WHITE, [DISPLAY_WIDTH - BLOCK_SIZE, 0, BLOCK_SIZE, DISPLAY_HEIGHT])

def play_sound(sound):
    if SOUNDS_AVAILABLE:
        try:
            sound.play()
        except:
            pass

def game_intro():
    intro = True
    while intro:
        game_display.fill(BLACK)
        message("欢迎来到贪吃蛇游戏!", GREEN, -100)
        message("使用方向键或WASD控制蛇的移动", WHITE, -50)
        message("按空格键开始游戏或暂停", WHITE, 0)
        message("按Q退出游戏", WHITE, 50)
        
        high_score = load_high_score()
        if high_score > 0:
            high_msg = score_font.render("当前最高分: " + str(high_score), True, YELLOW)
            game_display.blit(high_msg, [DISPLAY_WIDTH/2 - 120, DISPLAY_HEIGHT/2 + 100])
        
        pygame.display.update()
        
        for event in pygame.event.get():
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    intro = False
                if event.key == pygame.K_q:
                    pygame.quit()
                    quit()
            if event.type == pygame.QUIT:
                pygame.quit()
                quit()

def gameLoop():
    high_score = load_high_score()
    game_over = False
    game_close = False
    paused = False
    
    x1 = DISPLAY_WIDTH / 2
    y1 = DISPLAY_HEIGHT / 2
    
    x1_change = 0
    y1_change = 0
    
    snake_List = []
    Length_of_snake = 1
    
    foodx = round(random.randrange(BLOCK_SIZE, DISPLAY_WIDTH - BLOCK_SIZE - BLOCK_SIZE) / BLOCK_SIZE) * BLOCK_SIZE
    foody = round(random.randrange(BLOCK_SIZE, DISPLAY_HEIGHT - BLOCK_SIZE - BLOCK_SIZE) / BLOCK_SIZE) * BLOCK_SIZE
    
    score = 0
    
    while not game_over:
        
        while game_close == True:
            game_display.fill(BLACK)
            message("游戏结束!", RED, -50)
            message("你的得分: " + str(score), YELLOW, 0)
            if score > high_score:
                message("新纪录!", GREEN, 50)
                save_high_score(score)
            else:
                message("最高分: " + str(high_score), WHITE, 50)
            message("按空格键再玩一次或Q退出", WHITE, 100)
            pygame.display.update()
            
            play_sound(game_over_sound)
            
            for event in pygame.event.get():
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_q:
                        game_over = True
                        game_close = False
                    if event.key == pygame.K_SPACE:
                        gameLoop()
                if event.type == pygame.QUIT:
                    game_over = True
                    game_close = False
        
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                game_over = True
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    paused = not paused
                    if paused:
                        message("游戏暂停", YELLOW)
                        pygame.display.update()
                elif event.key == pygame.K_LEFT and x1_change == 0:
                    x1_change = -BLOCK_SIZE
                    y1_change = 0
                    play_sound(move_sound)
                elif event.key == pygame.K_RIGHT and x1_change == 0:
                    x1_change = BLOCK_SIZE
                    y1_change = 0
                    play_sound(move_sound)
                elif event.key == pygame.K_UP and y1_change == 0:
                    y1_change = -BLOCK_SIZE
                    x1_change = 0
                    play_sound(move_sound)
                elif event.key == pygame.K_DOWN and y1_change == 0:
                    y1_change = BLOCK_SIZE
                    x1_change = 0
                    play_sound(move_sound)
                elif event.key == pygame.K_a and x1_change == 0:
                    x1_change = -BLOCK_SIZE
                    y1_change = 0
                    play_sound(move_sound)
                elif event.key == pygame.K_d and x1_change == 0:
                    x1_change = BLOCK_SIZE
                    y1_change = 0
                    play_sound(move_sound)
                elif event.key == pygame.K_w and y1_change == 0:
                    y1_change = -BLOCK_SIZE
                    x1_change = 0
                    play_sound(move_sound)
                elif event.key == pygame.K_s and y1_change == 0:
                    y1_change = BLOCK_SIZE
                    x1_change = 0
                    play_sound(move_sound)
        
        if paused:
            continue
        
        if x1 >= DISPLAY_WIDTH - BLOCK_SIZE or x1 < BLOCK_SIZE or y1 >= DISPLAY_HEIGHT - BLOCK_SIZE or y1 < BLOCK_SIZE:
            game_close = True
        
        x1 += x1_change
        y1 += y1_change
        game_display.fill(GRAY)
        
        draw_border()
        
        pygame.draw.rect(game_display, RED, [foodx, foody, BLOCK_SIZE, BLOCK_SIZE])
        pygame.draw.rect(game_display, YELLOW, [foodx, foody, BLOCK_SIZE, BLOCK_SIZE], 2)
        
        snake_Head = []
        snake_Head.append(x1)
        snake_Head.append(y1)
        snake_List.append(snake_Head)
        
        if len(snake_List) > Length_of_snake:
            del snake_List[0]
        
        for x in snake_List[:-1]:
            if x == snake_Head:
                game_close = True
        
        our_snake(BLOCK_SIZE, snake_List)
        your_score(score, high_score)
        
        pygame.display.update()
        
        if x1 == foodx and y1 == foody:
            foodx = round(random.randrange(BLOCK_SIZE, DISPLAY_WIDTH - BLOCK_SIZE - BLOCK_SIZE) / BLOCK_SIZE) * BLOCK_SIZE
            foody = round(random.randrange(BLOCK_SIZE, DISPLAY_HEIGHT - BLOCK_SIZE - BLOCK_SIZE) / BLOCK_SIZE) * BLOCK_SIZE
            
            while [foodx, foody] in snake_List:
                foodx = round(random.randrange(BLOCK_SIZE, DISPLAY_WIDTH - BLOCK_SIZE - BLOCK_SIZE) / BLOCK_SIZE) * BLOCK_SIZE
                foody = round(random.randrange(BLOCK_SIZE, DISPLAY_HEIGHT - BLOCK_SIZE - BLOCK_SIZE) / BLOCK_SIZE) * BLOCK_SIZE
            
            Length_of_snake += 1
            score += 10
            
            play_sound(eat_sound)
        
        clock.tick(SPEED)
    
    pygame.quit()
    quit()

if __name__ == "__main__":
    if not os.path.exists('sounds'):
        os.makedirs('sounds')
    
    game_intro()
    gameLoop()
