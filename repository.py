# repository.py
import sqlite3
import pandas as pd
import os
from datetime import datetime
from config import DB_FILE, CSV_FILE, PHOTO_DIR
from models import FoodDTO, HistoryDTO, ProfileDTO, FriendRequestDTO


# =========================================================
# 1. DB 연결 및 초기화 (Connection & Init)
# =========================================================

def get_connection():
    """DB 연결 객체 반환 (컨텍스트 매니저용)"""
    return sqlite3.connect(DB_FILE)

def _safe_add_column(cursor, table: str, column_def: str):
    """테이블에 컬럼이 없을 때만 추가 (마이그레이션 용도)"""
    try:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column_def}")
    except Exception:
        pass  # 이미 존재하면 패스

def init_db():
    """데이터베이스 테이블 및 초기 설정 생성"""
    if not os.path.exists(PHOTO_DIR):
        os.makedirs(PHOTO_DIR)

    with get_connection() as conn:
        cursor = conn.cursor()
        
        # 1. 사용자 테이블
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 2. OAuth 매핑 테이블
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS oauth_users (
                kakao_id TEXT PRIMARY KEY,
                user_id TEXT,
                nickname TEXT,
                thumbnail_image TEXT,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
        """)

        # 3. 식단 기록 테이블
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS food_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                date TEXT,
                time_slot TEXT,
                food_name TEXT,
                kcal INTEGER
            )
        """)
        _safe_add_column(cursor, "food_history", "image_path TEXT")

        # 4. 싫어하는 음식 테이블
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS dislikes (
                user_id TEXT,
                food_name TEXT,
                PRIMARY KEY (user_id, food_name)
            )
        """)
        
        # 5. 소셜 활동 피드
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS activity_feed (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                action TEXT,
                food_name TEXT,
                date TEXT,
                time_slot TEXT,
                message TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 6. 친구 관계 및 요청
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS friends (
                user_id TEXT,
                friend_id TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, friend_id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS friend_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_user_id TEXT,
                to_user_id TEXT,
                status TEXT DEFAULT 'pending',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 7. 알림 상태 (컬럼 추가 방식 적용)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notification_state (
                user_id TEXT PRIMARY KEY,
                last_feed_seen_at DATETIME
            )
        """)
        _safe_add_column(cursor, "notification_state", "friend_req_last_seen_at DATETIME")
        
        # 8. 좋아요 테이블
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS food_likes (
                user_id TEXT, 
                history_id INTEGER, 
                PRIMARY KEY (user_id, history_id)
            )
        """)

        # 9. 사용자 목표 칼로리 테이블
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_goals (
                user_id TEXT PRIMARY KEY, 
                daily_goal INTEGER
            )
        """)
        
        conn.commit()


# =========================================================
# 2. 음식 데이터 (Food Data - DB Search)
# =========================================================

def get_calories(food_name: str) -> FoodDTO:
    """
    DB(food_cal 테이블)에서 정확한 음식 이름으로 칼로리 조회
    """
    with get_connection() as conn:
        sql = "SELECT food_name, kcal FROM food_cal WHERE food_name = ?"
        row = conn.execute(sql, (food_name,)).fetchone()
        
        if row:
            return FoodDTO(food_name=row[0], kcal=row[1])
        return None

def get_all_food_names() -> list[str]:
    """
    모든 음식 이름 가져오기 (안전장치 포함)
    """
    with get_connection() as conn:
        try:
            # 1. DB에서 조회 시도
            rows = conn.execute("SELECT food_name FROM food_cal").fetchall()
            return [r[0] for r in rows]
        except Exception:
            # [중요] 테이블이 없거나 에러가 나면 None이 아니라 '빈 리스트'를 줘야 함!
            # 그래야 len() 에러가 안 남
            return []

# =========================================================
# 3. 사용자 및 인증 (User & Auth)
# =========================================================

def user_exists(user_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,))
        return cur.fetchone() is not None

