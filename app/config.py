import os

from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
ES_URL = os.getenv("ES_URL", "http://localhost:9200")
ES_INDEX = "products"
