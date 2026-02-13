# services/auth_service.py
import requests
import os
from config import (
    KAKAO_REST_API_KEY, KAKAO_REDIRECT_URI, 
    KAKAO_AUTH_URL, KAKAO_TOKEN_URL, KAKAO_USER_URL
)

def kakao_is_configured() -> bool:
    """카카오 환경변수 설정 여부 확인"""
    return bool(KAKAO_REST_API_KEY) and bool(KAKAO_REDIRECT_URI)

def get_kakao_login_url(state: str) -> str:
    """로그인 인증 URL 생성"""
    return (f"{KAKAO_AUTH_URL}?client_id={KAKAO_REST_API_KEY}"
            f"&redirect_uri={KAKAO_REDIRECT_URI}&response_type=code&state={state}")

def handle_kakao_callback(code: str) -> dict:
    # 1. 토큰 요청
    data = {
        "grant_type": "authorization_code",
        "client_id": KAKAO_REST_API_KEY,
        "redirect_uri": KAKAO_REDIRECT_URI,
        "code": code
    }
    
    # 여기서 에러가 나면 config.py 설정 문제임
    res = requests.post(KAKAO_TOKEN_URL, data=data)
    token_res = res.json()

    # [중요] 카카오가 보낸 에러 메시지 확인
    if "error" in token_res:
        print(f"❌ KAKAO ERROR: {token_res}") # 터미널에 로그 출력
        raise Exception(f"카카오 로그인 실패: {token_res.get('error_description')}")

    access_token = token_res.get("access_token")
    if not access_token:
        raise Exception("액세스 토큰 발급 실패")

    # 2. 사용자 정보 요청
    headers = {"Authorization": f"Bearer {access_token}"}
    user_res = requests.get(KAKAO_USER_URL, headers=headers)
    
    return user_res.json()
