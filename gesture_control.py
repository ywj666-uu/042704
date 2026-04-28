import pygame
from enum import Enum
from threading import Thread
import time

try:
    import cv2
    import mediapipe as mp
    import numpy as np
    GESTURE_AVAILABLE = True
except ImportError:
    GESTURE_AVAILABLE = False
    cv2 = None
    mp = None
    np = None


class GestureDirection(Enum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    NONE = "none"


class HeadTracker:
    def __init__(self, screen_width: int = 800, screen_height: int = 600):
        self.screen_width = screen_width
        self.screen_height = screen_height
        
        if GESTURE_AVAILABLE:
            self.mp_face_detection = mp.solutions.face_detection
            self.mp_drawing = mp.solutions.drawing_utils
            
            self.face_detection = self.mp_face_detection.FaceDetection(
                model_selection=0, min_detection_confidence=0.5
            )
            
            try:
                self.cap = cv2.VideoCapture(0)
                self.camera_available = True
            except:
                self.cap = None
                self.camera_available = False
        else:
            self.mp_face_detection = None
            self.mp_drawing = None
            self.face_detection = None
            self.cap = None
            self.camera_available = False
        
        self.running = False
        self.thread = None
        
        self.current_x = 0.5
        self.current_y = 0.5
        
        self.sensitivity = 1.0
        self.threshold = 0.1
        
        self.last_direction = GestureDirection.NONE
        self.direction_change_time = 0
        self.direction_cooldown = 0.3
        
        self.debug_mode = False
        self.debug_window_name = "Head Tracking"
    
    def is_available(self) -> bool:
        return GESTURE_AVAILABLE and self.camera_available
    
    def start(self):
        if not self.running and self.is_available():
            self.running = True
            self.thread = Thread(target=self._tracking_loop, daemon=True)
            self.thread.start()
    
    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()
        if self.cap:
            self.cap.release()
    
    def _tracking_loop(self):
        while self.running and self.cap:
            success, image = self.cap.read()
            if not success:
                continue
            
            image = cv2.flip(image, 1)
            image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            
            results = self.face_detection.process(image_rgb)
            
            if results.detections:
                for detection in results.detections:
                    bbox = detection.location_data.relative_bounding_box
                    x_center = bbox.xmin + bbox.width / 2
                    y_center = bbox.ymin + bbox.height / 2
                    
                    self.current_x = x_center
                    self.current_y = y_center
                    
                    if self.debug_mode:
                        self.mp_drawing.draw_detection(image, detection)
            else:
                self.current_x = 0.5
                self.current_y = 0.5
            
            if self.debug_mode:
                cv2.imshow(self.debug_window_name, image)
                if cv2.waitKey(5) & 0xFF == 27:
                    self.debug_mode = False
            
            time.sleep(0.01)
    
    def get_direction(self) -> GestureDirection:
        if not GESTURE_AVAILABLE:
            return GestureDirection.NONE
        
        current_time = time.time()
        
        if current_time - self.direction_change_time < self.direction_cooldown:
            return self.last_direction
        
        delta_x = self.current_x - 0.5
        delta_y = self.current_y - 0.5
        
        threshold = self.threshold * self.sensitivity
        
        if abs(delta_x) > abs(delta_y):
            if delta_x > threshold:
                self.last_direction = GestureDirection.RIGHT
                self.direction_change_time = current_time
                return GestureDirection.RIGHT
            elif delta_x < -threshold:
                self.last_direction = GestureDirection.LEFT
                self.direction_change_time = current_time
                return GestureDirection.LEFT
        else:
            if delta_y > threshold:
                self.last_direction = GestureDirection.DOWN
                self.direction_change_time = current_time
                return GestureDirection.DOWN
            elif delta_y < -threshold:
                self.last_direction = GestureDirection.UP
                self.direction_change_time = current_time
                return GestureDirection.UP
        
        self.last_direction = GestureDirection.NONE
        return GestureDirection.NONE
    
    def set_sensitivity(self, sensitivity: float):
        self.sensitivity = max(0.5, min(2.0, sensitivity))
    
    def toggle_debug(self):
        self.debug_mode = not self.debug_mode


class GestureInputHandler:
    def __init__(self, game, tracker: HeadTracker):
        self.game = game
        self.tracker = tracker
        self.enabled = False
    
    def update(self):
        if not self.enabled or not self.tracker.is_available():
            return
        
        direction = self.tracker.get_direction()
        
        for snake in self.game.snakes:
            if not snake.is_ai and snake.alive:
                if direction == GestureDirection.UP:
                    snake.add_direction_input(pygame.K_UP)
                elif direction == GestureDirection.DOWN:
                    snake.add_direction_input(pygame.K_DOWN)
                elif direction == GestureDirection.LEFT:
                    snake.add_direction_input(pygame.K_LEFT)
                elif direction == GestureDirection.RIGHT:
                    snake.add_direction_input(pygame.K_RIGHT)
    
    def toggle(self):
        self.enabled = not self.enabled
        if self.enabled:
            self.tracker.start()
        else:
            self.tracker.stop()


class VoiceController:
    def __init__(self):
        try:
            import speech_recognition as sr
            self.recognizer = sr.Recognizer()
            self.microphone = sr.Microphone()
            self.available = True
        except ImportError:
            self.available = False
        
        self.running = False
        self.thread = None
        self.last_command = ""
    
    def start(self):
        if not self.available or self.running:
            return
        
        self.running = True
        self.thread = Thread(target=self._listen_loop, daemon=True)
        self.thread.start()
    
    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()
    
    def _listen_loop(self):
        while self.running:
            try:
                with self.microphone as source:
                    self.recognizer.adjust_for_ambient_noise(source)
                    audio = self.recognizer.listen(source, timeout=1, phrase_time_limit=1)
                
                text = self.recognizer.recognize_google(audio, language='zh-CN')
                self.last_command = text
                
                if "向上" in text or "上" in text:
                    self.last_command = "up"
                elif "向下" in text or "下" in text:
                    self.last_command = "down"
                elif "向左" in text or "左" in text:
                    self.last_command = "left"
                elif "向右" in text or "右" in text:
                    self.last_command = "right"
                elif "暂停" in text:
                    self.last_command = "pause"
                elif "开始" in text:
                    self.last_command = "start"
            
            except:
                self.last_command = ""
            
            time.sleep(0.1)
    
    def get_command(self) -> str:
        command = self.last_command
        self.last_command = ""
        return command


if __name__ == "__main__":
    if GESTURE_AVAILABLE:
        tracker = HeadTracker()
        if tracker.is_available():
            tracker.debug_mode = True
            tracker.start()
            
            try:
                while True:
                    direction = tracker.get_direction()
                    print(f"Direction: {direction}")
                    time.sleep(0.1)
            except KeyboardInterrupt:
                tracker.stop()
                cv2.destroyAllWindows()
        else:
            print("Camera not available")
    else:
        print("Gesture control not available - install opencv-python and mediapipe")
