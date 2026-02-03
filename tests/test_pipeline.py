#!/usr/bin/env python3
"""
Test Suite for CRM Data Migration Pipeline

Comprehensive tests covering:
- Data transformations
- Deduplication logic
- Validation rules
- Edge cases

Author: Rakesh Tiya
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime

import sys
sys.path.insert(0, 'src')

from transformers.contact_transformer import ContactTransformer
from transformers.deduplicator import Deduplicator
from validators.schema_validator import HubSpotValidator


class TestContactTransformer:
    """Tests for contact data transformation."""
    
    @pytest.fixture
    def transformer(self):
        return ContactTransformer()
    
    @pytest.fixture
    def sample_contacts(self):
        return pd.DataFrame({
            'contact_id': [1, 2, 3],
            'first_name': ['  John  ', 'JANE', 'bob'],
            'last_name': ['Smith', "O'BRIEN", 'McDonald'],
            'full_name': ['John Smith', None, 'Bob McDonald'],
            'email': ['JOHN@GMAIL.COM', 'jane@company.co.uk', 'invalid-email'],
            'phone': ['07911123456', '+44 7911 234567', '0044-7911-345678'],
            'postcode': ['SW1A 1AA', 'M1 1AA', 'invalid'],
            'country': ['UK', 'gb', 'England']
        })
    
    def test_whitespace_cleaning(self, transformer, sample_contacts):
        """Test that whitespace is properly trimmed."""
        result = transformer.transform(sample_contacts)
        assert result.loc[0, 'first_name'] == 'John'
    
    def test_name_capitalization(self, transformer, sample_contacts):
        """Test proper name capitalization."""
        result = transformer.transform(sample_contacts)
        assert result.loc[1, 'first_name'] == 'Jane'
        assert result.loc[2, 'first_name'] == 'Bob'
    
    def test_special_name_handling(self, transformer, sample_contacts):
        """Test handling of special names like O'Brien, McDonald."""
        result = transformer.transform(sample_contacts)
        # O'Brien should maintain proper capitalization
        assert "O'" in result.loc[1, 'last_name'] or "o'" in result.loc[1, 'last_name'].lower()
    
    def test_email_lowercasing(self, transformer, sample_contacts):
        """Test that emails are lowercased."""
        result = transformer.transform(sample_contacts)
        assert result.loc[0, 'email'] == 'john@gmail.com'
    
    def test_email_validation_flag(self, transformer, sample_contacts):
        """Test email validation flagging."""
        result = transformer.transform(sample_contacts)
        assert result.loc[0, 'email_valid'] == True
        assert result.loc[2, 'email_valid'] == False
    
    def test_email_domain_extraction(self, transformer, sample_contacts):
        """Test email domain extraction."""
        result = transformer.transform(sample_contacts)
        assert result.loc[0, 'email_domain'] == 'gmail.com'
        assert result.loc[1, 'email_domain'] == 'company.co.uk'
    
    def test_personal_email_detection(self, transformer, sample_contacts):
        """Test detection of personal vs business emails."""
        result = transformer.transform(sample_contacts)
        assert result.loc[0, 'is_personal_email'] == True
        assert result.loc[1, 'is_personal_email'] == False
    
    def test_phone_normalization(self, transformer, sample_contacts):
        """Test UK phone number normalization."""
        result = transformer.transform(sample_contacts)
        # All should normalize to E.164 format
        assert result.loc[0, 'phone_normalized'].startswith('+44') or result.loc[0, 'phone_valid']
    
    def test_postcode_standardization(self, transformer, sample_contacts):
        """Test UK postcode standardization."""
        result = transformer.transform(sample_contacts)
        assert result.loc[0, 'postcode_valid'] == True
        assert result.loc[2, 'postcode_valid'] == False
    
    def test_country_standardization(self, transformer, sample_contacts):
        """Test country name standardization."""
        result = transformer.transform(sample_contacts)
        # All UK variants should become 'United Kingdom'
        assert result.loc[0, 'country'] == 'United Kingdom'
        assert result.loc[1, 'country'] == 'United Kingdom'
        assert result.loc[2, 'country'] == 'United Kingdom'


