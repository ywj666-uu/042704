#!/usr/bin/env python
import pygame
import time
import random
import math
import os
import sys
import pickle
from typing import List, Dict, Tuple, Optional, Set, Callable
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from abc import ABC, abstractmethod
import copy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False


class TacticalMode(Enum):
    DEFENSIVE_CIRCUIT = "defensive_circuit"
    AGGRESSIVE_DRIFT = "aggressive_drift"
    BALANCED_PROBE = "balanced_probe"
    OPPORTUNISTIC_HUNT = "opportunistic_hunt"
    RETREAT_RECOVER = "retreat_recover"


class TileState(Enum):
    FROZEN_SOLID = "frozen_solid"
    PARTIALLY_MELTED = "partially_melted"
    SLUSHY_WET = "slushy_wet"
    OPEN_WATER = "open_water"
    DRY_GROUND = "dry_ground"


@dataclass
class EnvironmentStateVector:
    temperature: float = 0.0
    temperature_delta: float = 0.0
    humidity: float = 50.0
    wind_speed: float = 5.0
    
    melt_rate: float = 0.0005
    overall_melt_progress: float = 0.0
    
    current_tile_friction: float = 0.9
    adjacent_tile_frictions: List[float] = field(default_factory=lambda: [0.9, 0.9, 0.9, 0.9])
    
    is_daytime: bool = True
    visibility: float = 1.0
    
    time_since_weather_change: float = 0.0
    
    def to_feature_vector(self) -> List[float]:
        return [
            self.temperature / 30.0,
            self.temperature_delta / 10.0,
            self.humidity / 100.0,
            self.wind_speed / 20.0,
            self.melt_rate * 100.0,
            self.overall_melt_progress,
            self.current_tile_friction,
            sum(self.adjacent_tile_frictions) / 4.0,
            1.0 if self.is_daytime else -1.0,
            self.visibility,
            min(self.time_since_weather_change / 3600.0, 1.0),
        ]
    
    def feature_dimension(self) -> int:
        return 11


@dataclass
class AgentAction:
    direction: Tuple[int, int]
    tactical_mode: TacticalMode
    drift_intent: bool = False
    risk_tolerance: float = 0.3
    expected_success_prob: float = 0.7
    
    action_value: float = 0.0


@dataclass
class Experience:
    state_vector: List[float]
    action: AgentAction
    reward: float
    next_state_vector: List[float]
    done: bool = False
    
    tactical_mode: TacticalMode = TacticalMode.BALANCED_PROBE
    temperature: float = 0.0
    melt_progress: float = 0.0


class TransitionBuffer:
    def __init__(self, capacity: int = 10000):
        self.capacity = capacity
        self.buffer: List[Experience] = []
        self.position = 0
    
    def push(self, experience: Experience):
        if len(self.buffer) < self.capacity:
            self.buffer.append(experience)
        else:
            self.buffer[self.position] = experience
        self.position = (self.position + 1) % self.capacity
    
    def sample(self, batch_size: int) -> List[Experience]:
        if len(self.buffer) < batch_size:
            return self.buffer
        return random.sample(self.buffer, batch_size)
    
    def __len__(self):
        return len(self.buffer)
    
    def save(self, filepath: str):
        try:
            with open(filepath, 'wb') as f:
                pickle.dump(self.buffer, f)
        except:
            pass
    
    def load(self, filepath: str):
        try:
            if os.path.exists(filepath):
                with open(filepath, 'rb') as f:
                    self.buffer = pickle.load(f)
                self.position = len(self.buffer) % self.capacity
        except:
            pass


