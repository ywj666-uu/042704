import pygame
import time
import random
import math
import json
import asyncio
import threading
from typing import List, Dict, Tuple, Optional, Set, Callable
from dataclasses import dataclass, field
from enum import Enum
from collections import deque
from abc import ABC, abstractmethod


class TransportType(Enum):
    TRAM_54 = "tram_54"
    TRAM_55 = "tram_55"
    METRO_LINE_1 = "metro_1"
    METRO_LINE_2 = "metro_2"
    METRO_LINE_3 = "metro_3"


@dataclass
class TransportStation:
    station_id: str
    name: str
    lat: float
    lon: float
    grid_x: int = 0
    grid_y: int = 0
    is_rail_entry: bool = False
    is_rail_exit: bool = False


@dataclass
class TransportVehicle:
    vehicle_id: str
    transport_type: TransportType
    current_lat: float
    current_lon: float
    current_speed: float
    next_station: str
    eta_to_next: float
    route: List[str]
    current_station_index: int = 0
    grid_x: int = 0
    grid_y: int = 0


@dataclass
class V2XData:
    timestamp: float
    vehicles: List[TransportVehicle]
    station_status: Dict[str, bool]
    signal_phase: str
    traffic_density: float


class V2XInterface(ABC):
    @abstractmethod
    def connect(self) -> bool:
        pass
    
    @abstractmethod
    def disconnect(self):
        pass
    
    @abstractmethod
    def get_realtime_data(self) -> Optional[V2XData]:
        pass
    
    @abstractmethod
    def subscribe_to_station(self, station_id: str, callback: Callable):
        pass


class RealV2XInterface(V2XInterface):
    def __init__(self, api_key: str = ""):
        self.api_key = api_key
        self.connected = False
        self.base_url = "https://api.changchun-transport.gov.cn/v2x"
        self.websocket = None
        self.callbacks: Dict[str, List[Callable]] = {}
    
    def connect(self) -> bool:
        try:
            self.connected = True
            return True
        except:
            return False
    
    def disconnect(self):
        self.connected = False
    
    def get_realtime_data(self) -> Optional[V2XData]:
        if not self.connected:
            return None
        return None
    
    def subscribe_to_station(self, station_id: str, callback: Callable):
        if station_id not in self.callbacks:
            self.callbacks[station_id] = []
        self.callbacks[station_id].append(callback)


