import pygame
import math
import random
import time
import json
import urllib.request
import urllib.error
from typing import List, Dict, Tuple, Optional, Set, Callable
from dataclasses import dataclass, field
from enum import Enum
from collections import deque
from abc import ABC, abstractmethod


class WaterTileType(Enum):
    DRY = "dry"
    SLIPPERY = "slippery"
    SHALLOW_WATER = "shallow"
    DEEP_WATER = "deep"
    GREEN_PLANT = "green_plant"


class AIStrategy(Enum):
    AGGRESSIVE_CHASE = "aggressive_chase"
    INTERCEPT = "intercept"
    DRIFT_OPPORTUNITY = "drift"
    DEFENSIVE = "defensive"
    AMBUSH = "ambush"
    CIRCLE_TRAP = "circle_trap"
    WAIT_AND_SEE = "wait_and_see"


class WeatherCondition(Enum):
    SUNNY = "sunny"
    CLOUDY = "cloudy"
    LIGHT_RAIN = "light_rain"
    HEAVY_RAIN = "heavy_rain"
    SNOW = "snow"
    SLEET = "sleet"


@dataclass
class PhysicsParams:
    friction_dry: float = 0.95
    friction_ice: float = 0.25
    friction_shallow: float = 0.6
    friction_deep: float = 0.35
    
    inertia_max_steps: int = 4
    inertia_decay_rate: float = 0.65
    
    control_response_dry: float = 1.0
    control_response_ice: float = 0.25
    control_response_shallow: float = 0.6
    control_response_deep: float = 0.4
    
    slip_angle_threshold: float = math.pi / 5
    max_slip_probability: float = 0.85
    
    water_wave_drag: float = 0.15
    water_turn_penalty: float = 0.3


@dataclass
class WeatherData:
    temperature: float = 15.0
    humidity: float = 50.0
    wind_speed: float = 5.0
    condition: WeatherCondition = WeatherCondition.SUNNY
    precipitation: float = 0.0
    last_update: float = 0.0


@dataclass
class PathNode:
    x: int
    y: int
    g: float = float('inf')
    h: float = 0.0
    f: float = float('inf')
    parent: Optional['PathNode'] = None
    direction: Optional[Tuple[int, int]] = None
    tile_type: WaterTileType = WaterTileType.DRY
    current_direction: Optional[Tuple[int, int]] = None
    inertia_remaining: int = 0
    expected_slip_prob: float = 0.0
    accumulated_risk: float = 0.0
    
    def __eq__(self, other):
        if isinstance(other, PathNode):
            return self.x == other.x and self.y == other.y
        return False
    
    def __hash__(self):
        return hash((self.x, self.y))


@dataclass
class DriftOpportunity:
    target_grid: Tuple[int, int]
    entry_grid: Tuple[int, int]
    exit_grid: Tuple[int, int]
    entry_direction: Tuple[int, int]
    optimal_exit_direction: Tuple[int, int]
    drift_length: int
    success_probability: float
    expected_reward: float
    risk_penalty: float
    net_value: float = 0.0
    
    def __post_init__(self):
        self.net_value = self.expected_reward - self.risk_penalty


@dataclass
class EnvironmentState:
    weather: WeatherData = field(default_factory=WeatherData)
    current_tile_frictions: Dict[Tuple[int, int], float] = field(default_factory=dict)
    global_friction_multiplier: float = 1.0
    melt_rate_multiplier: float = 1.0
    visibility: float = 1.0


class WeatherAPI(ABC):
    @abstractmethod
    def get_current_weather(self, city: str = "长春") -> Optional[WeatherData]:
        pass
    
    @abstractmethod
    def get_forecast(self, city: str = "长春", hours: int = 24) -> Optional[List[WeatherData]]:
        pass


