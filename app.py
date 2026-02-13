# app.py

# streamlit run app.py
import time
import streamlit as st
import controller as ctrl
from config import API_MODE
import os, re
import config
from streamlit_cookies_manager import EncryptedCookieManager
from dotenv import load_dotenv
from datetime import datetime, date, timedelta
import calendar
import repository as repo
from services import ai_service as ai_svc

# 1. 기본 설정 및 쿠키 초기화
load_dotenv()
st.set_page_config(page_title="식단 봇", page_icon="🍚")

cookies = EncryptedCookieManager(
    prefix="mealbot_",
    password=os.getenv("COOKIE_SECRET", "default-secret-key"),
)
if not cookies.ready():
    st.stop()

if "code" in st.query_params:
    code = st.query_params["code"]
    with st.spinner("로그인 중입니다..."):
        user_id = ctrl.handle_kakao_login(code)
        if user_id:
            # 쿠키 & 세션 저장
            cookies["user_id"] = user_id
            cookies.save()
            st.session_state.user = user_id
            st.success("로그인 성공!")
            # URL 파라미터 청소 (새로고침 시 재로그인 방지)
            st.query_params.clear()
            st.rerun()
        else:
            st.error("로그인 실패. 다시 시도해주세요.")

# 2. 세션 상태 초기화
if "user" not in st.session_state:
    st.session_state.user = cookies.get("user_id") # 쿠키에서 복구

# =========================================================
# 사이드바: 로그인 및 내 정보
# =========================================================
with st.sidebar:
    st.header("내 정보")
    
    if st.session_state.user:
        # 로그인 된 상태
        profile = ctrl.get_user_profile(st.session_state.user)
        if profile.get("thumbnail_image"):
            st.image(profile["thumbnail_image"], width=50)
        current_nickname = profile.get('nickname', '알 수 없음')
        st.write(f"안녕하세요, **{current_nickname}**님!")
        
        with st.expander("닉네임 변경"):
            new_name = st.text_input("새 닉네임 (태그 자동생성)", placeholder="변경할 이름")
            if st.button("변경하기"):
                success, msg = ctrl.change_user_nickname(st.session_state.user, new_name)
                if success:
                    st.success(msg)
                    st.rerun() # 화면 갱신
                else:
                    st.error(msg)

        if st.button("로그아웃"):
            # 1. 내 앱의 세션/쿠키 먼저 삭제
            st.session_state.user = None
            cookies["user_id"] = ""
            cookies.save()
            
            time.sleep(0.5)

            # 2. 카카오 로그아웃 URL로 이동 (Streamlit Link 방식 사용 불가 -> JS나 마크다운 활용)
            logout_url = ctrl.get_kakao_logout_url()
            st.markdown(f"<meta http-equiv='refresh' content='0; url={logout_url}'>", unsafe_allow_html=True)
            
    else:
        # 로그인 안 된 상태
        st.write("로그인이 필요합니다.")
        
        # 1. [기존] 카카오 로그인 버튼
        login_url = ctrl.get_kakao_login_page()

        st.markdown(f'''
            <a href="{login_url}" target="_self" style="text-decoration: none;">
                <div style="
                    background-color: #FEE500; 
                    color: #000000; 
                    padding: 12px 20px; 
                    border-radius: 8px; 
                    text-align: center; 
                    font-weight: bold;
                    font-size: 16px;
                    margin-top: 10px;
                    cursor: pointer;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                    transition: 0.3s;
                ">
                    💬 카카오 계정으로 시작하기
                </div>
            </a>
            ''', 
            unsafe_allow_html=True
        )

        # ---------------------------------------------------------
        # 2. [추가] 개발자용 간편 로그인 (테스트용)
        # ---------------------------------------------------------
        if not config.IS_PROD:
            st.divider() # 구분선
            with st.expander("🔧 개발자용 간편 로그인", expanded=True):
                st.caption("닉네임만 입력하면 테스트 계정이 생성됩니다.")
                dev_nick = st.text_input("테스트 닉네임", placeholder="예: 홍길동")
                
                if st.button("🚀 바로 접속하기"):
                    if dev_nick:
                        with st.spinner("테스트 계정 생성 중..."):
                            user_id = ctrl.handle_dev_login(dev_nick)
                            if user_id:
                                # 세션 및 쿠키 저장 (카카오 로그인과 동일한 처리)
                                cookies["user_id"] = user_id
                                cookies.save()
                                st.session_state.user = user_id
                                st.rerun()
                    else:
                        st.warning("닉네임을 입력해주세요.")
            
    # 친구 관리 및 소셜 기능 (로그인 시에만)
    if st.session_state.user:
        st.divider()
        st.subheader("친구 관리")
        
        # 친구 추가
        target_nick = st.text_input("친구 닉네임 검색")
        if st.button("친구 요청 보내기"):
            success, msg = ctrl.request_friend(st.session_state.user, target_nick)
            if success: st.success(msg)
            else: st.error(msg)
            
        # 대기 중인 요청 확인
        reqs = ctrl.get_social_dashboard_data(st.session_state.user)['requests']
        if reqs:
            st.warning(f"친구 요청 {len(reqs)}건이 있습니다!")
            for req in reqs:
                c1, c2, c3 = st.columns([2, 1, 1])
                c1.write(f"{req['nickname']}님의 요청")
                if c2.button("수락", key=f"acc_{req['id']}"):
                    st.success(ctrl.handle_friend_request(req['id'], "accept"))
                    st.rerun()
                if c3.button("거절", key=f"rej_{req['id']}"):
                    st.info(ctrl.handle_friend_request(req['id'], "reject"))
                    st.rerun()

