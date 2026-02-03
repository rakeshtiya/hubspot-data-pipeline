#!/usr/bin/env python3
"""
Contact Transformer

Transforms and cleans contact data from legacy CRM format to HubSpot-ready format.
Handles phone normalization, email validation, address standardization, and name parsing.

Author: Rakesh Tiya
"""

import re
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

import pandas as pd
import numpy as np

# Phone number library for proper UK phone validation
try:
    import phonenumbers
    from phonenumbers import NumberParseException
    HAS_PHONENUMBERS = True
except ImportError:
    HAS_PHONENUMBERS = False


@dataclass
class TransformationStats:
    """Statistics from transformation process."""
    total_records: int = 0
    phones_normalized: int = 0
    emails_cleaned: int = 0
    names_parsed: int = 0
    addresses_standardized: int = 0
    records_enriched: int = 0


class ContactTransformer:
    """
    Transforms contact data from legacy format to HubSpot-compatible format.
    
    Key transformations:
    - Phone number normalization to E.164 format
    - Email validation and domain extraction
    - Name parsing (first/last from full name)
    - Address standardization (UK postcodes)
    - Data type enforcement
    """
    
    # UK postcode regex pattern
    UK_POSTCODE_PATTERN = re.compile(
        r'^([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})$',
        re.IGNORECASE
    )
    
    # Email validation pattern
    EMAIL_PATTERN = re.compile(
        r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    )
    
    # Common personal email domains
    PERSONAL_DOMAINS = {
        'gmail.com', 'yahoo.com', 'yahoo.co.uk', 'hotmail.com', 
        'hotmail.co.uk', 'outlook.com', 'live.com', 'icloud.com',
        'aol.com', 'btinternet.com', 'sky.com', 'virginmedia.com'
    }
    
    def __init__(self, config: dict = None):
        """
        Initialize transformer with configuration.
        
        Args:
            config: Transformation configuration dictionary
        """
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
        self.stats = TransformationStats()
        
        # Configuration options
        self.default_country = self.config.get('phone_normalization', {}).get('default_country', 'GB')
        self.phone_format = self.config.get('phone_normalization', {}).get('format', 'E164')
        self.extract_domain = self.config.get('email_validation', {}).get('extract_domain', True)
        
    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply all transformations to contact dataframe.
        
        Args:
            df: Input dataframe with legacy contact data
            
        Returns:
            Transformed dataframe ready for HubSpot
        """
        self.logger.info(f"Starting contact transformation for {len(df)} records")
        self.stats.total_records = len(df)
        
        # Create a copy to avoid modifying original
        result = df.copy()
        
        # Apply transformations in order
        result = self._clean_whitespace(result)
        result = self._normalize_names(result)
        result = self._normalize_phones(result)
        result = self._validate_emails(result)
        result = self._standardize_addresses(result)
        result = self._standardize_country(result)
        result = self._parse_dates(result)
        result = self._add_hubspot_fields(result)
        
        self.logger.info(f"Transformation complete. Stats: {self.stats}")
        
        return result
    
    def _clean_whitespace(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove leading/trailing whitespace from all string columns."""
        string_cols = df.select_dtypes(include=['object']).columns
        
        for col in string_cols:
            df[col] = df[col].apply(
                lambda x: x.strip() if isinstance(x, str) else x
            )
        
        return df
    
    def _normalize_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize and parse names.
        
        - Parse full_name into first/last if missing
        - Standardize capitalization
        - Remove special characters
        """
        # If first_name or last_name is missing, try to parse from full_name
        if 'full_name' in df.columns:
            mask = df['first_name'].isna() | df['last_name'].isna()
            
            for idx in df[mask].index:
                full_name = df.at[idx, 'full_name']
                if pd.notna(full_name):
                    first, last = self._parse_full_name(full_name)
                    if pd.isna(df.at[idx, 'first_name']):
                        df.at[idx, 'first_name'] = first
                    if pd.isna(df.at[idx, 'last_name']):
                        df.at[idx, 'last_name'] = last
                    self.stats.names_parsed += 1
        
        # Standardize capitalization
        for col in ['first_name', 'last_name']:
            if col in df.columns:
                df[col] = df[col].apply(
                    lambda x: self._title_case(x) if isinstance(x, str) else x
                )
        
        # Regenerate full_name in consistent format
        if 'first_name' in df.columns and 'last_name' in df.columns:
            df['full_name'] = df.apply(
                lambda row: f"{row['first_name']} {row['last_name']}"
                if pd.notna(row['first_name']) and pd.notna(row['last_name'])
                else row.get('full_name'),
                axis=1
            )
        
        return df
    
    def _parse_full_name(self, full_name: str) -> Tuple[str, str]:
        """
        Parse full name into first and last name.
        
        Handles formats:
        - "First Last"
        - "Last, First"
        - "First Middle Last"
        """
        if not full_name or not isinstance(full_name, str):
            return None, None
        
        name = full_name.strip()
        
        # Handle "Last, First" format
        if ',' in name:
            parts = [p.strip() for p in name.split(',', 1)]
            return parts[1] if len(parts) > 1 else None, parts[0]
        
        # Handle "First Last" or "First Middle Last"
        parts = name.split()
        if len(parts) == 1:
            return parts[0], None
        elif len(parts) == 2:
            return parts[0], parts[1]
        else:
            # First name is first part, last name is last part
            return parts[0], parts[-1]
    
    def _title_case(self, name: str) -> str:
        """Apply proper title case, handling special cases like O'Brien, McDonald."""
        if not name:
            return name
        
        # Basic title case
        name = name.title()
        
        # Handle special prefixes
        special_cases = [
            ("O'", "O'"),
            ("Mc", "Mc"),
            ("Mac", "Mac"),
        ]
        
        for prefix, correct in special_cases:
            if prefix.lower() in name.lower():
                # Fix the casing after the prefix
                idx = name.lower().find(prefix.lower())
                if idx >= 0:
                    end_idx = idx + len(prefix)
                    if end_idx < len(name):
                        name = name[:end_idx] + name[end_idx].upper() + name[end_idx+1:]
        
        return name
    
    def _normalize_phones(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize phone numbers to E.164 format.
        
        Handles various UK formats:
        - 07911123456
        - +447911123456
        - 0044 7911 123456
        - (020) 1234 5678
        """
        phone_columns = ['phone', 'mobile']
        
        for col in phone_columns:
            if col not in df.columns:
                continue
            
            df[f'{col}_normalized'] = df[col].apply(self._normalize_single_phone)
            df[f'{col}_valid'] = df[f'{col}_normalized'].apply(
                lambda x: x is not None and x != ''
            )
            
            # Count normalizations
            valid_count = df[f'{col}_valid'].sum()
            self.stats.phones_normalized += valid_count
        
        return df
    
    def _normalize_single_phone(self, phone: str) -> Optional[str]:
        """Normalize a single phone number."""
        if pd.isna(phone) or not phone:
            return None
        
        # Clean the phone number
        phone = str(phone).strip()
        
        # Remove common formatting characters
        cleaned = re.sub(r'[\s\-\.\(\)]', '', phone)
        
        # Handle various UK prefixes
        if cleaned.startswith('0044'):
            cleaned = '+44' + cleaned[4:]
        elif cleaned.startswith('44') and not cleaned.startswith('+'):
            cleaned = '+44' + cleaned[2:]
        elif cleaned.startswith('0'):
            cleaned = '+44' + cleaned[1:]
        elif not cleaned.startswith('+'):
            cleaned = '+44' + cleaned
        
        # Validate using phonenumbers library if available
        if HAS_PHONENUMBERS:
            try:
                parsed = phonenumbers.parse(cleaned, self.default_country)
                if phonenumbers.is_valid_number(parsed):
                    return phonenumbers.format_number(
                        parsed, 
                        phonenumbers.PhoneNumberFormat.E164
                    )
            except NumberParseException:
                pass
        
        # Fallback: basic validation for UK numbers
        if re.match(r'^\+44\d{10}$', cleaned):
            return cleaned
        
        return None
    
    def _validate_emails(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Validate and enrich email addresses.
        
        - Validate email format
        - Extract domain
        - Flag personal vs business emails
        """
        if 'email' not in df.columns:
            return df
        
        # Clean and lowercase emails
        df['email'] = df['email'].apply(
            lambda x: x.lower().strip() if isinstance(x, str) else x
        )
        
        # Validate email format
        df['email_valid'] = df['email'].apply(
            lambda x: bool(self.EMAIL_PATTERN.match(x)) if isinstance(x, str) else False
        )
        
        # Extract domain
        if self.extract_domain:
            df['email_domain'] = df['email'].apply(self._extract_domain)
            
            # Flag personal vs business emails
            df['is_personal_email'] = df['email_domain'].apply(
                lambda x: x in self.PERSONAL_DOMAINS if x else None
            )
        
        # Count valid emails
        self.stats.emails_cleaned = df['email_valid'].sum()
        
        return df
    
    def _extract_domain(self, email: str) -> Optional[str]:
        """Extract domain from email address."""
        if not email or not isinstance(email, str) or '@' not in email:
            return None
        
        try:
            return email.split('@')[1].lower()
        except (IndexError, AttributeError):
            return None
    
    def _standardize_addresses(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Standardize UK addresses.
        
        - Validate and format postcodes
        - Standardize city names
        - Extract postcode prefix for matching
        """
        # Standardize postcodes
        if 'postcode' in df.columns:
            df['postcode'] = df['postcode'].apply(self._standardize_postcode)
            df['postcode_valid'] = df['postcode'].apply(
                lambda x: bool(self.UK_POSTCODE_PATTERN.match(x)) if x else False
            )
            df['postcode_prefix'] = df['postcode'].apply(self._extract_postcode_prefix)
            
            self.stats.addresses_standardized = df['postcode_valid'].sum()
        
        # Standardize city names
        if 'city' in df.columns:
            df['city'] = df['city'].apply(
                lambda x: x.title().strip() if isinstance(x, str) else x
            )
        
        return df
    
    def _standardize_postcode(self, postcode: str) -> Optional[str]:
        """Standardize UK postcode format."""
        if pd.isna(postcode) or not postcode:
            return None
        
        # Remove extra whitespace and uppercase
        postcode = str(postcode).upper().strip()
        postcode = re.sub(r'\s+', ' ', postcode)
        
        # Try to fix missing space
        if ' ' not in postcode and len(postcode) >= 5:
            # UK postcodes have the inward code as last 3 characters
            postcode = postcode[:-3] + ' ' + postcode[-3:]
        
        # Validate
        if self.UK_POSTCODE_PATTERN.match(postcode):
            return postcode
        
        return None
    
    def _extract_postcode_prefix(self, postcode: str) -> Optional[str]:
        """Extract postcode area (first 1-2 letters) for matching."""
        if not postcode:
            return None
        
        # Extract letters from the start
        match = re.match(r'^([A-Z]{1,2})', postcode)
        return match.group(1) if match else None
    
    def _standardize_country(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize country field to ISO format."""
        if 'country' not in df.columns:
            return df
        
        # Mapping of variations to standard
        country_map = {
            'uk': 'United Kingdom',
            'u.k.': 'United Kingdom',
            'gb': 'United Kingdom',
            'great britain': 'United Kingdom',
            'england': 'United Kingdom',
            'scotland': 'United Kingdom',
            'wales': 'United Kingdom',
            'northern ireland': 'United Kingdom',
        }
        
        df['country'] = df['country'].apply(
            lambda x: country_map.get(str(x).lower().strip(), x) if pd.notna(x) else 'United Kingdom'
        )
        
        return df
    
    def _parse_dates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Parse and standardize date fields."""
        date_columns = ['created_date', 'last_modified']
        
        for col in date_columns:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce')
        
        return df
    
    def _add_hubspot_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add HubSpot-specific fields."""
        # Lifecycle stage mapping
        if 'lead_source' in df.columns:
            df['lifecyclestage'] = 'lead'  # Default for migration
        
        # Create HubSpot-compatible contact ID
        df['hs_object_id'] = df['contact_id'].apply(
            lambda x: f"legacy_{x}" if pd.notna(x) else None
        )
        
        return df
    
    def get_transformation_report(self) -> Dict:
        """Get detailed transformation statistics."""
        return {
            'total_records': self.stats.total_records,
            'phones_normalized': self.stats.phones_normalized,
            'emails_cleaned': self.stats.emails_cleaned,
            'names_parsed': self.stats.names_parsed,
            'addresses_standardized': self.stats.addresses_standardized,
            'phone_normalization_rate': self.stats.phones_normalized / max(self.stats.total_records, 1) * 100,
            'email_validation_rate': self.stats.emails_cleaned / max(self.stats.total_records, 1) * 100,
            'address_standardization_rate': self.stats.addresses_standardized / max(self.stats.total_records, 1) * 100
        }
