#!/usr/bin/env python3
"""
HubSpot Data Loader

Exports transformed data to HubSpot-compatible formats.
Supports CSV export for bulk import and JSON for API.

Author: Rakesh Tiya
"""

import json
import logging
from pathlib import Path
from datetime import datetime

import pandas as pd


class HubSpotLoader:
    """
    Loads data to HubSpot-compatible formats.
    
    Supports:
    - CSV for bulk import
    - JSON for API integration
    - Association mapping
    """
    
    # HubSpot field mappings
    CONTACT_FIELD_MAP = {
        'email': 'email',
        'first_name': 'firstname',
        'last_name': 'lastname',
        'phone_normalized': 'phone',
        'mobile_normalized': 'mobilephone',
        'job_title': 'jobtitle',
        'city': 'city',
        'postcode': 'zip',
        'country': 'country',
        'lifecyclestage': 'lifecyclestage'
    }
    
    COMPANY_FIELD_MAP = {
        'company_name': 'name',
        'domain': 'domain',
        'industry': 'industry',
        'phone': 'phone',
        'city': 'city',
        'postcode': 'zip',
        'country': 'country',
        'website': 'website'
    }
    
    DEAL_FIELD_MAP = {
        'deal_name': 'dealname',
        'amount': 'amount',
        'stage': 'dealstage',
        'close_date': 'closedate',
        'pipeline': 'pipeline'
    }
    
    def __init__(self, config: dict = None):
        """Initialize loader with configuration."""
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
        self.output_dir = Path(self.config.get('output_dir', 'data/processed'))
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
    def load_contacts(self, df: pd.DataFrame) -> str:
        """Export contacts to HubSpot format."""
        return self._export('contacts', df, self.CONTACT_FIELD_MAP)
    
    def load_companies(self, df: pd.DataFrame) -> str:
        """Export companies to HubSpot format."""
        return self._export('companies', df, self.COMPANY_FIELD_MAP)
    
    def load_deals(self, df: pd.DataFrame) -> str:
        """Export deals to HubSpot format."""
        return self._export('deals', df, self.DEAL_FIELD_MAP)
    
    def create_associations(
        self, 
        contacts: pd.DataFrame, 
        companies: pd.DataFrame, 
        deals: pd.DataFrame
    ) -> str:
        """Create association mapping file."""
        associations = []
        
        # Contact to Company associations
        if 'company_id' in contacts.columns and 'contact_id' in contacts.columns:
            for _, row in contacts.iterrows():
                if pd.notna(row.get('company_id')):
                    associations.append({
                        'from_type': 'contact',
                        'from_id': row['contact_id'],
                        'to_type': 'company',
                        'to_id': row['company_id']
                    })
        
        # Deal to Contact/Company associations
        if 'contact_id' in deals.columns and 'deal_id' in deals.columns:
            for _, row in deals.iterrows():
                if pd.notna(row.get('contact_id')):
                    associations.append({
                        'from_type': 'deal',
                        'from_id': row['deal_id'],
                        'to_type': 'contact',
                        'to_id': row['contact_id']
                    })
                if pd.notna(row.get('company_id')):
                    associations.append({
                        'from_type': 'deal',
                        'from_id': row['deal_id'],
                        'to_type': 'company',
                        'to_id': row['company_id']
                    })
        
        # Export associations
        assoc_df = pd.DataFrame(associations)
        output_path = self.output_dir / f'hubspot_associations_{self.timestamp}.csv'
        assoc_df.to_csv(output_path, index=False)
        
        self.logger.info(f"Exported {len(associations)} associations to {output_path}")
        return str(output_path)
    
    def _export(self, entity: str, df: pd.DataFrame, field_map: dict) -> str:
        """Export entity to file."""
        # Map columns to HubSpot names
        export_df = pd.DataFrame()
        for source, target in field_map.items():
            if source in df.columns:
                export_df[target] = df[source]
        
        # Add original ID for reference
        id_col = f'{entity[:-1]}_id'  # contacts -> contact_id
        if id_col in df.columns:
            export_df['legacy_id'] = df[id_col]
        
        # Export
        output_format = self.config.get('format', 'csv')
        if output_format == 'csv':
            output_path = self.output_dir / f'hubspot_{entity}_{self.timestamp}.csv'
            export_df.to_csv(output_path, index=False)
        else:
            output_path = self.output_dir / f'hubspot_{entity}_{self.timestamp}.json'
            export_df.to_json(output_path, orient='records', indent=2)
        
        self.logger.info(f"Exported {len(export_df)} {entity} to {output_path}")
        return str(output_path)
