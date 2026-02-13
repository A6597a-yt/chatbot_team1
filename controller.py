# controller.py
import uuid
from datetime import datetime, timedelta
import streamlit as st
import utils
from config import API_MODE

# 1. 쪼개진 서비스들 불러오기
from services import auth_service as auth_svc
from services import food_service as food_svc
from services import ai_service as ai_svc

# 2. 데이터 및 유틸리티 불러오기
import repository as repo
from utils import get_current_time_slot

# =========================================================
# 1. 인증 및 사용자 관리 (Auth Flow)
# =========================================================

def handle_kakao_login(code: str) -> str:
    try:
        user_info = auth_svc.handle_kakao_callback(code)
        
        kakao_id = str(user_info.get("id"))
        original_nickname = user_info.get("properties", {}).get("nickname", "사용자")
        thumbnail = user_info.get("properties", {}).get("thumbnail_image", "")
        
        user_id = f"kakao_{kakao_id}"
        
        # [핵심 로직] 신규 유저인 경우에만 닉네임 생성 과정 진행
        if not repo.user_exists(user_id):
            # 중복되지 않는 닉네임이 나올 때까지 반복 (#0000 ~ #9999)
            while True:
                discriminator = utils.generate_discriminator()
                full_nickname = f"{original_nickname}#{discriminator}"
                
                if not repo.is_nickname_taken(full_nickname):
                    break # 중복 없으면 통과
            
            # 유니크한 닉네임으로 저장
            repo.create_oauth_user(kakao_id, user_id, full_nickname, thumbnail)
        
        # 기존 유저는 닉네임 변경 없이 로그인만 처리 (프로필 사진은 업데이트 가능하나 일단 둠)
        return user_id
        
    except Exception as e:
        print(f"Login Error: {e}")
        st.error(f"로그인 처리 중 오류: {e}")
        return None

def change_user_nickname(user_id: str, new_base_name: str):
    """사용자 요청으로 닉네임 변경 (자동으로 태그 생성)"""
    if not new_base_name:
        return False, "닉네임을 입력해주세요."
    
    # 닉네임 길이 제한 등 유효성 검사
    if len(new_base_name) > 10:
        return False, "닉네임은 10자 이내여야 합니다."

    # 새로운 태그 생성 및 중복 검사
    while True:
        discriminator = utils.generate_discriminator()
        full_nickname = f"{new_base_name}#{discriminator}"
        
        # 본인이 원래 쓰던 거면 패스 (확률 낮지만)
        if not repo.is_nickname_taken(full_nickname):
            break
            
    repo.update_nickname(user_id, full_nickname)
    return True, f"닉네임이 '{full_nickname}'(으)로 변경되었습니다."

def get_kakao_login_page():
    """로그인 페이지 URL 반환"""
    state = utils.new_oauth_state() 
    # utils가 아니라 auth_service 안에 있거나 utils에서 가져와야 함
    # auth_service.py에 new_oauth_state가 없다면 utils.new_oauth_state()를 쓰세요.
    # 여기서는 auth_service가 config 등을 참조하므로, auth_service의 함수를 호출합니다.
    return auth_svc.get_kakao_login_url(state)

def get_kakao_logout_url():
    """
    카카오 계정 로그아웃 URL 반환
    (로그아웃 후 다시 우리 앱 메인으로 돌아오게 설정)
    """
    client_id = auth_svc.KAKAO_REST_API_KEY
    logout_redirect_uri = auth_svc.KAKAO_REDIRECT_URI
    
    # 카카오 공식 로그아웃 URL 포맷
    return f"https://kauth.kakao.com/oauth/logout?client_id={client_id}&logout_redirect_uri={logout_redirect_uri}"

def get_user_profile(user_id: str):
    """사용자 프로필 정보 조회"""
    return repo.get_profile(user_id)

# =========================================================
# 2. 식단 기록 및 이미지 처리 (Food & Photo)
# =========================================================

