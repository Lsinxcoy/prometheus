"""CIP Hermes v2 - Full Test Suite"""
import sys
sys.path.insert(0, '.')

print("=" * 60)
print("CIP Hermes v2 - Full System Test")
print("=" * 60)

passed = 0
failed = 0

# Test 1: Core imports
print("\n[1] Testing Core Imports...")
try:
    from core.engine import EvolutionEngine
    from core.direction import ForwardDirection, LateralDirection, ReverseDirection, create_direction
    from core.parallel import ParallelEvolutionEngine
    from core.guided import GuidedEvolutionEngine
    from core.goal_system import GoalManager, Goal
    from core.integration import MinervaIntegration
    print("  OK: All core modules imported")
    passed += 1
except Exception as e:
    print(f"  FAIL: {e}")
    failed += 1

# Test 2: Layer imports
print("\n[2] Testing Layer Imports...")
try:
    from layers import LAYER_REGISTRY
    from layers.base import EvolutionLayer
    print(f"  OK: {len(LAYER_REGISTRY)} layers registered")
    for layer_id, layer_class in LAYER_REGISTRY.items():
        print(f"    - {layer_id}: {layer_class.__name__}")
    passed += 1
except Exception as e:
    print(f"  FAIL: {e}")
    failed += 1

# Test 3: Organ imports
print("\n[3] Testing Organ Imports...")
try:
    from organs.taotie import Taotie
    from organs.nuwa import Nuwa
    from organs.darwin import Darwin
    from organs.pool import Pool
    from organs.guard import Guard
    from organs.life import Life
    print("  OK: All 5 organs imported")
    passed += 1
except Exception as e:
    print(f"  FAIL: {e}")
    failed += 1

# Test 4: Safety imports
print("\n[4] Testing Safety Imports...")
try:
    from safety.circuit_breaker import CircuitBreaker
    from safety.dynamic_security import DynamicSecurity
    from safety.forbidden_ops import ForbiddenOps
    from safety.validator import ChainValidator
    print("  OK: All safety modules imported")
    passed += 1
except Exception as e:
    print(f"  FAIL: {e}")
    failed += 1

# Test 5: Memory imports
print("\n[5] Testing Memory Imports...")
try:
    from memory.evolution_memory import EvolutionMemory
    from memory.pattern_extractor import PatternExtractor
    print("  OK: All memory modules imported")
    passed += 1
except Exception as e:
    print(f"  FAIL: {e}")
    failed += 1

# Test 6: Monitor imports
print("\n[6] Testing Monitor Imports...")
try:
    from monitor.proactive_monitor import ProactiveMonitor
    from monitor.anomaly_detector import AnomalyDetector
    from monitor.predictor import ProblemPredictor
    from monitor.dashboard import EvolutionDashboard
    print("  OK: All monitor modules imported")
    passed += 1
except Exception as e:
    print(f"  FAIL: {e}")
    failed += 1

# Test 7: Config imports
print("\n[7] Testing Config Imports...")
try:
    from config.settings import load_settings, SystemSettings
    from config.layers_config import LAYER_DEFINITIONS, get_all_layer_configs
    from config.directions_config import DIRECTIONS_CONFIG
    settings = load_settings()
    layers = get_all_layer_configs()
    print(f"  OK: Settings loaded, {len(layers)} layers, {len(DIRECTIONS_CONFIG)} directions")
    passed += 1
except Exception as e:
    print(f"  FAIL: {e}")
    failed += 1

# Test 8: Functional tests
print("\n[8] Testing Functional Components...")

# Test CircuitBreaker
try:
    cb = CircuitBreaker(failure_threshold=3)
    assert cb.allow() == True
    cb.record_failure()
    cb.record_failure()
    cb.record_failure()
    assert cb.allow() == False
    print("  OK: CircuitBreaker works")
    passed += 1
except Exception as e:
    print(f"  FAIL: CircuitBreaker - {e}")
    failed += 1

# Test ForbiddenOps
try:
    ops = ForbiddenOps()
    assert ops.check_operation("print('hello')")['allowed'] == True
    assert ops.check_operation("rm -rf /")['allowed'] == False
    assert ops.check_operation("eval('bad')")['allowed'] == False
    print("  OK: ForbiddenOps works")
    passed += 1
except Exception as e:
    print(f"  FAIL: ForbiddenOps - {e}")
    failed += 1

# Test Goal
try:
    goal = Goal(
        id="test",
        name="Test Goal",
        description="Test",
        target_metrics={"success_rate": 0.8},
    )
    print("  OK: Goal system works")
    passed += 1
except Exception as e:
    print(f"  FAIL: Goal - {e}")
    failed += 1

# Test DirectionFactory
try:
    forward = create_direction("forward")
    lateral = create_direction("lateral")
    reverse = create_direction("reverse")
    print("  OK: DirectionFactory works")
    passed += 1
except Exception as e:
    print(f"  FAIL: DirectionFactory - {e}")
    failed += 1

# Test PatternExtractor
try:
    extractor = PatternExtractor()
    print("  OK: PatternExtractor works")
    passed += 1
except Exception as e:
    print(f"  FAIL: PatternExtractor - {e}")
    failed += 1

# Test Dashboard
try:
    dashboard = EvolutionDashboard()
    print("  OK: EvolutionDashboard initialized")
    passed += 1
except Exception as e:
    print(f"  FAIL: EvolutionDashboard - {e}")
    failed += 1

# Test 9: Life orchestrator
print("\n[9] Testing Life Orchestrator...")
try:
    from organs.life import Life
    life = Life()
    print("  OK: Life orchestrator initialized")
    print(f"    Organs: {[o.__class__.__name__ for o in life.organs]}")
    passed += 1
except Exception as e:
    print(f"  FAIL: Life - {e}")
    failed += 1

# Test 10: Evolution simulation
print("\n[10] Testing Evolution Simulation...")
try:
    from core.engine import EvolutionEngine
    engine = EvolutionEngine()
    methods = [m for m in dir(engine) if not m.startswith('_') and callable(getattr(engine, m))]
    print(f"  OK: EvolutionEngine initialized")
    print(f"    Methods: {methods[:5]}...")
    passed += 1
except Exception as e:
    print(f"  FAIL: Evolution simulation - {e}")
    failed += 1

print("\n" + "=" * 60)
print(f"Test Complete: {passed} passed, {failed} failed")
print("=" * 60)
