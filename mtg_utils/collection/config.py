"""Quellen, Spaltennamen und Ablage der Sammlung."""

from pathlib import Path

# Ablageordner im Projekt (in .gitignore): hier wird der neueste CSV-Export gesucht
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

# Moxfield-Export (Collection -> Export als CSV)
MOXFIELD_COUNT = "Count"
MOXFIELD_NAME = "Name"
MOXFIELD_EDITION = "Edition"
MOXFIELD_NUMBER = "Collector Number"
MOXFIELD_PROXY = "Proxy"  # optional; "True" zählt nicht als Besitz
MOXFIELD_FOIL = "Foil"  # leer, "foil" oder "etched"
MOXFIELD_LANGUAGE = "Language"
MOXFIELD_MODIFIED = "Last Modified"
MOXFIELD_PURCHASE_PRICE = "Purchase Price"