class QValueNetwork:
    def __init__(self, state_dim: int, action_dim: int, hidden_dim: int = 64):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.hidden_dim = hidden_dim
        
        self.weights_1: List[List[float]] = []
        self.bias_1: List[float] = []
        self.weights_2: List[List[float]] = []
        self.bias_2: List[float] = []
        
        self._initialize_weights()
        
        self.learning_rate = 0.001
        self.gamma = 0.99
        self.epsilon = 1.0
        self.epsilon_decay = 0.995
        self.epsilon_min = 0.05
    
    def _initialize_weights(self):
        limit_1 = math.sqrt(6.0 / (self.state_dim + self.hidden_dim))
        self.weights_1 = [
            [random.uniform(-limit_1, limit_1) for _ in range(self.state_dim)]
            for _ in range(self.hidden_dim)
        ]
        self.bias_1 = [0.0 for _ in range(self.hidden_dim)]
        
        limit_2 = math.sqrt(6.0 / (self.hidden_dim + self.action_dim))
        self.weights_2 = [
            [random.uniform(-limit_2, limit_2) for _ in range(self.hidden_dim)]
            for _ in range(self.action_dim)
        ]
        self.bias_2 = [0.0 for _ in range(self.action_dim)]
    
    def _relu(self, x: float) -> float:
        return max(0.0, x)
    
    def _relu_derivative(self, x: float) -> float:
        return 1.0 if x > 0.0 else 0.0
    
    def forward(self, state: List[float]) -> List[float]:
        hidden = []
        for i in range(self.hidden_dim):
            val = 0.0
            for j in range(self.state_dim):
                val += self.weights_1[i][j] * state[j]
            val += self.bias_1[i]
            hidden.append(self._relu(val))
        
        outputs = []
        for i in range(self.action_dim):
            val = 0.0
            for j in range(self.hidden_dim):
                val += self.weights_2[i][j] * hidden[j]
            val += self.bias_2[i]
            outputs.append(val)
        
        return outputs, hidden
    
    def get_action(self, state: List[float], tactical_mode: TacticalMode = None) -> Tuple[int, float]:
        q_values, _ = self.forward(state)
        
        if random.random() < self.epsilon:
            action = random.randint(0, self.action_dim - 1)
            return action, q_values[action]
        
        mode_biases = self._get_tactical_biases(tactical_mode)
        
        adjusted_q = []
        for i, q in enumerate(q_values):
            adjusted_q.append(q + mode_biases[i])
        
        action = max(range(self.action_dim), key=lambda i: adjusted_q[i])
        return action, q_values[action]
    
    def _get_tactical_biases(self, tactical_mode: TacticalMode) -> List[float]:
        biases = [0.0] * self.action_dim
        
        if tactical_mode == TacticalMode.DEFENSIVE_CIRCUIT:
            for i in range(4):
                biases[i] = 0.2
        elif tactical_mode == TacticalMode.AGGRESSIVE_DRIFT:
            for i in range(4):
                biases[i] = random.uniform(-0.1, 0.3)
        elif tactical_mode == TacticalMode.OPPORTUNISTIC_HUNT:
            pass
        
        return biases
    
    def train_step(self, experiences: List[Experience]):
        if not experiences:
            return
        
        for exp in experiences:
            current_q, hidden = self.forward(exp.state_vector)
            next_q, _ = self.forward(exp.next_state_vector)
            
            target = exp.reward
            if not exp.done:
                target += self.gamma * max(next_q)
            
            action_idx = self._action_to_index(exp.action.direction)
            
            error = target - current_q[action_idx]
            
            for i in range(self.hidden_dim):
                for j in range(self.state_dim):
                    grad = error * self._relu_derivative(hidden[i]) * exp.state_vector[j]
                    self.weights_1[i][j] += self.learning_rate * grad
                
                grad_bias = error * self._relu_derivative(hidden[i])
                self.bias_1[i] += self.learning_rate * grad_bias
            
            for i in range(self.action_dim):
                if i == action_idx:
                    for j in range(self.hidden_dim):
                        grad = error * hidden[j]
                        self.weights_2[i][j] += self.learning_rate * grad
                    
                    self.bias_2[i] += self.learning_rate * error
        
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)
    
    def _action_to_index(self, direction: Tuple[int, int]) -> int:
        action_map = {
            (0, -1): 0,
            (0, 1): 1,
            (-1, 0): 2,
            (1, 0): 3,
        }
        return action_map.get(direction, random.randint(0, 3))
    
    def _index_to_action(self, index: int) -> Tuple[int, int]:
        actions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        return actions[index % 4]
    
    def save(self, filepath: str):
        try:
            data = {
                'weights_1': self.weights_1,
                'bias_1': self.bias_1,
                'weights_2': self.weights_2,
                'bias_2': self.bias_2,
                'epsilon': self.epsilon,
                'state_dim': self.state_dim,
                'action_dim': self.action_dim,
                'hidden_dim': self.hidden_dim,
            }
            with open(filepath, 'wb') as f:
                pickle.dump(data, f)
        except:
            pass
    
    def load(self, filepath: str):
        try:
            if os.path.exists(filepath):
                with open(filepath, 'rb') as f:
                    data = pickle.load(f)
                
                self.weights_1 = data['weights_1']
                self.bias_1 = data['bias_1']
                self.weights_2 = data['weights_2']
                self.bias_2 = data['bias_2']
                self.epsilon = data.get('epsilon', 0.5)
        except:
            pass


class ChangchunAprilEnvironment:
    def __init__(self):
        self.base_day_temp = 12.0
        self.base_night_temp = 2.0
        self.temperature_variation = 3.0
        
        self.day_start_hour = 5
        self.night_start_hour = 19
        
        self.melt_cycle_data: Dict[str, float] = {
            'frozen_solid_temp': -2.0,
            'partial_melt_temp': 3.0,
            'slushy_temp': 6.0,
            'open_water_temp': 10.0,
        }
        
        self.current_hour = 12
        self.simulated_days = 0
        self.hourly_time_scale = 0.1
    
    def get_current_temperature(self, hour: int = None) -> float:
        if hour is None:
            hour = self.current_hour
        
        if self.day_start_hour <= hour < self.night_start_hour:
            day_progress = (hour - self.day_start_hour) / (self.night_start_hour - self.day_start_hour)
            temp_swing = self.base_day_temp - self.base_night_temp
            temperature = self.base_night_temp + temp_swing * math.sin(day_progress * math.pi)
        else:
            if hour >= self.night_start_hour:
                night_progress = (hour - self.night_start_hour) / (24 - self.night_start_hour + self.day_start_hour)
            else:
                night_progress = (hour + 24 - self.night_start_hour) / (24 - self.night_start_hour + self.day_start_hour)
            
            temperature = self.base_day_temp - (self.base_day_temp - self.base_night_temp) * (1.0 + math.cos(night_progress * math.pi)) / 2.0
        
        temperature += random.uniform(-self.temperature_variation, self.temperature_variation)
        
        return temperature
    
    def get_temperature_delta(self, last_temp: float, current_temp: float) -> float:
        return current_temp - last_temp
    
    def get_tile_state(self, temperature: float, melt_progress: float) -> TileState:
        combined_factor = temperature * 0.6 + melt_progress * 30.0 * 0.4
        
        if combined_factor < self.melt_cycle_data['frozen_solid_temp']:
            return TileState.FROZEN_SOLID
        elif combined_factor < self.melt_cycle_data['partial_melt_temp']:
            return TileState.PARTIALLY_MELTED
        elif combined_factor < self.melt_cycle_data['slushy_temp']:
            return TileState.SLUSHY_WET
        elif combined_factor < self.melt_cycle_data['open_water_temp']:
            return TileState.OPEN_WATER
        else:
            return TileState.DRY_GROUND
    
    def get_friction_for_tile_state(self, tile_state: TileState) -> float:
        friction_map = {
            TileState.FROZEN_SOLID: 0.15,
            TileState.PARTIALLY_MELTED: 0.35,
            TileState.SLUSHY_WET: 0.55,
            TileState.OPEN_WATER: 0.75,
            TileState.DRY_GROUND: 0.95,
        }
        return friction_map.get(tile_state, 0.5)
    
    def advance_time(self, delta_seconds: float):
        hour_increment = delta_seconds * self.hourly_time_scale / 3600.0 * 1000
        self.current_hour = (self.current_hour + hour_increment) % 24
        
        if self.current_hour < hour_increment:
            self.simulated_days += 1
    
    def is_daytime(self) -> bool:
        return self.day_start_hour <= self.current_hour < self.night_start_hour
    
    def get_visibility(self, temperature: float, hour: int = None) -> float:
        if hour is None:
            hour = self.current_hour
        
        if self.is_daytime():
            base_visibility = 0.9
        else:
            base_visibility = 0.5
        
        if temperature < 0:
            base_visibility *= 0.8
        
        return min(1.0, max(0.2, base_visibility + random.uniform(-0.1, 0.1)))


