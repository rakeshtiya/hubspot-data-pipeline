#!/usr/bin/env python3
"""
CRM Data Migration Pipeline: Legacy to HubSpot

Main orchestration script for the ETL pipeline that migrates data from
a legacy CRM system to HubSpot-compatible format.

Author: Rakesh Tiya
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
import yaml

from extractors.legacy_extractor import LegacyExtractor
from transformers.contact_transformer import ContactTransformer
from transformers.company_transformer import CompanyTransformer
from transformers.deal_transformer import DealTransformer
from transformers.deduplicator import Deduplicator
from validators.schema_validator import HubSpotValidator
from loaders.hubspot_loader import HubSpotLoader
from utils.logger import setup_logging
from utils.config import PipelineConfig


class MigrationPipeline:
    """
    Orchestrates the complete ETL pipeline for CRM data migration.
    
    This pipeline follows the Extract-Transform-Load pattern with
    additional validation and quality reporting steps.
    """
    
    def __init__(self, config_path: str):
        """
        Initialize the pipeline with configuration.
        
        Args:
            config_path: Path to YAML configuration file
        """
        self.config = PipelineConfig.from_yaml(config_path)
        self.logger = logging.getLogger(__name__)
        
        # Initialize components
        self.extractor = LegacyExtractor(self.config.extraction)
        self.contact_transformer = ContactTransformer(self.config.transformation)
        self.company_transformer = CompanyTransformer(self.config.transformation)
        self.deal_transformer = DealTransformer(self.config.transformation)
        self.deduplicator = Deduplicator(self.config.transformation.deduplication)
        self.validator = HubSpotValidator(self.config.validation)
        self.loader = HubSpotLoader(self.config.loading)
        
        # Pipeline state
        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.metrics = {}
        
    def run(self, validate_only: bool = False, generate_report: bool = True) -> dict:
        """
        Execute the complete migration pipeline.
        
        Args:
            validate_only: If True, only validate without loading
            generate_report: If True, generate quality report
            
        Returns:
            Dictionary containing pipeline metrics and status
        """
        self.logger.info(f"Starting migration pipeline - Run ID: {self.run_id}")
        start_time = datetime.now()
        
        try:
            # ============== EXTRACTION PHASE ==============
            self.logger.info("=" * 50)
            self.logger.info("PHASE 1: EXTRACTION")
            self.logger.info("=" * 50)
            
            raw_contacts = self.extractor.extract_contacts()
            raw_companies = self.extractor.extract_companies()
            raw_deals = self.extractor.extract_deals()
            
            self.metrics['extraction'] = {
                'contacts_extracted': len(raw_contacts),
                'companies_extracted': len(raw_companies),
                'deals_extracted': len(raw_deals)
            }
            
            self.logger.info(f"Extracted: {len(raw_contacts)} contacts, "
                           f"{len(raw_companies)} companies, {len(raw_deals)} deals")
            
            # ============== TRANSFORMATION PHASE ==============
            self.logger.info("=" * 50)
            self.logger.info("PHASE 2: TRANSFORMATION")
            self.logger.info("=" * 50)
            
            # Transform contacts
            self.logger.info("Transforming contacts...")
            transformed_contacts = self.contact_transformer.transform(raw_contacts)
            
            # Deduplicate contacts
            self.logger.info("Deduplicating contacts...")
            dedup_contacts, contact_merge_map = self.deduplicator.deduplicate(
                transformed_contacts, 
                entity_type='contact'
            )
            
            # Transform companies
            self.logger.info("Transforming companies...")
            transformed_companies = self.company_transformer.transform(raw_companies)
            
            # Deduplicate companies
            self.logger.info("Deduplicating companies...")
            dedup_companies, company_merge_map = self.deduplicator.deduplicate(
                transformed_companies,
                entity_type='company'
            )
            
            # Transform deals (with updated associations)
            self.logger.info("Transforming deals...")
            transformed_deals = self.deal_transformer.transform(
                raw_deals,
                contact_merge_map=contact_merge_map,
                company_merge_map=company_merge_map
            )
            
            self.metrics['transformation'] = {
                'contacts_after_dedup': len(dedup_contacts),
                'contacts_duplicates_merged': len(raw_contacts) - len(dedup_contacts),
                'companies_after_dedup': len(dedup_companies),
                'companies_duplicates_merged': len(raw_companies) - len(dedup_companies),
                'deals_transformed': len(transformed_deals)
            }
            
            self.logger.info(f"After deduplication: {len(dedup_contacts)} contacts, "
                           f"{len(dedup_companies)} companies")
            
            # ============== VALIDATION PHASE ==============
            self.logger.info("=" * 50)
            self.logger.info("PHASE 3: VALIDATION")
            self.logger.info("=" * 50)
            
            contact_validation = self.validator.validate(dedup_contacts, 'contact')
            company_validation = self.validator.validate(dedup_companies, 'company')
            deal_validation = self.validator.validate(transformed_deals, 'deal')
            
            self.metrics['validation'] = {
                'contacts_valid': contact_validation.valid_count,
                'contacts_invalid': contact_validation.invalid_count,
                'contacts_errors': contact_validation.error_summary,
                'companies_valid': company_validation.valid_count,
                'companies_invalid': company_validation.invalid_count,
                'companies_errors': company_validation.error_summary,
                'deals_valid': deal_validation.valid_count,
                'deals_invalid': deal_validation.invalid_count,
                'deals_errors': deal_validation.error_summary
            }
            
            self.logger.info(f"Validation complete: "
                           f"Contacts {contact_validation.valid_count}/{len(dedup_contacts)} valid, "
                           f"Companies {company_validation.valid_count}/{len(dedup_companies)} valid, "
                           f"Deals {deal_validation.valid_count}/{len(transformed_deals)} valid")
            
            if validate_only:
                self.logger.info("Validation-only mode - skipping load phase")
            else:
                # ============== LOADING PHASE ==============
                self.logger.info("=" * 50)
                self.logger.info("PHASE 4: LOADING")
                self.logger.info("=" * 50)
                
                # Filter to valid records only
                valid_contacts = contact_validation.valid_records
                valid_companies = company_validation.valid_records
                valid_deals = deal_validation.valid_records
                
                # Load to HubSpot format
                self.loader.load_contacts(valid_contacts)
                self.loader.load_companies(valid_companies)
                self.loader.load_deals(valid_deals)
                self.loader.create_associations(valid_contacts, valid_companies, valid_deals)
                
                self.metrics['loading'] = {
                    'contacts_loaded': len(valid_contacts),
                    'companies_loaded': len(valid_companies),
                    'deals_loaded': len(valid_deals)
                }
                
                self.logger.info(f"Loaded: {len(valid_contacts)} contacts, "
                               f"{len(valid_companies)} companies, {len(valid_deals)} deals")
            
            # ============== REPORTING ==============
            if generate_report:
                self._generate_report()
            
            # Calculate totals
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            self.metrics['summary'] = {
                'run_id': self.run_id,
                'status': 'SUCCESS',
                'duration_seconds': duration,
                'start_time': start_time.isoformat(),
                'end_time': end_time.isoformat()
            }
            
            self.logger.info("=" * 50)
            self.logger.info(f"PIPELINE COMPLETE - Duration: {duration:.2f}s")
            self.logger.info("=" * 50)
            
            return self.metrics
            
        except Exception as e:
            self.logger.error(f"Pipeline failed: {str(e)}", exc_info=True)
            self.metrics['summary'] = {
                'run_id': self.run_id,
                'status': 'FAILED',
                'error': str(e)
            }
            raise
    
    def _generate_report(self):
        """Generate HTML quality report."""
        report_path = Path(self.config.output_dir) / f"migration_report_{self.run_id}.html"
        
        html_content = self._build_report_html()
        
        with open(report_path, 'w') as f:
            f.write(html_content)
        
        self.logger.info(f"Quality report generated: {report_path}")
    
    def _build_report_html(self) -> str:
        """Build HTML content for the quality report."""
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Migration Report - {self.run_id}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; }}
                h1 {{ color: #333; }}
                .metric-card {{ 
                    background: #f5f5f5; 
                    padding: 20px; 
                    margin: 10px 0; 
                    border-radius: 8px; 
                }}
                .success {{ color: #28a745; }}
                .warning {{ color: #ffc107; }}
                .error {{ color: #dc3545; }}
                table {{ border-collapse: collapse; width: 100%; }}
                th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                th {{ background-color: #4CAF50; color: white; }}
            </style>
        </head>
        <body>
            <h1>CRM Migration Report</h1>
            <p>Run ID: {self.run_id}</p>
            
            <div class="metric-card">
                <h2>Extraction Summary</h2>
                <p>Contacts: {self.metrics.get('extraction', {}).get('contacts_extracted', 'N/A')}</p>
                <p>Companies: {self.metrics.get('extraction', {}).get('companies_extracted', 'N/A')}</p>
                <p>Deals: {self.metrics.get('extraction', {}).get('deals_extracted', 'N/A')}</p>
            </div>
            
            <div class="metric-card">
                <h2>Transformation Summary</h2>
                <p>Duplicate contacts merged: {self.metrics.get('transformation', {}).get('contacts_duplicates_merged', 'N/A')}</p>
                <p>Duplicate companies merged: {self.metrics.get('transformation', {}).get('companies_duplicates_merged', 'N/A')}</p>
            </div>
            
            <div class="metric-card">
                <h2>Validation Summary</h2>
                <p class="success">Valid contacts: {self.metrics.get('validation', {}).get('contacts_valid', 'N/A')}</p>
                <p class="error">Invalid contacts: {self.metrics.get('validation', {}).get('contacts_invalid', 'N/A')}</p>
            </div>
        </body>
        </html>
        """


