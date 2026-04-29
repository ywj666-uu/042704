import pygame
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from game_core import Game, Config, GameMode, Theme
from gesture_control import HeadTracker, GestureInputHandler
from lan_server import LANServer


class GameLauncher:
    def __init__(self):
        self.config = Config()
        self.game = None
        self.head_tracker = None
        self.gesture_handler = None
        self.lan_server = None
    
    def _setup_gesture_control(self):
        try:
            self.head_tracker = HeadTracker(
                screen_width=self.config.settings.display_width,
                screen_height=self.config.settings.display_height
            )
            print("Gesture control initialized (requires mediapipe and opencv)")
            return True
        except ImportError:
            print("Gesture control not available (install mediapipe and opencv)")
            return False
    
    def _start_lan_server(self):
        self.lan_server = LANServer()
        if self.lan_server.start():
            print("LAN server started")
            return True
        return False
    
    def run(self):
        print("=== 贪吃蛇大作战 ===")
        print("1. 单人模式")
        print("2. AI对抗模式")
        print("3. 局域网对战")
        print("4. 开启体感控制")
        print("5. 切换长春主题")
        
        use_gesture = False
        
        while True:
            choice = input("请选择模式 (输入数字): ").strip()
            
            if choice == "1":
                self.game = Game(self.config)
                self.game.start_single_player()
                break
            
            elif choice == "2":
                self.config.current_theme = Theme.CHANGCHUN
                self.game = Game(self.config)
                self.game.start_ai_mode()
                break
            
            elif choice == "3":
                if self._start_lan_server():
                    self.game = Game(self.config)
                    self.game.start_lan_battle()
                    break
                else:
                    print("Failed to start LAN server")
            
            elif choice == "4":
                if self._setup_gesture_control():
                    use_gesture = True
                    print("体感控制已启用")
                else:
                    print("无法启用体感控制")
            
            elif choice == "5":
                if self.config.current_theme == Theme.CLASSIC:
                    self.config.current_theme = Theme.CHANGCHUN
                    print("已切换到长春主题")
                else:
                    self.config.current_theme = Theme.CLASSIC
                    print("已切换到经典主题")
            
            elif choice == "quit":
                return
            
            else:
                print("无效选择，请重新输入")
        
        if use_gesture and self.head_tracker:
            self.head_tracker.start()
        
        try:
            self.game.run()
        finally:
            if self.head_tracker:
                self.head_tracker.stop()
            if self.lan_server:
                self.lan_server.stop()


def main():
    launcher = GameLauncher()
    launcher.run()


if __name__ == "__main__":
    main()
