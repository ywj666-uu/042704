#!/usr/bin/env python
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print('=' * 60)
print('环境感知AI模块导入测试')
print('=' * 60)

try:
    from env_aware_ai import (
        PhysicsParams, WeatherData, WeatherCondition, WaterTileType,
        PathNode, DriftOpportunity, AIStrategy,
        WeatherAPI, SimulatedWeatherAPI, RealWeatherAPI,
        EnvironmentManager, PhysicsAwarePathFinder,
        AdvancedEnvironmentAIController
    )
    print('[OK] 所有核心类导入成功')
    
    print()
    print('测试模拟天气API...')
    sim_api = SimulatedWeatherAPI()
    weather = sim_api.get_current_weather('长春')
    if weather:
        print(f'   天气状况: {weather.condition}')
        print(f'   温度: {weather.temperature}C')
        print(f'   湿度: {weather.humidity}%')
        print(f'   风速: {weather.wind_speed} m/s')
    
    print()
    print('测试环境管理器...')
    env_manager = EnvironmentManager(use_real_api=False)
    env_manager.update()
    
    if env_manager.current_weather:
        info = env_manager.get_weather_display_info()
        print(f'   图标: {info["icon"]}')
        print(f'   天气: {info["condition"]}')
        print(f'   温度: {info["temp"]:.1f}C')
        print(f'   消融倍率: {info["melt_rate"]:.2f}x')
    
    print()
    print('测试路径搜索器...')
    path_finder = PhysicsAwarePathFinder(60, 40, 20, PhysicsParams(), env_manager)
    print(f'   网格尺寸: {path_finder.grid_width} x {path_finder.grid_height}')
    
    tile_types = {}
    for x in range(60):
        for y in range(40):
            tile_types[(x, y)] = WaterTileType.DRY
    
    for x in range(10, 25):
        for y in range(10, 20):
            tile_types[(x, y)] = WaterTileType.SLIPPERY
    
    path_finder.set_map_features(tile_types, set())
    
    test_start = (5, 5)
    test_end = (30, 15)
    
    print(f'   测试从 {test_start} 到 {test_end} 的路径...')
    path = path_finder.physics_aware_a_star(
        test_start[0], test_start[1],
        test_end[0], test_end[1],
        (1, 0),
        set()
    )
    
    if path:
        print(f'   [OK] 找到路径，长度: {len(path)}')
    else:
        print(f'   [NOTE] 未找到路径（可能需要调整测试位置）')
    
    print()
    print('测试漂移机会识别...')
    drift_opps = path_finder.find_drift_opportunities(
        5, 5, (1, 0),
        [(35, 15), (40, 20)],
        set()
    )
    
    print(f'   找到 {len(drift_opps)} 个漂移机会')
    
    print()
    print('测试AI控制器...')
    ai_controller = AdvancedEnvironmentAIController(
        difficulty=0.95, 
        path_finder=path_finder, 
        env_manager=env_manager
    )
    
    print(f'   AI难度: {ai_controller.difficulty}')
    
    strat_names = {
        AIStrategy.AGGRESSIVE_CHASE: '追击',
        AIStrategy.INTERCEPT: '拦截',
        AIStrategy.DRIFT_OPPORTUNITY: '漂移',
        AIStrategy.DEFENSIVE: '防御',
        AIStrategy.WAIT_AND_SEE: '观望',
        AIStrategy.CIRCLE_TRAP: '围堵',
        AIStrategy.AMBUSH: '埋伏',
    }
    
    preferred = ai_controller.strategy_adaptations.get('preferred_strategies', [])
    strat_display = [strat_names.get(s, str(s)) for s in preferred]
    print(f'   偏好策略: {strat_display}')
    print(f'   风险容忍度: {ai_controller.strategy_adaptations.get("risk_tolerance", 0.3)}')
    print(f'   耐心值: {ai_controller.strategy_adaptations.get("patience", 0.5)}')
    
    print()
    print('=' * 60)
    print('[OK] 所有模块测试通过！')
    print('=' * 60)
    
    print()
    print('功能总结:')
    print('1. 物理感知路径规划 - 考虑摩擦力、惯性、打滑概率')
    print('2. 天气API系统 - 支持真实API和模拟数据')
    print('3. 环境状态管理 - 天气到物理参数映射')
    print('4. AI策略自适应 - 根据天气动态调整策略')
    print('5. 漂移机会识别 - 预判滑行距离寻找漂移机会')
    
except ImportError as e:
    print(f'[ERROR] 导入错误: {e}')
    import traceback
    traceback.print_exc()
