"""Local test harness only: generated market/Fed fixtures, mocked push delivery.

The shipping Compose command uses thoth.lab:app, never this test harness.
"""
from tools.lab_fixtures import install
install()
from thoth.lab import app
from thoth import app as native
from types import SimpleNamespace
native.phone_alerts.sender=lambda *args:SimpleNamespace(status_code=201)
# Warm only the mocked calendar when a test runs with lifespan workers off.
native.fed_calendar.update()

from thoth.lab_runtime import _DIRECTORY
index=_DIRECTORY/'assets'/'index.html'
index.write_text(index.read_text().replace('<body>','<body><aside style="background:#24446b;color:white;padding:8px">LOCAL TEST FIXTURES — generated market and Fed responses; push delivery mocked.</aside>'))
