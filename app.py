import streamlit as st
import gspread
import pandas as pd
from datetime import datetime
from google.oauth2.service_account import Credentials

# 1. 페이지 설정 (제목, 레이아웃)
st.set_page_config(page_title="식권 체크", layout="wide")

# 2. 구글 시트 연결 (배포 환경 + 로컬 환경 호환)
# 이 부분이 배포의 핵심입니다!
@st.cache_resource
def init_connection():
    scope = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    
    try:
        # [1순위] Streamlit Cloud의 비밀 금고(Secrets)를 먼저 확인
        if "gcp_service_account" in st.secrets:
            creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scope)
        # [2순위] 내 컴퓨터의 key.json 확인 (테스트용)
        else:
            creds = Credentials.from_service_account_file('key.json', scopes=scope)
            
        client = gspread.authorize(creds)
        
        # ⚠️ 여기에 본인의 시트 ID를 넣으세요!
        SHEET_ID = "129CVd3AEkJnyQmgJ1lkfM39kaZhhSWm7fUsDPVJlslY" 
        return client.open_by_key(SHEET_ID)
        
    except Exception as e:
        return None

# 3. 데이터 로딩 (속도 최적화: 유저 정보만 캐싱)
@st.cache_data(ttl=3600) # 1시간 동안 저장
def get_users_and_settings(_doc):
    try:
        u_sheet = _doc.worksheet("Users")
        s_sheet = _doc.worksheet("Settings")
        
        # 유저 목록 가져오기
        users_data = u_sheet.get_values()
        if len(users_data) > 1:
            headers = users_data.pop(0)
            users = pd.DataFrame(users_data, columns=headers)
        else:
            users = pd.DataFrame(columns=['소속', '이름'])
            
        # 단가 가져오기
        try:
            price_val = s_sheet.acell('A2').value
            price = int(price_val) if price_val else 9000
        except:
            price = 9000
            
        return users, price
    except:
        return pd.DataFrame(), 9000

# 4. 로그 불러오기 (캐시 없음 - 관리자용)
def get_logs(_doc):
    try:
        l_sheet = _doc.worksheet("Logs")
        logs_data = l_sheet.get_values()
        if len(logs_data) > 1:
            headers = logs_data.pop(0)
            return pd.DataFrame(logs_data, columns=headers)
        return pd.DataFrame()
    except:
        return pd.DataFrame()

# --- 세션 상태 관리 (화면 기억하기) ---
if 'selected_dept' not in st.session_state:
    st.session_state.selected_dept = None
if 'show_guest_input' not in st.session_state:
    st.session_state.show_guest_input = False

def set_dept(name):
    st.session_state.selected_dept = name

def reset_dept():
    st.session_state.selected_dept = None

def toggle_guest():
    st.session_state.show_guest_input = not st.session_state.show_guest_input

# --- 메인 실행 로직 ---

doc = init_connection()

if not doc:
    st.error("🚨 연결 실패!")
    st.info("배포 환경이라면 Secrets 설정을, 로컬이라면 key.json을 확인하세요.")
    st.stop()

# 유저 데이터 미리 로딩 (빠른 속도)
users_df, meal_price = get_users_and_settings(doc)

st.title("🍴 식사 체크인")

tab1, tab2 = st.tabs(["📍 체크인", "🔒 관리자"])

# [탭 1] 모바일 최적화 체크인 화면
with tab1:
    # 데이터 검증
    if users_df.empty or '소속' not in users_df.columns:
        st.error("데이터를 불러오지 못했습니다. Users 시트를 확인하세요.")
        st.stop()

    # 1. 소속 선택 화면 (버튼 방식)
    if st.session_state.selected_dept is None:
        st.info("👇 소속 부서를 선택해주세요")
        
        depts = sorted(users_df['소속'].unique().tolist())
        cols = st.columns(2) # 모바일용 2열 배치
        
        for idx, dept in enumerate(depts):
            if cols[idx % 2].button(dept, key=f"dept_{idx}", use_container_width=True):
                set_dept(dept)
                st.rerun()
        
        st.divider()
        
        # 게스트 버튼
        if st.button("➕ 게스트 / 외부인", on_click=toggle_guest, use_container_width=True):
            pass

    # 2. 이름 선택 화면
    else:
        dept = st.session_state.selected_dept
        
        # 상단 뒤로가기 바
        c_back, c_title = st.columns([1, 4])
        if c_back.button("⬅ 뒤로"):
            reset_dept()
            st.rerun()
        c_title.subheader(f"[{dept}]")
        
        # 이름 버튼 나열
        names = users_df[users_df['소속'] == dept]['이름'].tolist()
        name_cols = st.columns(3)
        
        for idx, name in enumerate(names):
            if name_cols[idx % 3].button(name, key=f"user_{idx}", use_container_width=True):
                # 시트에 기록
                try:
                    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    doc.worksheet("Logs").append_row([now, dept, name, "직원", meal_price])
                    st.success(f"✅ {name}님 식사 맛있게 하세요!")
                    st.balloons()
                except:
                    st.error("기록 저장 실패. 인터넷 연결을 확인하세요.")

    # 3. 게스트 입력창 (토글 상태일 때만 표시)
    if st.session_state.show_guest_input and st.session_state.selected_dept is None:
        st.write("---")
        with st.form("guest_form"):
            st.write("외부 방문자 입력")
            g_name = st.text_input("업체명 또는 성함")
            
            if st.form_submit_button("입력 완료", use_container_width=True):
                if g_name:
                    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    doc.worksheet("Logs").append_row([now, "게스트", g_name, "게스트", meal_price])
                    st.success(f"✅ {g_name}님 등록되었습니다.")
                    st.session_state.show_guest_input = False # 입력 후 닫기
                    st.rerun()
                else:
                    st.warning("이름을 입력해주세요.")

# [탭 2] 관리자 페이지 (비밀번호 보호)
with tab2:
    password = st.text_input("관리자 비밀번호", type="password")
    
    if password == "1234": # 비밀번호 변경 가능
        st.success("접속되었습니다.")
        
        if st.button("🔄 데이터 새로고침", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
            
        # 로그 데이터는 여기서만 로딩 (속도 최적화)
        logs_df = get_logs(doc)
        
        if not logs_df.empty:
            # 날짜 변환 및 필터링
            if '시간' in logs_df.columns and '비용' in logs_df.columns:
                logs_df['시간'] = pd.to_datetime(logs_df['시간'])
                today = datetime.now().date()
                today_logs = logs_df[logs_df['시간'].dt.date == today]
                
                # 통계 지표
                m1, m2 = st.columns(2)
                m1.metric("오늘 총 인원", f"{len(today_logs)}명")
                
                # 비용 계산 (콤마 제거 안전장치)
                try:
                    total_cost = today_logs['비용'].astype(str).str.replace(',', '').astype(int).sum()
                except:
                    total_cost = 0
                m2.metric("오늘 예상 비용", f"{total_cost:,}원")
                
                st.divider()
                st.dataframe(today_logs.sort_values('시간', ascending=False), use_container_width=True)
            else:
                st.error("Logs 시트의 헤더(시간, 비용 등) 형식이 맞지 않습니다.")
        else:
            st.info("아직 데이터가 없습니다.")
    elif password:
        st.error("비밀번호가 틀렸습니다.")