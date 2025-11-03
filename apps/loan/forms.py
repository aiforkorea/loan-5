# apps/loan/forms.py

from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, SelectField, HiddenField, IntegerField, TextAreaField, DecimalField, DateField
from wtforms.validators import DataRequired, Length, Optional, NumberRange
from wtforms.widgets import NumberInput

# 기본 필드 선택지
GENDER_CHOICES = [('Male', '남성'), ('Female', '여성'), ('Other', '기타')]
MARRIED_CHOICES = [('Yes', '기혼'), ('No', '미혼')]
EDUCATION_CHOICES = [('Graduate', '대학원 졸업'), ('Not Graduate', '미졸업')]
EMPLOYED_CHOICES = [('Yes', '자영업'), ('No', '비자영업')]
PROPERTY_CHOICES = [('Urban', '도시'), ('Semiurban', '준도시'), ('Rural', '시골')]
LOAN_DEFAULT_CHOICES = [('Yes', '연체'), ('No', '정상')]
LOAN_STATUS_CHOICES = [('Approved', '승인'), ('Rejected', '거절')] # Loan Applicant Status

# --- 1. CustInfo 폼 ---
class CustInfoForm(FlaskForm):
    base_dt = DateField('정보 기준일', validators=[DataRequired()], format='%Y-%m-%d')
    cust_id = HiddenField('고객 ID') 
    
    gender = SelectField('성별', choices=GENDER_CHOICES, validators=[Optional()])
    married = SelectField('결혼여부', choices=MARRIED_CHOICES, validators=[Optional()])
    education = SelectField('교육 수준', choices=EDUCATION_CHOICES, validators=[Optional()])
    self_employed = SelectField('자영업 여부', choices=EMPLOYED_CHOICES, validators=[Optional()])
    
    submit = SubmitField('고객 정보 저장')

# --- 2. FamilyInfo 폼 ---
class FamilyInfoForm(FlaskForm):
    base_dt = DateField('정보 기준일', validators=[DataRequired()], format='%Y-%m-%d')
    cust_id = HiddenField('고객 ID')
    family_cust_id = StringField('가족 구성원 ID', validators=[DataRequired(), Length(max=10)])
    
    living_together = SelectField('동거 여부', choices=MARRIED_CHOICES, validators=[Optional()]) # Yes/No 사용
    
    submit = SubmitField('가족 정보 저장')

# --- 3. LoanDefaultAccount 폼 ---
class LoanDefaultAccountForm(FlaskForm):
    loan_account_id = StringField('계좌 ID', validators=[DataRequired(), Length(max=12)])
    registration_date = DateField('연체 등록일', validators=[Optional()], format='%Y-%m-%d')
    registration_time = StringField('등록 시간 (HHMMSS)', validators=[Optional(), Length(max=6)])
    loan_default = SelectField('연체 여부', choices=LOAN_DEFAULT_CHOICES, validators=[Optional()])
    
    submit = SubmitField('연체 계좌 정보 저장')

# --- 4. LoanApplicantInfo 폼 ---
class LoanApplicantInfoForm(FlaskForm):
    applicant_id = StringField('신청 ID', validators=[DataRequired(), Length(max=10)])
    applicant_date = DateField('신청일', validators=[DataRequired()], format='%Y-%m-%d')
    applicant_time = StringField('신청 시간 (HHMMSS)', validators=[DataRequired(), Length(max=6)])
    cust_id = HiddenField('고객 ID') # User.id

    applicant_income = IntegerField('신청인 수입', validators=[Optional(), NumberRange(min=0)], widget=NumberInput())
    coapplicant_income = IntegerField('공동 신청인 수입', validators=[Optional(), NumberRange(min=0)], widget=NumberInput())
    credit_history = DecimalField('신용 기록값', places=2, validators=[Optional(), NumberRange(min=0, max=1)], widget=NumberInput())
    property_area = SelectField('주거 지역', choices=PROPERTY_CHOICES, validators=[Optional()])
    loan_amount = IntegerField('대출 금액', validators=[Optional(), NumberRange(min=0)], widget=NumberInput())
    loan_amount_term = IntegerField('대출 기간 (개월)', validators=[Optional(), NumberRange(min=1)], widget=NumberInput())
    
    loan_account_id = SelectField('연체 계좌 ID (선택)', choices=[('', '--- 선택 안 함 ---')], validators=[Optional()])
    
    submit = SubmitField('대출 신청 저장')
    
# --- 5. 학습 데이터 조회 폼 ---
class FeatureTargetQueryForm(FlaskForm):
    base_ym = StringField('기준 연월 (YYYYMM)', validators=[Optional(), Length(max=6)])
    loan_status = SelectField('대출 상태 (정답지)', choices=[('', '--- 전체 ---')] + LOAN_STATUS_CHOICES, validators=[Optional()])
    submit = SubmitField('조회')