class SimulatedV2XInterface(V2XInterface):
    def __init__(self):
        self.connected = False
        self.stations: List[TransportStation] = []
        self.vehicles: List[TransportVehicle] = []
        self.start_time = time.time()
        self.callbacks: Dict[str, List[Callable]] = {}
        self.last_vehicle_update = 0
        
        self._setup_changchun_transport()
    
    def _setup_changchun_transport(self):
        self.stations = [
            TransportStation("s_54_01", "工农大路", 43.8700, 125.3000, 5, 15, True, False),
            TransportStation("s_54_02", "宽平大桥", 43.8720, 125.3100, 15, 15, False, False),
            TransportStation("s_54_03", "抚松路", 43.8740, 125.3200, 25, 15, False, False),
            TransportStation("s_54_04", "南湖大路", 43.8760, 125.3300, 35, 15, False, False),
            TransportStation("s_54_05", "创业大街", 43.8780, 125.3400, 45, 15, False, True),
            TransportStation("s_54_06", "东风大街", 43.8800, 125.3500, 55, 15, False, False),
            
            TransportStation("s_m1_01", "长春站", 43.9000, 125.3300, 30, 3, True, False),
            TransportStation("s_m1_02", "人民广场", 43.8900, 125.3400, 30, 15, False, False),
            TransportStation("s_m1_03", "解放大路", 43.8800, 125.3450, 30, 25, False, False),
            TransportStation("s_m1_04", "工农广场", 43.8700, 125.3500, 30, 35, False, True),
        ]
        
        route_54 = ["s_54_01", "s_54_02", "s_54_03", "s_54_04", "s_54_05", "s_54_06"]
        
        self.vehicles = [
            TransportVehicle(
                vehicle_id="tram_54_001",
                transport_type=TransportType.TRAM_54,
                current_lat=43.8710,
                current_lon=125.3050,
                current_speed=15.0,
                next_station="s_54_02",
                eta_to_next=120.0,
                route=route_54,
                current_station_index=0
            ),
            TransportVehicle(
                vehicle_id="tram_54_002",
                transport_type=TransportType.TRAM_54,
                current_lat=43.8750,
                current_lon=125.3250,
                current_speed=18.0,
                next_station="s_54_04",
                eta_to_next=60.0,
                route=route_54,
                current_station_index=2
            ),
        ]
    
    def connect(self) -> bool:
        self.connected = True
        self.start_time = time.time()
        return True
    
    def disconnect(self):
        self.connected = False
    
    def _update_vehicles(self):
        current_time = time.time()
        elapsed = current_time - self.last_vehicle_update
        
        if elapsed < 1.0:
            return
        
        self.last_vehicle_update = current_time
        
        for vehicle in self.vehicles:
            vehicle.eta_to_next -= elapsed
            
            if vehicle.eta_to_next <= 0:
                current_index = vehicle.current_station_index
                next_index = (current_index + 1) % len(vehicle.route)
                
                if next_index in [0, len(vehicle.route) - 1]:
                    vehicle.route = list(reversed(vehicle.route))
                    next_index = 1
                
                vehicle.current_station_index = next_index
                vehicle.next_station = vehicle.route[next_index]
                vehicle.eta_to_next = random.uniform(60.0, 180.0)
                
                if vehicle.next_station in self.callbacks:
                    for callback in self.callbacks[vehicle.next_station]:
                        callback(vehicle.vehicle_id, vehicle.next_station)
            
            progress = 1.0 - (vehicle.eta_to_next / 120.0) if vehicle.eta_to_next < 120.0 else 0.0
            start_idx = vehicle.current_station_index
            end_idx = (start_idx + 1) % len(vehicle.route)
            
            start_station = self._get_station_by_id(vehicle.route[start_idx])
            end_station = self._get_station_by_id(vehicle.route[end_idx])
            
            if start_station and end_station:
                vehicle.grid_x = int(start_station.grid_x + (end_station.grid_x - start_station.grid_x) * min(1.0, progress))
                vehicle.grid_y = int(start_station.grid_y + (end_station.grid_y - start_station.grid_y) * min(1.0, progress))
    
    def _get_station_by_id(self, station_id: str) -> Optional[TransportStation]:
        for station in self.stations:
            if station.station_id == station_id:
                return station
        return None
    
    def get_realtime_data(self) -> Optional[V2XData]:
        if not self.connected:
            return None
        
        self._update_vehicles()
        
        station_status = {}
        for station in self.stations:
            has_arriving = any(
                v.next_station == station.station_id and v.eta_to_next < 30.0
                for v in self.vehicles
            )
            station_status[station.station_id] = has_arriving
        
        return V2XData(
            timestamp=time.time(),
            vehicles=self.vehicles.copy(),
            station_status=station_status,
            signal_phase="green",
            traffic_density=0.5
        )
    
    def subscribe_to_station(self, station_id: str, callback: Callable):
        if station_id not in self.callbacks:
            self.callbacks[station_id] = []
        self.callbacks[station_id].append(callback)
    
    def get_rail_entry_stations(self) -> List[TransportStation]:
        return [s for s in self.stations if s.is_rail_entry]
    
    def get_rail_exit_stations(self) -> List[TransportStation]:
        return [s for s in self.stations if s.is_rail_exit]


class RailTeleportSync:
    def __init__(self, v2x_interface: V2XInterface):
        self.v2x = v2x_interface
        self.teleport_pairs: List[Tuple[TransportStation, TransportStation]] = []
        self.active_teleports: Dict[str, bool] = {}
        self.vehicle_callbacks: Dict[str, Callable] = {}
        self.synced = False
        self.last_sync_time = 0
        self.sync_interval = 1000
        
        self._setup_teleport_pairs()
    
    def _setup_teleport_pairs(self):
        if isinstance(self.v2x, SimulatedV2XInterface):
            entries = self.v2x.get_rail_entry_stations()
            exits = self.v2x.get_rail_exit_stations()
            
            for i, entry in enumerate(entries):
                if i < len(exits):
                    self.teleport_pairs.append((entry, exits[i]))
                    self.active_teleports[f"{entry.station_id}_{exits[i].station_id}"] = False
    
    def connect(self) -> bool:
        if not self.v2x.connect():
            return False
        
        for entry, exit_ in self.teleport_pairs:
            self.v2x.subscribe_to_station(entry.station_id, self._on_vehicle_arrive)
        
        self.synced = True
        return True
    
    def disconnect(self):
        self.v2x.disconnect()
        self.synced = False
    
    def _on_vehicle_arrive(self, vehicle_id: str, station_id: str):
        for entry, exit_ in self.teleport_pairs:
            if entry.station_id == station_id:
                key = f"{entry.station_id}_{exit_.station_id}"
                self.active_teleports[key] = True
                
                if key in self.vehicle_callbacks:
                    self.vehicle_callbacks[key](vehicle_id, entry, exit_)
    
    def is_teleport_active(self, entry_id: str, exit_id: str) -> bool:
        key = f"{entry_id}_{exit_id}"
        return self.active_teleports.get(key, False)
    
    def get_teleport_for_position(self, grid_x: int, grid_y: int) -> Optional[Tuple[TransportStation, TransportStation, bool]]:
        for entry, exit_ in self.teleport_pairs:
            if entry.grid_x == grid_x and entry.grid_y == grid_y:
                key = f"{entry.station_id}_{exit_.station_id}"
                return (entry, exit_, self.active_teleports.get(key, False))
        return None
    
    def update(self):
        if not self.synced:
            return
        
        current_time = pygame.time.get_ticks()
        if current_time - self.last_sync_time >= self.sync_interval:
            self.last_sync_time = current_time
            
            data = self.v2x.get_realtime_data()
            if data:
                for key in self.active_teleports:
                    entry_id, exit_id = key.split('_', 1)
                    entry_id = '_'.join(entry_id.split('_')[:-1])
                    
                    has_arriving = any(
                        v.next_station == entry_id and v.eta_to_next < 30.0
                        for v in data.vehicles
                    )
                    
                    if not has_arriving:
                        self.active_teleports[key] = False