class SimulatedWeatherAPI(WeatherAPI):
    def __init__(self):
        self.base_temperature = 8.0
        self.temperature_variation = 15.0
        self.last_update = 0.0
        self.current_condition = WeatherCondition.SUNNY
        self.condition_duration = 0
        self.condition_transitions = {
            WeatherCondition.SUNNY: [WeatherCondition.SUNNY, WeatherCondition.CLOUDY, WeatherCondition.LIGHT_RAIN],
            WeatherCondition.CLOUDY: [WeatherCondition.SUNNY, WeatherCondition.CLOUDY, WeatherCondition.LIGHT_RAIN, WeatherCondition.SNOW],
            WeatherCondition.LIGHT_RAIN: [WeatherCondition.CLOUDY, WeatherCondition.LIGHT_RAIN, WeatherCondition.HEAVY_RAIN],
            WeatherCondition.HEAVY_RAIN: [WeatherCondition.LIGHT_RAIN, WeatherCondition.HEAVY_RAIN, WeatherCondition.SLEET],
            WeatherCondition.SNOW: [WeatherCondition.CLOUDY, WeatherCondition.SNOW, WeatherCondition.SLEET],
            WeatherCondition.SLEET: [WeatherCondition.SNOW, WeatherCondition.SLEET, WeatherCondition.LIGHT_RAIN],
        }
    
    def get_current_weather(self, city: str = "长春") -> Optional[WeatherData]:
        current_time = time.time()
        
        if current_time - self.last_update > 300:
            self.last_update = current_time
            self._update_weather()
        
        hour_of_day = time.localtime().tm_hour
        day_factor = math.sin((hour_of_day - 6) * math.pi / 12)
        day_factor = max(0, day_factor)
        
        temperature = self.base_temperature + day_factor * self.temperature_variation
        temperature += random.uniform(-2.0, 2.0)
        
        humidity = self._calculate_humidity()
        wind_speed = self._calculate_wind_speed()
        precipitation = self._calculate_precipitation()
        
        return WeatherData(
            temperature=temperature,
            humidity=humidity,
            wind_speed=wind_speed,
            condition=self.current_condition,
            precipitation=precipitation,
            last_update=current_time
        )
    
    def _update_weather(self):
        self.condition_duration -= 1
        if self.condition_duration <= 0:
            transitions = self.condition_transitions.get(self.current_condition, [self.current_condition])
            self.current_condition = random.choice(transitions)
            self.condition_duration = random.randint(2, 6)
        
        if self.current_condition in [WeatherCondition.SNOW, WeatherCondition.SLEET]:
            self.base_temperature = max(-5.0, min(2.0, self.base_temperature + random.uniform(-1.0, 0.5)))
        elif self.current_condition in [WeatherCondition.HEAVY_RAIN, WeatherCondition.LIGHT_RAIN]:
            self.base_temperature = max(5.0, min(15.0, self.base_temperature + random.uniform(-0.5, 1.0)))
        else:
            self.base_temperature = max(-3.0, min(18.0, self.base_temperature + random.uniform(-0.3, 0.3)))
    
    def _calculate_humidity(self) -> float:
        base_humidity = {
            WeatherCondition.SUNNY: 35.0,
            WeatherCondition.CLOUDY: 55.0,
            WeatherCondition.LIGHT_RAIN: 75.0,
            WeatherCondition.HEAVY_RAIN: 90.0,
            WeatherCondition.SNOW: 65.0,
            WeatherCondition.SLEET: 80.0,
        }
        return base_humidity.get(self.current_condition, 50.0) + random.uniform(-10.0, 10.0)
    
    def _calculate_wind_speed(self) -> float:
        base_wind = {
            WeatherCondition.SUNNY: 3.0,
            WeatherCondition.CLOUDY: 6.0,
            WeatherCondition.LIGHT_RAIN: 8.0,
            WeatherCondition.HEAVY_RAIN: 15.0,
            WeatherCondition.SNOW: 10.0,
            WeatherCondition.SLEET: 12.0,
        }
        return base_wind.get(self.current_condition, 5.0) + random.uniform(-2.0, 5.0)
    
    def _calculate_precipitation(self) -> float:
        precip_values = {
            WeatherCondition.SUNNY: 0.0,
            WeatherCondition.CLOUDY: 0.0,
            WeatherCondition.LIGHT_RAIN: 2.5,
            WeatherCondition.HEAVY_RAIN: 12.0,
            WeatherCondition.SNOW: 4.0,
            WeatherCondition.SLEET: 6.0,
        }
        base = precip_values.get(self.current_condition, 0.0)
        return base * random.uniform(0.8, 1.2)
    
    def get_forecast(self, city: str = "长春", hours: int = 24) -> Optional[List[WeatherData]]:
        forecast = []
        current_temp = self.base_temperature
        
        for hour in range(hours):
            day_factor = math.sin((hour + time.localtime().tm_hour - 6) * math.pi / 12)
            day_factor = max(0, day_factor)
            
            temp = current_temp + day_factor * self.temperature_variation
            temp += random.uniform(-1.5, 1.5)
            
            condition = random.choice(list(WeatherCondition))
            
            forecast.append(WeatherData(
                temperature=temp,
                humidity=50.0 + random.uniform(-15.0, 15.0),
                wind_speed=5.0 + random.uniform(-3.0, 8.0),
                condition=condition,
                precipitation=random.uniform(0.0, 10.0) if condition in [WeatherCondition.LIGHT_RAIN, WeatherCondition.HEAVY_RAIN, WeatherCondition.SNOW, WeatherCondition.SLEET] else 0.0,
                last_update=time.time() + hour * 3600
            ))
            
            if condition in [WeatherCondition.SNOW, WeatherCondition.SLEET]:
                current_temp = max(-5.0, current_temp + random.uniform(-0.5, 0.2))
            elif condition == WeatherCondition.SUNNY:
                current_temp = min(15.0, current_temp + random.uniform(0.0, 0.5))
        
        return forecast


class RealWeatherAPI(WeatherAPI):
    def __init__(self, api_key: str = ""):
        self.api_key = api_key
        self.base_url = "http://wttr.in/{}?format=j1"
        self.last_data: Optional[WeatherData] = None
        self.cache_duration = 300
    
    def get_current_weather(self, city: str = "长春") -> Optional[WeatherData]:
        try:
            url = self.base_url.format(city)
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            response = urllib.request.urlopen(req, timeout=10)
            data = json.loads(response.read().decode('utf-8'))
            
            current = data.get('current_condition', [{}])[0]
            
            temp_c = float(current.get('temp_C', 15))
            humidity = float(current.get('humidity', 50))
            wind_speed = float(current.get('windspeedKmph', 10)) * 0.2778
            
            weather_code = current.get('weatherCode', '113')
            condition = self._code_to_condition(weather_code)
            
            weather_data = WeatherData(
                temperature=temp_c,
                humidity=humidity,
                wind_speed=wind_speed,
                condition=condition,
                precipitation=0.0,
                last_update=time.time()
            )
            
            self.last_data = weather_data
            return weather_data
            
        except (urllib.error.URLError, json.JSONDecodeError, KeyError) as e:
            print(f"Weather API error: {e}")
            if self.last_data:
                return self.last_data
            return None
    
    def _code_to_condition(self, code: str) -> WeatherCondition:
        code_map = {
            '113': WeatherCondition.SUNNY,
            '116': WeatherCondition.CLOUDY,
            '119': WeatherCondition.CLOUDY,
            '122': WeatherCondition.CLOUDY,
            '143': WeatherCondition.CLOUDY,
            '176': WeatherCondition.LIGHT_RAIN,
            '179': WeatherCondition.SLEET,
            '182': WeatherCondition.SLEET,
            '185': WeatherCondition.LIGHT_RAIN,
            '200': WeatherCondition.HEAVY_RAIN,
            '227': WeatherCondition.SNOW,
            '230': WeatherCondition.SNOW,
            '248': WeatherCondition.CLOUDY,
            '260': WeatherCondition.CLOUDY,
            '263': WeatherCondition.LIGHT_RAIN,
            '266': WeatherCondition.LIGHT_RAIN,
            '281': WeatherCondition.LIGHT_RAIN,
            '284': WeatherCondition.LIGHT_RAIN,
            '293': WeatherCondition.LIGHT_RAIN,
            '296': WeatherCondition.LIGHT_RAIN,
            '299': WeatherCondition.HEAVY_RAIN,
            '302': WeatherCondition.HEAVY_RAIN,
            '305': WeatherCondition.HEAVY_RAIN,
            '308': WeatherCondition.HEAVY_RAIN,
            '311': WeatherCondition.LIGHT_RAIN,
            '314': WeatherCondition.HEAVY_RAIN,
            '317': WeatherCondition.SLEET,
            '320': WeatherCondition.SNOW,
            '323': WeatherCondition.SNOW,
            '326': WeatherCondition.SNOW,
            '329': WeatherCondition.SNOW,
            '332': WeatherCondition.SNOW,
            '335': WeatherCondition.SNOW,
            '338': WeatherCondition.SNOW,
            '350': WeatherCondition.SLEET,
            '353': WeatherCondition.LIGHT_RAIN,
            '356': WeatherCondition.HEAVY_RAIN,
            '359': WeatherCondition.HEAVY_RAIN,
            '362': WeatherCondition.SLEET,
            '365': WeatherCondition.SLEET,
            '368': WeatherCondition.SNOW,
            '371': WeatherCondition.SNOW,
            '374': WeatherCondition.SLEET,
            '377': WeatherCondition.SLEET,
            '386': WeatherCondition.SLEET,
            '389': WeatherCondition.HEAVY_RAIN,
            '392': WeatherCondition.SNOW,
            '395': WeatherCondition.SNOW,
        }
        return code_map.get(code, WeatherCondition.SUNNY)
    
    def get_forecast(self, city: str = "长春", hours: int = 24) -> Optional[List[WeatherData]]:
        return None