def create_oauth_user(kakao_id: str, user_id: str, nickname: str, thumbnail_image: str = None):
    """
    카카오 유저 정보 저장 (이미지 포함)
    - INSERT OR REPLACE: 이미 있으면 정보 업데이트, 없으면 신규 생성
    """
    with get_connection() as conn:
        # 1. users 테이블에 먼저 존재해야 함 (Foreign Key 제약 조건)
        conn.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        
        # 2. oauth_users 테이블에 상세 정보 저장
        sql = """
            INSERT OR REPLACE INTO oauth_users 
            (kakao_id, user_id, nickname, thumbnail_image) 
            VALUES (?, ?, ?, ?)
        """
        conn.execute(sql, (kakao_id, user_id, nickname, thumbnail_image))
        conn.commit()

def get_profile(user_id: str) -> dict:
    """프로필 정보 조회 (닉네임 등)"""
    with get_connection() as conn:
        row = conn.execute("SELECT nickname, thumbnail_image FROM oauth_users WHERE user_id = ?", (user_id,)).fetchone()
        if row:
            return {"nickname": row[0], "thumbnail_image": row[1]}
    return {"nickname": user_id, "thumbnail_image": None}

def nickname_exists(nickname: str) -> bool:
    with get_connection() as conn:
        row = conn.execute("SELECT 1 FROM oauth_users WHERE nickname = ?", (nickname,)).fetchone()
        return row is not None

def find_user_by_nickname(nickname: str) -> str:
    """닉네임으로 user_id 찾기 (친구 추가 시 사용)"""
    with get_connection() as conn:
        row = conn.execute("SELECT user_id FROM oauth_users WHERE nickname = ?", (nickname,)).fetchone()
        return row[0] if row else None

def is_nickname_taken(nickname: str) -> bool:
    """해당 닉네임(풀네임)이 이미 존재하는지 확인"""
    with get_connection() as conn:
        row = conn.execute("SELECT 1 FROM oauth_users WHERE nickname = ?", (nickname,)).fetchone()
        return row is not None

def update_nickname(user_id: str, new_nickname: str):
    """사용자 닉네임 변경"""
    with get_connection() as conn:
        conn.execute("UPDATE oauth_users SET nickname = ? WHERE user_id = ?", (new_nickname, user_id))
        conn.commit()

def get_user_by_nickname(full_nickname: str):
    """닉네임(태그 포함)으로 유저 ID 조회"""
    with get_connection() as conn:
        # oauth_users 테이블에서 해당 닉네임의 user_id를 가져옴
        row = conn.execute(
            "SELECT user_id FROM oauth_users WHERE nickname = ?", 
            (full_nickname,)
        ).fetchone()
        return row[0] if row else None

# =========================================================
# 4. 식단 기록 관리 (History)
# =========================================================

def save_food_history(user_id, date, time_slot, food_name, kcal, image_path=None):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO food_history (user_id, date, time_slot, food_name, kcal, image_path) 
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, date, time_slot, food_name, kcal, image_path))
        conn.commit()

def save_activity_feed(user_id, action, food_name, message, time_slot):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO activity_feed (user_id, action, food_name, message, time_slot) 
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, action, food_name, message, time_slot))
        conn.commit()

def upsert_history(user_id: str, date: str, slot: str, food_name: str, kcal: int, image_path: str = None):
    """식단 기록 추가 (이미지 포함)"""
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO food_history (user_id, date, time_slot, food_name, kcal, image_path)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, date, slot, food_name, kcal, image_path))
        conn.commit()

def get_history_by_date(user_id: str, date: str) -> list[HistoryDTO]:
    """특정 날짜의 식단 기록 조회"""
    with get_connection() as conn:
        sql = """
            SELECT id, user_id, date, time_slot, food_name, kcal, image_path
            FROM food_history
            WHERE user_id = ? AND date = ?
        """
        rows = conn.execute(sql, (user_id, date)).fetchall()
        
    return [HistoryDTO(*r) for r in rows]

