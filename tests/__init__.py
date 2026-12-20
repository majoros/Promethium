import os

# The suite runs as DEV so the settings import does not need a signing key and
# the dev seed/engine paths accept it. Must run before any promethium import.
os.environ.setdefault("PM_ENV_ENVIRONMENT", "DEV")