class EnvironmentManager:
    def __init__(self, use_real_api: bool = False, api_key: str = ""):
        if use_real_api:
            self.weather_api = RealWeatherAPI(api_key)
        else:
            self.weather_api = SimulatedWeatherAPI()
        
        self.current_weather: Optional[WeatherData] = None
        self.environment_state = EnvironmentState()
        self.weather_callbacks: List[Callable[[WeatherData], None]] = []
        
        self.ice_melt_base_rate = 0.0005
        self.ice_melt_temp_threshold = 2.0
        
        self.tile_cache: Dict[Tuple[int, int], Tuple[WaterTileType, float]] = {}
        self.cache_time = 0
    
    def update(self):
        new_weather = self.weather_api.get_current_weather("长春")
        
        if new_weather:
            weather_changed = (self.current_weather is None or 
                             self.current_weather.condition != new_weather.condition or
                             abs(self.current_weather.temperature - new_weather.temperature) > 1.0)
            
            self.current_weather = new_weather
            self._update_environment_state()
            
            if weather_changed:
                for callback in self.weather_callbacks:
                    callback(new_weather)
    
    def _update_environment_state(self):
        if not self.current_weather:
            return
        
        weather = self.current_weather
        
        friction_multiplier = 1.0
        if weather.condition in [WeatherCondition.LIGHT_RAIN, WeatherCondition.CLOUDY]:
            friction_multiplier = 0.85
        elif weather.condition in [WeatherCondition.HEAVY_RAIN, WeatherCondition.SLEET]:
            friction_multiplier = 0.65
        elif weather.condition == WeatherCondition.SNOW:
            friction_multiplier = 0.55
        
        self.environment_state.global_friction_multiplier = friction_multiplier
        
        temp_factor = max(0.0, (weather.temperature - self.ice_melt_temp_threshold) / 15.0)
        temp_factor = min(2.0, temp_factor)
        
        precip_factor = 0.0
        if weather.condition in [WeatherCondition.LIGHT_RAIN, WeatherCondition.HEAVY_RAIN]:
            precip_factor = weather.precipitation / 10.0
        elif weather.condition in [WeatherCondition.SLEET, WeatherCondition.SNOW]:
            if weather.temperature > 0:
                precip_factor = weather.precipitation / 15.0
        
        self.environment_state.melt_rate_multiplier = 1.0 + temp_factor + precip_factor
        
        visibility = 1.0
        if weather.condition in [WeatherCondition.CLOUDY]:
            visibility = 0.9
        elif weather.condition in [WeatherCondition.LIGHT_RAIN, WeatherCondition.SLEET]:
            visibility = 0.75
        elif weather.condition in [WeatherCondition.HEAVY_RAIN, WeatherCondition.SNOW]:
            visibility = 0.5
        
        self.environment_state.visibility = visibility
    
    def get_tile_friction(self, grid_x: int, grid_y: int, 
                          tile_type: WaterTileType) -> float:
        base_friction = self._get_base_friction(tile_type)
        return base_friction * self.environment_state.global_friction_multiplier
    
    def _get_base_friction(self, tile_type: WaterTileType) -> float:
        friction_map = {
            WaterTileType.DRY: 0.95,
            WaterTileType.SLIPPERY: 0.25,
            WaterTileType.SHALLOW_WATER: 0.6,
            WaterTileType.DEEP_WATER: 0.35,
            WaterTileType.GREEN_PLANT: 0.9,
        }
        return friction_map.get(tile_type, 0.95)
    
    def get_melt_rate(self) -> float:
        return self.ice_melt_base_rate * self.environment_state.melt_rate_multiplier
    
    def get_control_response(self, tile_type: WaterTileType) -> float:
        response_map = {
            WaterTileType.DRY: 1.0,
            WaterTileType.SLIPPERY: 0.25,
            WaterTileType.SHALLOW_WATER: 0.6,
            WaterTileType.DEEP_WATER: 0.4,
            WaterTileType.GREEN_PLANT: 1.0,
        }
        base = response_map.get(tile_type, 1.0)
        return base * self.environment_state.global_friction_multiplier
    
    def get_slip_probability(self, current_dir: Tuple[int, int], 
                             target_dir: Tuple[int, int],
                             tile_type: WaterTileType,
                             physics_params: PhysicsParams) -> float:
        if tile_type != WaterTileType.SLIPPERY:
            return 0.0
        
        angle_current = math.atan2(current_dir[1], current_dir[0])
        angle_target = math.atan2(target_dir[1], target_dir[0])
        angle_diff = abs(angle_current - angle_target)
        angle_diff = min(angle_diff, 2 * math.pi - angle_diff)
        
        if angle_diff <= physics_params.slip_angle_threshold:
            base_prob = 0.1
        else:
            base_prob = physics_params.max_slip_probability * (angle_diff / math.pi)
        
        weather_factor = self.environment_state.global_friction_multiplier
        adjusted_prob = base_prob * (1.0 + (1.0 - weather_factor))
        
        return min(physics_params.max_slip_probability, adjusted_prob)
    
    def get_estimated_inertia(self, tile_type: WaterTileType,
                              current_dir: Tuple[int, int],
                              physics_params: PhysicsParams) -> int:
        if tile_type != WaterTileType.SLIPPERY:
            return 0
        
        base_inertia = physics_params.inertia_max_steps
        
        weather_factor = self.environment_state.global_friction_multiplier
        if weather_factor < 0.7:
            adjusted = int(base_inertia * (1.0 + (1.0 - weather_factor)))
            return min(base_inertia + 2, adjusted)
        
        return base_inertia
    
    def subscribe_to_weather_changes(self, callback: Callable[[WeatherData], None]):
        self.weather_callbacks.append(callback)
    
    def get_weather_display_info(self) -> Dict:
        if not self.current_weather:
            return {'condition': '未知', 'temp': 0.0, 'icon': '❓'}
        
        weather = self.current_weather
        icons = {
            WeatherCondition.SUNNY: '☀️',
            WeatherCondition.CLOUDY: '⛅',
            WeatherCondition.LIGHT_RAIN: '🌧️',
            WeatherCondition.HEAVY_RAIN: '🌧️',
            WeatherCondition.SNOW: '❄️',
            WeatherCondition.SLEET: '🌨️',
        }
        
        condition_names = {
            WeatherCondition.SUNNY: '晴',
            WeatherCondition.CLOUDY: '多云',
            WeatherCondition.LIGHT_RAIN: '小雨',
            WeatherCondition.HEAVY_RAIN: '大雨',
            WeatherCondition.SNOW: '雪',
            WeatherCondition.SLEET: '雨夹雪',
        }
        
        return {
            'condition': condition_names.get(weather.condition, '未知'),
            'temp': weather.temperature,
            'humidity': weather.humidity,
            'wind_speed': weather.wind_speed,
            'icon': icons.get(weather.condition, '❓'),
            'visibility': self.environment_state.visibility,
            'melt_rate': self.environment_state.melt_rate_multiplier,
        }