class PerceptionActionLoop:
    def __init__(self, state_dim: int = 11, action_dim: int = 4):
        self.env_state = EnvironmentStateVector()
        self.changchun_env = ChangchunAprilEnvironment()
        
        self.transition_buffer = TransitionBuffer(capacity=10000)
        self.q_network = QValueNetwork(state_dim, action_dim, hidden_dim=64)
        
        self.current_tactical_mode = TacticalMode.BALANCED_PROBE
        self.last_state_vector: List[float] = []
        self.last_action: Optional[AgentAction] = None
        
        self.total_reward = 0.0
        self.episode_count = 0
        self.batch_size = 32
        self.update_frequency = 4
        self.step_counter = 0
        
        self.last_temperature = 8.0
        self.accumulated_rewards: Dict[TacticalMode, List[float]] = {
            mode: [] for mode in TacticalMode
        }
        
        self.model_path = "rl_agent_model.pkl"
        self.buffer_path = "rl_agent_buffer.pkl"
        
        self._load_if_exists()
    
    def _load_if_exists(self):
        if os.path.exists(self.model_path):
            self.q_network.load(self.model_path)
        if os.path.exists(self.buffer_path):
            self.transition_buffer.load(self.buffer_path)
    
    def save_state(self):
        self.q_network.save(self.model_path)
        self.transition_buffer.save(self.buffer_path)
    
    def perceive(self, 
                  environment_manager=None,
                  current_grid: Tuple[int, int] = None,
                  tile_types: Dict = None,
                  obstacles: Set = None) -> EnvironmentStateVector:
        state = EnvironmentStateVector()
        
        if self.changchun_env:
            current_temp = self.changchun_env.get_current_temperature()
            state.temperature = current_temp
            state.temperature_delta = self.changchun_env.get_temperature_delta(
                self.last_temperature, current_temp
            )
            self.last_temperature = current_temp
            
            state.is_daytime = self.changchun_env.is_daytime()
            state.visibility = self.changchun_env.get_visibility(current_temp)
        
        if environment_manager:
            weather = environment_manager.current_weather
            if weather:
                state.temperature = weather.temperature
                state.humidity = weather.humidity
                state.wind_speed = weather.wind_speed
                
                melt_info = environment_manager.get_melt_info()
                state.melt_rate = melt_info.get('melt_rate', 0.0005)
                state.overall_melt_progress = min(1.0, melt_info.get('progress', 0.0))
        
        if current_grid and tile_types:
            grid_x, grid_y = current_grid
            current_tile = tile_types.get((grid_x, grid_y), 'DRY')
            
            from env_aware_ai import WaterTileType, EnvironmentManager as EnvMan
            
            if environment_manager and isinstance(environment_manager, EnvMan):
                state.current_tile_friction = environment_manager.get_tile_friction(
                    grid_x, grid_y, current_tile
                )
            
            directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
            for i, (dx, dy) in enumerate(directions):
                adj_grid = (grid_x + dx, grid_y + dy)
                adj_tile = tile_types.get(adj_grid, current_tile)
                
                if environment_manager and isinstance(environment_manager, EnvMan):
                    friction = environment_manager.get_tile_friction(
                        grid_x + dx, grid_y + dy, adj_tile
                    )
                else:
                    tile_friction_map = {
                        'DRY': 0.9,
                        'SLIPPERY': 0.3,
                        'SHALLOW_WATER': 0.7,
                        'DEEP_WATER': 0.5,
                    }
                    friction = tile_friction_map.get(str(adj_tile), 0.5)
                
                state.adjacent_tile_frictions[i] = friction
        
        self.env_state = state
        return state
    
    def decide(self, 
               state_vector: List[float] = None,
               tactical_mode: TacticalMode = None) -> AgentAction:
        if state_vector is None:
            state_vector = self.env_state.to_feature_vector()
        
        if tactical_mode is None:
            tactical_mode = self.current_tactical_mode
        
        action_idx, action_value = self.q_network.get_action(state_vector, tactical_mode)
        
        action_direction = self.q_network._index_to_action(action_idx)
        
        drift_intent = self._should_drift(tactical_mode, state_vector)
        risk_tolerance = self._calculate_risk_tolerance(tactical_mode, state_vector)
        success_prob = self._predict_success_probability(action_direction, state_vector)
        
        action = AgentAction(
            direction=action_direction,
            tactical_mode=tactical_mode,
            drift_intent=drift_intent,
            risk_tolerance=risk_tolerance,
            expected_success_prob=success_prob,
            action_value=action_value
        )
        
        self.last_state_vector = state_vector
        self.last_action = action
        
        return action
    
    def _should_drift(self, tactical_mode: TacticalMode, state_vector: List[float]) -> bool:
        if tactical_mode == TacticalMode.AGGRESSIVE_DRIFT:
            return random.random() < 0.6
        
        friction = state_vector[6] if len(state_vector) > 6 else 0.5
        
        if friction < 0.4:
            melt_progress = state_vector[5] if len(state_vector) > 5 else 0.5
            
            if tactical_mode == TacticalMode.OPPORTUNISTIC_HUNT:
                return random.random() < 0.4
            elif tactical_mode == TacticalMode.BALANCED_PROBE:
                return random.random() < 0.2
        
        return False
    
    def _calculate_risk_tolerance(self, tactical_mode: TacticalMode, 
                                    state_vector: List[float]) -> float:
        base_tolerance = {
            TacticalMode.DEFENSIVE_CIRCUIT: 0.1,
            TacticalMode.AGGRESSIVE_DRIFT: 0.7,
            TacticalMode.BALANCED_PROBE: 0.3,
            TacticalMode.OPPORTUNISTIC_HUNT: 0.5,
            TacticalMode.RETREAT_RECOVER: 0.05,
        }
        
        tolerance = base_tolerance.get(tactical_mode, 0.3)
        
        friction = state_vector[6] if len(state_vector) > 6 else 0.5
        if friction < 0.3:
            tolerance *= 0.7
        
        is_day = state_vector[8] if len(state_vector) > 8 else 1.0
        if is_day < 0:
            tolerance *= 0.6
        
        return max(0.0, min(1.0, tolerance))
    
    def _predict_success_probability(self, action_direction: Tuple[int, int],
                                      state_vector: List[float]) -> float:
        friction = state_vector[6] if len(state_vector) > 6 else 0.5
        
        base_prob = 0.7
        
        if friction < 0.3:
            base_prob = 0.4
        elif friction < 0.5:
            base_prob = 0.55
        elif friction < 0.7:
            base_prob = 0.65
        
        visibility = state_vector[9] if len(state_vector) > 9 else 1.0
        base_prob *= (0.5 + 0.5 * visibility)
        
        return max(0.1, min(0.95, base_prob))
    
    def learn(self, reward: float, 
              next_state_vector: List[float],
              done: bool = False):
        if self.last_state_vector and self.last_action:
            experience = Experience(
                state_vector=self.last_state_vector,
                action=self.last_action,
                reward=reward,
                next_state_vector=next_state_vector,
                done=done,
                tactical_mode=self.current_tactical_mode,
                temperature=self.env_state.temperature,
                melt_progress=self.env_state.overall_melt_progress
            )
            
            self.transition_buffer.push(experience)
            
            self.accumulated_rewards[self.current_tactical_mode].append(reward)
            
            self.total_reward += reward
        
        self.step_counter += 1
        
        if self.step_counter % self.update_frequency == 0:
            batch = self.transition_buffer.sample(self.batch_size)
            self.q_network.train_step(batch)
        
        if done:
            self.episode_count += 1
            if self.episode_count % 50 == 0:
                self.save_state()
    
    def select_tactical_mode(self, 
                              temperature: float,
                              melt_progress: float,
                              is_daytime: bool,
                              agent_score: float,
                              opponent_score: float) -> TacticalMode:
        recent_rewards = {}
        for mode, rewards in self.accumulated_rewards.items():
            if rewards:
                recent = rewards[-min(len(rewards), 50):]
                recent_rewards[mode] = sum(recent) / len(recent)
        
        if recent_rewards:
            best_mode = max(recent_rewards.keys(), key=lambda m: recent_rewards.get(m, 0))
            if recent_rewards.get(best_mode, 0) > 1.0:
                if random.random() < 0.6:
                    self.current_tactical_mode = best_mode
                    return best_mode
        
        tile_state = self.changchun_env.get_tile_state(temperature, melt_progress)
        
        score_diff = agent_score - opponent_score
        
        if tile_state == TileState.FROZEN_SOLID:
            if not is_daytime:
                self.current_tactical_mode = TacticalMode.DEFENSIVE_CIRCUIT
            else:
                self.current_tactical_mode = TacticalMode.BALANCED_PROBE
        
        elif tile_state == TileState.PARTIALLY_MELTED:
            if is_daytime and temperature > 0:
                if score_diff > 0:
                    self.current_tactical_mode = TacticalMode.AGGRESSIVE_DRIFT
                else:
                    self.current_tactical_mode = TacticalMode.OPPORTUNISTIC_HUNT
            else:
                self.current_tactical_mode = TacticalMode.BALANCED_PROBE
        
        elif tile_state == TileState.SLUSHY_WET:
            if temperature > 5 and is_daytime:
                self.current_tactical_mode = TacticalMode.OPPORTUNISTIC_HUNT
            else:
                self.current_tactical_mode = TacticalMode.DEFENSIVE_CIRCUIT
        
        elif tile_state == TileState.OPEN_WATER:
            self.current_tactical_mode = TacticalMode.DEFENSIVE_CIRCUIT
        
        else:
            if score_diff > 20:
                self.current_tactical_mode = TacticalMode.AGGRESSIVE_DRIFT
            else:
                self.current_tactical_mode = TacticalMode.BALANCED_PROBE
        
        if score_diff < -30:
            self.current_tactical_mode = TacticalMode.RETREAT_RECOVER
        
        return self.current_tactical_mode
    
    def calculate_reward(self,
                         achieved_goal: bool,
                         collided: bool,
                         drift_success: bool,
                         distance_to_food: float,
                         score_gained: float,
                         tactical_mode: TacticalMode) -> float:
        reward = 0.0
        
        if collided:
            reward = -100.0
            return reward
        
        if achieved_goal:
            reward += 10.0
            reward += score_gained * 0.5
        
        if drift_success:
            reward += 15.0
        
        if distance_to_food is not None:
            reward += (1.0 / (distance_to_food + 1.0)) * 2.0
        
        if tactical_mode == TacticalMode.AGGRESSIVE_DRIFT:
            if not drift_success:
                reward -= 2.0
        
        if tactical_mode == TacticalMode.DEFENSIVE_CIRCUIT:
            if not collided:
                reward += 0.1
        
        return reward
    
    def advance_simulation_time(self, delta_seconds: float):
        self.changchun_env.advance_time(delta_seconds)