def delete_history_items(user_id: str, ids: list[int]):
    """식단 기록 삭제"""
    if not ids: return
    with get_connection() as conn:
        placeholders = ','.join('?' * len(ids))
        sql = f"DELETE FROM food_history WHERE user_id = ? AND id IN ({placeholders})"
        conn.execute(sql, [user_id] + ids)
        conn.commit()

def get_history_by_month(user_id: str, year: int, month: int) -> list[HistoryDTO]:
    """특정 연/월의 모든 식단 기록 조회 (아침->점심->저녁->간식 순으로 정렬)"""
    date_str = f"{year}-{month:02d}-%"
    with get_connection() as conn:
        # ORDER BY 부분에 CASE 문을 넣어 인위적으로 순서를 부여합니다.
        sql = """
            SELECT id, user_id, date, time_slot, food_name, kcal, image_path
            FROM food_history
            WHERE user_id = ? AND date LIKE ?
            ORDER BY date ASC, 
                CASE time_slot 
                    WHEN '아침' THEN 1 
                    WHEN '점심' THEN 2 
                    WHEN '저녁' THEN 3 
                    WHEN '간식' THEN 4 
                    ELSE 5 
                END ASC
        """
        rows = conn.execute(sql, (user_id, date_str)).fetchall()
    return [HistoryDTO(*r) for r in rows]

def get_daily_history(user_id: str) -> list[HistoryDTO]:
    """오늘의 기록 조회 (아침->점심->저녁->간식 순으로 정렬)"""
    today = datetime.now().strftime("%Y-%m-%d")
    with get_connection() as conn:
        sql = """
            SELECT id, user_id, date, time_slot, food_name, kcal, image_path
            FROM food_history
            WHERE user_id = ? AND date = ?
            ORDER BY 
                CASE time_slot 
                    WHEN '아침' THEN 1 
                    WHEN '점심' THEN 2 
                    WHEN '저녁' THEN 3 
                    WHEN '간식' THEN 4 
                    ELSE 5 
                END ASC
        """
        rows = conn.execute(sql, (user_id, today)).fetchall()
    return [HistoryDTO(*r) for r in rows]

def update_history(history_id: int, new_food_name: str, new_kcal: int):
    """식단 기록 수정 (메뉴 변경, 칼로리 변경)"""
    with get_connection() as conn:
        conn.execute("""
            UPDATE food_history 
            SET food_name = ?, kcal = ? 
            WHERE id = ?
        """, (new_food_name, new_kcal, history_id))
        conn.commit()

def delete_history(history_id: int):
    """식단 기록 삭제"""
    with get_connection() as conn:
        conn.execute("DELETE FROM food_history WHERE id = ?", (history_id,))
        conn.commit()

def get_history_by_range(user_id: str, start_date: str, end_date: str) -> list[HistoryDTO]:
    """[수정] 날짜 형식에 상관없이 정확하게 범위를 조회"""
    with get_connection() as conn:
        # DATE(date)를 사용하여 문자열/날짜 형식을 통일하여 비교합니다.
        sql = """
            SELECT id, user_id, date, time_slot, food_name, kcal, image_path
            FROM food_history
            WHERE user_id = ? AND DATE(date) BETWEEN DATE(?) AND DATE(?)
            ORDER BY date ASC
        """
        rows = conn.execute(sql, (user_id, start_date, end_date)).fetchall()
    return [HistoryDTO(*r) for r in rows]

def get_user_goal(user_id: str) -> int:
    """사용자의 일일 목표 칼로리 조회 (기본값 2000)"""
    with get_connection() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS user_goals (user_id TEXT PRIMARY KEY, daily_goal INTEGER)")
        row = conn.execute("SELECT daily_goal FROM user_goals WHERE user_id = ?", (user_id,)).fetchone()
        return row[0] if row else 2000 # 설정 없으면 기본 2000kcal

