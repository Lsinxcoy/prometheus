# CIP Hermes v2

Advanced Evolution System for CIP Hermes - A goal-driven evolution framework with 12-layer architecture and 3-direction optimization.

## Features

- **12-Layer Evolution Architecture**: Comprehensive evolution across meta-parameters, strategies, skills, configuration, code, memory, communication, perception, reasoning, learning, adaptation, and integration.
- **3-Direction Optimization**: Performance, capability, and robustness evolution directions.
- **Goal-Driven Evolution**: Intelligent goal management system that guides evolution process.
- **Minerva V2 Integration**: Seamless integration with Minerva V2 for advanced AI capabilities.
- **Docker Deployment**: Easy deployment with Docker Compose.
- **Monitoring & Observability**: Built-in Prometheus and Grafana integration.

## Architecture

```
CIP Hermes v2
├── config/                  # Configuration management
│   ├── settings.py          # Pydantic-based settings
│   ├── layers_config.py     # 12 layer configurations
│   └── directions_config.py # 3 direction configurations
├── core/                    # Core system components
│   ├── integration.py       # Minerva V2 integration
│   ├── goal_system.py       # Goal management
│   └── goal_driven.py       # Goal-driven evolution
├── layers/                  # Evolution layers (existing)
├── memory/                  # Memory management (existing)
├── monitor/                 # Monitoring systems (existing)
├── organs/                  # Organ systems (existing)
├── safety/                  # Safety systems (existing)
└── tests/                   # Test suite
```

## Installation

### From source

```bash
git clone https://github.com/cip-hermes/cip-hermes-v2.git
cd cip-hermes-v2
pip install -e ".[dev]"
```

### With Docker

```bash
docker-compose up -d
```

## Quick Start

### Basic Usage

```python
from config.settings import load_settings
from core.goal_driven import GoalDrivenEvolution
from core.goal_system import GoalPriority

# Load settings
settings = load_settings()

# Initialize evolution system
evolution = GoalDrivenEvolution(settings)

# Create a goal
goal = evolution.create_evolution_goal(
    name="Performance Optimization",
    target_metrics={"speed": 0.8, "efficiency": 0.7},
    target_layers=[0, 1, 2],
    priority=GoalPriority.HIGH,
)

# Run evolution cycle
steps = evolution.run_evolution_cycle(max_steps=100)

# Get status
status = evolution.get_status()
print(status)
```

### Command Line

```bash
# Run the system
python life.py --mode run

# Run with specific log level
python life.py --mode run --log-level DEBUG

# Run tests
python life.py --mode test
```

## Configuration

### Environment Variables

All settings can be configured via environment variables with the prefix `CIP_HERMES_`:

```bash
export CIP_HERMES_SYSTEM_NAME="My System"
export CIP_HERMES_DEBUG=true
export CIP_HERMES_LOG_LEVEL=DEBUG
export CIP_HERMES_MINERVA_V2_ENDPOINT="http://minerva:8000"
```

### Configuration Files

- `config/settings.py`: Main system settings
- `config/layers_config.py`: Layer-specific configurations
- `config/directions_config.py`: Direction-specific configurations

## Docker Deployment

### Services

- **cip-hermes**: Main application container
- **minerva**: Minerva V2 AI service
- **redis**: Caching and message queue
- **prometheus**: Metrics collection
- **grafana**: Metrics visualization

### Deployment Commands

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f cip-hermes

# Stop services
docker-compose down
```

## Development

### Setup Development Environment

```bash
pip install -e ".[dev]"
pre-commit install
```

### Code Quality

```bash
# Format code
black .

# Lint code
ruff check .

# Type checking
mypy .

# Run tests
pytest
```

## Monitoring

### Prometheus Metrics

The system exposes metrics at `/metrics` endpoint for Prometheus scraping.

### Grafana Dashboards

Access Grafana at `http://localhost:3000` with default credentials:
- Username: `admin`
- Password: `admin`

## API Reference

### MinervaIntegration

```python
from core.integration import MinervaIntegration

async with MinervaIntegration(endpoint="http://localhost:8000") as client:
    # Health check
    response = await client.health_check()
    
    # Send evolution data
    response = await client.send_evolution_data(layer_id=0, data={})
    
    # Get history
    response = await client.get_evolution_history(layer_id=0)
```

### GoalManager

```python
from core.goal_system import GoalManager, GoalPriority

manager = GoalManager(max_active_goals=10)

# Create goal
goal = manager.create_goal(
    name="Test Goal",
    priority=GoalPriority.HIGH,
    target_metrics={"accuracy": 0.9},
)

# Activate goal
manager.activate_goal(goal.id)

# Update progress
manager.update_progress(goal.id, {"accuracy": 0.85})
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Push to the branch
5. Create a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

- Documentation: [https://cip-hermes-v2.readthedocs.io](https://cip-hermes-v2.readthedocs.io)
- Issues: [GitHub Issues](https://github.com/cip-hermes/cip-hermes-v2/issues)
- Discussions: [GitHub Discussions](https://github.com/cip-hermes/cip-hermes-v2/discussions)
