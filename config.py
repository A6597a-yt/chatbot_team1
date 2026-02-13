# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# DB 및 파일 경로
DB_FILE = "food_info.db"
CSV_FILE = "food_cal.csv"
PHOTO_DIR = "uploads"

# 카카오 OAuth 설정
KAKAO_REST_API_KEY = os.getenv("KAKAO_REST_API_KEY")
KAKAO_REDIRECT_URI = os.getenv("KAKAO_REDIRECT_URI")
KAKAO_AUTH_URL = "https://kauth.kakao.com/oauth/authorize"
KAKAO_TOKEN_URL = "https://kauth.kakao.com/oauth/token"
KAKAO_USER_URL  = "https://kapi.kakao.com/v2/user/me"

# API 설정
TEST_MODE = False
API_MODE = 0  # 0: Gemini, 1: OpenAI

# False면 개발 모드(DEV), True면 배포 모드(PROD)
IS_PROD = False

# 쿠키 설정
COOKIE_SECRET = os.getenv("COOKIE_SECRET", "dev-cookie-secret-change-me")