def register_food(user_id: str, food_name: str):
    """
    텍스트로 식단 기록
    검색 -> 저장 -> 피드 기록
    """
    # 1. 스마트 검색 (Food Service)
    food_dto, msg = food_svc.search_food_smart(food_name)
    kcal = food_dto.kcal if food_dto else 0
    
    # 2. 기본 정보 설정
    date = datetime.now().strftime("%Y-%m-%d")
    slot = get_current_time_slot()
    
    # 3. DB 저장 (Repository)
    repo.upsert_history(user_id, date, slot, food_name, kcal)
    
    # 4. 활동 피드 남기기
    repo.add_activity(user_id, "EAT", food_name, date, slot, f"{food_name} 냠냠")
    
    return food_dto, msg

def save_meal_with_photo(user_id: str, uploaded_file, food_name: str):
    """
    사진과 함께 식단 기록
    파일 저장 -> 검색 -> DB 저장 -> 피드 기록
    """
    if not uploaded_file:
        return None, "파일이 없습니다."

    # 1. 파일명 난수화 (중복 방지)
    ext = uploaded_file.name.split('.')[-1]
    filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"
    
    # 2. 물리적 파일 저장 (Repository)
    saved_name = repo.save_uploaded_file(uploaded_file, filename)
    
    # 3. 음식 정보 검색 (Food Service)
    # (사진만 있고 이름이 없으면 여기서 AI Vision을 호출할 수도 있음 - 확장 포인트)
    food_dto, msg = food_svc.search_food_smart(food_name)
    kcal = food_dto.kcal if food_dto else 0
    
    # 4. DB 저장 (이미지 경로 포함)
    date = datetime.now().strftime("%Y-%m-%d")
    slot = get_current_time_slot()
    repo.upsert_history(user_id, date, slot, food_name, kcal, image_path=saved_name)
    
    # 5. 피드 기록
    repo.add_activity(user_id, "PHOTO", food_name, date, slot, "사진으로 기록함")
    
    return food_dto, "사진과 함께 기록되었습니다!"

def get_daily_history(user_id: str):
    """오늘 먹은 기록 조회"""
    today = datetime.now().strftime("%Y-%m-%d")
    return repo.get_history_by_date(user_id, today)

def delete_history(user_id: str, history_ids: list):
    """기록 삭제"""
    repo.delete_history_items(user_id, history_ids)

def get_monthly_stats(user_id: str, year: int, month: int, selected_date=None):
    
    print(f"--- 진단 시작 ---")
    print(f"유저아이디: {user_id}")
    print(f"선택날짜: {selected_date} (타입: {type(selected_date)})")
    # 1. 월간 데이터 (기존 로직 유지하되 안전장치 추가)
    history = repo.get_history_by_month(user_id, year, month)
    daily_summary = {}
    for h in history:
        # DB 날짜에서 날짜만 추출 (혹시 모를 시간 정보 제거)
        d_str = str(h.date).split(' ')[0] 
        daily_summary[d_str] = daily_summary.get(d_str, 0) + h.kcal

    total_kcal = sum(daily_summary.values())
    recorded_days_count = len(daily_summary)
    monthly_avg = total_kcal / recorded_days_count if recorded_days_count > 0 else 0

    # 2. [핵심] 주간 데이터 로직 강화
    weekly_avg = 0
    if selected_date:
        # selected_date가 어떤 타입이든 date 객체로 변환
        if isinstance(selected_date, datetime):
            selected_date = selected_date.date()
            
        # 이번 주의 월요일(0)과 일요일(6) 계산
        monday = selected_date - timedelta(days=selected_date.weekday())
        sunday = monday + timedelta(days=6)
        
        # 문자열로 변환하여 DB 요청
        start_str = monday.strftime("%Y-%m-%d")
        end_str = sunday.strftime("%Y-%m-%d")
        
        week_history = repo.get_history_by_range(user_id, start_str, end_str)
        
        # [진단 코드 추가]
        print(f"주간범위: {start_str} ~ {end_str}")
        print(f"가져온 데이터 개수: {len(week_history)}")

        # 일별로 다시 묶기 (중복 날짜 처리 및 기록일수 계산)
        week_daily = {}
        for wh in week_history:
            wh_date_str = str(wh.date).split(' ')[0]
            week_daily[wh_date_str] = week_daily.get(wh_date_str, 0) + wh.kcal
        
        if week_daily:
            weekly_avg = sum(week_daily.values()) / len(week_daily)

    return {
        "history_list": history,
        "daily_summary": daily_summary,
        "total_kcal": total_kcal,
        "monthly_avg": int(monthly_avg),
        "weekly_avg": int(weekly_avg)
    }

