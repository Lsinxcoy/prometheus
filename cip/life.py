#!/usr/bin/env python3
"""Main entry point for CIP Hermes v2."""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from config.settings import load_settings, SystemSettings
from config.layers_config import get_all_layer_configs
from config.directions_config import get_all_direction_configs
from core.integration import MinervaIntegration
from core.goal_system import GoalManager, GoalPriority
from core.goal_driven import GoalDrivenEvolution


def setup_logging(log_level: str = "INFO"):
    """Setup logging configuration."""
    # Create logs directory if it doesn't exist
    Path("logs").mkdir(exist_ok=True)
    
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("logs/cip_hermes.log"),
        ],
    )


async def run_system(settings: SystemSettings):
    """Run the main system."""
    logger = logging.getLogger(__name__)
    logger.info("Starting CIP Hermes v2 system")
    
    # Initialize components
    evolution = GoalDrivenEvolution(settings)
    
    # Create initial goals
    evolution.create_evolution_goal(
        name="Performance Optimization",
        target_metrics={"speed": 0.8, "efficiency": 0.7},
        target_layers=[0, 1, 2],
        priority=GoalPriority.HIGH,
    )
    
    evolution.create_evolution_goal(
        name="Capability Expansion",
        target_metrics={"features": 0.6, "skills": 0.5},
        target_layers=[3, 4, 5],
        priority=GoalPriority.MEDIUM,
    )
    
    # Run evolution cycle
    steps = evolution.run_evolution_cycle(max_steps=50)
    logger.info(f"Completed {len(steps)} evolution steps")
    
    # Print status
    status = evolution.get_status()
    logger.info(f"System status: {status}")
    
    return status


def main():
    """Main function."""
    parser = argparse.ArgumentParser(description="CIP Hermes v2 System")
    parser.add_argument(
        "--mode",
        choices=["run", "server", "test"],
        default="run",
        help="Operating mode",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Path to configuration file",
    )
    
    args = parser.parse_args()
    
    # Setup logging
    setup_logging(args.log_level)
    
    # Load settings
    settings = load_settings()
    
    # Create logs directory
    Path("logs").mkdir(exist_ok=True)
    
    if args.mode == "run":
        asyncio.run(run_system(settings))
    elif args.mode == "server":
        print("Server mode not implemented yet")
    elif args.mode == "test":
        print("Running tests...")
        # Import and run tests if available
        try:
            from tests import run_tests
            run_tests()
        except ImportError:
            print("No test module found")


if __name__ == "__main__":
    main()
