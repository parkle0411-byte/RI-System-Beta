"""On/off switches read from the environment (2026-12-03 code cleanup, owner decision: one shared reader).

env_on(name): on unless the variable is set to "false" (any case, surrounding spaces ignored); unset means on.
Settings in ri_system/settings.py that are off unless set to "true" keep their own reading."""
import os


def env_on(name):
    return os.environ.get(name, 'true').strip().lower() != 'false'
