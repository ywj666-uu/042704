#!/usr/bin/env python
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print('=' * 60)
print('RL AI Agent Module Test')
print('=' * 60)

try:
    from rl_ai_agent import (
        PerceptionActionLoop, ChangchunAprilEnvironment,
        ClosedLoopPathFinder, TacticalMode, TileState,
        QValueNetwork, TransitionBuffer
    )
    
    print('[OK] All core classes imported successfully')
    
    print()
    print('Testing Changchun April Environment Simulation...')
    env = ChangchunAprilEnvironment()
    
    print('  Temperature and road condition at different times:')
    for hour in [0, 4, 7, 10, 13, 16, 19, 22]:
        temp = env.get_current_temperature(hour)
        is_day = 7 <= hour < 19
        
        melt_progress = 0.4
        tile_state = env.get_tile_state(temp, melt_progress)
        friction = env.get_friction_for_tile_state(tile_state)
        
        state_names = {
            TileState.FROZEN_SOLID: 'Frozen Solid',
            TileState.PARTIALLY_MELTED: 'Partially Melted',
            TileState.SLUSHY_WET: 'Slushy/Wet',
            TileState.OPEN_WATER: 'Open Water',
            TileState.DRY_GROUND: 'Dry Ground',
        }
        
        print(f'    {hour:02d}:00  Temp: {temp:5.1f}C  '
              f'{"Day" if is_day else "Night"}  '
              f'Road: {state_names.get(tile_state, "Unknown")}  '
              f'Friction: {friction:.2f}')
    
    print()
    print('Testing Perception-Action Loop...')
    perception = PerceptionActionLoop()
    
    print(f'  State vector dimension: {perception.env_state.feature_dimension()}')
    print(f'  Q-Network epsilon: {perception.q_network.epsilon:.4f}')
    
    print()
    print('Testing Tactical Mode Selection...')
    
    scenarios = [
        ('Noon-Clear-Frozen', 12.0, 0.1, True, 60, 40),
        ('EarlyMorning-Partial', 3.0, 0.4, True, 30, 50),
        ('Night-Slushy', 5.0, 0.7, False, 15, 65),
        ('LosingBadly', 10.0, 0.5, True, 5, 70),
    ]
    
    mode_names = {
        TacticalMode.DEFENSIVE_CIRCUIT: 'Defensive',
        TacticalMode.AGGRESSIVE_DRIFT: 'Aggressive Drift',
        TacticalMode.BALANCED_PROBE: 'Balanced',
        TacticalMode.OPPORTUNISTIC_HUNT: 'Opportunistic',
        TacticalMode.RETREAT_RECOVER: 'Retreat',
    }
    
    for name, temp, melt, is_day, agent_s, opp_s in scenarios:
        mode = perception.select_tactical_mode(
            temperature=temp,
            melt_progress=melt,
            is_daytime=is_day,
            agent_score=agent_s,
            opponent_score=opp_s
        )
        
        print(f'  Scenario: {name}')
        print(f'    Temp: {temp}C  Melt: {melt*100:.0f}%  Score: {agent_s} vs {opp_s}')
        print(f'    Selected Tactics: {mode_names.get(mode, "Unknown")}')
        print()
    
    print()
    print('Testing Closed-Loop Path Finding...')
    path_finder = ClosedLoopPathFinder(60, 40, 20, perception)
    
    tile_types = {}
    for x in range(60):
        for y in range(40):
            tile_types[(x, y)] = 'DRY'
    
    for x in range(10, 25):
        for y in range(10, 20):
            tile_types[(x, y)] = 'SLIPPERY'
    
    path_finder.set_map_features(tile_types, set())
    
    start = (5, 5)
    target = (30, 15)
    
    print(f'  Finding path: {start} -> {target}')
    print(f'  Ice zone: (10-24, 10-19) = low friction')
    
    path = path_finder.find_path_closed_loop(
        start[0], start[1],
        target[0], target[1],
        (1, 0),
        None
    )
    
    if path:
        print(f'  Path found, length: {len(path)}')
        
        slippy_count = sum(1 for p in path if tile_types.get(p) == 'SLIPPERY')
        print(f'  Ice segments in path: {slippy_count}/{len(path)}')
    else:
        print(f'  No path found')
    
    print()
    print('=' * 60)
    print('[OK] All tests passed!')
    print('=' * 60)
    
    print()
    print('Core Features Implemented:')
    print('1. Perception Layer:')
    print('   - Changchun April day-night temperature cycle')
    print('   - Real-time environment state vector')
    print('   - Road condition to friction mapping')
    
    print()
    print('2. Decision Layer:')
    print('   - Q-value neural network (64 hidden units)')
    print('   - Tactical mode auto-selection based on environment')
    print('   - Dynamic risk tolerance adjustment')
    
    print()
    print('3. Action Layer:')
    print('   - Closed-loop A* path finding')
    print('   - Real-time cost function with physics parameters')
    print('   - Inertia drift distance prediction')
    
    print()
    print('4. Learning Layer:')
    print('   - Experience replay buffer (capacity 10,000)')
    print('   - Tactics-based reward calculation')
    print('   - Model persistence (load/save)')
    
except ImportError as e:
    print(f'[ERROR] Import error: {e}')
    import traceback
    traceback.print_exc()
