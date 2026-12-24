"""Applied before test module collection, including direct python -m pytest."""
import os
import tempfile

os.environ["UBAAS_TEST_MODE"] = "1"
_test_storage = tempfile.mkdtemp(prefix="ubaas-test-")
os.environ["UBAAS_TEST_STORAGE_ROOT"] = _test_storage
# Avoid native Windows COM callbacks during automated Qt tests; native smoke
# testing remains separate and can explicitly select the platform.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
