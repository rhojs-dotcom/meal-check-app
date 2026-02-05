import streamlit as st
import gspread
import pandas as pd
from datetime import datetime
import pytz
from google.oauth2.service_account import Credentials

# 1. 페이지 설정
st.set_page_config(page_title="식권 체크", layout="wide")

# --- 한국 시간 설정 (KST) ---
KST = pytz.timezone('Asia/Seoul')

def get_current_time():
    return datetime.now(KST)

# 2. 구글 시트 연결
@st.cache_resource
def init_connection():
    scope = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    try:
        if "gcp_service_account" in st.secrets:
            creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scope)
        else:
            creds = Credentials.from_service_account_file('key.json', scopes=scope)
        client = gspread.authorize(creds)
        SHEET_ID = "129CVd3AEkJnyQmgJ1lkfM39kaZhhSWm7fUsDPVJlslY" 
        return client.open_by_key(SHEET_ID)
    except:
        return None

# 3. 데이터 로딩 (Users 시트: 회사명, 팀명, 이름)
@st.cache_data(ttl=3600)
def get_users_and_settings(_doc):
    try:
        u_sheet = _doc.worksheet("Users")
        s_sheet = _doc.worksheet("Settings")
        
        users_data = u_sheet.get_values()
        if len(users_data) > 1:
            headers = users_data.pop(0)
            users = pd.DataFrame(users_data, columns=headers)
        else:
            users = pd.DataFrame(columns=['회사명', '팀명', '이름'])
            
        try:
            price_val = s_sheet.acell('A2').value
            price = int(price_val) if price_val else 9000
        except:
            price = 9000
            
        return users, price
    except:
        return pd.DataFrame(), 9000

# 4. 오늘 식사한 사람 확인 (이름 숨기기용)
def get_today_checked_names(_doc):
    try:
        l_sheet = _doc.worksheet("Logs")
        logs_data = l_sheet.get_values()
        if len(logs_data) > 1:
            headers = logs_data.pop(0)
            df = pd.DataFrame(logs_data, columns=headers)
            if '시간' in df.columns and '이름' in df.columns:
                today_str = get_current_time().strftime("%Y-%m-%d")
                return set(df[df['시간'].str.startswith(today_str)]['이름'].tolist())
        return set()
    except:
        return set()

# 5. 관리자용 로그 가져오기
def get_all_logs(_doc):
    try:
        l_sheet = _doc.worksheet("Logs")
        logs = l_sheet.get_values()
        return pd.DataFrame(logs[1:], columns=logs[0]) if len(logs) > 1 else pd.DataFrame()
    except:
        return pd.DataFrame()

# --- 상태 관리 ---
if 'step' not in st.session_state: st.session_state.step = 0 # 0:회사, 1:팀, 2:이름
if 'selected_company' not in st.session_state: st.session_state.selected_company = None
if 'selected_team' not in st.session_state: st.session_state.selected_team = None
if 'show_guest_input' not in st.session_state: st.session_state.show_guest_input = False

def set_company(name): 
    st.session_state.selected_company = name
    st.session_state.step = 1

def set_team(name): 
    st.session_state.selected_team = name
    st.session_state.step = 2
    st.session_state.show_guest_input = False # 팀 바꿀때 게스트창 닫기

def go_back():
    if st.session_state.step > 0:
        st.session_state.step -= 1
        if st.session_state.step == 0: st.session_state.selected_company = None
        if st.session_state.step == 1: st.session_state.selected_team = None

def toggle_guest():
    st.session_state.show_guest_input = not st.session_state.show_guest_input

# --- 메인 실행 ---
doc = init_connection()
if not doc:
    st.error("연결 실패")
    st.stop()

users_df, meal_price = get_users_and_settings(doc)
now_kst = get_current_time()
date_display = now_kst.strftime(f"%Y년 %m월 %d일 ({['월','화','수','목','금','토','일'][now_kst.weekday()]}요일)")

st.title(f"🍴 식권 체크 ({date_display})")
tab1, tab2 = st.tabs(["📍 체크인", "🔒 관리자"])

