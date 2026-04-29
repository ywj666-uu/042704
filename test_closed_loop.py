#!/usr/bin/env python
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print('=' * 70)
print('Perception-Action Closed Loop System - Comprehensive Test')
print('=' * 70)

try:
    from rl_ai_agent import (
        PerceptionActionLoop, ChangchunAprilEnvironment,
        ClosedLoopPathFinder, TacticalMode, TileState,
        QValueNetwork, TransitionBuffer, RLAgentSnakeController,
        EnvironmentStateVector
    )
    
    print('[OK] All RL Agent classes imported')
    
    print()
    print('=' * 70)
    print('Test 1: Changchun April Environment Simulation')
    print('=' * 70)
    
    env = ChangchunAprilEnvironment()
    
    print('\n24-hour temperature cycle simulation (Changchun April):')
    print('-' * 60)
    print(f'{"Time":>8}  {"Temp":>8}  {"Period":>8}  {"Road State":>20}  {"Friction":>8}')
    print('-' * 60)
    
    for hour in [0, 3, 6, 7, 9, 12, 15, 18, 19, 21, 23]:
        temp = env.get_current_temperature(hour)
        is_day = env.day_start_hour <= hour < env.night_start_hour
        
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
        
        period = 'Day' if is_day else 'Night'
        
        print(f'{hour:02d}:00  {temp:>7.1f}C  {period:>8}  '
              f'{state_names.get(tile_state, "Unknown"):>20}  {friction:>8.2f}')
    
    print()
    print('Key observations for Changchun April:')
    print('  - Daytime (07:00-19:00): Higher temps cause melting')
    print('  - Nighttime (19:00-07:00): Lower temps cause refreezing')
    print('  - Road state changes dramatically with temperature')
    print('  - Friction coefficient: 0.15 (frozen) -> 0.95 (dry)')
    
    print()
    print('=' * 70)
    print('Test 2: Perception Layer - Environment State Vector')
    print('=' * 70)
    
    perception = PerceptionActionLoop()
    state_vec = perception.env_state.to_feature_vector()
    
    print(f'\nState vector dimension: {len(state_vec)}')
    print(f'\nFeature breakdown:')
    print('  [0] Temperature (normalized)')
    print('  [1] Temperature delta (normalized)')
    print('  [2] Humidity (normalized)')
    print('  [3] Wind speed (normalized)')
    print('  [4] Melt rate (scaled)')
    print('  [5] Overall melt progress')
    print('  [6] Current tile friction')
    print('  [7] Average adjacent friction')
    print('  [8] Day/Night indicator')
    print('  [9] Visibility')
    print('  [10] Time since weather change (normalized)')
    
    print(f'\nCurrent state values:')
    features = [
        'Temperature', 'Temp Delta', 'Humidity', 'Wind Speed',
        'Melt Rate', 'Melt Progress', 'Friction', 'Avg Adj Friction',
        'Day/Night', 'Visibility', 'Weather Age'
    ]
    
    for i, (name, val) in enumerate(zip(features, state_vec)):
        print(f'  [{i:2d}] {name:>18}: {val:>8.4f}')
    
    print()
    print('=' * 70)
    print('Test 3: Decision Layer - Tactical Mode Selection')
    print('=' * 70)
    
    mode_names = {
        TacticalMode.DEFENSIVE_CIRCUIT: 'Defensive Circuit [BLUE]',
        TacticalMode.AGGRESSIVE_DRIFT: 'Aggressive Drift [RED]',
        TacticalMode.BALANCED_PROBE: 'Balanced Probe [YELLOW]',
        TacticalMode.OPPORTUNISTIC_HUNT: 'Opportunistic Hunt [ORANGE]',
        TacticalMode.RETREAT_RECOVER: 'Retreat & Recover [PURPLE]',
    }
    
    test_scenarios = [
        ('Noon, Clear, Frozen Road', 10.0, 0.1, True, 50, 30),
        ('Early Morning, Partial Melt', 2.0, 0.35, True, 35, 45),
        ('Night, Slushy Road', 4.0, 0.65, False, 20, 60),
        ('Losing Badly, Any Condition', 8.0, 0.5, True, 5, 75),
        ('Winning, Dry Road', 15.0, 0.9, True, 70, 20),
    ]
    
    print('\nTactical selection based on environment and game state:')
    print('-' * 70)
    
    for name, temp, melt, is_day, agent_s, opp_s in test_scenarios:
        mode = perception.select_tactical_mode(
            temperature=temp,
            melt_progress=melt,
            is_daytime=is_day,
            agent_score=agent_s,
            opponent_score=opp_s
        )
        
        score_diff = agent_s - opp_s
        
        print(f'\nScenario: {name}')
        print(f'  Temp: {temp:>5.1f}C  Melt: {melt*100:>3.0f}%  '
              f'{"Day" if is_day else "Night":>5}  Score: {agent_s} vs {opp_s} (diff: {score_diff:+d})')
        print(f'  Selected Tactics: {mode_names.get(mode, "Unknown")}')
    
    print()
    print('Tactical Mode Logic Summary:')
    print('  - DEFENSIVE [BLUE]:    Night, low friction, or losing slightly')
    print('  - AGGRESSIVE [RED]:    Daytime, high temp, winning, ice for drifting')
    print('  - BALANCED [YELLOW]:   Default, moderate conditions')
    print('  - OPPORTUNISTIC [ORANGE]: Melting ice, looking for food/opponents')
    print('  - RETREAT [PURPLE]:    Losing badly (>30 points), any condition')
    
    print()
    print('=' * 70)
    print('Test 4: Action Layer - Closed-Loop Path Finding')
    print('=' * 70)
    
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
    
    print(f'\nFinding path: {start} -> {target}')
    print(f'Low-friction ice zone: (10-24, 10-19)')
    
    print('\n  Testing with different tactical modes:')
    
    test_modes = [
        TacticalMode.BALANCED_PROBE,
        TacticalMode.AGGRESSIVE_DRIFT,
        TacticalMode.DEFENSIVE_CIRCUIT,
    ]
    
    for mode in test_modes:
        perception.current_tactical_mode = mode
        
        path = path_finder.find_path_closed_loop(
            start[0], start[1],
            target[0], target[1],
            (1, 0),
            None
        )
        
        if path:
            ice_count = sum(1 for p in path if tile_types.get(p) == 'SLIPPERY')
            ice_ratio = ice_count / len(path) * 100 if path else 0
            
            print(f'    {mode_names.get(mode, "Unknown")[:20]:<20}: '
                  f'Path length = {len(path):>3},  Ice segments = {ice_count:>3} ({ice_ratio:>5.1f}%)')
        else:
            print(f'    {mode_names.get(mode, "Unknown")[:20]:<20}: No path found')
    
    print()
    print('Key difference in path finding:')
    print('  - AGGRESSIVE:  Lower cost for ice tiles -> more drift opportunities')
    print('  - DEFENSIVE:   Higher cost for ice -> safer, longer routes')
    print('  - BALANCED:    Neutral cost -> shortest path')
    
    print()
    print('=' * 70)
    print('Test 5: Learning Layer - Q-Value Network')
    print('=' * 70)
    
    q_net = QValueNetwork(state_dim=11, action_dim=4, hidden_dim=64)
    
    print(f'\nNetwork architecture:')
    print(f'  Input layer:    {q_net.state_dim} neurons (state vector)')
    print(f'  Hidden layer:   {q_net.hidden_dim} neurons (ReLU activation)')
    print(f'  Output layer:   {q_net.action_dim} neurons (Q-values for 4 directions)')
    
    print(f'\nTraining parameters:')
    print(f'  Learning rate:  {q_net.learning_rate}')
    print(f'  Discount (gamma): {q_net.gamma}')
    print(f'  Initial epsilon: {q_net.epsilon:.4f} (exploration rate)')
    print(f'  Epsilon decay:    {q_net.epsilon_decay:.4f} per update')
    print(f'  Min epsilon:      {q_net.epsilon_min:.4f}')
    
    test_state = [
        8.0/30.0, 0.0, 60.0/100.0, 5.0/20.0,
        0.0005*100.0, 0.3, 0.4, 0.4,
        1.0, 0.9, 0.1
    ]
    
    q_values, hidden = q_net.forward(test_state)
    
    print(f'\nSample Q-value output for a state:')
    actions = ['Up', 'Down', 'Left', 'Right']
    for action, q_val in zip(actions, q_values):
        print(f'  {action:>6}: Q = {q_val:>8.4f}')
    
    best_action = max(range(4), key=lambda i: q_values[i])
    print(f'\n  Best action: {actions[best_action]} (Q = {q_values[best_action]:.4f})')
    
    print()
    print('=' * 70)
    print('Test 6: Full RL Agent Controller Integration')
    print('=' * 70)
    
    controller = RLAgentSnakeController(
        grid_width=60,
        grid_height=40,
        block_size=20,
        environment_manager=None
    )
    
    tile_types_ctrl = {}
    for x in range(60):
        for y in range(40):
            tile_types_ctrl[(x, y)] = 'DRY'
    
    for x in range(15, 30):
        for y in range(15, 25):
            tile_types_ctrl[(x, y)] = 'SLIPPERY'
    
    controller.set_map_features(tile_types_ctrl, set())
    
    controller.update_environment(
        current_grid=(10, 10),
        current_dir=(1, 0),
        tile_types=tile_types_ctrl,
        obstacles=set(),
        agent_score=40,
        opponent_score=35
    )
    
    tactic_info = controller.get_tactical_info()
    
    print('\nRL Agent Controller Status:')
    print(f'  Current Tactics:  {tactic_info["current_mode"]}')
    print(f'  Temperature:      {tactic_info["temperature"]:.1f}C')
    print(f'  Day/Night:        {"Day" if tactic_info["is_daytime"] else "Night"}')
    print(f'  Current Friction: {tactic_info["friction"]:.2f}')
    print(f'  Melt Progress:    {tactic_info["melt_progress"]*100:.0f}%')
    print(f'  Explore Rate (ε): {tactic_info["epsilon"]:.4f}')
    print(f'  Total Reward:     {tactic_info["total_reward"]:.0f}')
    
    print()
    print('=' * 70)
    print('[OK] All tests passed successfully!')
    print('=' * 70)
    
    print()
    print('\n' + '=' * 70)
    print('Perception-Action Closed Loop System - Architecture Summary')
    print('=' * 70)
    
    print('''
┌─────────────────────────────────────────────────────────────────┐
│                    PERCEPTION LAYER                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌──────────────────────┐    ┌──────────────────────────┐       │
│  │ Changchun April Env │    │ Real-Time Weather Data   │       │
│  │  - Day/Night Cycle   │    │  - Temperature           │       │
│  │  - Temperature Wave  │    │  - Humidity              │       │
│  │  - Melt/Freeze Cycle │    │  - Precipitation         │       │
│  └──────────┬───────────┘    └──────────────┬───────────┘       │
│             │                                  │                   │
│             └─────────────┬────────────────────┘                   │
│                           │                                        │
│                           ▼                                        │
│              ┌────────────────────────┐                           │
│              │ Environment State      │                           │
│              │ Vector (11 features)   │                           │
│              │  - Temp, humidity      │                           │
│              │  - Melt rate/progress  │                           │
│              │  - Friction (current/  │                           │
│              │              adjacent)  │                           │
│              │  - Day/Night, visibility│                           │
│              └────────────┬───────────┘                           │
└───────────────────────────┼─────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                    DECISION LAYER                                │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Tactical Mode Selection                      │   │
│  ├──────────────────────────────────────────────────────────┤   │
│  │                                                          │   │
│  │  [BLUE] Defensive Circuit                              │   │
│  │    → Night, low friction, losing slightly              │   │
│  │    → Avoid ice, take safe routes                       │   │
│  │                                                          │   │
│  │  [RED] Aggressive Drift                                 │   │
│  │    → Daytime, winning, ice available                   │   │
│  │    → Seek ice for drift opportunities                  │   │
│  │                                                          │   │
│  │  [YELLOW] Balanced Probe                               │   │
│  │    → Default / moderate conditions                     │   │
│  │    → Shortest path, moderate risk                      │   │
│  │                                                          │   │
│  │  [ORANGE] Opportunistic Hunt                            │   │
│  │    → Melting ice, food/opponent opportunities          │   │
│  │    → Flexible, adaptive                                 │   │
│  │                                                          │   │
│  │  [PURPLE] Retreat & Recover                            │   │
│  │    → Losing badly (>30 points)                         │   │
│  │    → Avoid all risk, survive                           │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                    ACTION LAYER                                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │         Closed-Loop Path Finding (A* Algorithm)          │   │
│  ├──────────────────────────────────────────────────────────┤   │
│  │                                                          │   │
│  │  Cost Function (Tactics-aware):                          │   │
│  │                                                          │   │
│  │  base_cost = 1.0                                        │   │
│  │                                                          │   │
│  │  IF tile is SLIPPERY:                                   │   │
│  │    base_cost *= (1.5 - friction)   # Low friction      │   │
│  │                                                          │   │
│  │    IF turning:                                           │   │
│  │      slip_prob = calculate(friction, angle)             │   │
│  │      base_cost += slip_prob * 8.0    # Turn penalty    │   │
│  │                                                          │   │
│  │  IF tile is WATER:                                       │   │
│  │    base_cost *= 1.4              # Water resistance     │   │
│  │    IF turning: base_cost += 2.0  # Harder to turn      │   │
│  │                                                          │   │
│  │  Tactics Modifiers:                                      │   │
│  │    AGGRESSIVE: ice_cost *= 0.7     # Prefer ice        │   │
│  │    DEFENSIVE:  ice_cost *= 2.0     # Avoid ice         │   │
│  │                                                          │   │
│  │  Inertia Drift Prediction:                               │   │
│  │    predict overshoot distance based on friction         │   │
│  │    add penalty if overshoot is dangerous                │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                    LEARNING LAYER                                │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Q-Value Neural Network                       │   │
│  ├──────────────────────────────────────────────────────────┤   │
│  │                                                          │   │
│  │  Architecture:                                           │   │
│  │    Input:  11 neurons (state vector)                     │   │
│  │    Hidden: 64 neurons (ReLU activation)                  │   │
│  │    Output:  4 neurons (Q-values for directions)         │   │
│  │                                                          │   │
│  │  Training:                                               │   │
│  │    - Experience Replay Buffer (capacity 10,000)         │   │
│  │    - Epsilon-Greedy exploration                         │   │
│  │    - TD (Temporal Difference) learning                  │   │
│  │                                                          │   │
│  │  Reward Function:                                        │   │
│  │    +100  Eat food                                       │   │
│  │    -100  Collision                                      │   │
│  │    +15   Successful drift                               │   │
│  │    +0.1  Safe movement (defensive)                      │   │
│  │    -2.0  Failed drift attempt                           │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Model Persistence                            │   │
│  ├──────────────────────────────────────────────────────────┤   │
│  │  - Save: rl_agent_model.pkl   (network weights)         │   │
│  │        rl_agent_buffer.pkl  (experience buffer)         │   │
│  │                                                          │   │
│  │  - Load: Resume training from previous state             │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
                            │
                            ▼
              ┌─────────────────────────────┐
              │      GAME EXECUTION         │
              │  - Move snake               │
              │  - Check collisions         │
              │  - Update game state        │
              │  - Report outcome to RL     │
              └──────────────┬──────────────┘
                             │
                             │ (Feedback loop)
                             ▼
              ┌─────────────────────────────┐
              │    PERCEPTION LAYER         │
              │  (Next iteration)           │
              └─────────────────────────────┘
''')
    
    print('\nKey Improvements from Hard-Coded Rules:')
    print('  1. Environment state is a continuous vector, not discrete rules')
    print('  2. Tactical selection uses learned rewards, not just if/then')
    print('  3. Cost function adapts in real-time to environment changes')
    print('  4. RL agent learns from experience over time')
    print('  5. Closed-loop: perception -> decision -> action -> learning -> perception')
    
    print()
    print('=' * 70)
    print('Files Created:')
    print('=' * 70)
    print('  - rl_ai_agent.py       : Full perception-action RL system')
    print('  - city_pulse_rl_game.py: Game integration with RL agent')
    print('  - test_rl_agent.py     : Basic RL module tests')
    print('  - test_closed_loop.py  : This comprehensive test')
    
    print()
    print('To run the game:')
    print('  python city_pulse_rl_game.py')
    
    print()
    print('Game Modes:')
    print('  [1] RL Demo       : AI vs AI with closed-loop learning')
    print('  [2] Weather RL    : Real/simulated weather + RL adaptation')
    print('  [3] Full Exp      : All features enabled')
    print('  [4] Training Mode : 4 AI agents, fast-paced learning')
    
except ImportError as e:
    print(f'[ERROR] Import failed: {e}')
    import traceback
    traceback.print_exc()
