#!/usr/bin/env python3
"""
Legacy CRM Data Generator

Generates realistic, messy data that simulates a legacy CRM system.
This data includes common data quality issues found in real migrations:
- Inconsistent formatting
- Duplicate records
- Missing fields
- Invalid data

Author: Rakesh Tiya
"""

import argparse
import random
import string
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Tuple
import uuid

import pandas as pd
import numpy as np


# UK-specific data for realistic generation
UK_FIRST_NAMES = [
    'James', 'Oliver', 'William', 'Harry', 'George', 'Jack', 'Thomas', 'Noah',
    'Emma', 'Olivia', 'Ava', 'Sophia', 'Isabella', 'Mia', 'Charlotte', 'Amelia',
    'Mohammed', 'Muhammad', 'Aisha', 'Fatima', 'Chen', 'Wei', 'Priya', 'Raj'
]

UK_LAST_NAMES = [
    'Smith', 'Jones', 'Williams', 'Brown', 'Taylor', 'Davies', 'Wilson', 'Evans',
    'Thomas', 'Johnson', 'Roberts', 'Walker', 'Wright', 'Robinson', 'Thompson',
    'Patel', 'Khan', 'Singh', 'Kumar', 'O\'Brien', 'Murphy', 'McCarthy'
]

UK_CITIES = [
    ('London', 'Greater London', ['EC', 'WC', 'E', 'N', 'NW', 'SE', 'SW', 'W']),
    ('Manchester', 'Greater Manchester', ['M']),
    ('Birmingham', 'West Midlands', ['B']),
    ('Leeds', 'West Yorkshire', ['LS']),
    ('Glasgow', 'Scotland', ['G']),
    ('Liverpool', 'Merseyside', ['L']),
    ('Bristol', 'Bristol', ['BS']),
    ('Sheffield', 'South Yorkshire', ['S']),
    ('Edinburgh', 'Scotland', ['EH']),
    ('Cardiff', 'Wales', ['CF']),
    ('Newcastle', 'Tyne and Wear', ['NE']),
    ('Nottingham', 'Nottinghamshire', ['NG']),
    ('Chester', 'Cheshire', ['CH']),
]

COMPANY_SUFFIXES = ['Ltd', 'Limited', 'PLC', 'LLP', 'Group', 'Holdings', 'UK', 'International']

INDUSTRIES = [
    'Technology', 'Finance', 'Healthcare', 'Retail', 'Manufacturing',
    'Professional Services', 'Education', 'Construction', 'Media', 'Hospitality'
]

DEAL_STAGES = [
    'Qualification', 'Discovery', 'Proposal', 'Negotiation', 'Closed Won', 'Closed Lost'
]