# [탭 1] 체크인
with tab1:
    if users_df.empty:
        st.error("Users 데이터가 없습니다. 시트 헤더(회사명, 팀명, 이름)를 확인하세요.")
        st.stop()

    # [1단계] 회사 선택
    if st.session_state.step == 0:
        st.info("👇 소속 회사를 선택하세요")
        if '회사명' in users_df.columns:
            companies = sorted(users_df['회사명'].unique().tolist())
            cols = st.columns(2)
            for i, comp in enumerate(companies):
                if cols[i%2].button(comp, key=f"c_{i}", use_container_width=True):
                    set_company(comp)
                    st.rerun()
        else:
            st.error("'회사명' 열이 없습니다.")

    # [2단계] 팀 선택
    elif st.session_state.step == 1:
        comp = st.session_state.selected_company
        st.info(f"👇 [{comp}] 팀을 선택하세요")
        
        # 뒤로가기
        if st.button("⬅ 다른 회사 선택"): go_back(); st.rerun()
        
        teams = sorted(users_df[users_df['회사명'] == comp]['팀명'].unique().tolist())
        cols = st.columns(2)
        for i, team in enumerate(teams):
            if cols[i%2].button(team, key=f"t_{i}", use_container_width=True):
                set_team(team)
                st.rerun()

    # [3단계] 이름 선택 및 게스트
    elif st.session_state.step == 2:
        comp = st.session_state.selected_company
        team = st.session_state.selected_team
        
        c_back, c_title = st.columns([1, 3])
        if c_back.button("⬅ 팀 다시 선택"): go_back(); st.rerun()
        c_title.subheader(f"{comp} > {team}")
        
        # 이름 목록 (이미 체크한 사람 제외)
        checked_set = get_today_checked_names(doc)
        members = users_df[(users_df['회사명']==comp) & (users_df['팀명']==team)]['이름'].tolist()
        visible_members = [m for m in members if m not in checked_set]
        
        if not visible_members:
            st.success("✅ 모든 직원이 식사를 완료했습니다!")
        else:
            st.write("👇 본인 이름을 눌러주세요")
            ncols = st.columns(3)
            for i, name in enumerate(visible_members):
                if ncols[i%3].button(name, key=f"u_{i}", use_container_width=True):
                    ts = get_current_time().strftime("%Y-%m-%d %H:%M:%S")
                    # 로그 저장: 시간, 회사, 팀, 이름, 구분, 비용
                    doc.worksheet("Logs").append_row([ts, comp, team, name, "직원", meal_price])
                    st.success(f"✅ {name}님 확인!"); st.balloons()
                    import time; time.sleep(1); st.rerun()

        st.divider()
        
        # --- 게스트 입력 (팀 화면 안에 통합) ---
        if st.button(f"➕ [{team}] 손님/게스트 등록", on_click=toggle_guest, use_container_width=True): pass
        
        if st.session_state.show_guest_input:
            with st.form("guest_form"):
                st.write(f"**[{team}] 방문 게스트**")
                g_name = st.text_input("업체명 또는 방문자 성함")
                if st.form_submit_button("입력 완료", use_container_width=True):
                    if g_name:
                        ts = get_current_time().strftime("%Y-%m-%d %H:%M:%S")
                        # 게스트도 해당 회사/팀 소속으로 기록됨
                        doc.worksheet("Logs").append_row([ts, comp, team, g_name, "게스트", meal_price])
                        st.success(f"✅ [{g_name}]님 등록되었습니다.")
                        st.session_state.show_guest_input = False
                        st.rerun()
                    else:
                        st.warning("이름을 입력해주세요.")

# [탭 2] 관리자
with tab2:
    pwd = st.text_input("비밀번호", type="password")
    if pwd == "1234":
        if st.button("새로고침", use_container_width=True): st.cache_data.clear(); st.rerun()
        logs = get_all_logs(doc)
        if not logs.empty and '시간' in logs.columns:
            logs['시간'] = pd.to_datetime(logs['시간'])
            today = get_current_time().date()
            today_logs = logs[logs['시간'].dt.date == today]
            
            m1, m2 = st.columns(2)
            m1.metric("오늘 인원", f"{len(today_logs)}명")
            try: cost = today_logs['비용'].astype(str).str.replace(',','').astype(int).sum()
            except: cost = 0
            m2.metric("오늘 비용", f"{cost:,}원")
            
            st.dataframe(today_logs.sort_values('시간', ascending=False), use_container_width=True)
        else:
            st.info("데이터가 없습니다.")