def modify_record(history_id: int, name: str, kcal: int):
    """기록 수정"""
    repo.update_history(history_id, name, kcal)
    return True, "수정되었습니다."

def delete_record(history_id: int):
    """기록 삭제"""
    repo.delete_history(history_id)
    return True, "삭제되었습니다."

def add_past_record(user_id: str, date: str, time_slot: str, food_name: str):
    """
    DB 결과와 AI 추정치를 비교하여, 차이가 너무 크면 AI 값을 선택
    """
    # 1. DB 검색 (Smart Search)
    db_dto, _ = food_svc.search_food_smart(food_name)
    
    # 2. AI 추정치 가져오기 (항상 가져와서 검증용으로 사용)
    client = ai_svc.get_ai_client(API_MODE)
    ai_kcal = ai_svc.estimate_calories_by_ai(food_name, API_MODE, client)
    
    final_kcal = 0
    source = ""

    if db_dto:
        db_kcal = db_dto.kcal
        
        # 3. 비교 로직: DB값과 AI값의 차이가 40% 이상 나면 AI가 더 정확하다고 판단
        # (예: 시리얼 200 vs 시리얼바 1000 -> 차이가 너무 크므로 AI 선택)
        diff_ratio = abs(db_kcal - ai_kcal) / max(db_kcal, 1)
        
        if diff_ratio > 0.4: # 40% 이상 차이나면
            final_kcal = ai_kcal
            source = f"AI 추정 (DB와 {int(diff_ratio*100)}% 차이로 AI 선택)"
        else:
            final_kcal = db_kcal
            source = "DB 데이터"
    else:
        # DB에 없으면 당연히 AI 값 사용
        final_kcal = ai_kcal if ai_kcal > 0 else 300
        source = "AI 추정"

    # 4. 저장
    repo.save_food_history(user_id, date, time_slot, food_name, final_kcal, image_path=None)
    
    # 피드에도 기록 (선택 사항)
    repo.save_activity_feed(user_id, "EAT", food_name, f"{food_name} 추가 기록", time_slot)
    
    return final_kcal, source

    # 4. 저장
    repo.save_food_history(user_id, date, time_slot, food_name, kcal, image_path=None)
    
    return kcal, source

def get_daily_goal(user_id: str):
    return repo.get_user_goal(user_id)

def update_daily_goal(user_id: str, kcal: int):
    repo.set_user_goal(user_id, kcal)
    return True

def generate_weekly_report(user_id: str, selected_date):
    """주간 식단을 텍스트로 요약하여 AI 리포트 생성"""
    # 1. 주간 범위 계산 (월~일)
    monday = selected_date - timedelta(days=selected_date.weekday())
    sunday = monday + timedelta(days=6)
    
    # 2. 주간 데이터 가져오기
    week_history = repo.get_history_by_range(
        user_id, 
        monday.strftime("%Y-%m-%d"), 
        sunday.strftime("%Y-%m-%d")
    )
    
    if not week_history:
        return "이번 주 기록이 없어 리포트를 생성할 수 없습니다."

    # 3. AI에게 보낼 텍스트 가공
    logs_summary = "\n".join([
        f"- {h.date} [{h.time_slot}] {h.food_name} ({h.kcal}kcal)" 
        for h in week_history
    ])

    # 4. AI 분석 요청
    client = ai_svc.get_ai_client(API_MODE)
    report = ai_svc.get_weekly_diet_analysis(logs_summary, API_MODE, client)
    
    return report

# =========================================================
# 3. AI 및 추천 (AI Assistant)
# =========================================================