def set_user_goal(user_id: str, kcal: int):
    """사용자의 일일 목표 칼로리 저장/수정"""
    with get_connection() as conn:
        conn.execute("INSERT OR REPLACE INTO user_goals (user_id, daily_goal) VALUES (?, ?)", (user_id, kcal))
        conn.commit()

def get_user_diet_pattern(user_id: str):
    """유저의 선호 음식 Top 5와 최근 식사 3개를 가져옴"""
    with get_connection() as conn:
        # 1. 가장 많이 먹은 음식 Top 5
        top_sql = """
            SELECT food_name FROM food_history 
            WHERE user_id = ? 
            GROUP BY food_name 
            ORDER BY COUNT(*) DESC LIMIT 5
        """
        top_foods = [row[0] for row in conn.execute(top_sql, (user_id,)).fetchall()]

        # 2. 최근에 먹은 음식 3개
        recent_sql = """
            SELECT food_name FROM food_history 
            WHERE user_id = ? 
            ORDER BY date DESC, id DESC LIMIT 3
        """
        recent_foods = [row[0] for row in conn.execute(recent_sql, (user_id,)).fetchall()]

    return {"top": top_foods, "recent": recent_foods}

# =========================================================
# 5. 싫어하는 음식 관리 (Preferences)
# =========================================================

def add_dislike(user_id: str, food_name: str):
    with get_connection() as conn:
        conn.execute("INSERT OR IGNORE INTO dislikes (user_id, food_name) VALUES (?, ?)", (user_id, food_name))
        conn.commit()

def remove_dislike(user_id: str, food_list: list[str]):
    with get_connection() as conn:
        for food in food_list:
            conn.execute("DELETE FROM dislikes WHERE user_id = ? AND food_name = ?", (user_id, food))
        conn.commit()

def get_dislikes(user_id: str) -> list[str]:
    with get_connection() as conn:
        rows = conn.execute("SELECT food_name FROM dislikes WHERE user_id = ?", (user_id,)).fetchall()
    return [r[0] for r in rows]

# =========================================================
# 6. 소셜 기능 (Social & Feed)
# =========================================================

def add_activity(user_id, action, food_name=None, date=None, time_slot=None, message=""):
    """활동 피드에 기록 추가"""
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO activity_feed (user_id, action, food_name, date, time_slot, message)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, action, food_name, date, time_slot, message))
        conn.commit()

def get_combined_feed(user_id: str, limit=20):
    """나와 친구들의 활동 피드 조회"""
    with get_connection() as conn:
        # 친구 목록 서브쿼리 활용
        sql = """
            SELECT A.user_id, O.nickname, A.action, A.food_name, A.message, A.created_at, A.time_slot
            FROM activity_feed A
            LEFT JOIN oauth_users O ON A.user_id = O.user_id
            WHERE A.user_id = ? 
               OR A.user_id IN (SELECT friend_id FROM friends WHERE user_id = ?)
            ORDER BY A.created_at DESC
            LIMIT ?
        """
        rows = conn.execute(sql, (user_id, user_id, limit)).fetchall()
    
    # 딕셔너리 리스트로 변환하여 반환
    return [
        {
            "user_id": r[0], "nickname": r[1] or r[0], 
            "action": r[2], "food_name": r[3], 
            "message": r[4], "created_at": r[5], "time_slot": r[6]
        }
        for r in rows
    ]

