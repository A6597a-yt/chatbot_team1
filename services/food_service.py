# services/food_service.py
import repository as repo
from utils import find_closest_food_name
from models import FoodDTO

def search_food_smart(food_name: str) -> tuple[FoodDTO, str]:
    """
    스마트 음식 검색:
    1. 정확히 일치하는 음식이 있으면 바로 반환
    2. 없으면 유사한 이름(자모 분석)을 찾아 제안
    """
    # 1. 정확한 매칭 시도
    exact_res = repo.get_calories(food_name)
    if exact_res:
        return exact_res, f"'{food_name}' 데이터를 찾았습니다."

    # 2. 유사 검색 시도 (전체 음식 목록 로드 필요)
    # 성능을 위해 전체 리스트를 가져오는 함수가 repo에 필요 (아래 참고)
    all_foods = repo.get_all_food_names() 
    closest = find_closest_food_name(food_name, all_foods)
    
    if closest:
        # 유사한 이름을 찾았으면 그 칼로리 정보를 가져옴
        suggested_res = repo.get_calories(closest)
        return suggested_res, f"'{food_name}'은(는) 없지만, 대신 '{closest}'를 찾았습니다."
    
    return None, "해당하는 음식 정보를 찾을 수 없습니다."