#!/usr/bin/env python3
"""
Company and Deal Transformers

Author: Rakesh Tiya
"""

import re
import logging
from typing import Dict, Optional

import pandas as pd
import numpy as np


class CompanyTransformer:
    """Transforms company data for HubSpot compatibility."""
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
    
    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply all company transformations."""
        result = df.copy()
        
        # Clean company names
        result['company_name'] = result['company_name'].apply(self._standardize_company_name)
        
        # Standardize domain
        result['domain'] = result['domain'].apply(self._clean_domain)
        
        # Clean phone
        result['phone'] = result['phone'].apply(self._clean_phone)
        
        # Standardize country
        result['country'] = result['country'].apply(self._standardize_country)
        
        # Parse employee count
        result['employee_count_normalized'] = result['employee_count'].apply(self._parse_employee_count)
        
        # Parse revenue
        result['annual_revenue_normalized'] = result['annual_revenue'].apply(self._parse_revenue)
        
        return result
    
    def _standardize_company_name(self, name: str) -> Optional[str]:
        if pd.isna(name):
            return None
        
        name = str(name).strip()
        
        # Standardize suffixes
        replacements = [
            (r'\bLtd\.?\b', 'Limited'),
            (r'\bCo\.?\b', 'Company'),
            (r'\bInc\.?\b', 'Incorporated'),
            (r'\s+', ' '),  # Multiple spaces
        ]
        
        for pattern, replacement in replacements:
            name = re.sub(pattern, replacement, name, flags=re.IGNORECASE)
        
        return name.strip()
    
    def _clean_domain(self, domain: str) -> Optional[str]:
        if pd.isna(domain):
            return None
        
        domain = str(domain).lower().strip()
        domain = domain.replace('www.', '')
        
        return domain if domain else None
    
    def _clean_phone(self, phone: str) -> Optional[str]:
        if pd.isna(phone):
            return None
        
        # Remove formatting
        cleaned = re.sub(r'[\s\-\.\(\)]', '', str(phone))
        return cleaned if cleaned else None
    
    def _standardize_country(self, country: str) -> str:
        if pd.isna(country):
            return 'United Kingdom'
        
        country_map = {
            'uk': 'United Kingdom',
            'gb': 'United Kingdom',
            'england': 'United Kingdom',
        }
        
        return country_map.get(str(country).lower().strip(), country)
    
    def _parse_employee_count(self, count: str) -> Optional[int]:
        if pd.isna(count) or count == '':
            return None
        
        # Extract first number
        match = re.search(r'(\d+)', str(count))
        return int(match.group(1)) if match else None
    
    def _parse_revenue(self, revenue: str) -> Optional[float]:
        if pd.isna(revenue) or revenue == '':
            return None
        
        revenue = str(revenue).upper()
        
        # Remove currency symbols
        revenue = re.sub(r'[£$€GBP\s,]', '', revenue)
        
        # Handle M/K suffixes
        multiplier = 1
        if 'M' in revenue:
            multiplier = 1_000_000
            revenue = revenue.replace('M', '')
        elif 'K' in revenue:
            multiplier = 1_000
            revenue = revenue.replace('K', '')
        
        try:
            return float(revenue) * multiplier
        except ValueError:
            return None


class DealTransformer:
    """Transforms deal data for HubSpot compatibility."""
    
    STAGE_MAP = {
        'in progress': 'Qualification',
        'new': 'Qualification',
        'won': 'Closed Won',
        'lost': 'Closed Lost',
        'pending': 'Negotiation',
    }
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
    
    def transform(
        self, 
        df: pd.DataFrame,
        contact_merge_map: Dict = None,
        company_merge_map: Dict = None
    ) -> pd.DataFrame:
        """Apply all deal transformations."""
        result = df.copy()
        
        # Update associations based on merge maps
        if contact_merge_map:
            result['contact_id'] = result['contact_id'].apply(
                lambda x: contact_merge_map.get(x, x)
            )
        
        if company_merge_map:
            result['company_id'] = result['company_id'].apply(
                lambda x: company_merge_map.get(x, x)
            )
        
        # Parse amount
        result['amount_normalized'] = result['amount'].apply(self._parse_amount)
        
        # Standardize stage
        result['stage'] = result['stage'].apply(self._standardize_stage)
        
        # Standardize currency
        result['currency'] = 'GBP'
        
        # Parse dates
        result['close_date'] = pd.to_datetime(result['close_date'], errors='coerce')
        
        return result
    
    def _parse_amount(self, amount: str) -> Optional[float]:
        if pd.isna(amount):
            return None
        
        # Clean amount string
        amount = str(amount)
        amount = re.sub(r'[£$€GBP\s,]', '', amount)
        
        try:
            return float(amount)
        except ValueError:
            return None
    
    def _standardize_stage(self, stage: str) -> str:
        if pd.isna(stage):
            return 'Qualification'
        
        stage_lower = str(stage).lower().strip()
        
        # Check mapping
        if stage_lower in self.STAGE_MAP:
            return self.STAGE_MAP[stage_lower]
        
        # Valid HubSpot stages
        valid_stages = ['Qualification', 'Discovery', 'Proposal', 
                       'Negotiation', 'Closed Won', 'Closed Lost']
        
        # Return as-is if valid, otherwise default
        return stage if stage in valid_stages else 'Qualification'