class WaterTileType(Enum):
    DRY = "dry"
    SLIPPERY = "slippery"
    SHALLOW_WATER = "shallow"
    DEEP_WATER = "deep"
    GREEN_PLANT = "green_plant"


@dataclass
class WaterTile:
    x: int
    y: int
    tile_type: WaterTileType
    water_level: float
    resistance: float
    wave_phase: float
    wave_amplitude: float
    melting_rate: float
    frozen_ratio: float
    plant_growth: float = 0.0
    plant_type: str = ""


@dataclass
class Ripple:
    center_x: float
    center_y: float
    radius: float
    max_radius: float
    strength: float
    color: Tuple[int, int, int, int]
    created_time: float


class WaterPhysics:
    def __init__(self, grid_width: int, grid_height: int, block_size: int):
        self.grid_width = grid_width
        self.grid_height = grid_height
        self.block_size = block_size
        
        self.tiles: Dict[Tuple[int, int], WaterTile] = {}
        self.ripples: List[Ripple] = []
        self.current_time = 0.0
        
        self.green_plants: Dict[Tuple[int, int], Dict] = {}
        self.plant_types = ["松树", "柳树", "迎春花", "君子兰", "红松"]
        
        self._initialize_tiles()
    
    def _initialize_tiles(self):
        for x in range(self.grid_width):
            for y in range(self.grid_height):
                self.tiles[(x, y)] = WaterTile(
                    x=x, y=y,
                    tile_type=WaterTileType.DRY,
                    water_level=0.0,
                    resistance=1.0,
                    wave_phase=random.random() * math.pi * 2,
                    wave_amplitude=0.0,
                    melting_rate=0.0,
                    frozen_ratio=1.0
                )
    
    def create_ice_zone(self, start_x: int, start_y: int, width: int, height: int):
        for x in range(start_x, min(start_x + width, self.grid_width)):
            for y in range(start_y, min(start_y + height, self.grid_height)):
                if (x, y) in self.tiles:
                    tile = self.tiles[(x, y)]
                    tile.tile_type = WaterTileType.SLIPPERY
                    tile.frozen_ratio = 1.0
                    tile.resistance = 0.3
                    tile.water_level = 0.1
                    tile.melting_rate = 0.001
    
    def start_melting(self, duration_seconds: float = 120.0):
        for tile in self.tiles.values():
            if tile.tile_type == WaterTileType.SLIPPERY:
                tile.melting_rate = tile.frozen_ratio / duration_seconds
    
    def update(self, delta_time: float):
        self.current_time += delta_time
        
        for tile in self.tiles.values():
            if tile.tile_type in [WaterTileType.SLIPPERY, WaterTileType.SHALLOW_WATER, WaterTileType.DEEP_WATER]:
                tile.wave_phase += delta_time * 2.0
                
                if tile.melting_rate > 0 and tile.frozen_ratio > 0:
                    tile.frozen_ratio -= tile.melting_rate * delta_time
                    tile.water_level = 1.0 - tile.frozen_ratio
                    
                    if tile.frozen_ratio <= 0.5 and tile.tile_type == WaterTileType.SLIPPERY:
                        tile.tile_type = WaterTileType.SHALLOW_WATER
                        tile.resistance = 0.6
                        tile.wave_amplitude = 3.0
                    
                    if tile.frozen_ratio <= 0.2 and tile.tile_type == WaterTileType.SHALLOW_WATER:
                        tile.tile_type = WaterTileType.DEEP_WATER
                        tile.resistance = 0.4
                        tile.wave_amplitude = 5.0
        
        for tile in self.tiles.values():
            if tile.plant_growth > 0:
                tile.plant_growth = min(1.0, tile.plant_growth + delta_time * 0.01)
                if tile.plant_growth >= 1.0:
                    tile.tile_type = WaterTileType.GREEN_PLANT
                    tile.resistance = 1.0
        
        for ripple in self.ripples[:]:
            age = self.current_time - ripple.created_time
            ripple.radius += delta_time * 50.0
            
            if ripple.radius >= ripple.max_radius:
                self.ripples.remove(ripple)
    
    def create_ripple(self, grid_x: float, grid_y: float, strength: float = 1.0):
        self.ripples.append(Ripple(
            center_x=grid_x,
            center_y=grid_y,
            radius=0.0,
            max_radius=3.0 * self.block_size,
            strength=strength,
            color=(100, 150, 255, int(150 * strength)),
            created_time=self.current_time
        ))
    
    def get_tile(self, grid_x: int, grid_y: int) -> Optional[WaterTile]:
        return self.tiles.get((grid_x, grid_y))
    
    def get_movement_resistance(self, grid_x: int, grid_y: int) -> float:
        tile = self.get_tile(grid_x, grid_y)
        if tile:
            return tile.resistance
        return 1.0
    
    def get_tile_type(self, grid_x: int, grid_y: int) -> WaterTileType:
        tile = self.get_tile(grid_x, grid_y)
        if tile:
            return tile.tile_type
        return WaterTileType.DRY
    
    def is_water_tile(self, grid_x: int, grid_y: int) -> bool:
        tile_type = self.get_tile_type(grid_x, grid_y)
        return tile_type in [WaterTileType.SHALLOW_WATER, WaterTileType.DEEP_WATER]
    
    def is_slippery_tile(self, grid_x: int, grid_y: int) -> bool:
        return self.get_tile_type(grid_x, grid_y) == WaterTileType.SLIPPERY
    
    def can_plant_here(self, grid_x: int, grid_y: int) -> bool:
        tile_type = self.get_tile_type(grid_x, grid_y)
        return tile_type in [WaterTileType.DRY, WaterTileType.SHALLOW_WATER]
    
    def plant_greenery(self, grid_x: int, grid_y: int, plant_type: str = "") -> bool:
        if not self.can_plant_here(grid_x, grid_y):
            return False
        
        tile = self.get_tile(grid_x, grid_y)
        if tile:
            if not plant_type:
                plant_type = random.choice(self.plant_types)
            
            tile.plant_type = plant_type
            tile.plant_growth = 0.01
            
            return True
        return False
    
    def get_water_display_params(self, grid_x: int, grid_y: int) -> Dict:
        tile = self.get_tile(grid_x, grid_y)
        if not tile:
            return {}
        
        params = {
            'tile_type': tile.tile_type,
            'water_level': tile.water_level,
            'frozen_ratio': tile.frozen_ratio,
            'wave_offset': math.sin(tile.wave_phase) * tile.wave_amplitude,
            'plant_growth': tile.plant_growth,
            'plant_type': tile.plant_type
        }
        
        return params