class ClosedLoopPathFinder:
    def __init__(self, 
                 grid_width: int,
                 grid_height: int,
                 block_size: int,
                 perception_loop: PerceptionActionLoop):
        
        self.grid_width = grid_width
        self.grid_height = grid_height
        self.block_size = block_size
        self.perception_loop = perception_loop
        
        self.tile_types: Dict[Tuple[int, int], str] = {}
        self.obstacles: Set[Tuple[int, int]] = set()
        
        self.current_grid: Tuple[int, int] = (0, 0)
        self.current_direction: Tuple[int, int] = (1, 0)
    
    def set_map_features(self, 
                         tile_types: Dict[Tuple[int, int], str],
                         obstacles: Set[Tuple[int, int]]):
        self.tile_types = tile_types
        self.obstacles = obstacles
    
    def update_position(self, grid_x: int, grid_y: int, 
                        direction: Tuple[int, int]):
        self.current_grid = (grid_x, grid_y)
        self.current_direction = direction
    
    def is_valid_position(self, grid_x: int, grid_y: int) -> bool:
        if not (0 < grid_x < self.grid_width - 1 and 0 < grid_y < self.grid_height - 1):
            return False
        
        if (grid_x, grid_y) in self.obstacles:
            return False
        
        return True
    
    def calculate_real_time_cost(self,
                                  from_x: int,
                                  from_y: int,
                                  to_x: int,
                                  to_y: int,
                                  current_dir: Tuple[int, int],
                                  target_dir: Tuple[int, int],
                                  environment_manager=None) -> Tuple[float, float]:
        
        state = self.perception_loop.env_state
        tactical_mode = self.perception_loop.current_tactical_mode
        
        tile_type = self.tile_types.get((to_x, to_y), 'DRY')
        
        base_cost = 1.0
        risk_penalty = 0.0
        
        friction = state.current_tile_friction
        
        if tile_type == 'SLIPPERY' or friction < 0.4:
            base_cost *= (1.5 - friction)
            
            is_turn = (current_dir != target_dir)
            if is_turn:
                turn_angle = self._calculate_turn_angle(current_dir, target_dir)
                slip_probability = self._calculate_slip_probability(
                    friction, turn_angle, tactical_mode
                )
                base_cost += slip_probability * 8.0
        
        elif tile_type in ['SHALLOW_WATER', 'DEEP_WATER']:
            base_cost *= 1.4
            
            is_turn = (current_dir != target_dir)
            if is_turn:
                base_cost += 2.0
        
        if tactical_mode == TacticalMode.AGGRESSIVE_DRIFT:
            if tile_type == 'SLIPPERY' and friction < 0.4:
                base_cost *= 0.7
        
        elif tactical_mode == TacticalMode.DEFENSIVE_CIRCUIT:
            if tile_type == 'SLIPPERY':
                base_cost *= 2.0
                risk_penalty += 1.0
        
        inertia_distance = self._predict_inertia_distance(
            self.current_direction,
            friction,
            state.overall_melt_progress
        )
        
        if inertia_distance > 1:
            overshoot_x = to_x + current_dir[0] * inertia_distance
            overshoot_y = to_y + current_dir[1] * inertia_distance
            
            if not self.is_valid_position(int(overshoot_x), int(overshoot_y)):
                risk_penalty += 0.5
                base_cost *= 1.3
        
        return base_cost, risk_penalty
    
    def _calculate_turn_angle(self, dir1: Tuple[int, int], dir2: Tuple[int, int]) -> float:
        if dir1 == dir2:
            return 0.0
        
        if (dir1[0] * dir2[0] + dir1[1] * dir2[1]) == -1:
            return 180.0
        
        return 90.0
    
    def _calculate_slip_probability(self, 
                                      friction: float,
                                      turn_angle: float,
                                      tactical_mode: TacticalMode) -> float:
        base_slip = (1.0 - friction) * 0.8
        
        if turn_angle == 90.0:
            base_slip *= 1.5
        elif turn_angle == 180.0:
            base_slip *= 2.0
        
        if tactical_mode == TacticalMode.AGGRESSIVE_DRIFT:
            base_slip *= 0.8
        
        return min(0.95, max(0.0, base_slip))
    
    def _predict_inertia_distance(self,
                                   direction: Tuple[int, int],
                                   friction: float,
                                   melt_progress: float) -> int:
        base_distance = 0
        
        if friction < 0.3:
            base_distance = int(3 + melt_progress * 3)
        elif friction < 0.5:
            base_distance = int(2 + melt_progress * 2)
        elif friction < 0.7:
            base_distance = int(1 + melt_progress)
        
        return base_distance
    
    def find_path_closed_loop(self,
                               start_x: int,
                               start_y: int,
                               target_x: int,
                               target_y: int,
                               current_dir: Tuple[int, int],
                               environment_manager=None) -> List[Tuple[int, int]]:
        
        self.update_position(start_x, start_y, current_dir)
        
        if not self.is_valid_position(target_x, target_y):
            return []
        
        open_set: Dict[Tuple[int, int], float] = {}
        came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
        
        g_score: Dict[Tuple[int, int], float] = {}
        f_score: Dict[Tuple[int, int], float] = {}
        
        start = (start_x, start_y)
        target = (target_x, target_y)
        
        open_set[start] = 0.0
        g_score[start] = 0.0
        f_score[start] = self._heuristic(start, target)
        
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        while open_set:
            current = min(open_set.keys(), key=lambda k: f_score.get(k, float('inf')))
            
            if current == target:
                return self._reconstruct_path(came_from, current)
            
            del open_set[current]
            
            current_dir = self._get_direction(came_from, current, start)
            
            for dx, dy in directions:
                neighbor = (current[0] + dx, current[1] + dy)
                
                if not self.is_valid_position(neighbor[0], neighbor[1]):
                    continue
                
                move_dir = (dx, dy)
                
                move_cost, risk = self.calculate_real_time_cost(
                    current[0], current[1],
                    neighbor[0], neighbor[1],
                    current_dir,
                    move_dir,
                    environment_manager
                )
                
                tentative_g = g_score.get(current, 0.0) + move_cost + risk
                
                if tentative_g < g_score.get(neighbor, float('inf')):
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    f_score[neighbor] = tentative_g + self._heuristic(neighbor, target)
                    
                    if neighbor not in open_set:
                        open_set[neighbor] = f_score[neighbor]
        
        return []
    
    def _heuristic(self, a: Tuple[int, int], b: Tuple[int, int]) -> float:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])
    
    def _get_direction(self, came_from: Dict, current: Tuple, start: Tuple) -> Tuple[int, int]:
        if current == start:
            return self.current_direction
        
        previous = came_from.get(current)
        if previous is None:
            return self.current_direction
        
        dx = current[0] - previous[0]
        dy = current[1] - previous[1]
        
        if dx == 0 and dy == 0:
            return self.current_direction
        
        dx_norm = dx // abs(dx) if dx != 0 else 0
        dy_norm = dy // abs(dy) if dy != 0 else 0
        
        return (dx_norm, dy_norm)
    
    def _reconstruct_path(self, came_from: Dict, current: Tuple) -> List[Tuple]:
        path = [current]
        while current in came_from:
            current = came_from[current]
            path.append(current)
        path.reverse()
        return path


