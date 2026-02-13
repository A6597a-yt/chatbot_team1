# services/ai_service.py
import os
from google import genai
from openai import OpenAI
import re

def get_ai_client(api_mode: int):
    """API 모드에 따라 클라이언트 생성 (0: Gemini, 1: OpenAI)"""
    if api_mode == 0:
        api_key = os.getenv("GEMINI_API_KEY")
        return genai.Client(api_key=api_key) if api_key else None
    else:
        api_key = os.getenv("OPENAI_API_KEY")
        return OpenAI(api_key=api_key) if api_key else None

def get_ai_response(prompt: str, api_mode: int, client) -> str:
    """AI에게 질문하고 응답 텍스트만 반환"""
    if not client:
        return "AI 클라이언트 설정 오류: API 키를 확인하세요."

    try:
        if api_mode == 0: # Gemini
            response = client.models.generate_content(
                model="gemini-2.0-flash", 
                contents=prompt
            )
            return response.text
        else: # OpenAI
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}]
            )
            return response.choices[0].message.content
    except Exception as e:
        return f"AI 응답 생성 중 오류 발생: {str(e)}"
    
def get_diet_recommendations(api_mode: int, client) -> str:
    """
    AI에게 식단 추천을 요청하고 파싱하기 쉬운 문자열로 받음
    형식: 메뉴1|칼로리1, 메뉴2|칼로리2, 메뉴3|칼로리3
    """
    # prompt = (
    #     "현재 시간대에 어울리는 건강한 식단 메뉴 3가지를 추천해줘. "
    #     "다른 말은 절대 하지 말고, 오직 아래 형식으로만 답변해. "
    #     "형식: 메뉴명1|예상칼로리(숫자만), 메뉴명2|예상칼로리, 메뉴명3|예상칼로리"
    #     "예시: 닭가슴살샐러드|250, 현미밥과된장찌개|400, 그릭요거트|150"
    # )
    prompt = (
    "Role: Professional Nutritionist and Menu Planner.\n"
    "Task: Recommend 3 meal items suitable for the current time of day.\n"
    "Output Language: Korean.\n"
    "Constraint: Respond ONLY in the following format. No conversational filler, no introduction, no conclusion.\n"
    "Format: MenuName1|Calories(Number only), MenuName2|Calories, MenuName3|Calories\n"
    "Example: 닭가슴살 샐러드|250, 현미밥과 된장찌개|400, 그릭요거트|150"
    )
    return get_ai_response(prompt, api_mode, client)

def estimate_calories_by_ai(food_name: str, api_mode: int, client) -> int:
    """
    음식 이름을 주면 AI가 예상 칼로리를 숫자만 반환
    """
    # prompt = (
    #     f"'{food_name}' 1인분의 대략적인 칼로리를 숫자만 알려줘. "
    #     "단위(kcal)나 설명 빼고 오직 숫자만. (예: 300)"
    # )
    prompt = (
    f"Task: Estimate the calories for 1 serving of the specified Korean food.\n"
    f"Input Food Name: '{food_name}'\n"
    "Constraint: Return ONLY the raw integer value. No 'kcal', no units, no explanation.\n"
    "Example Output: 300"
    )
    
    response_text = get_ai_response(prompt, api_mode, client)
    
    # AI가 "약 300kcal 입니다"라고 할 수 있으니 숫자만 추출
    try:
        numbers = re.findall(r'\d+', response_text)
        if numbers:
            return int(numbers[0])
        return 0
    except Exception:
        return 0
    

def get_weekly_diet_analysis(weekly_logs_text: str, api_mode: int, client) -> str:
    """
    한 주간의 식단 리스트를 받아 탄단지 분석 및 개선안 제안
    """
    # prompt = f"""
    # 당신은 전문 영양사입니다. 아래는 사용자의 한 주간 식단 기록입니다.
    
    # [식단 기록]
    # {weekly_logs_text}
    
    # 이 데이터를 바탕으로 다음 내용을 분석해주세요:
    # 1. 전체적인 탄단지(탄수화물, 단백질, 지방) 추정 비율 (예: 5:3:2)
    # 2. 영양학적 관점에서의 장점과 부족한 점
    # 3. 다음 주를 위한 구체적인 식단 개선 제언
    
    # 답변은 친절하고 전문적인 톤으로 작성하고, 가독성을 위해 마크다운 형식을 사용하세요.
    # """
    prompt = f"""
    Role: Professional Clinical Nutritionist.
    Context: Below is the user's diet log for the past week.
    [Diet Log]
    {weekly_logs_text}

    Task: Provide a comprehensive nutritional analysis and health report based on the log.
    Output Language: Korean.

    Requirements:
    1. Estimate the overall Macro-nutrient ratio (Carbohydrates:Protein:Fat, e.g., 5:3:2).
    2. Analyze the strengths and weaknesses of the current eating habits.
    3. Provide 3-4 specific, actionable dietary suggestions for the upcoming week.

    Tone: Professional, encouraging, and kind.
    Format: Use Markdown (headings, bullet points) for clarity.
    """
    return get_ai_response(prompt, api_mode, client)