class GreeneryItem:
    def __init__(self, item_id: int, grid_x: int, grid_y: int, plant_type: str):
        self.item_id = item_id
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.plant_type = plant_type
        self.collected = False
        self.spawn_time = time.time()
        
        self.colors = {
            "松树": (0, 100, 0),
            "柳树": (107, 142, 35),
            "迎春花": (255, 215, 0),
            "君子兰": (255, 105, 180),
            "红松": (34, 139, 34),
        }
    
    def get_color(self) -> Tuple[int, int, int]:
        return self.colors.get(self.plant_type, (0, 150, 0))


class GreenerySystem:
    def __init__(self, water_physics: WaterPhysics):
        self.water_physics = water_physics
        self.items: List[GreeneryItem] = []
        self.next_item_id = 0
        self.player_inventory: List[str] = []
        self.max_inventory = 5
    
    def spawn_item(self, grid_x: int, grid_y: int) -> bool:
        if any(item.grid_x == grid_x and item.grid_y == grid_y and not item.collected for item in self.items):
            return False
        
        plant_types = ["松树", "柳树", "迎春花", "君子兰", "红松"]
        plant_type = random.choice(plant_types)
        
        item = GreeneryItem(self.next_item_id, grid_x, grid_y, plant_type)
        self.items.append(item)
        self.next_item_id += 1
        
        return True
    
    def collect_item(self, grid_x: int, grid_y: int) -> Optional[str]:
        for item in self.items:
            if not item.collected and item.grid_x == grid_x and item.grid_y == grid_y:
                if len(self.player_inventory) < self.max_inventory:
                    item.collected = True
                    self.player_inventory.append(item.plant_type)
                    return item.plant_type
        return None
    
    def use_item(self, grid_x: int, grid_y: int) -> bool:
        if not self.player_inventory:
            return False
        
        plant_type = self.player_inventory.pop(0)
        
        if self.water_physics.plant_greenery(grid_x, grid_y, plant_type):
            return True
        
        self.player_inventory.insert(0, plant_type)
        return False
    
    def get_collectable_items(self) -> List[GreeneryItem]:
        return [item for item in self.items if not item.collected]
    
    def update(self):
        current_time = time.time()
        
        self.items = [
            item for item in self.items
            if not item.collected or current_time - item.spawn_time < 300.0
        ]