class PhysicsAwarePathFinder:
    def __init__(self, grid_width: int, grid_height: int, block_size: int,
                 physics_params: PhysicsParams = None,
                 env_manager: EnvironmentManager = None):
        self.grid_width = grid_width
        self.grid_height = grid_height
        self.block_size = block_size
        self.physics = physics_params or PhysicsParams()
        self.env_manager = env_manager
        
        self.tile_types: Dict[Tuple[int, int], WaterTileType] = {}
        self.obstacles: Set[Tuple[int, int]] = set()
    
    def set_map_features(self, tile_types: Dict[Tuple[int, int], WaterTileType],
                          obstacles: Set[Tuple[int, int]]):
        self.tile_types = tile_types.copy()
        self.obstacles = obstacles.copy()
    
    def get_tile_type(self, grid_x: int, grid_y: int) -> WaterTileType:
        return self.tile_types.get((grid_x, grid_y), WaterTileType.DRY)
    
    def is_valid_position(self, grid_x: int, grid_y: int) -> bool:
        if not (0 < grid_x < self.grid_width - 1 and 0 < grid_y < self.grid_height - 1):
            return False
        if (grid_x, grid_y) in self.obstacles:
            return False
        tile_type = self.get_tile_type(grid_x, grid_y)
        if tile_type == WaterTileType.GREEN_PLANT:
            return False
        return True
    
    def calculate_move_cost(self, from_x: int, from_y: int,
                            to_x: int, to_y: int,
                            current_direction: Tuple[int, int],
                            target_direction: Tuple[int, int],
                            inertia_remaining: int) -> Tuple[float, float]:
        tile_type = self.get_tile_type(to_x, to_y)
        
        base_cost = 1.0
        
        if self.env_manager:
            friction = self.env_manager.get_tile_friction(to_x, to_y, tile_type)
            response = self.env_manager.get_control_response(tile_type)
        else:
            friction_map = {
                WaterTileType.DRY: 0.95,
                WaterTileType.SLIPPERY: 0.25,
                WaterTileType.SHALLOW_WATER: 0.6,
                WaterTileType.DEEP_WATER: 0.35,
                WaterTileType.GREEN_PLANT: 0.9,
            }
            friction = friction_map.get(tile_type, 0.95)
            response = 1.0 if tile_type == WaterTileType.DRY else 0.6
        
        if friction < 0.5:
            base_cost *= (1.5 - friction)
        
        is_turn = (current_direction != target_direction)
        slip_prob = 0.0
        
        if is_turn and tile_type == WaterTileType.SLIPPERY:
            if self.env_manager:
                slip_prob = self.env_manager.get_slip_probability(
                    current_direction, target_direction, tile_type, self.physics
                )
            else:
                angle_current = math.atan2(current_direction[1], current_direction[0])
                angle_target = math.atan2(target_direction[1], target_direction[0])
                angle_diff = abs(angle_current - angle_target)
                angle_diff = min(angle_diff, 2 * math.pi - angle_diff)
                
                if angle_diff > math.pi / 5:
                    slip_prob = 0.85 * (angle_diff / math.pi)
            
            base_cost += slip_prob * 5.0
        
        if tile_type in [WaterTileType.SHALLOW_WATER, WaterTileType.DEEP_WATER]:
            base_cost *= 1.3
            
            if is_turn:
                base_cost += 1.5
        
        risk_penalty = 0.0
        if tile_type == WaterTileType.SLIPPERY:
            risk_penalty = 0.5
        elif tile_type == WaterTileType.DEEP_WATER:
            risk_penalty = 0.3
        
        return base_cost, risk_penalty
    
    def predict_glide_path(self, start_x: int, start_y: int,
                           initial_direction: Tuple[int, int],
                           start_tile: WaterTileType) -> List[Tuple[int, int]]:
        path = []
        current_x, current_y = start_x, start_y
        current_dir = initial_direction
        
        if self.env_manager:
            estimated_inertia = self.env_manager.get_estimated_inertia(
                start_tile, initial_direction, self.physics
            )
        else:
            estimated_inertia = self.physics.inertia_max_steps if start_tile == WaterTileType.SLIPPERY else 0
        
        remaining_inertia = estimated_inertia
        
        while remaining_inertia > 0:
            current_x += current_dir[0]
            current_y += current_dir[1]
            
            if not self.is_valid_position(current_x, current_y):
                break
            
            path.append((current_x, current_y))
            
            tile_type = self.get_tile_type(current_x, current_y)
            
            if tile_type == WaterTileType.SLIPPERY:
                remaining_inertia = int(remaining_inertia * self.physics.inertia_decay_rate)
            else:
                remaining_inertia = 0
        
        return path
    
    def find_drift_opportunities(self, hunter_x: int, hunter_y: int,
                                  hunter_dir: Tuple[int, int],
                                  food_positions: List[Tuple[int, int]],
                                  obstacles: Set[Tuple[int, int]]) -> List[DriftOpportunity]:
        opportunities = []
        
        hunter_tile = self.get_tile_type(hunter_x, hunter_y)
        
        for food in food_positions:
            path_to_food = self.simple_path_find(hunter_x, hunter_y, food[0], food[1], obstacles)
            
            if not path_to_food or len(path_to_food) < 2:
                continue
            
            ice_segments = []
            for i, pos in enumerate(path_to_food):
                tile_type = self.get_tile_type(pos[0], pos[1])
                if tile_type == WaterTileType.SLIPPERY:
                    ice_segments.append((i, pos))
            
            if len(ice_segments) < 2:
                continue
            
            for start_idx in range(len(ice_segments) - 1):
                entry_pos = ice_segments[start_idx][1]
                exit_idx = min(start_idx + 1, len(ice_segments) - 1)
                exit_pos = ice_segments[exit_idx][1]
                
                if start_idx > 0:
                    before_pos = path_to_food[ice_segments[start_idx][0] - 1]
                    entry_dir = (entry_pos[0] - before_pos[0], entry_pos[1] - before_pos[1])
                else:
                    entry_dir = hunter_dir
                
                after_idx = ice_segments[exit_idx][0] + 1
                if after_idx < len(path_to_food):
                    after_pos = path_to_food[after_idx]
                    optimal_exit_dir = (after_pos[0] - exit_pos[0], after_pos[1] - exit_pos[1])
                else:
                    optimal_exit_dir = entry_dir
                
                drift_length = exit_idx - start_idx + 1
                
                if self.env_manager:
                    slip_prob = self.env_manager.get_slip_probability(
                        entry_dir, optimal_exit_dir, WaterTileType.SLIPPERY, self.physics
                    )
                else:
                    angle_current = math.atan2(entry_dir[1], entry_dir[0])
                    angle_target = math.atan2(optimal_exit_dir[1], optimal_exit_dir[0])
                    angle_diff = abs(angle_current - angle_target)
                    angle_diff = min(angle_diff, 2 * math.pi - angle_diff)
                    
                    if angle_diff <= math.pi / 5:
                        slip_prob = 0.1
                    else:
                        slip_prob = 0.85 * (angle_diff / math.pi)
                
                success_prob = 1.0 - slip_prob
                
                distance_to_food = len(path_to_food) - ice_segments[exit_idx][0]
                base_reward = 100.0 + (drift_length * 15.0) + (max(0, 10 - distance_to_food) * 5.0)
                expected_reward = base_reward * success_prob
                
                risk_penalty = (1.0 - success_prob) * 80.0
                
                if drift_length >= 2:
                    opportunity = DriftOpportunity(
                        target_grid=food,
                        entry_grid=entry_pos,
                        exit_grid=exit_pos,
                        entry_direction=entry_dir,
                        optimal_exit_direction=optimal_exit_dir,
                        drift_length=drift_length,
                        success_probability=success_prob,
                        expected_reward=expected_reward,
                        risk_penalty=risk_penalty
                    )
                    opportunities.append(opportunity)
        
        opportunities.sort(key=lambda o: o.net_value, reverse=True)
        return opportunities
    
    def simple_path_find(self, start_x: int, start_y: int,
                          goal_x: int, goal_y: int,
                          obstacles: Set[Tuple[int, int]]) -> Optional[List[Tuple[int, int]]]:
        if start_x == goal_x and start_y == goal_y:
            return []
        
        open_set = set()
        open_set.add((start_x, start_y))
        
        came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
        g_score: Dict[Tuple[int, int], float] = {}
        f_score: Dict[Tuple[int, int], float] = {}
        
        g_score[(start_x, start_y)] = 0.0
        f_score[(start_x, start_y)] = abs(goal_x - start_x) + abs(goal_y - start_y)
        
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        while open_set:
            current = min(open_set, key=lambda pos: f_score.get(pos, float('inf')))
            cx, cy = current
            
            if cx == goal_x and cy == goal_y:
                path = []
                while current in came_from:
                    path.append(current)
                    current = came_from[current]
                path.reverse()
                return path
            
            open_set.remove(current)
            
            for dx, dy in directions:
                nx, ny = cx + dx, cy + dy
                
                if not (0 < nx < self.grid_width - 1 and 0 < ny < self.grid_height - 1):
                    continue
                if (nx, ny) in obstacles:
                    continue
                
                tentative_g = g_score[current] + 1.0
                
                if tentative_g < g_score.get((nx, ny), float('inf')):
                    came_from[(nx, ny)] = current
                    g_score[(nx, ny)] = tentative_g
                    f_score[(nx, ny)] = tentative_g + abs(goal_x - nx) + abs(goal_y - ny)
                    
                    if (nx, ny) not in open_set:
                        open_set.add((nx, ny))
        
        return None
    
    def physics_aware_a_star(self, start_x: int, start_y: int,
                               goal_x: int, goal_y: int,
                               start_direction: Tuple[int, int],
                               obstacles: Set[Tuple[int, int]]) -> Optional[List[Tuple[int, int]]]:
        if start_x == goal_x and start_y == goal_y:
            return []
        
        start_tile = self.get_tile_type(start_x, start_y)
        
        start_node = PathNode(
            x=start_x, y=start_y,
            g=0.0,
            h=abs(goal_x - start_x) + abs(goal_y - start_y),
            tile_type=start_tile,
            current_direction=start_direction,
            inertia_remaining=self.physics.inertia_max_steps if start_tile == WaterTileType.SLIPPERY else 0
        )
        start_node.f = start_node.h
        
        open_set = {start_node}
        closed_set = set()
        came_from: Dict[PathNode, PathNode] = {}
        
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        while open_set:
            current = min(open_set, key=lambda n: n.f)
            
            if current.x == goal_x and current.y == goal_y:
                path = []
                while current in came_from:
                    path.append((current.x, current.y))
                    current = came_from[current]
                path.reverse()
                return path
            
            open_set.remove(current)
            closed_set.add(current)
            
            for direction in directions:
                if current.current_direction:
                    is_opposite = (current.current_direction[0] == -direction[0] and 
                                   current.current_direction[1] == -direction[1])
                    if is_opposite:
                        continue
                
                new_x = current.x + direction[0]
                new_y = current.y + direction[1]
                
                if not self.is_valid_position(new_x, new_y):
                    continue
                if (new_x, new_y) in obstacles:
                    continue
                
                new_tile_type = self.get_tile_type(new_x, new_y)
                
                move_cost, risk = self.calculate_move_cost(
                    current.x, current.y,
                    new_x, new_y,
                    current.current_direction or direction,
                    direction,
                    current.inertia_remaining
                )
                
                new_inertia = 0
                if new_tile_type == WaterTileType.SLIPPERY:
                    if current.current_direction == direction:
                        if current.inertia_remaining > 0:
                            new_inertia = int(current.inertia_remaining * self.physics.inertia_decay_rate)
                        else:
                            if self.env_manager:
                                new_inertia = self.env_manager.get_estimated_inertia(
                                    new_tile_type, direction, self.physics
                                )
                            else:
                                new_inertia = self.physics.inertia_max_steps
                
                neighbor = PathNode(
                    x=new_x, y=new_y,
                    tile_type=new_tile_type,
                    current_direction=direction,
                    inertia_remaining=new_inertia,
                    accumulated_risk=current.accumulated_risk + risk
                )
                
                if neighbor in closed_set:
                    continue
                
                tentative_g = current.g + move_cost + risk
                
                tentative_g += neighbor.accumulated_risk * 0.5
                
                if tentative_g < neighbor.g:
                    came_from[neighbor] = current
                    neighbor.g = tentative_g
                    neighbor.h = abs(goal_x - new_x) + abs(goal_y - new_y)
                    
                    visibility_factor = 1.0
                    if self.env_manager:
                        visibility_factor = self.env_manager.environment_state.visibility
                    neighbor.h /= visibility_factor
                    
                    neighbor.f = neighbor.g + neighbor.h
                    
                    if neighbor not in open_set:
                        open_set.add(neighbor)
        
        return None


