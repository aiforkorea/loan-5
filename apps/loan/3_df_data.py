import sqlite3
import pandas as pd
import os
from flask import current_app # Flask 애플리케이션 컨텍스트 내에서 실행할 경우

# ====
# 1. 데이터 추출 및 로드
# ====

# 1. 데이터베이스 파일 경로 설정
try:
    # Flask 앱 컨텍스트 내에서 instance/mydb.sqlite3 경로 설정
    db_path = os.path.join(current_app.instance_path, 'mydb.sqlite3')
    print(f"Using Flask instance path: {db_path}")
except RuntimeError:
    # Flask 앱 컨텍스트 밖에서 실행할 경우 (스크립트 단독 실행)
    print("Warning: Running outside of Flask app context. Attempting to locate 'instance/mydb.sqlite3' relative to the project root.")
    
    # 💡 [경로 수정] 스크립트 파일 위치를 기준으로 프로젝트 루트를 계산합니다.
    # 스크립트 위치: apps/loan/3_df_data.py
    # 프로젝트 루트: os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # 현재 실행 중인 스크립트의 절대 경로 (os.path.abspath(__file__))
    script_abs_path = os.path.abspath(__file__)
    
    # 1. 스크립트 디렉토리: .../apps/loan
    script_dir = os.path.dirname(script_abs_path)
    # 2. apps 디렉토리: .../apps
    apps_dir = os.path.dirname(script_dir)
    # 3. 프로젝트 루트: .../loan-4
    project_root = os.path.dirname(apps_dir) 
    
    # 최종 DB 경로: PROJECT_ROOT/instance/mydb.sqlite3
    db_path = os.path.join(project_root, 'instance', 'mydb.sqlite3')
    print(f"Adjusted DB Path (Project Root based): {db_path}")

# 💡 NameError 방지를 위해 DataFrame을 미리 빈 값으로 초기화합니다.
loan_df = pd.DataFrame() 
conn = None

# 2. SQL 쿼리 및 테이블 이름 설정
table_name = 'ineligible_loan_model_features_target'
query = f"SELECT * FROM {table_name}"

# 3. 데이터 조회 및 DataFrame으로 저장
try:
    # 데이터베이스 연결
    conn = sqlite3.connect(db_path)
    
    # pandas의 read_sql_query 함수를 사용하여 데이터 조회 및 DataFrame 생성
    loan_df = pd.read_sql_query(query, conn)
    
    print(f"'{table_name}' 테이블의 데이터를 성공적으로 'loan_df' DataFrame에 저장했습니다.")
    print(f"DataFrame의 크기: {loan_df.shape}")
    print("\n초기 5개 행:")
    print(loan_df.head())
    print("\n마지막 5개 행:")
    print(loan_df.tail())
    
except sqlite3.Error as e:
    print("-" * 50)
    print(f"❌ 데이터베이스 오류가 발생했습니다: {e}")
    print(f"❌ 경로 확인 필요: {db_path}")
    print("-" * 50)
except Exception as e:
    print(f"일반 오류가 발생했습니다: {e}")
finally:
    # 연결 닫기 (오류 발생 여부와 관계없이)
    if conn:
        conn.close()

## 결과 확인
print("\n######### loan_df #########")
if loan_df.empty:
    print("데이터 로드 실패. 이후 전처리 및 저장 작업이 실행되지 않습니다.")
else:
    print("Rows: ", len(loan_df))
    print("Columns: ", len(loan_df.columns))
    print("Shape : ", loan_df.shape)
    
    # 💡 데이터 로드에 성공했을 때만 나머지 전처리 및 저장 로직을 실행합니다.
    ###########################################################################
    ## 3. CSV 파일로 저장 및 확인
    ###########################################################################

    # 저장할 파일 이름 설정
    output_filename = 'ineligible_loan_data.csv'

    try:
        # DataFrame을 CSV 파일로 저장
        loan_df.to_csv(output_filename, index=False, encoding='utf-8')
        
        # 저장 결과 확인
        file_size = os.path.getsize(output_filename) / (1024 * 1024) # MB 단위로 변환
        
        print("-" * 50)
        print(f"✅ DataFrame 내용이 '{output_filename}' 파일로 성공적으로 저장되었습니다.")
        print(f"📌 저장 위치: {os.path.abspath(output_filename)}")
        print(f"📄 파일 크기: {file_size:.2f} MB")
        print("-" * 50)

    except Exception as e:
        print(f"CSV 파일 저장 중 오류가 발생했습니다: {e}")
        
    ###########################################################################
    ## 2. 데이터 전처리
    ###########################################################################

    # random 처리 시 항상 동일한 결과를 생성될 수 있도록, random_state값을 설정한다.
    random_state = 100

    # df.sample(frac=1)은 데이터프레임을 완전히 섞는 작업을 수행한다.
    # random_state=random_state로 섞는 작업의 결과가 항상 동일하도록 설정한다.
    # reset_index(drop=True)를 통해 인덱스를 재설정하고 이전의 인덱스를 삭제한다.
    loan_df = loan_df.sample(frac=1,random_state=random_state).reset_index(drop=True)
    print("결측치 처리 전:")
    print(loan_df.isna().sum())

    """
    결측치(N/A) 제거
    - family_dependents와 loan_amount_term의 결측치를 채우는 작업을 수행한다.
    - 'fillna'는 결측치를 채우는 메서드이며, 'inplace=True'는 원본 데이터프레임을 직접 수정함을 의미한다.
    - loan_amount_term은 데이터 과학자가 대출서비스에서 발생하는 대출기간의 기본값은 60개월로 설정하므로 60으로 결측값을 채웠다.
    """

    # 'family_dependents' 결측치를 '0'으로 채웁니다.
    # .loc을 사용하여 원본 DataFrame에 직접 할당합니다.
    loan_df.loc[:, 'family_dependents'] = loan_df['family_dependents'].fillna('0')

    # 'loan_amount_term' 결측치를 60으로 채웁니다.
    # .loc을 사용하여 원본 DataFrame에 직접 할당합니다.
    loan_df.loc[:, 'loan_amount_term'] = loan_df['loan_amount_term'].fillna(60)

    # 결과 확인
    print("결측치 처리 후:")
    print(loan_df.isna().sum())