class RLAgentSnakeController:
    def __init__(self, 
                 grid_width: int,
                 grid_height: int,
                 block_size: int,
                 environment_manager=None):
        
        self.perception_loop = PerceptionActionLoop()
        
        self.path_finder = ClosedLoopPathFinder(
            grid_width,
            grid_height,
            block_size,
            self.perception_loop
        )
        
        self.env_manager = environment_manager
        
        self.current_score = 0
        self.opponent_score = 0
        
        self.last_reward = 0.0
        self.last_action: Optional[AgentAction] = None
        
        self.consecutive_drifts = 0
        self.consecutive_failures = 0
    
    def set_map_features(self, tile_types: Dict, obstacles: Set):
        self.path_finder.set_map_features(tile_types, obstacles)
    
    def update_environment(self,
                           current_grid: Tuple[int, int],
                           current_dir: Tuple[int, int],
                           tile_types: Dict[Tuple[int, int], str],
                           obstacles: Set[Tuple[int, int]],
                           agent_score: float,
                           opponent_score: float):
        
        self.current_score = agent_score
        self.opponent_score = opponent_score
        
        self.perception_loop.perceive(
            environment_manager=self.env_manager,
            current_grid=current_grid,
            tile_types=tile_types,
            obstacles=obstacles
        )
        
        state = self.perception_loop.env_state
        
        new_mode = self.perception_loop.select_tactical_mode(
            temperature=state.temperature,
            melt_progress=state.overall_melt_progress,
            is_daytime=state.is_daytime,
            agent_score=agent_score,
            opponent_score=opponent_score
        )
        
        self.path_finder.update_position(
            current_grid[0], current_grid[1],
            current_dir
        )
    
    def decide_next_move(self,
                         hunter_head_grid: Tuple[int, int],
                         prey_head_grid: Tuple[int, int],
                         hunter_direction: Tuple[int, int],
                         food_grids: List[Tuple[int, int]],
                         obstacles: Set[Tuple[int, int]]) -> Optional[Tuple[int, int]]:
        
        state_vector = self.perception_loop.env_state.to_feature_vector()
        tactical_mode = self.perception_loop.current_tactical_mode
        
        action = self.perception_loop.decide(state_vector, tactical_mode)
        self.last_action = action
        
        if tactical_mode == TacticalMode.AGGRESSIVE_DRIFT:
            drift_opp = self._find_best_drift_opportunity(
                hunter_head_grid, hunter_direction,
                food_grids, prey_head_grid
            )
            
            if drift_opp:
                self.consecutive_drifts += 1
                return drift_opp
        
        elif tactical_mode in [TacticalMode.DEFENSIVE_CIRCUIT, TacticalMode.RETREAT_RECOVER]:
            escape_dir = self._find_safe_direction(
                hunter_head_grid, prey_head_grid, obstacles
            )
            
            if escape_dir:
                return escape_dir
        
        elif tactical_mode == TacticalMode.OPPORTUNISTIC_HUNT:
            if food_grids:
                nearest_food = min(
                    food_grids,
                    key=lambda f: abs(f[0] - hunter_head_grid[0]) + abs(f[1] - hunter_head_grid[1])
                )
                
                path = self.path_finder.find_path_closed_loop(
                    hunter_head_grid[0], hunter_head_grid[1],
                    nearest_food[0], nearest_food[1],
                    hunter_direction,
                    self.env_manager
                )
                
                if len(path) >= 2:
                    dx = path[1][0] - path[0][0]
                    dy = path[1][1] - path[0][1]
                    
                    if dx != 0 or dy != 0:
                        dx_norm = dx // abs(dx) if dx != 0 else 0
                        dy_norm = dy // abs(dy) if dy != 0 else 0
                        return (dx_norm, dy_norm)
        
        path = self.path_finder.find_path_closed_loop(
            hunter_head_grid[0], hunter_head_grid[1],
            prey_head_grid[0], prey_head_grid[1],
            hunter_direction,
            self.env_manager
        )
        
        if len(path) >= 2:
            dx = path[1][0] - path[0][0]
            dy = path[1][1] - path[0][1]
            
            if dx != 0 or dy != 0:
                dx_norm = dx // abs(dx) if dx != 0 else 0
                dy_norm = dy // abs(dy) if dy != 0 else 0
                return (dx_norm, dy_norm)
        
        return action.direction
    
    def _find_best_drift_opportunity(self,
                                       hunter_grid: Tuple[int, int],
                                       hunter_dir: Tuple[int, int],
                                       food_grids: List[Tuple[int, int]],
                                       prey_grid: Tuple[int, int]) -> Optional[Tuple[int, int]]:
        
        state = self.perception_loop.env_state
        friction = state.current_tile_friction
        
        if friction > 0.5:
            return None
        
        targets = food_grids + [prey_grid]
        
        best_direction = None
        best_value = -float('inf')
        
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        for dx, dy in directions:
            if (hunter_dir[0] * dx + hunter_dir[1] * dy) == -1:
                continue
            
            is_turn = (dx, dy) != hunter_dir
            
            if is_turn:
                drift_distance = self.path_finder._predict_inertia_distance(
                    hunter_dir, friction, state.overall_melt_progress
                )
                
                for target in targets:
                    future_x = hunter_grid[0] + dx * (1 + drift_distance)
                    future_y = hunter_grid[1] + dy * (1 + drift_distance)
                    
                    distance_to_target = (
                        abs(future_x - target[0]) + 
                        abs(future_y - target[1])
                    )
                    
                    value = 50.0 - distance_to_target * 2.0
                    
                    if value > best_value:
                        best_value = value
                        best_direction = (dx, dy)
        
        if best_direction and best_value > 0:
            return best_direction
        
        return None
    
    def _find_safe_direction(self,
                              hunter_grid: Tuple[int, int],
                              threat_grid: Tuple[int, int],
                              obstacles: Set[Tuple[int, int]]) -> Optional[Tuple[int, int]]:
        
        directions = [(0, -1), (0, 1), (-1, 0), (1, 0)]
        
        away_directions = []
        safe_directions = []
        
        threat_dx = threat_grid[0] - hunter_grid[0]
        threat_dy = threat_grid[1] - hunter_grid[1]
        
        for dx, dy in directions:
            new_x = hunter_grid[0] + dx
            new_y = hunter_grid[1] + dy
            
            if not self.path_finder.is_valid_position(new_x, new_y):
                continue
            
            if (new_x, new_y) in obstacles:
                continue
            
            away_score = -(dx * threat_dx + dy * threat_dy)
            if away_score > 0:
                away_directions.append(((dx, dy), away_score))
            
            tile_type = self.path_finder.tile_types.get((new_x, new_y), 'DRY')
            if tile_type != 'SLIPPERY':
                safe_directions.append((dx, dy))
        
        if away_directions:
            away_directions.sort(key=lambda x: x[1], reverse=True)
            return away_directions[0][0]
        
        if safe_directions:
            return random.choice(safe_directions)
        
        return None
    
    def report_outcome(self,
                       food_eaten: bool = False,
                       collision: bool = False,
                       drift_success: bool = None,
                       distance_to_target: float = None,
                       score_gained: float = 0.0):
        
        tactical_mode = self.perception_loop.current_tactical_mode
        
        reward = self.perception_loop.calculate_reward(
            achieved_goal=food_eaten,
            collided=collision,
            drift_success=drift_success if drift_success is not None else False,
            distance_to_food=distance_to_target,
            score_gained=score_gained,
            tactical_mode=tactical_mode
        )
        
        self.last_reward = reward
        
        next_state = self.perception_loop.env_state.to_feature_vector()
        
        self.perception_loop.learn(reward, next_state, done=collision)
        
        if drift_success:
            self.consecutive_drifts += 1
            self.consecutive_failures = 0
        elif drift_success is False:
            self.consecutive_failures += 1
            self.consecutive_drifts = 0
    
    def get_tactical_info(self) -> Dict:
        state = self.perception_loop.env_state
        
        mode_names = {
            TacticalMode.DEFENSIVE_CIRCUIT: "防守绕行",
            TacticalMode.AGGRESSIVE_DRIFT: "激进漂移",
            TacticalMode.BALANCED_PROBE: "平衡探索",
            TacticalMode.OPPORTUNISTIC_HUNT: "伺机狩猎",
            TacticalMode.RETREAT_RECOVER: "后撤恢复",
        }
        
        return {
            'current_mode': mode_names.get(self.perception_loop.current_tactical_mode, "未知"),
            'mode_enum': self.perception_loop.current_tactical_mode,
            'temperature': state.temperature,
            'is_daytime': state.is_daytime,
            'friction': state.current_tile_friction,
            'melt_progress': state.overall_melt_progress,
            'total_reward': self.perception_loop.total_reward,
            'epsilon': self.perception_loop.q_network.epsilon,
            'consecutive_drifts': self.consecutive_drifts,
            'consecutive_failures': self.consecutive_failures,
        }
    
    def advance_time(self, delta_seconds: float):
        self.perception_loop.advance_simulation_time(delta_seconds)
    
    def save_agent(self):
        self.perception_loop.save_state()


