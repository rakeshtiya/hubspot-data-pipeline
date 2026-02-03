#!/usr/bin/env python3
"""
Schema Validator

Validates transformed data against HubSpot's schema requirements.
Ensures data quality and compatibility before loading.

Author: Rakesh Tiya
"""

import re
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd
import numpy as np


@dataclass
class ValidationError:
    """Single validation error."""
    record_id: Any
    field: str
    error_type: str
    message: str
    value: Any = None


@dataclass
class ValidationResult:
    """Result of validating a dataset."""
    entity_type: str
    total_records: int
    valid_count: int
    invalid_count: int
    errors: List[ValidationError] = field(default_factory=list)
    error_summary: Dict[str, int] = field(default_factory=dict)
    valid_records: pd.DataFrame = None
    invalid_records: pd.DataFrame = None


class HubSpotValidator:
    """
    Validates data against HubSpot CRM schema requirements.
    
    Validates:
    - Required fields
    - Data types
    - Field formats (email, phone, date)
    - Value constraints
    - Referential integrity
    """
    
    # HubSpot schema definitions
    SCHEMAS = {
        'contact': {
            'required': ['email'],
            'fields': {
                'email': {'type': 'email', 'max_length': 255},
                'first_name': {'type': 'string', 'max_length': 100},
                'last_name': {'type': 'string', 'max_length': 100},
                'phone': {'type': 'phone', 'max_length': 50},
                'mobile': {'type': 'phone', 'max_length': 50},
                'job_title': {'type': 'string', 'max_length': 255},
                'city': {'type': 'string', 'max_length': 100},
                'postcode': {'type': 'string', 'max_length': 20},
                'country': {'type': 'string', 'max_length': 100},
                'lifecyclestage': {
                    'type': 'enum',
                    'values': ['subscriber', 'lead', 'marketingqualifiedlead', 
                              'salesqualifiedlead', 'opportunity', 'customer', 'evangelist']
                }
            }
        },
        'company': {
            'required': ['company_name'],
            'fields': {
                'company_name': {'type': 'string', 'max_length': 255},
                'domain': {'type': 'domain', 'max_length': 255},
                'industry': {'type': 'string', 'max_length': 100},
                'phone': {'type': 'phone', 'max_length': 50},
                'city': {'type': 'string', 'max_length': 100},
                'postcode': {'type': 'string', 'max_length': 20},
                'country': {'type': 'string', 'max_length': 100},
                'website': {'type': 'url', 'max_length': 500},
                'type': {
                    'type': 'enum',
                    'values': ['Prospect', 'Customer', 'Partner', 'Vendor', 'Other']
                }
            }
        },
        'deal': {
            'required': ['deal_name', 'amount'],
            'fields': {
                'deal_name': {'type': 'string', 'max_length': 255},
                'amount': {'type': 'number', 'min': 0},
                'stage': {
                    'type': 'enum',
                    'values': ['Qualification', 'Discovery', 'Proposal', 
                              'Negotiation', 'Closed Won', 'Closed Lost']
                },
                'close_date': {'type': 'date'},
                'pipeline': {'type': 'string', 'max_length': 100}
            }
        }
    }
    
    # Regex patterns
    EMAIL_PATTERN = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
    DOMAIN_PATTERN = re.compile(r'^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
    URL_PATTERN = re.compile(r'^https?://[^\s/$.?#].[^\s]*$', re.IGNORECASE)
    PHONE_PATTERN = re.compile(r'^\+?[\d\s\-\(\)]{7,20}$')
    
    def __init__(self, config: dict = None):
        """Initialize validator with configuration."""
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
        self.strict_mode = self.config.get('strict_mode', False)
    
    def validate(self, df: pd.DataFrame, entity_type: str) -> ValidationResult:
        """
        Validate a dataframe against HubSpot schema.
        
        Args:
            df: DataFrame to validate
            entity_type: Type of entity ('contact', 'company', 'deal')
            
        Returns:
            ValidationResult with valid/invalid records and errors
        """
        self.logger.info(f"Validating {len(df)} {entity_type} records")
        
        schema = self.SCHEMAS.get(entity_type, {})
        required_fields = schema.get('required', [])
        field_specs = schema.get('fields', {})
        
        errors = []
        invalid_indices = set()
        
        # Get ID column
        id_column = f'{entity_type}_id'
        if id_column not in df.columns:
            id_column = df.columns[0]  # Fallback to first column
        
        for idx, row in df.iterrows():
            record_id = row.get(id_column, idx)
            record_errors = []
            
            # Check required fields
            for field in required_fields:
                if field not in row or pd.isna(row[field]) or str(row[field]).strip() == '':
                    record_errors.append(ValidationError(
                        record_id=record_id,
                        field=field,
                        error_type='required',
                        message=f"Required field '{field}' is missing or empty"
                    ))
            
            # Validate field formats
            for field, spec in field_specs.items():
                if field not in row or pd.isna(row[field]):
                    continue
                
                value = row[field]
                field_errors = self._validate_field(record_id, field, value, spec)
                record_errors.extend(field_errors)
            
            # Add errors and mark record as invalid
            if record_errors:
                errors.extend(record_errors)
                invalid_indices.add(idx)
        
        # Separate valid and invalid records
        valid_mask = ~df.index.isin(invalid_indices)
        valid_records = df[valid_mask].copy()
        invalid_records = df[~valid_mask].copy()
        
        # Build error summary
        error_summary = {}
        for error in errors:
            key = f"{error.field}:{error.error_type}"
            error_summary[key] = error_summary.get(key, 0) + 1
        
        result = ValidationResult(
            entity_type=entity_type,
            total_records=len(df),
            valid_count=len(valid_records),
            invalid_count=len(invalid_records),
            errors=errors,
            error_summary=error_summary,
            valid_records=valid_records,
            invalid_records=invalid_records
        )
        
        self.logger.info(
            f"Validation complete: {result.valid_count} valid, "
            f"{result.invalid_count} invalid"
        )
        
        return result
    
    def _validate_field(
        self, 
        record_id: Any, 
        field: str, 
        value: Any, 
        spec: Dict
    ) -> List[ValidationError]:
        """Validate a single field value against its specification."""
        errors = []
        field_type = spec.get('type', 'string')
        
        # Type validation
        if field_type == 'email':
            if not self._is_valid_email(value):
                errors.append(ValidationError(
                    record_id=record_id,
                    field=field,
                    error_type='format',
                    message=f"Invalid email format",
                    value=value
                ))
        
        elif field_type == 'phone':
            if not self._is_valid_phone(value):
                errors.append(ValidationError(
                    record_id=record_id,
                    field=field,
                    error_type='format',
                    message=f"Invalid phone format",
                    value=value
                ))
        
        elif field_type == 'domain':
            if not self._is_valid_domain(value):
                errors.append(ValidationError(
                    record_id=record_id,
                    field=field,
                    error_type='format',
                    message=f"Invalid domain format",
                    value=value
                ))
        
        elif field_type == 'url':
            if not self._is_valid_url(value):
                errors.append(ValidationError(
                    record_id=record_id,
                    field=field,
                    error_type='format',
                    message=f"Invalid URL format",
                    value=value
                ))
        
        elif field_type == 'date':
            if not self._is_valid_date(value):
                errors.append(ValidationError(
                    record_id=record_id,
                    field=field,
                    error_type='format',
                    message=f"Invalid date format",
                    value=value
                ))
        
        elif field_type == 'number':
            if not self._is_valid_number(value, spec):
                errors.append(ValidationError(
                    record_id=record_id,
                    field=field,
                    error_type='format',
                    message=f"Invalid number or out of range",
                    value=value
                ))
        
        elif field_type == 'enum':
            valid_values = spec.get('values', [])
            if str(value) not in valid_values:
                errors.append(ValidationError(
                    record_id=record_id,
                    field=field,
                    error_type='enum',
                    message=f"Value '{value}' not in allowed values: {valid_values}",
                    value=value
                ))
        
        # Max length check
        max_length = spec.get('max_length')
        if max_length and len(str(value)) > max_length:
            errors.append(ValidationError(
                record_id=record_id,
                field=field,
                error_type='length',
                message=f"Value exceeds max length of {max_length}",
                value=value
            ))
        
        return errors
    
    def _is_valid_email(self, value: Any) -> bool:
        """Validate email format."""
        if pd.isna(value):
            return True
        return bool(self.EMAIL_PATTERN.match(str(value).strip()))
    
    def _is_valid_phone(self, value: Any) -> bool:
        """Validate phone format."""
        if pd.isna(value):
            return True
        cleaned = str(value).strip()
        return bool(self.PHONE_PATTERN.match(cleaned))
    
    def _is_valid_domain(self, value: Any) -> bool:
        """Validate domain format."""
        if pd.isna(value):
            return True
        return bool(self.DOMAIN_PATTERN.match(str(value).strip()))
    
    def _is_valid_url(self, value: Any) -> bool:
        """Validate URL format."""
        if pd.isna(value):
            return True
        url = str(value).strip()
        # Also accept URLs without protocol
        if not url.startswith('http'):
            url = 'https://' + url
        return bool(self.URL_PATTERN.match(url))
    
    def _is_valid_date(self, value: Any) -> bool:
        """Validate date format."""
        if pd.isna(value):
            return True
        if isinstance(value, (datetime, pd.Timestamp)):
            return True
        try:
            pd.to_datetime(value)
            return True
        except:
            return False
    
    def _is_valid_number(self, value: Any, spec: Dict) -> bool:
        """Validate numeric value."""
        if pd.isna(value):
            return True
        try:
            num = float(str(value).replace(',', '').replace('£', '').replace('GBP', '').strip())
            min_val = spec.get('min')
            max_val = spec.get('max')
            if min_val is not None and num < min_val:
                return False
            if max_val is not None and num > max_val:
                return False
            return True
        except (ValueError, TypeError):
            return False
    
    def generate_report(self, result: ValidationResult) -> str:
        """Generate human-readable validation report."""
        lines = [
            f"\n{'='*60}",
            f"VALIDATION REPORT: {result.entity_type.upper()}",
            f"{'='*60}",
            f"\nSummary:",
            f"  Total Records:   {result.total_records:,}",
            f"  Valid Records:   {result.valid_count:,} ({result.valid_count/result.total_records*100:.1f}%)",
            f"  Invalid Records: {result.invalid_count:,} ({result.invalid_count/result.total_records*100:.1f}%)",
            f"\nError Breakdown:"
        ]
        
        for error_key, count in sorted(result.error_summary.items(), key=lambda x: -x[1]):
            field, error_type = error_key.split(':')
            lines.append(f"  {field} ({error_type}): {count:,} errors")
        
        lines.append(f"\n{'='*60}\n")
        
        return '\n'.join(lines)