class AdvancedEnvironmentAIController:
    def __init__(self, difficulty: float = 0.95,
                 path_finder: PhysicsAwarePathFinder = None,
                 env_manager: EnvironmentManager = None):
        self.difficulty = difficulty
        self.path_finder = path_finder
        self.env_manager = env_manager
        
        self.current_strategy = AIStrategy.AGGRESSIVE_CHASE
        self.consecutive_drifts = 0
        self.memory = deque(maxlen=200)
        
        self.last_decision_time = 0
        self.decision_cooldown = 150
        
        self.weather_aware = True
        self.last_weather_condition = None
        self.strategy_adaptations = {}
    
    def set_path_finder(self, path_finder: PhysicsAwarePathFinder):
        self.path_finder = path_finder
    
    def set_environment_manager(self, env_manager: EnvironmentManager):
        self.env_manager = env_manager
    
    def on_weather_change(self, weather: WeatherData):
        if self.last_weather_condition is None:
            self.last_weather_condition = weather.condition
            return
        
        if weather.condition != self.last_weather_condition:
            self.last_weather_condition = weather.condition
            self._adapt_strategy_to_weather(weather)
    
    def _adapt_strategy_to_weather(self, weather: WeatherData):
        adaptations = {
            WeatherCondition.SUNNY: {
                'preferred_strategies': [AIStrategy.AGGRESSIVE_CHASE, AIStrategy.INTERCEPT],
                'risk_tolerance': 0.3,
                'patience': 0.5,
            },
            WeatherCondition.CLOUDY: {
                'preferred_strategies': [AIStrategy.INTERCEPT, AIStrategy.AMBUSH],
                'risk_tolerance': 0.4,
                'patience': 0.6,
            },
            WeatherCondition.LIGHT_RAIN: {
                'preferred_strategies': [AIStrategy.DEFENSIVE, AIStrategy.WAIT_AND_SEE],
                'risk_tolerance': 0.2,
                'patience': 0.8,
            },
            WeatherCondition.HEAVY_RAIN: {
                'preferred_strategies': [AIStrategy.DEFENSIVE, AIStrategy.CIRCLE_TRAP],
                'risk_tolerance': 0.1,
                'patience': 0.9,
            },
            WeatherCondition.SNOW: {
                'preferred_strategies': [AIStrategy.DRIFT_OPPORTUNITY, AIStrategy.INTERCEPT],
                'risk_tolerance': 0.5,
                'patience': 0.7,
            },
            WeatherCondition.SLEET: {
                'preferred_strategies': [AIStrategy.AMBUSH, AIStrategy.WAIT_AND_SEE],
                'risk_tolerance': 0.25,
                'patience': 0.85,
            },
        }
        
        self.strategy_adaptations = adaptations.get(weather.condition, adaptations[WeatherCondition.SUNNY])
    
    def evaluate_move(self, hunter_snake, prey_snake, all_snakes,
                      display_width: int, display_height: int, block_size: int,
                      foods, obstacles: Set[Tuple[int, int]] = None) -> Optional[Tuple[int, int]]:
        if not prey_snake or not hunter_snake:
            return None
        
        current_time = pygame.time.get_ticks()
        if current_time - self.last_decision_time < self.decision_cooldown:
            return None
        
        self.last_decision_time = current_time
        
        if self.env_manager:
            self.env_manager.update()
        
        hunter_head = hunter_snake.get_head()
        prey_head = prey_snake.get_head()
        
        if not hunter_head or not prey_head:
            return None
        
        hunter_grid = (hunter_head.x // block_size, hunter_head.y // block_size)
        prey_grid = (prey_head.x // block_size, prey_head.y // block_size)
        
        if obstacles is None:
            obstacles = set()
        
        food_grids = [
            (food.get_rect().x // block_size, food.get_rect().y // block_size)
            for food in foods
        ]
        
        hunter_dir = (hunter_snake.direction.value[0], hunter_snake.direction.value[1])
        
        self._update_strategy(hunter_grid, prey_grid, hunter_dir, food_grids, obstacles)
        
        if self.current_strategy == AIStrategy.DRIFT_OPPORTUNITY and self.path_finder:
            drift_opps = self.path_finder.find_drift_opportunities(
                hunter_grid[0], hunter_grid[1],
                hunter_dir,
                food_grids,
                obstacles
            )
            
            if drift_opps:
                best_opp = drift_opps[0]
                
                if best_opp.success_probability > 0.4 and best_opp.net_value > 0:
                    self.consecutive_drifts += 1
                    return best_opp.entry_direction
        
        target = self._determine_target(hunter_grid, prey_grid, food_grids, obstacles)
        
        if self.path_finder:
            path = self.path_finder.physics_aware_a_star(
                hunter_grid[0], hunter_grid[1],
                target[0], target[1],
                hunter_dir,
                obstacles
            )
        else:
            path = self._simple_pathfind(hunter_grid, target, obstacles)
        
        if not path:
            return self._safe_direction(hunter_grid, hunter_dir, obstacles)
        
        next_grid = path[0] if path else hunter_grid
        
        new_direction = (
            next_grid[0] - hunter_grid[0],
            next_grid[1] - hunter_grid[1]
        )
        
        is_opposite = (hunter_dir[0] == -new_direction[0] and 
                      hunter_dir[1] == -new_direction[1])
        
        if is_opposite:
            return self._safe_direction(hunter_grid, hunter_dir, obstacles)
        
        if random.random() < self.difficulty:
            return new_direction
        
        return self._safe_direction(hunter_grid, hunter_dir, obstacles)
    
    def _update_strategy(self, hunter_grid, prey_grid, hunter_dir,
                          food_grids, obstacles):
        distance = abs(hunter_grid[0] - prey_grid[0]) + abs(hunter_grid[1] - prey_grid[1])
        
        if self.env_manager and self.path_finder:
            hunter_tile = self.path_finder.get_tile_type(hunter_grid[0], hunter_grid[1])
            prey_tile = self.path_finder.get_tile_type(prey_grid[0], prey_grid[1])
            
            if hunter_tile == WaterTileType.SLIPPERY or prey_tile == WaterTileType.SLIPPERY:
                drift_opps = self.path_finder.find_drift_opportunities(
                    hunter_grid[0], hunter_grid[1],
                    hunter_dir, food_grids, obstacles
                )
                
                if drift_opps and drift_opps[0].success_probability > 0.5:
                    self.current_strategy = AIStrategy.DRIFT_OPPORTUNITY
                    return
            
            if self.env_manager.current_weather:
                weather = self.env_manager.current_weather
                
                if weather.condition in [WeatherCondition.SNOW, WeatherCondition.SLEET]:
                    if distance < 5:
                        self.current_strategy = AIStrategy.DRIFT_OPPORTUNITY
                    else:
                        self.current_strategy = AIStrategy.INTERCEPT
                    return
                
                elif weather.condition in [WeatherCondition.HEAVY_RAIN, WeatherCondition.LIGHT_RAIN]:
                    if distance < 4:
                        self.current_strategy = AIStrategy.AGGRESSIVE_CHASE
                    else:
                        self.current_strategy = AIStrategy.DEFENSIVE
                    return
        
        if distance < 3:
            self.current_strategy = AIStrategy.AGGRESSIVE_CHASE
        elif distance < 8:
            self.current_strategy = AIStrategy.INTERCEPT
        else:
            self.current_strategy = AIStrategy.DEFENSIVE
        
        if hasattr(self, 'strategy_adaptations') and self.strategy_adaptations:
            preferred = self.strategy_adaptations.get('preferred_strategies', [])
            if preferred and random.random() < 0.7:
                self.current_strategy = random.choice(preferred)
    
    def _determine_target(self, hunter_grid, prey_grid, food_grids, obstacles):
        if self.current_strategy == AIStrategy.AGGRESSIVE_CHASE:
            return prey_grid
        
        elif self.current_strategy == AIStrategy.INTERCEPT:
            return self._predict_prey_position(prey_grid, (0, 0), 3)
        
        elif self.current_strategy == AIStrategy.DRIFT_OPPORTUNITY:
            if food_grids:
                nearest_food = min(
                    food_grids,
                    key=lambda f: abs(hunter_grid[0] - f[0]) + abs(hunter_grid[1] - f[1])
                )
                return nearest_food
            return prey_grid
        
        elif self.current_strategy == AIStrategy.DEFENSIVE:
            if food_grids:
                nearest_food = min(
                    food_grids,
                    key=lambda f: abs(hunter_grid[0] - f[0]) + abs(hunter_grid[1] - f[1])
                )
                
                prey_dist = abs(hunter_grid[0] - prey_grid[0]) + abs(hunter_grid[1] - prey_grid[1])
                food_dist = abs(hunter_grid[0] - nearest_food[0]) + abs(hunter_grid[1] - nearest_food[1])
                
                if food_dist < prey_dist / 2:
                    return nearest_food
            
            return prey_grid
        
        elif self.current_strategy == AIStrategy.AMBUSH:
            return self._find_ambush_point(hunter_grid, prey_grid, obstacles)
        
        elif self.current_strategy == AIStrategy.WAIT_AND_SEE:
            return prey_grid
        
        elif self.current_strategy == AIStrategy.CIRCLE_TRAP:
            return self._find_trap_point(hunter_grid, prey_grid, obstacles)
        
        return prey_grid
    
    def _predict_prey_position(self, prey_grid, direction, steps):
        return (prey_grid[0] + direction[0] * steps, prey_grid[1] + direction[1] * steps)
    
    def _find_ambush_point(self, hunter_grid, prey_grid, obstacles):
        candidates = [
            (prey_grid[0] - 3, prey_grid[1]),
            (prey_grid[0] + 3, prey_grid[1]),
            (prey_grid[0], prey_grid[1] - 3),
            (prey_grid[0], prey_grid[1] + 3),
        ]
        
        valid_candidates = []
        for candidate in candidates:
            if (candidate not in obstacles and 
                0 < candidate[0] < (self.path_finder.grid_width if self.path_finder else 50) - 1 and
                0 < candidate[1] < (self.path_finder.grid_height if self.path_finder else 35) - 1):
                valid_candidates.append(candidate)
        
        if valid_candidates:
            return min(valid_candidates, 
                      key=lambda c: abs(hunter_grid[0] - c[0]) + abs(hunter_grid[1] - c[1]))
        
        return prey_grid
    
    def _find_trap_point(self, hunter_grid, prey_grid, obstacles):
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        
        escape_routes = []
        for dx, dy in directions:
            test_pos = (prey_grid[0] + dx * 2, prey_grid[1] + dy * 2)
            if (test_pos not in obstacles and
                0 < test_pos[0] < (self.path_finder.grid_width if self.path_finder else 50) - 1 and
                0 < test_pos[1] < (self.path_finder.grid_height if self.path_finder else 35) - 1):
                escape_routes.append((test_pos, (dx, dy)))
        
        if escape_routes:
            best_block = max(escape_routes, 
                            key=lambda x: self._count_escape_blocked(x[0], prey_grid, obstacles))
            return best_block[0]
        
        return prey_grid
    
    def _count_escape_blocked(self, block_pos, prey_grid, obstacles):
        test_obstacles = obstacles.copy()
        test_obstacles.add(block_pos)
        
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        blocked = 0
        
        for dx, dy in directions:
            test_pos = (prey_grid[0] + dx, prey_grid[1] + dy)
            if test_pos in test_obstacles:
                blocked += 1
        
        return blocked
    
    def _simple_pathfind(self, start, goal, obstacles):
        if start == goal:
            return []
        
        dx = goal[0] - start[0]
        dy = goal[1] - start[1]
        
        path = []
        current = start
        
        while current != goal:
            if abs(dx) > abs(dy):
                if dx > 0:
                    next_step = (current[0] + 1, current[1])
                else:
                    next_step = (current[0] - 1, current[1])
            else:
                if dy > 0:
                    next_step = (current[0], current[1] + 1)
                else:
                    next_step = (current[0], current[1] - 1)
            
            if next_step in obstacles:
                alternatives = [
                    (current[0] + 1, current[1]),
                    (current[0] - 1, current[1]),
                    (current[0], current[1] + 1),
                    (current[0], current[1] - 1),
                ]
                
                for alt in alternatives:
                    if alt not in obstacles and alt != current:
                        next_step = alt
                        break
            
            path.append(next_step)
            current = next_step
            
            if len(path) > 50:
                return None
        
        return path
    
    def _safe_direction(self, current_grid, current_dir, obstacles):
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        safe = []
        for direction in directions:
            is_opposite = (current_dir[0] == -direction[0] and 
                          current_dir[1] == -direction[1])
            if is_opposite:
                continue
            
            next_pos = (current_grid[0] + direction[0], current_grid[1] + direction[1])
            if next_pos not in obstacles:
                safe.append(direction)
        
        if safe:
            return random.choice(safe)
        
        return current_dir


def main():
    pygame.init()
    
    env_manager = EnvironmentManager(use_real_api=False)
    env_manager.update()
    
    weather_info = env_manager.get_weather_display_info()
    print(f"长春天气: {weather_info['icon']} {weather_info['condition']}")
    print(f"温度: {weather_info['temp']}°C, 湿度: {weather_info['humidity']}%")
    print(f"风速: {weather_info['wind_speed']:.1f} m/s")
    print(f"消融速率倍率: {weather_info['melt_rate']:.2f}x")
    
    pygame.quit()


if __name__ == "__main__":
    main()
