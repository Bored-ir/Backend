from .settings import *

# Use the Docker Compose database hostname.
DATABASES["default"]["HOST"] = "db"
DATABASES["default"]["PORT"] = "5432"

# Django will create and use this database for tests.
DATABASES["default"]["TEST"] = {
    "NAME": "test_karboard",
}