# =========================================================
# 메인 화면: 식단 기록 및 피드
# =========================================================

st.title("🍚 AI 식단 매니저")

if not st.session_state.user:
    st.warning("왼쪽 사이드바에서 먼저 로그인을 해주세요.")
    st.stop()

# 탭 구성
tab1, tab2, tab3 = st.tabs(["🍽️ 식단 기록", "👀 친구들 뭐 먹지?", "📅 히스토리/수정"])

with tab1:
    st.header("✨ 오늘 뭐 먹지?")
    
    # [1] 데이터가 없으면 AI 추천 받기 (한 번만 실행됨)
    if "ai_recs" not in st.session_state:
        current_user = st.session_state.get("user", "guest")
        with st.spinner("사용자님의 취향을 분석 중..."):
            # 컨트롤러에서 딕셔너리 리스트를 가져옴
            st.session_state.ai_recs = ctrl.get_ai_recommendations(current_user)

    # [2] 추천 메뉴 버튼 출력 (여기서만 딱 한 번 실행!)
    if st.session_state.ai_recs:
        cols = st.columns(3)
        for idx, menu in enumerate(st.session_state.ai_recs):
            with cols[idx]:
                # 데이터 안전하게 가져오기
                m_name = menu.get('food_name', '알 수 없는 메뉴')
                m_kcal = menu.get('kcal', '0')
                
                label = f"🍴 {m_name}\n({m_kcal}kcal)"
                
                # 중복 에러 방지를 위한 고유 키
                unique_key = f"ai_btn_final_{idx}_{m_name}" 
                
                if st.button(label, key=unique_key, use_container_width=True):
                    dto, msg = ctrl.save_smart_food(st.session_state.user, m_name, int(m_kcal))
                    
                    if dto:
                        st.success(f"✅ {m_name} 기록 완료! ({dto.kcal}kcal)")
                        st.rerun()

    st.divider()

    # [3] 메뉴가 맘에 안 들 때 새로고침 버튼
    if st.button("🔄 다른 메뉴 추천받기", key="refresh_ai_btn_final"):
        if "ai_recs" in st.session_state:
            del st.session_state.ai_recs
        st.rerun()
    st.divider()

    # =======================================================
    # 2. 오늘의 기록 리스트 (입력창 위에 보여주는 게 보통)
    # =======================================================
    st.subheader("오늘의 기록")
    history = ctrl.get_daily_history(st.session_state.user)
    
    if history:
        total_kcal = sum(h.kcal for h in history)
        st.caption(f"총 섭취 칼로리: {total_kcal} kcal")
        for h in history:
            # 리스트 형태로 깔끔하게 출력
            st.markdown(f"- **[{h.time_slot}]** {h.food_name} `({h.kcal}kcal)`")
    else:
        st.info("아직 기록이 없습니다. 위 버튼을 누르거나 아래에 입력하세요!")

    # =======================================================
    # 3. 입력 영역 (사진 + 채팅)
    # =======================================================
    st.write("") # 여백
    
    # 사진 업로드는 chat_input과 겹치지 않게 '접이식'으로 둠
    with st.expander("📸 사진으로 기록하려면 여기를 클릭하세요"):
        uploaded_file = st.file_uploader("음식 사진 업로드", type=['jpg', 'png'])

    # ---------------------------------------------------------
    # 채팅창: 오직 대화와 추천만 수행 (기록 권한 X)
    # ---------------------------------------------------------
    if u_input := st.chat_input("메뉴를 물어보세요 (예: 매운거 땡겨, 라면 어때?)"):
        # 1. 내가 쓴 말 화면에 표시
        st.chat_message("user").write(u_input)
        
        # 2. AI(봇)의 응답 처리 (무조건 상담 모드)
        with st.chat_message("assistant"):
            with st.spinner("영양사가 고민 중..."):
                import utils
                
                # 유저 정보(취향, 시간) 가져오기
                pattern = repo.get_user_diet_pattern(st.session_state.user)
                time_slot = utils.get_current_time_slot()
                
                # AI에게 넘길 상황표(Context)
                context = {
                    "time": time_slot,
                    "top": pattern['top'],
                    "recent": pattern['recent']
                }
                
                # [핵심] 안전장치 가동!

                try:
                    # AI 호출 시도
                    client = ai_svc.get_ai_client(API_MODE)
                    response = ai_svc.get_chat_response(API_MODE, client, u_input, context)
                    
                    # --- 수정된 부분 시작 ---
                    
                    # 1. AI 응답에서 [MENU: ...] 태그를 제외한 순수 텍스트만 먼저 출력
                    clean_response = re.sub(r"\[MENU:.*?\]", "", response).strip()
                    st.write(clean_response)

                    # 2. 응답 내용에서 메뉴와 칼로리 정보 추출
                    # 예: [MENU: 매콤한 닭꼬치 | 250] -> ('매콤한 닭꼬치', '250')
                    menus = re.findall(r"\[MENU:\s*(.*?)\s*\|\s*(\d+)\s*\]", response)

                    if menus:
                        st.write("---")
                        st.caption("📍 추천된 메뉴를 바로 기록하려면 버튼을 누르세요:")
                        
                        # 메뉴 개수만큼 가로 칸(Column) 생성
                        cols = st.columns(len(menus))
                        
                        for i, (m_name, m_kcal) in enumerate(menus):
                            # 버튼 생성 (고유한 key값 부여)
                            if cols[i].button(f"🍴 {m_name}", key=f"chat_rec_{i}"):
                                # 컨트롤러의 기록 함수 호출
                                # (기존 코드 상단에 정의된 time_slot 변수 활용)
                                added_kcal, source = ctrl.add_past_record(
                                    st.session_state.user, 
                                    date.today().strftime("%Y-%m-%d"), 
                                    time_slot, 
                                    m_name
                                )
                                st.success(f"✅ {m_name}({added_kcal}kcal) 기록 완료!")
                                st.rerun() # 화면 갱신하여 상단 '오늘의 기록'에 반영
                



                    
                except Exception as e:
                    # 에러 메시지 분석 (429 에러인지 확인)
                    error_msg = str(e)
                    if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
                        st.warning("🔥 AI가 과열되었습니다! 1분만 쉬었다가 다시 물어봐주세요. (Too Many Requests)")
                    else:
                        st.error(f"오류가 발생했습니다: {e}")