def main():
    """Main entry point for the pipeline."""
    parser = argparse.ArgumentParser(
        description='CRM Data Migration Pipeline: Legacy to HubSpot'
    )
    parser.add_argument(
        '--config', '-c',
        required=True,
        help='Path to pipeline configuration YAML file'
    )
    parser.add_argument(
        '--validate',
        action='store_true',
        help='Run validation only, skip loading'
    )
    parser.add_argument(
        '--report',
        action='store_true',
        help='Generate quality report'
    )
    parser.add_argument(
        '--log-level',
        default='INFO',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        help='Logging level'
    )
    
    args = parser.parse_args()
    
    # Setup logging
    setup_logging(args.log_level)
    
    # Run pipeline
    pipeline = MigrationPipeline(args.config)
    metrics = pipeline.run(
        validate_only=args.validate,
        generate_report=args.report
    )
    
    # Print summary
    print("\n" + "=" * 50)
    print("PIPELINE SUMMARY")
    print("=" * 50)
    print(f"Status: {metrics['summary']['status']}")
    print(f"Duration: {metrics['summary'].get('duration_seconds', 'N/A'):.2f}s")
    
    return 0 if metrics['summary']['status'] == 'SUCCESS' else 1


if __name__ == '__main__':
    sys.exit(main())