def get_ai_advice(user_id: str, query: str, api_mode: int):
    """
    AI에게 조언 요청
    사용자의 '싫어하는 음식' 정보를 포함해서 질문함
    """
    # 1. AI 클라이언트 생성 (AI Service)
    client = ai_svc.get_ai_client(api_mode)
    if not client:
        return "AI 설정이 되어있지 않습니다."
        
    # 2. 사용자 맥락 데이터 조회 (Repository)
    dislikes = repo.get_dislikes(user_id)
    
    # 3. 프롬프트 구성
    context_prompt = f"""
    사용자가 질문함: '{query}'
    참고: 이 사용자는 {dislikes}를 싫어함.
    친구처럼 짧고 굵게 반말(친근하게)로 대답해줘.
    """
    
    # 4. 답변 생성 (AI Service)
    return ai_svc.get_ai_response(context_prompt, api_mode, client)

# AI 추천 메뉴 가져오기 및 파싱
def get_ai_menu_recommendations(api_mode: int):
    client = ai_svc.get_ai_client(api_mode)
    raw_text = ai_svc.get_diet_recommendations(api_mode, client)
    
    recommendations = []
    try:
        # "메뉴1|100, 메뉴2|200" 형태를 분해
        items = raw_text.split(',')
        for item in items:
            name, kcal = item.split('|')
            recommendations.append({
                "food_name": name.strip(),
                "kcal": int(kcal.strip())
            })
    except Exception as e:
        print(f"AI 파싱 에러: {e}")
        # 에러나면 기본값 리턴
        recommendations = [
            {"food_name": "닭가슴살 샐러드", "kcal": 250},
            {"food_name": "현미밥", "kcal": 300},
            {"food_name": "아메리카노", "kcal": 10}
        ]
            
    return recommendations[:3] # 혹시 모르니 3개만 자름

def get_ai_recommendations(user_id: str):
    # 1. 유저 패턴 분석
    pattern = repo.get_user_diet_pattern(user_id)
    
    # 2. AI 호출 (raw_text는 "메뉴1|100, 메뉴2|200..." 형태의 문자열)
    client = ai_svc.get_ai_client(API_MODE)
    raw_text = ai_svc.get_personalized_recommendations(API_MODE, client, pattern)
    
    # 3. [핵심] 문자열을 딕셔너리 리스트로 변환 (Parsing)
    recommendations = []
    try:
        # ", "로 먼저 나누고 각 항목을 "|"로 나눕니다.
        items = raw_text.split(", ")
        for item in items:
            if "|" in item:
                name, kcal = item.split("|")
                recommendations.append({
                    "food_name": name.strip(),
                    "kcal": kcal.strip()
                })
    except Exception as e:
        print(f"데이터 파싱 에러: {e}")
        # 실패 시 빈 리스트 반환하여 앱이 뻗지 않게 함
        return []

    return recommendations

# 지능형 기록 (DB vs AI 칼로리 비교)
def save_smart_food(user_id: str, ai_food_name: str, ai_kcal: int):
    """
    검색 과정 없이 AI가 준 정보 그대로 바로 저장
    """
    # 1. DB에 같은 메뉴가 있는지 재미로 확인 (없으면 패스)
    # get_calories가 에러 안 나게 try-except로 감싸줍니다.
    try:
        db_food = repo.get_calories(ai_food_name)
    except Exception:
        db_food = None
    
    final_kcal = ai_kcal
    
    # 2. DB 값이 있고 오차범위 30% 이내면 DB 값으로 보정
    if db_food:
        db_kcal = db_food.kcal
        if abs(db_kcal - ai_kcal) <= (db_kcal * 0.3):
            final_kcal = db_kcal

    # 3. [중요] register_food를 거치지 않고 바로 DB에 꽂아버림 (에러 원천 차단)
    # 필요한 날짜, 시간 정보 생성
    today = datetime.now().strftime("%Y-%m-%d")
    time_slot = utils.get_current_time_slot()
    
    # (1) 내 기록장에 저장
    # repo.save_food_history 인자는 (user_id, date, time_slot, food_name, kcal, image_path) 순서
    repo.save_food_history(user_id, today, time_slot, ai_food_name, final_kcal, None)
    
    # (2) 친구들이 보는 피드에 저장
    repo.save_activity_feed(user_id, "EAT", ai_food_name, f"{ai_food_name} 먹음!", time_slot)
    
    # 결과 리턴 (FoodDTO 객체로)
    return repo.FoodDTO(ai_food_name, final_kcal), "기록 완료"

