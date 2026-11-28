import os
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:1234/0")
ES_URL = os.getenv("ES_URL", "http://localhost:4321")
ES_INDEX = "products"