def main():
    print("=" * 60)
    print("RL AI Agent - 感知-行动闭环系统")
    print("=" * 60)
    
    print("\n初始化感知-行动闭环...")
    perception_loop = PerceptionActionLoop()
    
    print("\n测试长春4月昼夜温差模拟...")
    changchun_env = perception_loop.changchun_env
    
    print("\n一天中不同时间的温度:")
    for hour in [0, 3, 6, 9, 12, 15, 18, 21]:
        temp = changchun_env.get_current_temperature(hour)
        is_day = changchun_env.day_start_hour <= hour < changchun_env.night_start_hour
        tile_state = changchun_env.get_tile_state(temp, 0.3)
        friction = changchun_env.get_friction_for_tile_state(tile_state)
        
        print(f"  时间 {hour:02d}:00  温度: {temp:5.1f}°C  "
              f"{'白天' if is_day else '夜晚'}  "
              f"路面: {tile_state.value}  摩擦: {friction:.2f}")
    
    print("\n\n测试战术模式选择...")
    
    test_scenarios = [
        ("晴天中午-冰封路面", 10.0, 0.1, True, 50, 30),
        ("清晨-部分融化", 2.0, 0.3, True, 20, 40),
        ("夜晚-湿滑路面", 4.0, 0.6, False, 10, 60),
        ("正午-开放水域", 15.0, 0.8, True, 45, 40),
    ]
    
    for name, temp, melt, is_day, agent_score, opp_score in test_scenarios:
        mode = perception_loop.select_tactical_mode(
            temperature=temp,
            melt_progress=melt,
            is_daytime=is_day,
            agent_score=agent_score,
            opponent_score=opp_score
        )
        
        mode_names = {
            TacticalMode.DEFENSIVE_CIRCUIT: "防守绕行",
            TacticalMode.AGGRESSIVE_DRIFT: "激进漂移",
            TacticalMode.BALANCED_PROBE: "平衡探索",
            TacticalMode.OPPORTUNISTIC_HUNT: "伺机狩猎",
            TacticalMode.RETREAT_RECOVER: "后撤恢复",
        }
        
        print(f"  场景: {name}")
        print(f"    温度: {temp}°C  融化进度: {melt*100:.0f}%  "
              f"{'白天' if is_day else '夜晚'}")
        print(f"    比分: {agent_score} vs {opp_score}")
        print(f"    选择战术: {mode_names.get(mode, '未知')}\n")
    
    print("\n\n测试Q值网络...")
    test_state = [
        8.0 / 30.0,
        0.0,
        60.0 / 100.0,
        5.0 / 20.0,
        0.0005 * 100.0,
        0.3,
        0.3,
        0.3,
        1.0,
        0.9,
        0.1,
    ]
    
    action_idx, q_value = perception_loop.q_network.get_action(test_state)
    actions = ["上", "下", "左", "右"]
    print(f"  输入状态特征向量长度: {len(test_state)}")
    print(f"  选择动作: {actions[action_idx]}")
    print(f"  Q值: {q_value:.4f}")
    print(f"  探索率 (epsilon): {perception_loop.q_network.epsilon:.4f}")
    
    print("\n\n测试闭环路径搜索...")
    closed_loop_finder = ClosedLoopPathFinder(60, 40, 20, perception_loop)
    
    tile_types = {}
    for x in range(60):
        for y in range(40):
            tile_types[(x, y)] = 'DRY'
    
    for x in range(10, 25):
        for y in range(10, 20):
            tile_types[(x, y)] = 'SLIPPERY'
    
    closed_loop_finder.set_map_features(tile_types, set())
    
    start = (5, 5)
    target = (30, 15)
    
    print(f"  搜索路径: {start} -> {target}")
    print(f"  中间区域 (10-24, 10-19) 为冰面 (低摩擦)")
    
    path = closed_loop_finder.find_path_closed_loop(
        start[0], start[1],
        target[0], target[1],
        (1, 0),
        None
    )
    
    if path:
        print(f"  找到路径，长度: {len(path)}")
        
        slippy_count = 0
        for p in path:
            if tile_types.get(p) == 'SLIPPERY':
                slippy_count += 1
        
        print(f"  路径中冰面路段: {slippy_count}/{len(path)}")
    else:
        print(f"  未找到路径")
    
    print("\n" + "=" * 60)
    print("测试完成！感知-行动闭环系统运行正常")
    print("=" * 60)
    
    print("\n功能总结:")
    print("1. 感知层 (Perception):")
    print("   - 长春4月昼夜温差模拟")
    print("   - 实时环境状态向量构建")
    print("   - 路面状态与摩擦系数映射")
    
    print("\n2. 决策层 (Decision):")
    print("   - 强化学习Q值网络")
    print("   - 战术模式自主选择")
    print("   - 风险容忍度动态调整")
    
    print("\n3. 行动层 (Action):")
    print("   - 闭环路径搜索")
    print("   - 实时成本函数计算")
    print("   - 惯性滑行距离预判")
    
    print("\n4. 学习层 (Learning):")
    print("   - 经验回放缓冲区")
    print("   - 基于战术的奖励计算")
    print("   - 模型持久化存储")


if __name__ == "__main__":
    main()