# =========================================================
# 4. 소셜 및 친구 관리 (Social)
# =========================================================

def get_social_dashboard_data(user_id: str):
    """
    소셜 화면 렌더링에 필요한 모든 데이터를 한 번에 조회
    (UI가 여러 번 DB를 호출하지 않게 함)
    """
    # 읽지 않은 알림 처리
    unseen_count = repo.get_unseen_feed_count(user_id)
    
    # 피드 확인 시점 갱신 (이제 봤으니까)
    repo.update_notification_state(user_id)
    
    return {
        "feed": repo.get_combined_feed(user_id),
        "friends": repo.get_friends(user_id),
        "requests": repo.get_pending_requests(user_id), # 친구 요청 목록
        "badges": {
            "unseen_feed": unseen_count,
            "pending_req": repo.get_pending_request_count(user_id)
        }
    }

def request_friend(from_user: str, target_nickname: str):
    """닉네임으로 친구 요청 보내기"""
    # 1. 닉네임으로 ID 찾기 (Repository에 함수 필요, 없으면 추가해야 함)
    target_user = repo.find_user_by_nickname(target_nickname)
    
    if not target_user:
        return False, "해당 닉네임의 사용자를 찾을 수 없습니다."
    
    if target_user == from_user:
        return False, "자기 자신에게는 요청할 수 없습니다."
        
    # 2. 요청 저장
    repo.create_friend_request(from_user, target_user)
    return True, f"{target_nickname}님에게 요청을 보냈습니다."

def handle_friend_request(request_id: int, action: str):
    """친구 요청 수락/거절"""
    if action == "accept":
        repo.accept_friend_request(request_id)
        return "친구가 되었습니다!"
    else:
        repo.reject_friend_request(request_id)
        return "요청을 거절했습니다."
    
def toggle_food_like(user_id: str, history_id: int):
    return repo.toggle_like(user_id, history_id)

def get_like_data(history_id: int, current_user_id: str):
    return repo.get_like_info(history_id, current_user_id)


# =========================================================
# 5. 개발자용
# =========================================================

def handle_dev_login(input_nickname: str) -> str:
    """
    태그 포함 입력 시 기존 계정 접속, 미포함 시 신규 생성
    """
    if not input_nickname:
        return None

    # 1. 태그(#)가 포함되어 있는지 확인 (예: abc#3362)
    if "#" in input_nickname:
        # 기존 유저가 있는지 DB에서 확인
        existing_user_id = repo.get_user_by_nickname(input_nickname)
        if existing_user_id:
            print(f"기존 계정 발견: {input_nickname}")
            return existing_user_id
        else:
            # 태그까지 쳤는데 없으면 에러 혹은 그냥 진행 (여기선 진행)
            pass

    # 2. 태그가 없거나 기존 유저가 없으면 -> 신규 생성 (기존 로직)
    import uuid
    fake_uuid = str(uuid.uuid4())[:8]
    fake_kakao_id = f"dev_{fake_uuid}"
    user_id = f"kakao_{fake_kakao_id}"

    # 닉네임에서 태그 부분 제거 후 순수 닉네임만 추출 (혹시 모를 대비)
    pure_nickname = input_nickname.split("#")[0]
    
    while True:
        discriminator = utils.generate_discriminator()
        full_nickname = f"{pure_nickname}#{discriminator}"
        if not repo.is_nickname_taken(full_nickname):
            break
    
    repo.create_oauth_user(fake_kakao_id, user_id, full_nickname, thumbnail_image=None)
    return user_id