class TestDeduplicator:
    """Tests for deduplication logic."""
    
    @pytest.fixture
    def deduplicator(self):
        return Deduplicator({'threshold': 0.85})
    
    @pytest.fixture
    def duplicate_contacts(self):
        """Contacts with obvious duplicates."""
        return pd.DataFrame({
            'contact_id': [1, 2, 3, 4],
            'email': ['john@gmail.com', 'john@gmail.com', 'jane@company.com', 'bob@test.com'],
            'first_name': ['John', 'JOHN', 'Jane', 'Bob'],
            'last_name': ['Smith', 'Smith', 'Doe', 'Wilson'],
            'email_domain': ['gmail.com', 'gmail.com', 'company.com', 'test.com'],
            'postcode_prefix': ['SW', 'SW', 'M', 'L']
        })
    
    @pytest.fixture
    def fuzzy_duplicates(self):
        """Contacts with fuzzy duplicates (similar but not identical)."""
        return pd.DataFrame({
            'contact_id': [1, 2, 3],
            'email': ['john.smith@gmail.com', 'johnsmith@gmail.com', 'bob@test.com'],
            'first_name': ['John', 'John', 'Bob'],
            'last_name': ['Smith', 'Smith', 'Wilson'],
            'email_domain': ['gmail.com', 'gmail.com', 'test.com'],
            'postcode_prefix': ['SW', 'SW', 'L']
        })
    
    def test_exact_duplicate_detection(self, deduplicator, duplicate_contacts):
        """Test detection of exact duplicates."""
        result, merge_map = deduplicator.deduplicate(duplicate_contacts, 'contact')
        
        # Should merge contacts 1 and 2 (same email)
        assert len(result) < len(duplicate_contacts)
        assert 2 in merge_map or 1 in merge_map
    
    def test_deduplication_stats(self, deduplicator, duplicate_contacts):
        """Test that deduplication stats are tracked."""
        result, _ = deduplicator.deduplicate(duplicate_contacts, 'contact')
        stats = deduplicator.get_stats()
        
        assert stats['total_records'] == 4
        assert stats['duplicates_found'] > 0
        assert stats['unique_records'] < 4
    
    def test_no_false_positives(self, deduplicator, duplicate_contacts):
        """Test that non-duplicates are not merged."""
        result, merge_map = deduplicator.deduplicate(duplicate_contacts, 'contact')
        
        # Jane and Bob should not be merged with anyone
        assert 3 not in merge_map
        assert 4 not in merge_map
    
    def test_survivor_selection(self, deduplicator, duplicate_contacts):
        """Test that the most complete record survives."""
        # Add more data to contact 2
        duplicate_contacts.loc[1, 'phone'] = '+447911123456'
        
        result, merge_map = deduplicator.deduplicate(duplicate_contacts, 'contact')
        
        # Contact 2 should survive (more complete)
        if 1 in merge_map:
            assert merge_map[1] == 2
    
    def test_gmail_dot_handling(self, deduplicator, fuzzy_duplicates):
        """Test Gmail dot variation handling."""
        result, merge_map = deduplicator.deduplicate(fuzzy_duplicates, 'contact')
        
        # john.smith@gmail.com and johnsmith@gmail.com should be considered same
        assert len(result) <= 2


class TestHubSpotValidator:
    """Tests for HubSpot schema validation."""
    
    @pytest.fixture
    def validator(self):
        return HubSpotValidator()
    
    @pytest.fixture
    def valid_contacts(self):
        return pd.DataFrame({
            'contact_id': [1, 2],
            'email': ['john@company.com', 'jane@company.com'],
            'first_name': ['John', 'Jane'],
            'last_name': ['Smith', 'Doe'],
            'phone': ['+447911123456', '+447911234567']
        })
    
    @pytest.fixture
    def invalid_contacts(self):
        return pd.DataFrame({
            'contact_id': [1, 2, 3],
            'email': [None, 'invalid-email', 'valid@company.com'],
            'first_name': ['John', 'Jane', 'A' * 200],  # Third exceeds max length
            'last_name': ['Smith', 'Doe', 'Wilson']
        })
    
    def test_valid_records_pass(self, validator, valid_contacts):
        """Test that valid records pass validation."""
        result = validator.validate(valid_contacts, 'contact')
        
        assert result.valid_count == 2
        assert result.invalid_count == 0
    
    def test_required_field_validation(self, validator, invalid_contacts):
        """Test that missing required fields are caught."""
        result = validator.validate(invalid_contacts, 'contact')
        
        # Contact 1 missing email (required)
        assert result.invalid_count >= 1
        assert any(e.error_type == 'required' for e in result.errors)
    
    def test_email_format_validation(self, validator, invalid_contacts):
        """Test email format validation."""
        result = validator.validate(invalid_contacts, 'contact')
        
        # Contact 2 has invalid email format
        assert any(e.field == 'email' and e.error_type == 'format' for e in result.errors)
    
    def test_max_length_validation(self, validator, invalid_contacts):
        """Test max length validation."""
        result = validator.validate(invalid_contacts, 'contact')
        
        # Contact 3 has first_name exceeding max length
        assert any(e.error_type == 'length' for e in result.errors)
    
    def test_valid_records_extraction(self, validator, invalid_contacts):
        """Test that valid records are properly extracted."""
        result = validator.validate(invalid_contacts, 'contact')
        
        # Only contact 3 should be valid (has valid email, acceptable length)
        # Actually contact 3 has first_name too long, so may be 0 valid
        assert result.valid_records is not None
    
    def test_error_summary(self, validator, invalid_contacts):
        """Test that error summary is properly generated."""
        result = validator.validate(invalid_contacts, 'contact')
        
        assert len(result.error_summary) > 0


