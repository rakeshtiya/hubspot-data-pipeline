# CRM Data Migration Pipeline - Quick Start Guide

## Option 1: Run as Script (Recommended)

```bash
# Navigate to project root
cd hubspot-data-pipeline

# Install dependencies
pip install pandas numpy rapidfuzz phonenumbers pyyaml

# Run the demo
python demo.py
```

## Option 2: Run in Jupyter Notebook

If you want to run it cell by cell in Jupyter, copy this into your first cell:

```python
import sys
import os
from pathlib import Path

# Set the working directory to project root
# Adjust this path to match where you extracted the project
project_root = Path('/path/to/hubspot-data-pipeline')  # <-- CHANGE THIS
os.chdir(project_root)
sys.path.insert(0, str(project_root / 'src'))

# Now you can import and run
from data_generator import LegacyDataGenerator
from transformers.contact_transformer import ContactTransformer
from transformers.deduplicator import Deduplicator
from validators.schema_validator import HubSpotValidator
from loaders.hubspot_loader import HubSpotLoader

print("✅ All modules loaded successfully!")
```

Then in subsequent cells:

```python
# Generate sample data
generator = LegacyDataGenerator(seed=42)
contacts_df, companies_df, deals_df = generator.generate_all(
    num_contacts=5000,
    output_dir='data/raw'
)
```

```python
# Transform contacts
transformer = ContactTransformer()
transformed = transformer.transform(contacts_df.copy())
print(transformer.get_transformation_report())
```

```python
# Deduplicate
deduplicator = Deduplicator({'threshold': 0.85})
dedup_contacts, merge_map = deduplicator.deduplicate(transformed, 'contact')
print(deduplicator.get_stats())
```

## Option 3: Interactive Python

```bash
cd hubspot-data-pipeline
python -i demo.py  # Runs demo then drops into interactive mode
```

## Troubleshooting

**Error: `ModuleNotFoundError: No module named 'xxx'`**
```bash
pip install pandas numpy rapidfuzz phonenumbers pyyaml
```

**Error: `NameError: name '__file__' is not defined`**
- You're running in Jupyter - use Option 2 above

**Error: `FileNotFoundError: data/raw/...`**
- Make sure you're in the project root directory
- Run `os.chdir('/path/to/hubspot-data-pipeline')` first