class LegacyDataGenerator:
    """
    Generates realistic legacy CRM data with intentional quality issues.
    
    This simulates real-world data migration scenarios where source data
    has accumulated inconsistencies over years of manual entry.
    """
    
    def __init__(self, seed: int = 42):
        """
        Initialize the generator with a random seed for reproducibility.
        
        Args:
            seed: Random seed for reproducible data generation
        """
        random.seed(seed)
        np.random.seed(seed)
        self.company_id_counter = 1000
        self.contact_id_counter = 5000
        self.deal_id_counter = 10000
        
    def generate_all(
        self, 
        num_contacts: int = 50000,
        output_dir: str = 'data/raw'
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """
        Generate complete dataset with contacts, companies, and deals.
        
        Args:
            num_contacts: Number of contact records to generate
            output_dir: Directory to save generated CSV files
            
        Returns:
            Tuple of (contacts_df, companies_df, deals_df)
        """
        print(f"Generating {num_contacts} contacts with related companies and deals...")
        
        # Calculate related entity counts
        num_companies = int(num_contacts * 0.15)  # ~15% as many companies
        num_deals = int(num_contacts * 0.4)  # ~40% as many deals
        
        # Generate companies first (contacts reference these)
        print(f"  Generating {num_companies} companies...")
        companies_df = self.generate_companies(num_companies)
        company_ids = companies_df['company_id'].tolist()
        
        # Generate contacts (with company associations)
        print(f"  Generating {num_contacts} contacts...")
        contacts_df = self.generate_contacts(num_contacts, company_ids)
        contact_ids = contacts_df['contact_id'].tolist()
        
        # Generate deals (associated with contacts and companies)
        print(f"  Generating {num_deals} deals...")
        deals_df = self.generate_deals(num_deals, contact_ids, company_ids)
        
        # Save to CSV
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        contacts_df.to_csv(output_path / 'legacy_contacts.csv', index=False)
        companies_df.to_csv(output_path / 'legacy_companies.csv', index=False)
        deals_df.to_csv(output_path / 'legacy_deals.csv', index=False)
        
        print(f"\nData saved to {output_path}/")
        print(f"  - legacy_contacts.csv: {len(contacts_df)} records")
        print(f"  - legacy_companies.csv: {len(companies_df)} records")
        print(f"  - legacy_deals.csv: {len(deals_df)} records")
        
        # Print data quality stats
        self._print_quality_stats(contacts_df, companies_df, deals_df)
        
        return contacts_df, companies_df, deals_df
    
    def generate_contacts(
        self, 
        n: int, 
        company_ids: List[int]
    ) -> pd.DataFrame:
        """
        Generate contact records with realistic data quality issues.
        
        Issues introduced:
        - ~10% duplicate records (same person, different formats)
        - ~5% missing emails
        - ~15% inconsistent phone formats
        - ~8% invalid postcodes
        - ~12% missing company associations
        """
        contacts = []
        duplicate_pool = []  # Store some contacts for duplication
        
        for i in range(n):
            contact_id = self.contact_id_counter
            self.contact_id_counter += 1
            
            # Basic contact info
            first_name = random.choice(UK_FIRST_NAMES)
            last_name = random.choice(UK_LAST_NAMES)
            
            # Decide on data quality issues for this record
            is_duplicate = random.random() < 0.10 and duplicate_pool
            has_missing_email = random.random() < 0.05
            has_bad_phone = random.random() < 0.15
            has_bad_postcode = random.random() < 0.08
            has_no_company = random.random() < 0.12
            
            if is_duplicate:
                # Create variation of existing contact
                source = random.choice(duplicate_pool)
                first_name = self._create_name_variation(source['first_name'])
                last_name = source['last_name']
                email = self._create_email_variation(source['email']) if source['email'] else None
            else:
                email = self._generate_email(first_name, last_name) if not has_missing_email else None
            
            # Generate phone with various formats
            phone = self._generate_phone(messy=has_bad_phone)
            
            # Generate address
            city_data = random.choice(UK_CITIES)
            city, region, postcode_prefixes = city_data
            postcode = self._generate_postcode(postcode_prefixes, invalid=has_bad_postcode)
            
            # Company association
            company_id = None if has_no_company else random.choice(company_ids)
            
            # Job title variations
            job_title = self._generate_job_title()
            
            # Create date (random over last 5 years)
            created_date = self._random_date(years_back=5)
            
            contact = {
                'contact_id': contact_id,
                'first_name': first_name,
                'last_name': last_name,
                'full_name': self._format_full_name(first_name, last_name),
                'email': email,
                'phone': phone,
                'mobile': self._generate_phone(messy=True) if random.random() < 0.7 else None,
                'job_title': job_title,
                'company_id': company_id,
                'address_line_1': self._generate_street_address(),
                'address_line_2': random.choice(['', '', '', 'Suite 100', 'Floor 2', 'Unit 5']),
                'city': city,
                'region': region,
                'postcode': postcode,
                'country': 'UK' if random.random() < 0.95 else random.choice(['United Kingdom', 'GB', 'England']),
                'created_date': created_date,
                'last_modified': self._random_date_after(created_date),
                'lead_source': random.choice(['Website', 'Referral', 'Trade Show', 'Cold Call', 'LinkedIn', '', None]),
                'notes': self._generate_notes() if random.random() < 0.3 else None
            }
            
            contacts.append(contact)
            
            # Add to duplicate pool for potential future duplication
            if not is_duplicate and random.random() < 0.15:
                duplicate_pool.append(contact)
        
        return pd.DataFrame(contacts)
    
    def generate_companies(self, n: int) -> pd.DataFrame:
        """
        Generate company records with realistic data quality issues.
        
        Issues introduced:
        - ~8% duplicate companies (name variations)
        - Inconsistent naming (Ltd vs Limited vs PLC)
        - Missing industry classifications
        - Inconsistent employee count formats
        """
        companies = []
        company_names_used = set()
        
        base_names = [
            'Apex', 'Summit', 'Nexus', 'Vertex', 'Horizon', 'Pulse', 'Nova',
            'Atlas', 'Vector', 'Prime', 'Forge', 'Spark', 'Core', 'Edge',
            'Bridge', 'Anchor', 'Beacon', 'Crest', 'Delta', 'Echo', 'Fleet',
            'Grid', 'Haven', 'Impact', 'Junction', 'Keystone', 'Latitude',
            'Meridian', 'Northern', 'Orbit', 'Pacific', 'Quantum', 'Relay',
            'Sterling', 'Titan', 'Unity', 'Venture', 'Wave', 'Zenith'
        ]
        
        industries = ['Tech', 'Solutions', 'Systems', 'Digital', 'Global',
                     'Services', 'Consulting', 'Partners', 'Industries', 'Group']
        
        for i in range(n):
            company_id = self.company_id_counter
            self.company_id_counter += 1
            
            # Generate company name
            base = random.choice(base_names)
            industry_word = random.choice(industries)
            suffix = random.choice(COMPANY_SUFFIXES)
            
            # Create variations in naming
            if random.random() < 0.3:
                name = f"{base} {industry_word} {suffix}"
            elif random.random() < 0.5:
                name = f"{base} {suffix}"
            else:
                name = f"The {base} {industry_word}"
            
            # Add some duplicates with variations
            if name in company_names_used and random.random() < 0.5:
                name = self._create_company_name_variation(name)
            
            company_names_used.add(name)
            
            # Company details
            city_data = random.choice(UK_CITIES)
            city, region, postcode_prefixes = city_data
            
            # Employee count in various formats
            employee_count = self._generate_employee_count()
            
            # Revenue (sometimes missing or in different formats)
            annual_revenue = self._generate_revenue()
            
            created_date = self._random_date(years_back=7)
            
            company = {
                'company_id': company_id,
                'company_name': name,
                'domain': self._generate_domain(name),
                'industry': random.choice(INDUSTRIES) if random.random() < 0.85 else None,
                'employee_count': employee_count,
                'annual_revenue': annual_revenue,
                'phone': self._generate_phone(messy=True),
                'address': self._generate_street_address(),
                'city': city,
                'region': region,
                'postcode': self._generate_postcode(postcode_prefixes),
                'country': random.choice(['UK', 'United Kingdom', 'GB']),
                'website': self._generate_website(name) if random.random() < 0.8 else None,
                'linkedin_url': self._generate_linkedin(name) if random.random() < 0.6 else None,
                'created_date': created_date,
                'last_modified': self._random_date_after(created_date),
                'owner': random.choice(['John Sales', 'Sarah Account', 'Mike BDR', None]),
                'type': random.choice(['Prospect', 'Customer', 'Partner', 'Vendor', None])
            }
            
            companies.append(company)
        
        return pd.DataFrame(companies)
    
    def generate_deals(
        self, 
        n: int, 
        contact_ids: List[int], 
        company_ids: List[int]
    ) -> pd.DataFrame:
        """
        Generate deal records with realistic data quality issues.
        
        Issues introduced:
        - Orphaned deals (no associated contact/company)
        - Inconsistent currency formats
        - Missing close dates
        - Invalid stage names
        """
        deals = []
        
        for i in range(n):
            deal_id = self.deal_id_counter
            self.deal_id_counter += 1
            
            # Association issues
            has_no_contact = random.random() < 0.05
            has_no_company = random.random() < 0.08
            
            # Stage selection (weighted towards open deals)
            stage = random.choices(
                DEAL_STAGES,
                weights=[0.15, 0.20, 0.25, 0.15, 0.15, 0.10]
            )[0]
            
            # Add some invalid stages
            if random.random() < 0.03:
                stage = random.choice(['In Progress', 'Won', 'Lost', 'Pending', 'New'])
            
            # Amount in various formats
            amount = self._generate_deal_amount()
            
            created_date = self._random_date(years_back=2)
            close_date = self._generate_close_date(created_date, stage)
            
            deal = {
                'deal_id': deal_id,
                'deal_name': self._generate_deal_name(),
                'amount': amount,
                'currency': random.choice(['GBP', '£', 'GBP £', 'Pounds', '']),
                'stage': stage,
                'pipeline': random.choice(['Sales Pipeline', 'Enterprise', 'SMB', None]),
                'contact_id': None if has_no_contact else random.choice(contact_ids),
                'company_id': None if has_no_company else random.choice(company_ids),
                'close_date': close_date,
                'created_date': created_date,
                'last_modified': self._random_date_after(created_date),
                'probability': self._generate_probability(stage),
                'deal_type': random.choice(['New Business', 'Existing Business', 'Renewal', None]),
                'owner': random.choice(['John Sales', 'Sarah Account', 'Mike BDR', None]),
                'notes': self._generate_notes() if random.random() < 0.4 else None
            }
            
            deals.append(deal)
        
        return pd.DataFrame(deals)
    
    # ============== Helper Methods ==============
    
    def _generate_email(self, first: str, last: str) -> str:
        """Generate email with various formats."""
        domains = [
            'gmail.com', 'outlook.com', 'yahoo.co.uk', 'hotmail.com',
            'company.co.uk', 'business.com', 'enterprise.co.uk'
        ]
        
        formats = [
            f"{first.lower()}.{last.lower()}",
            f"{first.lower()}{last.lower()}",
            f"{first[0].lower()}{last.lower()}",
            f"{first.lower()}_{last.lower()}",
            f"{first.lower()}{random.randint(1, 99)}"
        ]
        
        return f"{random.choice(formats)}@{random.choice(domains)}"
    
    def _generate_phone(self, messy: bool = False) -> str:
        """Generate UK phone number with optional formatting issues."""
        area_codes = ['020', '0121', '0161', '0113', '0141', '0117', '0114', '01onal61']
        mobile_prefixes = ['07', '447', '+447']
        
        if random.random() < 0.6:  # Mobile
            prefix = random.choice(mobile_prefixes) if messy else '07'
            number = ''.join([str(random.randint(0, 9)) for _ in range(9)])
        else:  # Landline
            prefix = random.choice(area_codes)
            number = ''.join([str(random.randint(0, 9)) for _ in range(7)])
        
        if messy:
            # Add random formatting
            formats = [
                f"{prefix}{number}",
                f"{prefix} {number[:4]} {number[4:]}",
                f"{prefix}-{number[:4]}-{number[4:]}",
                f"({prefix}) {number}",
                f"+44 {prefix[1:]}{number}" if prefix.startswith('0') else f"+{prefix}{number}",
            ]
            return random.choice(formats)
        
        return f"{prefix}{number}"
    
    def _generate_postcode(self, prefixes: List[str], invalid: bool = False) -> str:
        """Generate UK postcode with optional invalidity."""
        prefix = random.choice(prefixes)
        
        if invalid:
            # Generate invalid formats
            invalid_formats = [
                f"{prefix}99 99ZZ",  # Invalid numbers
                f"{prefix}{random.randint(1, 9)}",  # Incomplete
                f"{prefix.lower()}{random.randint(1, 20)} {random.randint(1, 9)}AA",  # Lowercase
                "INVALID",
                ""
            ]
            return random.choice(invalid_formats)
        
        # Valid UK postcode format
        outward = f"{prefix}{random.randint(1, 20)}"
        inward = f"{random.randint(1, 9)}{random.choice(string.ascii_uppercase)}{random.choice(string.ascii_uppercase)}"
        return f"{outward} {inward}"
    
    def _generate_street_address(self) -> str:
        """Generate realistic UK street address."""
        numbers = [str(random.randint(1, 200))]
        street_types = ['Street', 'Road', 'Lane', 'Avenue', 'Way', 'Close', 'Drive', 'Court']
        street_names = ['High', 'Church', 'Station', 'Mill', 'Park', 'Victoria', 'King', 'Queen']
        
        return f"{random.choice(numbers)} {random.choice(street_names)} {random.choice(street_types)}"
    
    def _generate_job_title(self) -> str:
        """Generate job title with variations."""
        levels = ['', 'Junior ', 'Senior ', 'Lead ', 'Head of ', 'VP of ', 'Director of ', 'Chief ']
        roles = ['Marketing', 'Sales', 'Engineering', 'Operations', 'Finance', 'HR', 'IT', 'Product']
        titles = ['Manager', 'Executive', 'Specialist', 'Analyst', 'Coordinator', 'Officer', 'Associate']
        
        return f"{random.choice(levels)}{random.choice(roles)} {random.choice(titles)}".strip()
    
    def _generate_employee_count(self) -> str:
        """Generate employee count in various formats."""
        count = random.choice([5, 10, 25, 50, 100, 250, 500, 1000, 5000, 10000])
        
        formats = [
            str(count),
            f"{count}+",
            f"~{count}",
            f"{count}-{count + random.randint(10, 100)}",
            f"approx {count}",
            ""  # Missing
        ]
        
        return random.choice(formats)
    
    def _generate_revenue(self) -> str:
        """Generate revenue in various formats."""
        if random.random() < 0.3:
            return ""  # Missing
        
        amount = random.choice([100000, 500000, 1000000, 5000000, 10000000, 50000000])
        
        formats = [
            f"£{amount:,}",
            f"{amount}",
            f"£{amount/1000000:.1f}M",
            f"{amount/1000}k",
            f"GBP {amount:,}"
        ]
        
        return random.choice(formats)
    
    def _generate_domain(self, company_name: str) -> str:
        """Generate company domain from name."""
        # Simplified domain generation
        clean_name = company_name.lower()
        for word in ['ltd', 'limited', 'plc', 'llp', 'the', 'group', 'holdings']:
            clean_name = clean_name.replace(word, '')
        clean_name = ''.join(c for c in clean_name if c.isalnum())
        
        tlds = ['.co.uk', '.com', '.uk', '.io']
        return f"{clean_name[:20]}{random.choice(tlds)}" if clean_name else None
    
    def _generate_website(self, company_name: str) -> str:
        """Generate website URL with variations."""
        domain = self._generate_domain(company_name)
        if not domain:
            return None
        
        formats = [
            f"https://www.{domain}",
            f"http://www.{domain}",
            f"www.{domain}",
            f"https://{domain}",
            domain
        ]
        return random.choice(formats)
    
    def _generate_linkedin(self, company_name: str) -> str:
        """Generate LinkedIn URL."""
        clean_name = ''.join(c for c in company_name.lower() if c.isalnum() or c == ' ')
        clean_name = clean_name.replace(' ', '-')[:30]
        return f"https://www.linkedin.com/company/{clean_name}"
    
    def _generate_deal_name(self) -> str:
        """Generate realistic deal name."""
        products = ['Enterprise License', 'Platform Subscription', 'Consulting Services',
                   'Implementation', 'Support Package', 'Training', 'Custom Development']
        
        terms = ['Q1 2024', 'Annual', 'Multi-year', '3-year', 'Pilot', 'Expansion']
        
        return f"{random.choice(products)} - {random.choice(terms)}"
    
    def _generate_deal_amount(self) -> str:
        """Generate deal amount in various formats."""
        base_amounts = [5000, 10000, 25000, 50000, 100000, 250000, 500000]
        amount = random.choice(base_amounts) + random.randint(-1000, 10000)
        
        formats = [
            str(amount),
            f"£{amount:,}",
            f"{amount}.00",
            f"GBP {amount}",
            str(float(amount))
        ]
        
        return random.choice(formats)
    
    def _generate_probability(self, stage: str) -> str:
        """Generate probability based on deal stage."""
        stage_probs = {
            'Qualification': 10,
            'Discovery': 25,
            'Proposal': 50,
            'Negotiation': 75,
            'Closed Won': 100,
            'Closed Lost': 0
        }
        
        prob = stage_probs.get(stage, random.randint(10, 90))
        
        # Sometimes return in different formats
        formats = [str(prob), f"{prob}%", f"0.{prob}" if prob < 100 else "1.0"]
        return random.choice(formats)
    
    def _generate_close_date(self, created_date: str, stage: str) -> str:
        """Generate close date based on stage."""
        created = datetime.strptime(created_date, '%Y-%m-%d')
        
        if stage in ['Closed Won', 'Closed Lost']:
            # Past close date
            days_to_close = random.randint(30, 180)
            close_date = created + timedelta(days=days_to_close)
        else:
            # Future close date
            days_to_close = random.randint(30, 365)
            close_date = datetime.now() + timedelta(days=days_to_close)
        
        # Sometimes missing
        if random.random() < 0.1:
            return None
        
        return close_date.strftime('%Y-%m-%d')
    
    def _generate_notes(self) -> str:
        """Generate realistic notes."""
        notes = [
            "Spoke with decision maker. Very interested in Q1 implementation.",
            "Follow up scheduled for next week",
            "Needs budget approval from finance team",
            "Competitor evaluation in progress - we need to move fast",
            "Technical requirements received. Engineering review pending.",
            "Contract in legal review",
            "Waiting on procurement process to complete",
            "Champion leaving company - risk to deal",
            "Expansion opportunity identified",
            "Referred by existing customer"
        ]
        return random.choice(notes)
    
    def _random_date(self, years_back: int) -> str:
        """Generate random date within specified years."""
        days_back = years_back * 365
        random_days = random.randint(0, days_back)
        date = datetime.now() - timedelta(days=random_days)
        return date.strftime('%Y-%m-%d')
    
    def _random_date_after(self, date_str: str) -> str:
        """Generate random date after given date."""
        base_date = datetime.strptime(date_str, '%Y-%m-%d')
        days_after = random.randint(1, 365)
        new_date = min(base_date + timedelta(days=days_after), datetime.now())
        return new_date.strftime('%Y-%m-%d')
    
    def _create_name_variation(self, name: str) -> str:
        """Create variation of a name for duplicates."""
        variations = [
            name.upper(),
            name.lower(),
            name.title(),
            name + ' ',  # Trailing space
            ' ' + name,  # Leading space
            name.replace('a', '@') if 'a' in name.lower() else name,
        ]
        return random.choice(variations)
    
    def _create_email_variation(self, email: str) -> str:
        """Create variation of email for duplicates."""
        if not email:
            return None
        
        local, domain = email.split('@')
        variations = [
            email.upper(),
            email.lower(),
            f"{local}+spam@{domain}",  # Plus addressing
            email.replace('.', ''),  # Gmail dot variations
        ]
        return random.choice(variations)
    
    def _create_company_name_variation(self, name: str) -> str:
        """Create variation of company name."""
        replacements = [
            ('Ltd', 'Limited'),
            ('Limited', 'Ltd'),
            ('&', 'and'),
            ('and', '&'),
            (' ', '  '),  # Double space
        ]
        
        for old, new in replacements:
            if old in name:
                return name.replace(old, new)
        
        return name + ' '  # Trailing space
    
    def _format_full_name(self, first: str, last: str) -> str:
        """Format full name with occasional issues."""
        formats = [
            f"{first} {last}",
            f"{last}, {first}",
            f"{first.upper()} {last.upper()}",
            f" {first} {last}",  # Leading space
        ]
        return random.choice(formats) if random.random() < 0.2 else f"{first} {last}"
    
    def _print_quality_stats(
        self, 
        contacts: pd.DataFrame, 
        companies: pd.DataFrame, 
        deals: pd.DataFrame
    ):
        """Print data quality statistics."""
        print("\n" + "=" * 50)
        print("DATA QUALITY STATISTICS (Intentional Issues)")
        print("=" * 50)
        
        print("\nContacts:")
        print(f"  - Missing emails: {contacts['email'].isna().sum()} ({contacts['email'].isna().mean()*100:.1f}%)")
        print(f"  - Missing company links: {contacts['company_id'].isna().sum()} ({contacts['company_id'].isna().mean()*100:.1f}%)")
        
        print("\nCompanies:")
        print(f"  - Missing industry: {companies['industry'].isna().sum()} ({companies['industry'].isna().mean()*100:.1f}%)")
        print(f"  - Missing revenue: {(companies['annual_revenue'] == '').sum()} ({(companies['annual_revenue'] == '').mean()*100:.1f}%)")
        
        print("\nDeals:")
        print(f"  - Orphaned (no contact): {deals['contact_id'].isna().sum()} ({deals['contact_id'].isna().mean()*100:.1f}%)")
        print(f"  - Orphaned (no company): {deals['company_id'].isna().sum()} ({deals['company_id'].isna().mean()*100:.1f}%)")
        print(f"  - Missing close date: {deals['close_date'].isna().sum()} ({deals['close_date'].isna().mean()*100:.1f}%)")


def main():
    """Main entry point for data generation."""
    parser = argparse.ArgumentParser(description='Generate legacy CRM data for testing')
    parser.add_argument('--records', '-n', type=int, default=50000,
                       help='Number of contact records to generate')
    parser.add_argument('--output', '-o', type=str, default='data/raw',
                       help='Output directory for generated files')
    parser.add_argument('--seed', '-s', type=int, default=42,
                       help='Random seed for reproducibility')
    
    args = parser.parse_args()
    
    generator = LegacyDataGenerator(seed=args.seed)
    generator.generate_all(num_contacts=args.records, output_dir=args.output)


if __name__ == '__main__':
    main()