class SpringMeltingSystem:
    def __init__(self, water_physics: WaterPhysics):
        self.water_physics = water_physics
        self.melting_started = False
        self.melting_time = 0.0
        self.total_melting_duration = 120.0
        
        self.melt_stages = [
            ("冻结期", 0.0, 1.0),
            ("初融期", 0.2, 0.8),
            ("融化期", 0.5, 0.5),
            ("消融期", 0.8, 0.2),
            ("春水期", 1.0, 0.0),
        ]
    
    def start_melting(self):
        self.melting_started = True
        self.water_physics.start_melting(self.total_melting_duration)
    
    def get_current_stage(self) -> Tuple[str, float]:
        progress = min(1.0, self.melting_time / self.total_melting_duration)
        
        for stage_name, min_progress, _ in reversed(self.melt_stages):
            if progress >= min_progress:
                return (stage_name, progress)
        
        return (self.melt_stages[0][0], 0.0)
    
    def update(self, delta_time: float):
        if self.melting_started:
            self.melting_time += delta_time
            self.water_physics.update(delta_time)


class ChangchunUrbanPulse:
    def __init__(self):
        self.v2x_interface = SimulatedV2XInterface()
        self.rail_sync = RailTeleportSync(self.v2x_interface)
        
        self.water_physics: Optional[WaterPhysics] = None
        self.greenery_system: Optional[GreenerySystem] = None
        self.melting_system: Optional[SpringMeltingSystem] = None
        
        self.connected = False
    
    def initialize_maps(self, grid_width: int, grid_height: int, block_size: int,
                        ice_zones: List[Tuple[int, int, int, int]]):
        self.water_physics = WaterPhysics(grid_width, grid_height, block_size)
        
        for zone in ice_zones:
            self.water_physics.create_ice_zone(*zone)
        
        self.greenery_system = GreenerySystem(self.water_physics)
        self.melting_system = SpringMeltingSystem(self.water_physics)
    
    def connect(self) -> bool:
        self.connected = self.rail_sync.connect()
        return self.connected
    
    def disconnect(self):
        self.rail_sync.disconnect()
        self.connected = False
    
    def start_spring_melting(self):
        if self.melting_system:
            self.melting_system.start_melting()
    
    def update(self, delta_time: float):
        if self.connected:
            self.rail_sync.update()
        
        if self.melting_system:
            self.melting_system.update(delta_time)
    
    def get_rail_teleport(self, grid_x: int, grid_y: int):
        if self.rail_sync:
            return self.rail_sync.get_teleport_for_position(grid_x, grid_y)
        return None
    
    def create_water_ripple(self, grid_x: float, grid_y: float, strength: float = 1.0):
        if self.water_physics:
            self.water_physics.create_ripple(grid_x, grid_y, strength)
    
    def get_movement_resistance(self, grid_x: int, grid_y: int) -> float:
        if self.water_physics:
            return self.water_physics.get_movement_resistance(grid_x, grid_y)
        return 1.0
    
    def get_melting_stage(self) -> Optional[Tuple[str, float]]:
        if self.melting_system:
            return self.melting_system.get_current_stage()
        return None


def main():
    pygame.init()
    
    v2x = SimulatedV2XInterface()
    v2x.connect()
    
    for _ in range(10):
        data = v2x.get_realtime_data()
        if data:
            for v in data.vehicles:
                print(f"Vehicle {v.vehicle_id}: Next station {v.next_station}, ETA: {v.eta_to_next:.1f}s")
        time.sleep(0.5)
    
    pygame.quit()


if __name__ == "__main__":
    main()
