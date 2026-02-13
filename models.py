# models.py
from dataclasses import dataclass
from typing import Optional

@dataclass
class FoodDTO:
    """음식 정보 데이터 전송 객체"""
    food_name: str
    kcal: int

@dataclass
class HistoryDTO:
    """사용자 식단 기록 데이터"""
    id: int
    user_id: str
    date: str
    time_slot: str
    food_name: str
    kcal: int
    image_path: Optional[str] = None  # <-- [중요] 사진 경로 필드 추가됨
    nickname: str = "익명"

@dataclass
class UserProfileDTO:
    """사용자 프로필 정보"""
    user_id: str
    nickname: str
    thumbnail_image: Optional[str] = None
ProfileDTO = UserProfileDTO

@dataclass
class FeedDTO:
    """소셜 활동 피드 데이터"""
    user_id: str
    nickname: str
    action: str
    food_name: str
    message: str
    created_at: str
    time_slot: str

@dataclass
class FriendRequestDTO:
    """친구 요청 정보"""
    id: int
    from_user_nickname: str  # 요청 보낸 사람 닉네임 (화면 표시용)
    status: str