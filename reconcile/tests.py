import pandas as pd
from django.test import SimpleTestCase

from .views import process_reconciliation

COLUMNS = ['transaction_reference', 'amount', 'status', 'date', 'currency', 'customer_id']


class ProcessReconciliationTests(SimpleTestCase):
    def test_categories(self):
        internal = pd.DataFrame([
            ['T1', 100, 'Completed', '2025-06-01', 'USD', 'C1'],
            ['T2', 100, 'Completed', '2025-06-02', 'USD', 'C2'],
            ['T3', 50, 'Completed', '2025-06-03', 'USD', 'C3'],
        ], columns=COLUMNS)
        provider = pd.DataFrame([
            ['T1', 100, 'Completed', '2025-06-01', 'USD', 'C1'],
            ['T2', 120, 'Completed', '2025-06-02', 'USD', 'C2'],
            ['T4', 75, 'Completed', '2025-06-04', 'USD', 'C4'],
        ], columns=COLUMNS)

        true_matches, mismatched, internal_only, provider_only = process_reconciliation(internal, provider)

        self.assertEqual(list(true_matches['transaction_reference']), ['T1'])
        self.assertEqual(list(mismatched['transaction_reference']), ['T2'])
        self.assertEqual(list(internal_only['transaction_reference']), ['T3'])
        self.assertEqual(list(provider_only['transaction_reference']), ['T4'])

    def test_missing_columns(self):
        bad = pd.DataFrame({'transaction_reference': ['T1']})
        with self.assertRaises(ValueError):
            process_reconciliation(bad, bad)