with tab2:
    st.header("👥 친구들은 지금 뭐 먹을까?")
    
    # 본인을 제외한 피드 가져오기
    feed_data = repo.get_community_feed(st.session_state.user)
    
    if not feed_data:
        st.info("아직 친구들의 기록이 없습니다. 친구를 추가해보세요!")
    else:
        for post in feed_data:
            with st.container(border=True):
                # 여기서는 간단히 user_id 일부 노출
                user_label = post.user_id.split('_')[-1]
                
                st.write(f"**{post.nickname}** 님이 {post.time_slot}에 드셨어요")
                st.subheader(f"{post.food_name} ({post.kcal} kcal)")
                st.caption(f"날짜: {post.date}")

                # --- 좋아요 기능 섹션 ---
                like_count, is_liked = ctrl.get_like_data(post.id, st.session_state.user)
                
                # 버튼 색상 설정 (눌렀으면 빨간색/Primary)
                btn_type = "primary" if is_liked else "secondary"
                heart_icon = "❤️" if is_liked else "🤍"
                
                if st.button(f"{heart_icon} {like_count}", key=f"like_{post.id}", type=btn_type):
                    ctrl.toggle_food_like(st.session_state.user, post.id)
                    st.rerun()
                # -----------------------



with tab3:
    # [1] 세션 상태 초기화 (이게 가장 위에 있어야 합니다)
    if "selected_date" not in st.session_state:
        st.session_state.selected_date = datetime.now().date()

    st.header("📅 나의 식단 달력")
    
    # [2] 연/월 선택
    curr_date = st.session_state.selected_date
    sel_year = st.selectbox("연도", [2025, 2026, 2027], index=1)
    sel_month = st.selectbox("월", range(1, 13), index=curr_date.month - 1)

    # [3] 데이터 조회 (세션에 저장된 날짜를 '반드시' 전달)
    stats = ctrl.get_monthly_stats(
        st.session_state.user, 
        sel_year, 
        sel_month, 
        st.session_state.selected_date  # None이 아닌 확실한 날짜 객체 전달
    )
    
    # [4] 지표 표시
    daily_goal = ctrl.get_daily_goal(st.session_state.user)
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("🎯 나의 일일 목표", f"{daily_goal} kcal")
        # 목표 수정을 위한 작은 팝오버
        with st.popover("목표 수정"):
            new_goal = st.number_input("목표 칼로리 입력", value=daily_goal, step=100)
            if st.button("설정 완료"):
                ctrl.update_daily_goal(st.session_state.user, new_goal)
                st.rerun()
    c2.metric("월 평균", f"{stats['monthly_avg']} kcal")
    c3.metric("주 평균", f"{stats['weekly_avg']} kcal")

    st.divider()
    
    # -------------------------------------------------------
    # AI 주간 리포트 섹션
    # -------------------------------------------------------
    st.subheader("🤖 AI 주간 건강 리포트")
    
    # 해당 주의 범위를 표시
    monday = st.session_state.selected_date - timedelta(days=st.session_state.selected_date.weekday())
    sunday = monday + timedelta(days=6)
    st.caption(f"분석 범위: {monday.strftime('%m/%d')} ~ {sunday.strftime('%m/%d')}")

    if st.button("📊 이번 주 리포트 생성하기", use_container_width=True):
        with st.spinner("AI 영양사가 식단을 분석 중입니다..."):
            report_content = ctrl.generate_weekly_report(st.session_state.user, st.session_state.selected_date)
            
            # 리포트 결과 출력 (컨테이너에 예쁘게 담기)
            with st.container(border=True):
                st.markdown(report_content)
                
                # 시각적 효과를 위한 참고용 탄단지 그래프 (가상 데이터)
                # 실제 탄단지 데이터는 AI가 텍스트로 주므로, 향후 DB 고도화 시 차트화 가능
                st.info("💡 위 분석은 입력하신 메뉴명을 기반으로 AI가 추정한 영양 성분입니다.")

    st.divider()

    # 2. 달력 그리기 및 클릭 이벤트 처리
    import calendar
    cal = calendar.monthcalendar(sel_year, sel_month)
    cols = st.columns(7)
    for i, w in enumerate(["월", "화", "수", "목", "금", "토", "일"]):
        cols[i].caption(w)

    for week in cal:
        cols = st.columns(7)
        for i, day in enumerate(week):
            with cols[i]:
                if day != 0:
                    date_obj = datetime(sel_year, sel_month, day).date()
                    day_kcal = stats['daily_summary'].get(date_obj.strftime("%Y-%m-%d"), 0)
                    
                    # 현재 '세션'에 저장된 날짜와 같으면 강조(primary)
                    is_selected = (st.session_state.selected_date == date_obj)
                    btn_label = f"{day}\n({day_kcal})" if day_kcal > 0 else f"{day}"
                    
                    if st.button(btn_label, key=f"cal_{date_obj}", use_container_width=True, 
                                 type="primary" if is_selected else "secondary"):
                        # [클릭 시] 세션 날짜 변경 후 새로고침
                        st.session_state.selected_date = date_obj
                        st.rerun()

    st.divider()

    # 3. 상세 기록 수정/추가 섹션
    # 달력에서 클릭한 날짜가 자동으로 target_date가 됩니다.
    target_date = st.session_state.selected_date
    selected_date_str = target_date.strftime("%Y-%m-%d")

    st.subheader(f"📝 {target_date.strftime('%m월 %d일')} 상세 기록")

    # 날짜 직접 선택기도 세션 상태와 연동
    manual_date = st.date_input("날짜 이동", value=target_date)
    if manual_date != target_date:
        st.session_state.selected_date = manual_date
        st.rerun()

    # 해당 날짜 데이터 필터링
    daily_records = [h for h in stats['history_list'] if h.date == selected_date_str]

    # (1) 누락된 기록 추가하기
    with st.expander("➕ 이 날짜에 기록 추가하기"):
        with st.form("add_past_form"):
            col_t, col_n = st.columns([1, 3])
            p_time = col_t.selectbox("시간", ["아침", "점심", "저녁", "간식"])
            p_name = col_n.text_input("메뉴명 (예: 김밥)")
            
            if st.form_submit_button("추가"):
                if p_name:
                    with st.spinner("칼로리 분석 중..."):
                        added_kcal, source = ctrl.add_past_record(st.session_state.user, selected_date_str, p_time, p_name)
                    st.success(f"✅ 추가 완료! ({added_kcal}kcal) - {source}")
                    import time
                    time.sleep(1)
                    st.rerun()

    # (2) 기존 기록 수정/삭제
    if daily_records:
        for record in daily_records:
            with st.container(border=True):
                c1, c2, c3 = st.columns([3, 1, 1])
                c1.write(f"**[{record.time_slot}]** {record.food_name} ({record.kcal}kcal)")
                
                with c2.popover("수정"):
                    new_name = st.text_input("메뉴명 변경", value=record.food_name, key=f"n_{record.id}")
                    new_kcal = st.number_input("칼로리 변경", value=record.kcal, key=f"k_{record.id}")
                    if st.button("저장", key=f"save_{record.id}"):
                        ctrl.modify_record(record.id, new_name, new_kcal)
                        st.rerun()
                
                if c3.button("삭제", key=f"del_{record.id}"):
                    ctrl.delete_record(record.id)
                    st.rerun()
    else:
        # sel_date 대신 target_date 사용
        st.info(f"{target_date.month}월 {target_date.day}일에는 기록이 없습니다.")