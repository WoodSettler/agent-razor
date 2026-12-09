# 2024 Legacy Currency Migration Note

In Q2 2024 we retired the legacy PHP billing daemon and moved all USD/EUR orders to integer cents storage.
Historical CSV exports prior to 2024-06-01 used banker's rounding (ROUND_HALF_EVEN) for EUR VAT.
All current orders in this repository are USD-only with standard ROUND_HALF_UP tax calculation.
