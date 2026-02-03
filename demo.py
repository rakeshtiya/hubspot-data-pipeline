#!/usr/bin/env python3
"""
Quick Demo Script

Demonstrates the CRM Data Migration Pipeline in action.
Run this to see the full pipeline working end-to-end.

Usage:
    python demo.py

Author: Rakesh Tiya
"""

import sys
import os
from pathlib import Path

# Add src to path - works both as script and in notebook/interactive
try:
    # When running as a script
    base_path = Path(__file__).parent
except NameError:
    # When running in Jupyter notebook or interactive Python
    base_path = Path.cwd()

src_path = base_path / 'src'
if src_path.exists():
    sys.path.insert(0, str(src_path))
else:
    # Try parent directory (if running from notebooks folder)
    src_path = base_path.parent / 'src'
    if src_path.exists():
        sys.path.insert(0, str(src_path))

import pandas as pd
from datetime import datetime


def print_header(title: str):
    """Print a formatted header."""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def print_stats(label: str, value, total=None):
    """Print a statistic with optional percentage."""
    if total:
        pct = value / total * 100
        print(f"  {label}: {value:,} ({pct:.1f}%)")
    else:
        print(f"  {label}: {value:,}")


def main():
    """Run the pipeline demo."""
    print_header("CRM DATA MIGRATION PIPELINE DEMO")
    print("  Author: Rakesh Tiya")
    print("  Date: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    
    # ===== STEP 1: Generate Data =====
    print_header("STEP 1: Generating Legacy CRM Data")
    
    from data_generator import LegacyDataGenerator
    
    generator = LegacyDataGenerator(seed=42)
    contacts_df, companies_df, deals_df = generator.generate_all(
        num_contacts=5000,  # Smaller for demo
        output_dir='data/raw'
    )
    
    # ===== STEP 2: Transform Contacts =====
    print_header("STEP 2: Transforming Contact Data")
    
    from transformers.contact_transformer import ContactTransformer
    
    transformer = ContactTransformer()
    transformed_contacts = transformer.transform(contacts_df.copy())
    
    report = transformer.get_transformation_report()
    print("\n  Transformation Results:")
    print_stats("Phones normalized", report['phones_normalized'], report['total_records'])
    print_stats("Emails validated", report['emails_cleaned'], report['total_records'])
    print_stats("Addresses standardized", report['addresses_standardized'], report['total_records'])
    
    # Show sample transformation
    print("\n  Sample Before/After:")
    print("  BEFORE:", contacts_df.iloc[0][['first_name', 'email', 'phone', 'country']].to_dict())
    print("  AFTER: ", transformed_contacts.iloc[0][['first_name', 'email', 'phone_normalized', 'country']].to_dict())
    
    # ===== STEP 3: Deduplicate =====
    print_header("STEP 3: Deduplicating Records")
    
    from transformers.deduplicator import Deduplicator
    
    deduplicator = Deduplicator({'threshold': 0.85})
    dedup_contacts, merge_map = deduplicator.deduplicate(
        transformed_contacts,
        entity_type='contact'
    )
    
    stats = deduplicator.get_stats()
    print(f"\n  Original records: {stats['total_records']:,}")
    print(f"  After deduplication: {stats['unique_records']:,}")
    print(f"  Duplicates merged: {stats['duplicates_found']:,}")
    print(f"  Deduplication rate: {stats['deduplication_rate']:.1f}%")
    
    # ===== STEP 4: Validate =====
    print_header("STEP 4: Validating for HubSpot")
    
    from validators.schema_validator import HubSpotValidator
    
    validator = HubSpotValidator()
    validation_result = validator.validate(dedup_contacts, 'contact')
    
    print(f"\n  Total records: {validation_result.total_records:,}")
    print(f"  Valid records: {validation_result.valid_count:,} ({validation_result.valid_count/validation_result.total_records*100:.1f}%)")
    print(f"  Invalid records: {validation_result.invalid_count:,}")
    
    if validation_result.error_summary:
        print("\n  Top Validation Errors:")
        for error, count in list(validation_result.error_summary.items())[:5]:
            print(f"    - {error}: {count}")
    
    # ===== STEP 5: Export =====
    print_header("STEP 5: Exporting to HubSpot Format")
    
    from loaders.hubspot_loader import HubSpotLoader
    
    loader = HubSpotLoader({'output_dir': 'data/processed'})
    
    output_path = loader.load_contacts(validation_result.valid_records)
    print(f"\n  Contacts exported to: {output_path}")
    
    # ===== SUMMARY =====
    print_header("PIPELINE COMPLETE")
    
    print("\n  Summary:")
    print(f"    Input:  {len(contacts_df):,} raw contacts")
    print(f"    Output: {validation_result.valid_count:,} clean, validated contacts")
    print(f"    Improvement: {(1 - validation_result.valid_count/len(contacts_df))*100:.1f}% data reduction from cleaning")
    
    print("\n  Output Files:")
    for f in Path('data/processed').glob('*.csv'):
        print(f"    - {f}")
    
    print("\n" + "=" * 60)
    print("  Demo completed successfully!")
    print("=" * 60 + "\n")


if __name__ == '__main__':
    main()
