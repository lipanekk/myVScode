"""Allow ``python -m myvscode [file.py ...]``."""

from myvscode.app import main

raise SystemExit(main())
