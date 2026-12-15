import redis
import os
from dotenv import load_dotenv

load_dotenv()

# Password ab environment variable se aayega
REDIS_URL = os.getenv("REDIS_URL", "rediss://default:YOUR_DEFAULT_URL@learning-swine-93342.upstash.io:6379")

try:
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True, ssl_cert_reqs="none")
    r.ping()
    print("✅ BINGO! Redis ekdum theek kaam kar raha hai!")
except Exception as e:
    print(f"❌ ERROR AAYA: {e}")