def get_personalized_recommendations(api_mode, client, history_data: dict):
    """사용자 히스토리 기반 하이브리드 추천"""
    
    # 여기서 history_data가 문자열이면 에러가 납니다.
    # 안전하게 디버깅 코드를 한 줄 넣어보세요.
    print(f"DEBUG: history_data type is {type(history_data)}")

    # 히스토리 데이터를 텍스트로 변환
    top_list = ", ".join(history_data.get('top', [])) 
    recent_list = ", ".join(history_data.get('recent', []))

    prompt = f"""
    Role: Professional Nutritionist and Menu Planner.
    Context: Below is the user's dietary pattern.
    - User's Top 5 Favorite Foods: {top_list}
    - User's Recently Eaten Foods (Do NOT repeat these): {recent_list}

    Task: Recommend 3 NEW meal items suitable for the current time of day.
    Output Language: Korean.

    Instruction:
    1. Analyze the user's 'Top Favorite Foods' to understand their taste preferences.
    2. Suggest 3 menus that align with their tastes but provide variety (different from 'Recently Eaten Foods').
    3. Respond ONLY in the following format.

    [Critical Constraint]
    - Respond ONLY with the requested format.
    - DO NOT include any introductory or concluding remarks.
    - DO NOT include any text other than the 'Menu|Calories' list.
    - Ensure each item is separated by a comma and a space (, ).

    Format: MenuName1|Calories(Number only), MenuName2|Calories, MenuName3|Calories
    Example: 닭가슴살 샐러드|250, 현미밥과 된장찌개|400, 그릭요거트|150
    """
    
    return get_ai_response(prompt, api_mode, client)


# services/ai_service.py

def get_chat_response(api_mode, client, user_input, user_context=None):
    """
    챗봇 응답 생성 (메뉴 추천 기능 강화)
    user_context: {'top': [...], 'recent': [...], 'time': '점심'} 등
    """
    
    # 1. 유저의 상황(Context)을 텍스트로 정리
    context_str = "No specific data."
    if user_context:
        top_foods = ", ".join(user_context.get('top', []))
        recent_foods = ", ".join(user_context.get('recent', []))
        current_time = user_context.get('time', '식사 시간')
        
        context_str = (
            f"- Current Time Slot: {current_time}\n"
            f"- User's Favorites: {top_foods}\n"
            f"- Recently Eaten (Avoid these): {recent_foods}"
        )

    # 2. [핵심] 메뉴 추천 특화 프롬프트
    system_prompt = f"""
    Role: Professional Menu Recommender & Nutritionist.
    
    [User Context]
    {context_str}
    
    [Critical Mission]
    1. IF the user asks for a recommendation (e.g., "추천해봐", "뭐 먹지?", "점메추"):
       - DO NOT ask back ("What do you like?").
       - IMMEDIATELY suggest 3 specific menus suitable for the [Current Time Slot].
       - Format: "1. MenuName (approx. Kcal) - Reason"
       - Reflect user's favorites but avoid recently eaten foods.
       
    2. IF the user asks general health questions:
       - Answer politely and professionally.

    3. BUTTON GENERATION (Mandatory):
       - For every menu recommended in Mission 1, you MUST append a tag at the very end of your response.
       - Format: "[MENU: MenuName | KcalNumber]" (e.g., [MENU: 제육볶음 | 550])
       - Each tag should be on a new line.

    Tone: Witty, decisive, and friendly.
    Output Language: Korean.
    
    User Query: {user_input}
    """
    
    return get_ai_response(system_prompt, api_mode, client)