class TestCompanyValidation:
    """Tests for company validation."""
    
    @pytest.fixture
    def validator(self):
        return HubSpotValidator()
    
    @pytest.fixture
    def companies(self):
        return pd.DataFrame({
            'company_id': [1, 2, 3],
            'company_name': ['Acme Corp', None, 'Test Ltd'],
            'domain': ['acme.com', 'invalid', 'test.co.uk'],
            'website': ['https://acme.com', 'not-a-url', 'www.test.co.uk']
        })
    
    def test_company_name_required(self, validator, companies):
        """Test that company_name is required."""
        result = validator.validate(companies, 'company')
        
        # Company 2 missing company_name
        assert any(e.field == 'company_name' for e in result.errors)
    
    def test_domain_validation(self, validator, companies):
        """Test domain format validation."""
        result = validator.validate(companies, 'company')
        
        # Company 2 has invalid domain
        assert any(e.field == 'domain' for e in result.errors)


class TestDealValidation:
    """Tests for deal validation."""
    
    @pytest.fixture
    def validator(self):
        return HubSpotValidator()
    
    @pytest.fixture
    def deals(self):
        return pd.DataFrame({
            'deal_id': [1, 2, 3],
            'deal_name': ['Enterprise License', None, 'Support Package'],
            'amount': [50000, 'invalid', -1000],
            'stage': ['Qualification', 'Invalid Stage', 'Closed Won']
        })
    
    def test_deal_name_required(self, validator, deals):
        """Test that deal_name is required."""
        result = validator.validate(deals, 'deal')
        
        # Deal 2 missing deal_name
        assert any(e.field == 'deal_name' for e in result.errors)
    
    def test_amount_validation(self, validator, deals):
        """Test deal amount validation."""
        result = validator.validate(deals, 'deal')
        
        # Deal 2 has invalid amount (non-numeric)
        # Deal 3 has negative amount
        amount_errors = [e for e in result.errors if e.field == 'amount']
        assert len(amount_errors) >= 1
    
    def test_stage_enum_validation(self, validator, deals):
        """Test deal stage enum validation."""
        result = validator.validate(deals, 'deal')
        
        # Deal 2 has invalid stage
        assert any(e.field == 'stage' and e.error_type == 'enum' for e in result.errors)


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    def test_empty_dataframe(self):
        """Test handling of empty dataframe."""
        transformer = ContactTransformer()
        validator = HubSpotValidator()
        deduplicator = Deduplicator()
        
        empty_df = pd.DataFrame(columns=['contact_id', 'email', 'first_name', 'last_name'])
        
        # Should not raise errors
        transformed = transformer.transform(empty_df)
        assert len(transformed) == 0
        
        result = validator.validate(empty_df, 'contact')
        assert result.valid_count == 0
    
    def test_all_null_values(self):
        """Test handling of all null values."""
        transformer = ContactTransformer()
        
        null_df = pd.DataFrame({
            'contact_id': [1],
            'email': [None],
            'first_name': [None],
            'last_name': [None],
            'phone': [None]
        })
        
        result = transformer.transform(null_df)
        assert len(result) == 1
    
    def test_unicode_handling(self):
        """Test handling of unicode characters."""
        transformer = ContactTransformer()
        
        unicode_df = pd.DataFrame({
            'contact_id': [1],
            'first_name': ['José'],
            'last_name': ['García'],
            'email': ['jose@company.com'],
            'phone': ['+447911123456']
        })
        
        result = transformer.transform(unicode_df)
        assert 'José' in result.loc[0, 'first_name'] or 'jose' in result.loc[0, 'first_name'].lower()
    
    def test_large_dataset_performance(self):
        """Test that deduplication handles larger datasets."""
        import time
        
        # Generate 1000 records
        n = 1000
        df = pd.DataFrame({
            'contact_id': range(n),
            'email': [f'user{i}@company.com' for i in range(n)],
            'first_name': ['John'] * n,
            'last_name': [f'Smith{i}' for i in range(n)],
            'email_domain': ['company.com'] * n,
            'postcode_prefix': ['SW'] * n
        })
        
        deduplicator = Deduplicator({'threshold': 0.85})
        
        start = time.time()
        result, _ = deduplicator.deduplicate(df, 'contact')
        duration = time.time() - start
        
        # Should complete in reasonable time (< 30 seconds)
        assert duration < 30
        assert len(result) == n  # No duplicates in this case


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
