#!/usr/bin/env python3
"""
Logging configuration for the pipeline.

Author: Rakesh Tiya
"""

import logging
import sys
from pathlib import Path
from datetime import datetime


def setup_logging(level: str = 'INFO', log_file: str = None) -> logging.Logger:
    """
    Configure logging for the pipeline.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
        log_file: Optional file path for log output
        
    Returns:
        Configured logger
    """
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    
    handlers = [logging.StreamHandler(sys.stdout)]
    
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file))
    
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format=log_format,
        handlers=handlers
    )
    
    return logging.getLogger('pipeline')


class PipelineLogger:
    """
    Custom logger with pipeline-specific formatting.
    """
    
    def __init__(self, name: str = 'pipeline'):
        self.logger = logging.getLogger(name)
        self.start_time = None
        
    def start_phase(self, phase_name: str):
        """Log the start of a pipeline phase."""
        self.start_time = datetime.now()
        self.logger.info("=" * 50)
        self.logger.info(f"STARTING: {phase_name}")
        self.logger.info("=" * 50)
    
    def end_phase(self, phase_name: str, records_processed: int = None):
        """Log the end of a pipeline phase."""
        duration = (datetime.now() - self.start_time).total_seconds() if self.start_time else 0
        self.logger.info(f"COMPLETED: {phase_name} in {duration:.2f}s")
        if records_processed:
            self.logger.info(f"Records processed: {records_processed:,}")
    
    def log_stats(self, stats: dict):
        """Log statistics dictionary."""
        for key, value in stats.items():
            if isinstance(value, float):
                self.logger.info(f"  {key}: {value:.2f}")
            elif isinstance(value, int):
                self.logger.info(f"  {key}: {value:,}")
            else:
                self.logger.info(f"  {key}: {value}")
