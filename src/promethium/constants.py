from enum import Enum


class EnvironmentTypes(str, Enum):
    DEV = "DEV"
    TEST = "TEST"
    BUILD = "BUILD"
    STAGING = "STAGING"
    QA = "QA"
    PROD = "PROD"