def update_notification_state(user_id: str):
    """피드 확인 시점(last_feed_seen_at)을 현재 시간으로 갱신"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection() as conn:
        # 1. 일단 업데이트 시도
        cur = conn.execute("UPDATE notification_state SET last_feed_seen_at = ? WHERE user_id = ?", (now, user_id))
        
        # 2. 업데이트된 행이 없으면(첫 방문) 새로 삽입
        if cur.rowcount == 0:
            conn.execute("INSERT INTO notification_state (user_id, last_feed_seen_at) VALUES (?, ?)", (user_id, now))
        
        conn.commit()

def toggle_like(user_id: str, history_id: int):
    """좋아요 토글 (이미 있으면 삭제, 없으면 추가)"""
    with get_connection() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS food_likes (user_id TEXT, history_id INTEGER, PRIMARY KEY (user_id, history_id))")
        
        # 이미 좋아요를 눌렀는지 확인
        exists = conn.execute("SELECT 1 FROM food_likes WHERE user_id = ? AND history_id = ?", (user_id, history_id)).fetchone()
        
        if exists:
            conn.execute("DELETE FROM food_likes WHERE user_id = ? AND history_id = ?", (user_id, history_id))
            action = "removed"
        else:
            conn.execute("INSERT INTO food_likes (user_id, history_id) VALUES (?, ?)", (user_id, history_id))
            action = "added"
        conn.commit()
    return action

def get_like_info(history_id: int, current_user_id: str):
    """특정 기록의 좋아요 개수와 내가 눌렀는지 여부 반환 (안전장치 추가)"""
    with get_connection() as conn:
        # 1. 테이블이 없을 경우를 대비해 먼저 생성 시도
        conn.execute("""
            CREATE TABLE IF NOT EXISTS food_likes (
                user_id TEXT, 
                history_id INTEGER, 
                PRIMARY KEY (user_id, history_id)
            )
        """)
        
        # 2. 개수 조회
        count = conn.execute(
            "SELECT COUNT(*) FROM food_likes WHERE history_id = ?", 
            (history_id,)
        ).fetchone()[0]
        
        # 3. 본인 클릭 여부 조회
        is_liked = conn.execute(
            "SELECT 1 FROM food_likes WHERE user_id = ? AND history_id = ?", 
            (current_user_id, history_id)
        ).fetchone() is not None
        
    return count, is_liked

def get_community_feed(exclude_user_id: str):
    """ 친구들의 식단 피드 조회 (닉네임 포함)"""
    with get_connection() as conn:
        # oauth_users 테이블과 조인하여 nickname 가져오기
        sql = """
            SELECT 
                f.id, 
                f.user_id, 
                f.date, 
                f.time_slot, 
                f.food_name, 
                f.kcal, 
                f.image_path,
                u.nickname       -- [추가] 8번째 항목으로 닉네임 선택
            FROM food_history f
            LEFT JOIN oauth_users u 
                ON f.user_id = u.user_id
            WHERE f.user_id != ?
            ORDER BY f.date DESC, f.id DESC
            LIMIT 50
        """
        rows = conn.execute(sql, (exclude_user_id,)).fetchall()
    
    # 여기서 HistoryDTO(*r)로 변환할 때, r 안에 이제 닉네임까지 들어있습니다.
    return [HistoryDTO(*r) for r in rows]

# 친구 관련 간단 함수들
def get_friends(user_id: str):
    with get_connection() as conn:
        sql = """
            SELECT F.friend_id, O.nickname 
            FROM friends F
            LEFT JOIN oauth_users O ON F.friend_id = O.user_id
            WHERE F.user_id = ?
        """
        rows = conn.execute(sql, (user_id,)).fetchall()
    return [{"user_id": r[0], "nickname": r[1] or r[0]} for r in rows]

def get_pending_request_count(user_id: str) -> int:
    with get_connection() as conn:
        row = conn.execute("""
            SELECT COUNT(*) FROM friend_requests 
            WHERE to_user_id = ? AND status = 'pending'
        """, (user_id,)).fetchone()
    return row[0] if row else 0

def get_unseen_feed_count(user_id: str) -> int:
    # 마지막 확인 시간 조회
    with get_connection() as conn:
        row = conn.execute("SELECT last_feed_seen_at FROM notification_state WHERE user_id = ?", (user_id,)).fetchone()
        last_seen = row[0] if row else "1900-01-01 00:00:00"
        
        # 그 이후 생성된 피드 개수 (내 활동 제외)
        sql = """
            SELECT COUNT(*) FROM activity_feed A
            WHERE (A.user_id IN (SELECT friend_id FROM friends WHERE user_id = ?))
            AND A.created_at > ?
        """
        cnt = conn.execute(sql, (user_id, last_seen)).fetchone()
    return cnt[0] if cnt else 0

def find_user_by_nickname(nickname: str) -> str:
    """닉네임으로 user_id 찾기"""
    with get_connection() as conn:
        row = conn.execute("SELECT user_id FROM oauth_users WHERE nickname = ?", (nickname,)).fetchone()
        return row[0] if row else None

def create_friend_request(from_user: str, to_user: str):
    with get_connection() as conn:
        conn.execute("INSERT INTO friend_requests (from_user_id, to_user_id) VALUES (?, ?)", (from_user, to_user))
        conn.commit()

def get_pending_requests(user_id: str):
    """나에게 온 대기중인 친구 요청 조회"""
    with get_connection() as conn:
        sql = """
            SELECT R.id, O.nickname 
            FROM friend_requests R
            JOIN oauth_users O ON R.from_user_id = O.user_id
            WHERE R.to_user_id = ? AND R.status = 'pending'
        """
        rows = conn.execute(sql, (user_id,)).fetchall()
    return [{"id": r[0], "nickname": r[1]} for r in rows]

def accept_friend_request(req_id: int):
    """친구 요청 수락 -> friends 테이블에 양방향 추가"""
    with get_connection() as conn:
        # 1. 요청 정보 조회
        req = conn.execute("SELECT from_user_id, to_user_id FROM friend_requests WHERE id = ?", (req_id,)).fetchone()
        if req:
            u1, u2 = req
            # 2. 상태 변경
            conn.execute("UPDATE friend_requests SET status = 'accepted' WHERE id = ?", (req_id,))
            # 3. 친구 관계 맺기 (양방향)
            conn.execute("INSERT OR IGNORE INTO friends (user_id, friend_id) VALUES (?, ?)", (u1, u2))
            conn.execute("INSERT OR IGNORE INTO friends (user_id, friend_id) VALUES (?, ?)", (u2, u1))
            conn.commit()

def reject_friend_request(req_id: int):
    with get_connection() as conn:
        conn.execute("UPDATE friend_requests SET status = 'rejected' WHERE id = ?", (req_id,))
        conn.commit()

def get_recent_feed(limit=10):
    """
    food_history의 user_id와 oauth_users의 kakao_id를 연결해서 닉네임 가져오기
    """
    conn = get_connection()
    cur = conn.cursor()
    
    sql = """
    SELECT 
        u.nickname,      -- [1] 우리가 원하는 건 닉네임!
        f.food_name, 
        f.kcal, 
        f.date 
    FROM food_history f
    JOIN oauth_users u 
      ON f.user_id = u.kakao_id  -- [2] 연결 고리 (히스토리의 ID = 유저 테이블의 카카오ID)
    ORDER BY f.id DESC
    LIMIT ?
    """
    
    try:
        cur.execute(sql, (limit,))
        rows = cur.fetchall()
        return rows
    except Exception as e:
        print(f"피드 가져오기 오류: {e}")
        return []
    finally:
        conn.close()

# =========================================================
# 7. 이미지/파일 관리 (File Management)
# =========================================================

def save_uploaded_file(uploaded_file, filename: str) -> str:
    """Streamlit 업로드 파일을 서버(uploads 폴더)에 저장"""
    if not os.path.exists(PHOTO_DIR):
        os.makedirs(PHOTO_DIR)
        
    file_path = os.path.join(PHOTO_DIR, filename)
    
    # 파일 저장
    with open(file_path, "wb") as f:
        f.write(uploaded_file.getbuffer())
        
    return filename  # DB에는 파일명만 저장하는 것을 추천

def get_image_path(filename: str) -> str:
    """파일명으로 실제 경로 반환"""
    if not filename:
        return None
    return os.path.join(PHOTO_DIR, filename)