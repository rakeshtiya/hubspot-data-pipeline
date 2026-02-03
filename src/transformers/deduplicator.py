#!/usr/bin/env python3
"""
Deduplication Engine

Advanced deduplication using fuzzy matching, blocking keys, and configurable
merge rules for identifying and consolidating duplicate records.

Author: Rakesh Tiya
"""

import logging
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass
from collections import defaultdict

import pandas as pd
import numpy as np

try:
    from rapidfuzz import fuzz
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False


@dataclass
class MatchResult:
    """Result of comparing two records."""
    record_id_1: any
    record_id_2: any
    overall_score: float
    field_scores: Dict[str, float]
    is_match: bool


@dataclass  
class DeduplicationStats:
    """Statistics from deduplication process."""
    total_records: int = 0
    unique_records: int = 0
    duplicates_found: int = 0
    merge_groups: int = 0
    comparisons_made: int = 0


class Deduplicator:
    """
    Advanced deduplication engine using fuzzy matching.
    
    Features:
    - Configurable matching thresholds
    - Blocking keys for performance optimization
    - Field-level matching weights
    - Deterministic merge rules
    """
    
    DEFAULT_WEIGHTS = {
        'contact': {
            'email': 0.35, 'phone_normalized': 0.20, 'first_name': 0.15,
            'last_name': 0.15, 'postcode': 0.10, 'company_id': 0.05
        },
        'company': {
            'company_name': 0.40, 'domain': 0.25, 'postcode': 0.15,
            'phone': 0.10, 'industry': 0.10
        }
    }
    
    DEFAULT_BLOCKING_KEYS = {
        'contact': ['email_domain', 'postcode_prefix', 'last_name'],
        'company': ['postcode_prefix', 'domain', 'industry']
    }
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
        self.match_threshold = self.config.get('threshold', 0.85)
        self.blocking_keys = self.config.get('blocking_keys', None)
        self.stats = DeduplicationStats()
        self.merge_log: List[Dict] = []
    
    def deduplicate(
        self, 
        df: pd.DataFrame, 
        entity_type: str = 'contact',
        id_column: str = None
    ) -> Tuple[pd.DataFrame, Dict]:
        """Identify and merge duplicate records."""
        self.logger.info(f"Starting deduplication for {len(df)} {entity_type} records")
        self.stats = DeduplicationStats()
        self.stats.total_records = len(df)
        
        if id_column is None:
            id_column = f'{entity_type}_id'
        
        weights = self.DEFAULT_WEIGHTS.get(entity_type, {})
        blocking = self.blocking_keys or self.DEFAULT_BLOCKING_KEYS.get(entity_type, [])
        
        # Create blocking groups
        blocks = self._create_blocking_groups(df, blocking, id_column)
        
        # Find matches within blocks
        matches = self._find_matches_in_blocks(df, blocks, weights, id_column)
        
        # Build merge groups using Union-Find
        merge_groups = self._build_merge_groups(matches)
        
        # Merge records
        result_df, merge_map = self._merge_records(df, merge_groups, id_column)
        
        self.stats.unique_records = len(result_df)
        self.stats.duplicates_found = self.stats.total_records - self.stats.unique_records
        self.stats.merge_groups = len(merge_groups)
        
        self.logger.info(f"Deduplication complete: {self.stats.duplicates_found} duplicates merged")
        return result_df, merge_map
    
    def _create_blocking_groups(self, df: pd.DataFrame, blocking_keys: List[str], id_column: str) -> Dict[str, Set]:
        """Create blocking groups based on shared key values."""
        blocks = defaultdict(set)
        
        for idx, row in df.iterrows():
            record_id = row[id_column]
            for key in blocking_keys:
                if key in df.columns and pd.notna(row[key]):
                    value = str(row[key]).lower().strip()
                    if value:
                        blocks[f"{key}:{value}"].add(record_id)
        
        return blocks
    
    def _find_matches_in_blocks(self, df: pd.DataFrame, blocks: Dict, weights: Dict, id_column: str) -> List[MatchResult]:
        """Find matching records within each block."""
        matches = []
        compared_pairs = set()
        id_to_idx = {row[id_column]: idx for idx, row in df.iterrows()}
        
        for block_key, record_ids in blocks.items():
            record_list = list(record_ids)
            
            for i in range(len(record_list)):
                for j in range(i + 1, len(record_list)):
                    id1, id2 = record_list[i], record_list[j]
                    pair_key = tuple(sorted([str(id1), str(id2)]))
                    
                    if pair_key in compared_pairs:
                        continue
                    compared_pairs.add(pair_key)
                    
                    row1 = df.loc[id_to_idx[id1]]
                    row2 = df.loc[id_to_idx[id2]]
                    
                    match_result = self._compare_records(row1, row2, weights, id1, id2)
                    self.stats.comparisons_made += 1
                    
                    if match_result.is_match:
                        matches.append(match_result)
        
        return matches
    
    def _compare_records(self, row1: pd.Series, row2: pd.Series, weights: Dict, id1, id2) -> MatchResult:
        """Compare two records and calculate match score."""
        field_scores = {}
        total_weight = 0
        weighted_score = 0
        
        for field, weight in weights.items():
            if field not in row1.index or field not in row2.index:
                continue
            
            val1, val2 = row1[field], row2[field]
            if pd.isna(val1) and pd.isna(val2):
                continue
            
            score = self._calculate_field_score(val1, val2, field)
            field_scores[field] = score
            weighted_score += score * weight
            total_weight += weight
        
        overall_score = weighted_score / total_weight if total_weight > 0 else 0
        
        return MatchResult(
            record_id_1=id1, record_id_2=id2,
            overall_score=overall_score, field_scores=field_scores,
            is_match=overall_score >= self.match_threshold
        )
    
    def _calculate_field_score(self, val1, val2, field: str) -> float:
        """Calculate similarity score for a single field."""
        if pd.isna(val1) or pd.isna(val2):
            return 0.0
        
        str1 = str(val1).lower().strip()
        str2 = str(val2).lower().strip()
        
        if not str1 or not str2:
            return 0.0
        if str1 == str2:
            return 1.0
        
        # Email handling
        if field == 'email':
            return self._compare_emails(str1, str2)
        
        # Phone handling  
        if 'phone' in field:
            return self._compare_phones(str1, str2)
        
        # Fuzzy matching
        if HAS_RAPIDFUZZ:
            if field in ['full_name', 'company_name']:
                return fuzz.token_sort_ratio(str1, str2) / 100
            return fuzz.ratio(str1, str2) / 100
        
        return self._jaccard_similarity(str1, str2)
    
    def _compare_emails(self, email1: str, email2: str) -> float:
        """Compare emails with special handling."""
        if email1 == email2:
            return 1.0
        
        # Gmail dots handling
        if '@gmail.com' in email1 and '@gmail.com' in email2:
            local1 = email1.split('@')[0].replace('.', '')
            local2 = email2.split('@')[0].replace('.', '')
            if local1 == local2:
                return 0.95
        
        # Plus addressing
        base1 = email1.split('+')[0] + '@' + email1.split('@')[1] if '+' in email1 else email1
        base2 = email2.split('+')[0] + '@' + email2.split('@')[1] if '+' in email2 else email2
        if base1 == base2:
            return 0.90
        
        return 0.0
    
    def _compare_phones(self, phone1: str, phone2: str) -> float:
        """Compare phone numbers."""
        digits1 = ''.join(c for c in phone1 if c.isdigit())
        digits2 = ''.join(c for c in phone2 if c.isdigit())
        
        if digits1.startswith('44'):
            digits1 = '0' + digits1[2:]
        if digits2.startswith('44'):
            digits2 = '0' + digits2[2:]
        
        return 1.0 if digits1 == digits2 else 0.0
    
    def _jaccard_similarity(self, str1: str, str2: str) -> float:
        """Jaccard similarity fallback."""
        set1, set2 = set(str1.split()), set(str2.split())
        if not set1 and not set2:
            return 0.0
        return len(set1 & set2) / len(set1 | set2)
    
    def _build_merge_groups(self, matches: List[MatchResult]) -> List[Set]:
        """Build transitive merge groups using Union-Find."""
        if not matches:
            return []
        
        parent = {}
        
        def find(x):
            if x not in parent:
                parent[x] = x
            if parent[x] != x:
                parent[x] = find(parent[x])
            return parent[x]
        
        def union(x, y):
            px, py = find(x), find(y)
            if px != py:
                parent[px] = py
        
        for match in matches:
            union(match.record_id_1, match.record_id_2)
            self.merge_log.append({
                'id_1': match.record_id_1, 'id_2': match.record_id_2,
                'score': match.overall_score
            })
        
        groups = defaultdict(set)
        for record_id in parent:
            groups[find(record_id)].add(record_id)
        
        return [g for g in groups.values() if len(g) > 1]
    
    def _merge_records(self, df: pd.DataFrame, merge_groups: List[Set], id_column: str) -> Tuple[pd.DataFrame, Dict]:
        """Merge duplicate records."""
        merge_map = {}
        ids_to_remove = set()
        id_to_idx = {row[id_column]: idx for idx, row in df.iterrows()}
        
        for group in merge_groups:
            group_list = list(group)
            survivor_id = self._select_survivor(df, group_list, id_column)
            survivor_idx = id_to_idx[survivor_id]
            
            for record_id in group_list:
                if record_id != survivor_id:
                    merge_map[record_id] = survivor_id
                    ids_to_remove.add(record_id)
                    source_idx = id_to_idx[record_id]
                    
                    # Fill nulls in survivor
                    for col in df.columns:
                        if pd.isna(df.at[survivor_idx, col]) and pd.notna(df.at[source_idx, col]):
                            df.at[survivor_idx, col] = df.at[source_idx, col]
        
        return df[~df[id_column].isin(ids_to_remove)].copy(), merge_map
    
    def _select_survivor(self, df: pd.DataFrame, group_ids: List, id_column: str):
        """Select surviving record (most complete)."""
        id_to_idx = {row[id_column]: idx for idx, row in df.iterrows()}
        
        best_id, best_score = None, -1
        for record_id in group_ids:
            score = df.loc[id_to_idx[record_id]].notna().sum()
            if score > best_score or (score == best_score and (best_id is None or record_id < best_id)):
                best_score, best_id = score, record_id
        
        return best_id
    
    def get_stats(self) -> Dict:
        """Get deduplication statistics."""
        return {
            'total_records': self.stats.total_records,
            'unique_records': self.stats.unique_records,
            'duplicates_found': self.stats.duplicates_found,
            'deduplication_rate': self.stats.duplicates_found / max(self.stats.total_records, 1) * 100
        }
