"""Shared test setup.

Tests run Find a Pro on the TF-IDF stand-in: fast, no model download, and it avoids loading torch after
scikit-learn in one process (that can segfault on macOS). tests/test_find_pro.py checks the bge model in a
separate process when it is cached.
"""
import os

os.environ["FIXFAIR_EMBED"] = "tfidf"
