#!/usr/bin/env python3
"""
Utility functions for the CRM Data Migration Pipeline.

Author: Rakesh Tiya
"""

import logging
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, Any, Optional

import yaml


def setup_logging(level: str = 'INFO') -> None:
    """Configure logging for the pipeline."""
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )


@dataclass
class DeduplicationConfig:
    """Configuration for deduplication."""
    enabled: bool = True
    threshold: float = 0.85
    blocking_keys: Dict[str, list] = field(default_factory=dict)


@dataclass
class TransformationConfig:
    """Configuration for transformations."""
    phone_normalization: Dict[str, Any] = field(default_factory=dict)
    email_validation: Dict[str, Any] = field(default_factory=dict)
    deduplication: DeduplicationConfig = field(default_factory=DeduplicationConfig)


@dataclass
class ExtractionConfig:
    """Configuration for data extraction."""
    source_type: str = 'csv'
    files: Dict[str, str] = field(default_factory=dict)
    database: Dict[str, Any] = field(default_factory=dict)
    batch_size: int = 10000


@dataclass
class ValidationConfig:
    """Configuration for validation."""
    strict_mode: bool = False
    fail_on_error: bool = False


@dataclass
class LoadingConfig:
    """Configuration for data loading."""
    format: str = 'csv'
    output_dir: str = 'data/processed'


@dataclass
class PipelineConfig:
    """Complete pipeline configuration."""
    name: str = 'migration-pipeline'
    version: str = '1.0.0'
    extraction: ExtractionConfig = field(default_factory=ExtractionConfig)
    transformation: TransformationConfig = field(default_factory=TransformationConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    loading: LoadingConfig = field(default_factory=LoadingConfig)
    output_dir: str = 'data/processed'
    
    @classmethod
    def from_yaml(cls, path: str) -> 'PipelineConfig':
        """Load configuration from YAML file."""
        with open(path, 'r') as f:
            data = yaml.safe_load(f)
        
        config = cls()
        
        # Pipeline info
        pipeline_data = data.get('pipeline', {})
        config.name = pipeline_data.get('name', config.name)
        config.version = pipeline_data.get('version', config.version)
        
        # Extraction config
        ext_data = data.get('extraction', {})
        config.extraction = ExtractionConfig(
            source_type=ext_data.get('source_type', 'csv'),
            files=ext_data.get('files', {}),
            database=ext_data.get('database', {}),
            batch_size=ext_data.get('batch_size', 10000)
        )
        
        # Transformation config
        trans_data = data.get('transformation', {})
        dedup_data = trans_data.get('deduplication', {})
        config.transformation = TransformationConfig(
            phone_normalization=trans_data.get('phone_normalization', {}),
            email_validation=trans_data.get('email_validation', {}),
            deduplication=DeduplicationConfig(
                enabled=dedup_data.get('enabled', True),
                threshold=dedup_data.get('threshold', 0.85),
                blocking_keys=dedup_data.get('blocking_keys', {})
            )
        )
        
        # Validation config
        val_data = data.get('validation', {})
        config.validation = ValidationConfig(
            strict_mode=val_data.get('strict_mode', False),
            fail_on_error=val_data.get('fail_on_error', False)
        )
        
        # Loading config
        load_data = data.get('loading', {})
        config.loading = LoadingConfig(
            format=load_data.get('format', 'csv'),
            output_dir=load_data.get('output_dir', 'data/processed')
        )
        
        config.output_dir = data.get('output', {}).get('dir', 'data/processed')
        
        return config
