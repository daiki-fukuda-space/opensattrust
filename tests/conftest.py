import os, sys
# Make `import ost.score` work from a plain checkout (no install step).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
