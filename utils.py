# utils.py
import secrets
import difflib
from datetime import datetime
import random

def new_oauth_state() -> str:
    """OAuth 상태 토큰 생성"""
    return secrets.token_urlsafe(16)

def get_current_time_slot() -> str:
    """현재 시간에 따른 식사 시간대 판별"""
    hour = datetime.now().hour
    if 5 <= hour < 10: return "아침"
    if 11 <= hour < 14: return "점심"
    if 17 <= hour < 21: return "저녁"
    return "간식"

def hangul_to_jamo(text: str) -> str:
    """한글 문장을 자모음으로 분리"""
    CHOSUNG = ['ㄱ', 'ㄲ', 'ㄴ', 'ㄷ', 'ㄸ', 'ㄹ', 'ㅁ', 'ㅂ', 'ㅃ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅉ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']
    JUNGSUNG = ['ㅏ', 'ㅐ', 'ㅑ', 'ㅒ', 'ㅓ', 'ㅔ', 'ㅕ', 'ㅖ', 'ㅗ', 'ㅘ', 'ㅙ', 'ㅚ', 'ㅛ', 'ㅜ', 'ㅝ', 'ㅞ', 'ㅟ', 'ㅠ', 'ㅡ', 'ㅢ', 'ㅣ']
    JONGSUNG = ['', 'ㄱ', 'ㄲ', 'ㄳ', 'ㄴ', 'ㄵ', 'ㄶ', 'ㄷ', 'ㄹ', 'ㄺ', 'ㄻ', 'ㄼ', 'ㄽ', 'ㄾ', 'ㄿ', 'ㅀ', 'ㅁ', 'ㅂ', 'ㅄ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']

    out = []
    for ch in text:
        if '가' <= ch <= '힣':
            code = ord(ch) - 0xAC00
            jong = code % 28
            jung = (code // 28) % 21
            cho = code // (28 * 21)
            out.append(CHOSUNG[cho])
            out.append(JUNGSUNG[jung])
            if JONGSUNG[jong]: out.append(JONGSUNG[jong])
        else:
            out.append(ch)
    return "".join(out)

def find_closest_food_name(user_food: str, food_names: list[str]):
    """
    유사한 음식 이름 찾기 (자모 분리 + 텍스트 유사도)
    - user_food: 사용자가 입력한 검색어
    - food_names: DB나 CSV에 있는 전체 음식 이름 리스트
    """
    user_food = (user_food or "").strip()
    if not user_food or not food_names: return None

    # 짧은 단어는 더 엄격하게, 긴 단어는 관대하게
    cutoff = 0.60 if len(user_food) <= 3 else 0.75
    user_jamo = hangul_to_jamo(user_food)
    
    best_name, best_score = None, 0.0

    for name in food_names:
        # 길이 차이가 너무 크면 스킵 (성능 최적화)
        if abs(len(name) - len(user_food)) >= 2: continue
        
        name_jamo = hangul_to_jamo(name)
        
        # 자모 유사도 85% + 단순 글자 유사도 15% 가중치
        score = difflib.SequenceMatcher(None, user_jamo, name_jamo).ratio() * 0.85
        score += difflib.SequenceMatcher(None, user_food, name).ratio() * 0.15
        
        if score > best_score:
            best_score = score
            best_name = name

    return best_name if best_score >= cutoff else None

def generate_discriminator() -> str:
    """0000 ~ 9999 사이의 랜덤 숫자 생성 (예: '0412')"""
    return f"{random.randint(0, 9999):04d}"




