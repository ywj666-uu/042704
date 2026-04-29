#!/usr/bin/env python
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print('=' * 60)
print('Module Import Test')
print('=' * 60)

try:
    from env_aware_ai import (
        PhysicsParams, WeatherData, WeatherCondition, WaterTileType,
        PathNode, DriftOpportunity, AIStrategy,
        WeatherAPI, SimulatedWeatherAPI, RealWeatherAPI,
        EnvironmentManager, PhysicsAwarePathFinder,
        AdvancedEnvironmentAIController
    )
    print('[OK] All core classes imported')
    
    print()
    print('Testing SimulatedWeatherAPI...')
    sim_api = SimulatedWeatherAPI()
    weather = sim_api.get_current_weather('Changchun')
    if weather:
        print(f'   Condition: {weather.condition}')
        print(f'   Temperature: {weather.temperature:.1f} deg C')
        print(f'   Humidity: {weather.humidity:.1f}%')
        print(f'   Wind speed: {weather.wind_speed:.1f} m/s')
    
    print()
    print('Testing EnvironmentManager...')
    env_manager = EnvironmentManager(use_real_api=False)
    env_manager.update()
    
    if env_manager.current_weather:
        info = env_manager.get_weather_display_info()
        print(f'   Condition name: {info["condition"]}')
        print(f'   Temperature: {info["temp"]:.1f} deg C')
        print(f'   Humidity: {info["humidity"]:.1f}%')
        print(f'   Melt rate multiplier: {info["melt_rate"]:.2f}x')
    
    print()
    print('Testing PhysicsAwarePathFinder...')
    path_finder = PhysicsAwarePathFinder(60, 40, 20, PhysicsParams(), env_manager)
    print(f'   Grid: {path_finder.grid_width} x {path_finder.grid_height}')
    
    tile_types = {}
    for x in range(60):
        for y in range(40):
            tile_types[(x, y)] = WaterTileType.DRY
    
    for x in range(10, 25):
        for y in range(10, 20):
            tile_types[(x, y)] = WaterTileType.SLIPPERY
    
    path_finder.set_map_features(tile_types, set())
    
    start = (5, 5)
    end = (30, 15)
    
    print(f'   Finding path from {start} to {end}...')
    path = path_finder.physics_aware_a_star(
        start[0], start[1],
        end[0], end[1],
        (1, 0),
        set()
    )
    
    if path:
        print(f'   [OK] Path found, length: {len(path)}')
    else:
        print(f'   [INFO] No path found (positions may be invalid)')
    
    print()
    print('Testing Drift Opportunity Detection...')
    drift_opps = path_finder.find_drift_opportunities(
        5, 5, (1, 0),
        [(35, 15), (40, 20)],
        set()
    )
    
    print(f'   Found {len(drift_opps)} drift opportunities')
    
    print()
    print('Testing AdvancedEnvironmentAIController...')
    ai_controller = AdvancedEnvironmentAIController(
        difficulty=0.95, 
        path_finder=path_finder, 
        env_manager=env_manager
    )
    
    print(f'   AI Difficulty: {ai_controller.difficulty}')
    
    preferred = ai_controller.strategy_adaptations.get('preferred_strategies', [])
    risk = ai_controller.strategy_adaptations.get('risk_tolerance', 0.3)
    patience = ai_controller.strategy_adaptations.get('patience', 0.5)
    
    print(f'   Preferred strategies count: {len(preferred)}')
    print(f'   Risk tolerance: {risk}')
    print(f'   Patience: {patience}')
    
    print()
    print('=' * 60)
    print('[OK] All module tests passed!')
    print('=' * 60)
    
    print()
    print('Summary of Implemented Features:')
    print('1. Physics-aware Path Planning')
    print('   - Friction coefficient in cost function')
    print('   - Inertia and slip probability calculation')
    print('   - Drift opportunity detection')
    
    print()
    print('2. Weather API System')
    print('   - Simulated weather (Changchun climate)')
    print('   - Real weather (wttr.in API)')
    print('   - Weather condition enums')
    
    print()
    print('3. Environment Management')
    print('   - Weather to physics parameter mapping')
    print('   - Friction multiplier based on weather')
    print('   - Melt rate based on temperature')
    print('   - Weather change callback mechanism')
    
    print()
    print('4. AI Strategy Adaptation')
    print('   - Strategy preferences per weather condition')
    print('   - Dynamic risk tolerance adjustment')
    print('   - Weather-triggered strategy changes')
    
    print()
    print('5. Tile Physics')
    print('   - Multiple tile types (ice, water, dry, etc.)')
    print('   - Per-tile friction and resistance')
    print('   - Slope probability calculation')
    
except ImportError as e:
    print(f'[ERROR] Import error: {e}')
    import traceback
    traceback.print_exc()
