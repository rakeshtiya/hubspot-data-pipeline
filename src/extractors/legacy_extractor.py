#!/usr/bin/env python3
"""
Legacy CRM Data Extractor

Extracts data from legacy CRM sources (PostgreSQL, CSV, Excel).
Supports incremental extraction and batching.

Author: Rakesh Tiya
"""

import logging
from typing import Dict, Optional
from pathlib import Path

import pandas as pd


class LegacyExtractor:
    """
    Extracts data from legacy CRM systems.
    
    Supports:
    - PostgreSQL databases
    - CSV files
    - Excel files
    - Incremental extraction
    """
    
    def __init__(self, config: dict = None):
        """Initialize extractor with configuration."""
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
        self.source_type = self.config.get('source_type', 'csv')
        
    def extract_contacts(self, since: str = None) -> pd.DataFrame:
        """Extract contact records."""
        self.logger.info("Extracting contacts...")
        
        if self.source_type == 'csv':
            return self._extract_from_csv('contacts')
        elif self.source_type == 'postgresql':
            return self._extract_from_db('contacts', since)
        else:
            raise ValueError(f"Unsupported source type: {self.source_type}")
    
    def extract_companies(self, since: str = None) -> pd.DataFrame:
        """Extract company records."""
        self.logger.info("Extracting companies...")
        
        if self.source_type == 'csv':
            return self._extract_from_csv('companies')
        elif self.source_type == 'postgresql':
            return self._extract_from_db('companies', since)
        else:
            raise ValueError(f"Unsupported source type: {self.source_type}")
    
    def extract_deals(self, since: str = None) -> pd.DataFrame:
        """Extract deal records."""
        self.logger.info("Extracting deals...")
        
        if self.source_type == 'csv':
            return self._extract_from_csv('deals')
        elif self.source_type == 'postgresql':
            return self._extract_from_db('deals', since)
        else:
            raise ValueError(f"Unsupported source type: {self.source_type}")
    
    def _extract_from_csv(self, entity: str) -> pd.DataFrame:
        """Extract from CSV file."""
        files = self.config.get('files', {})
        file_path = files.get(entity, f'data/raw/legacy_{entity}.csv')
        
        if not Path(file_path).exists():
            self.logger.warning(f"File not found: {file_path}")
            return pd.DataFrame()
        
        df = pd.read_csv(file_path)
        self.logger.info(f"Extracted {len(df)} {entity} from {file_path}")
        return df
    
    def _extract_from_db(self, entity: str, since: str = None) -> pd.DataFrame:
        """Extract from PostgreSQL database."""
        try:
            from sqlalchemy import create_engine
        except ImportError:
            raise ImportError("sqlalchemy required for database extraction")
        
        db_config = self.config.get('database', {})
        connection_string = (
            f"postgresql://{db_config.get('user', '')}:{db_config.get('password', '')}"
            f"@{db_config.get('host', 'localhost')}:{db_config.get('port', 5432)}"
            f"/{db_config.get('database', 'legacy_crm')}"
        )
        
        engine = create_engine(connection_string)
        
        query = f"SELECT * FROM {entity}"
        if since:
            query += f" WHERE last_modified >= '{since}'"
        
        df = pd.read_sql(query, engine)
        self.logger.info(f"Extracted {len(df)} {entity} from database")
        return df
