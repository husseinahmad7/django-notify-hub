"""
Root conftest.py — ensures the package root is on sys.path so 'tests' is importable.

pytest_configure runs before pytest_load_initial_conftests (where pytest-django
tries to import DJANGO_SETTINGS_MODULE), so adding to sys.path here guarantees
`tests.settings` is importable when pytest-django needs it.
"""
import os
import sys


def pytest_configure(config):
    """Add the django-notify-hub root to sys.path before any plugin hooks run."""
    root = os.path.dirname(os.path.abspath(__file__))
    if root not in sys.path:
        sys.path.insert(0, root)


