# apps/loan/views.py

from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, OperationalError
from datetime import datetime

from apps.extensions import db
from apps.dbmodels import User
from .dbmodels import (
    CustInfo, FamilyInfo, LoanApplicantInfo, LoanDefaultAccount, IneligibleLoanModelFeaturesTarget
)
from .forms import (
    CustInfoForm, FamilyInfoForm, LoanApplicantInfoForm, LoanDefaultAccountForm, FeatureTargetQueryForm
)
from . import loan 

# --- 권한 확인 헬퍼 함수 ---
def is_expert():
    """사용자가 expert 권한을 가졌는지 확인"""
    # apps/dbmodels.py의 UserType enum을 가정
    return current_user.is_authenticated and current_user.user_type.name == 'EXPERT'

def is_admin():
    """사용자가 admin 권한을 가졌는지 확인"""
    return current_user.is_authenticated and current_user.user_type.name == 'ADMIN'

def check_expert_or_admin():
    if not is_expert() and not is_admin():
        abort(403) # Forbidden

# --- 대출 홈 (일반 사용자) ---
@loan.route('/')
@login_required
def index():
    if is_expert() or is_admin():
        return redirect(url_for('loan.expert_dashboard'))
    
    # 일반 사용자 대출 정보 요약
    loan_count = LoanApplicantInfo.query.filter_by(cust_id=current_user.id).count()
    return render_template('loan/index.html', loan_count=loan_count)

# -----------------------------------------------------
# A. EXPERT/ADMIN 관리 기능
# -----------------------------------------------------

@loan.route('/dashboard')
@login_required
def expert_dashboard():
    check_expert_or_admin()
    
    total_cust = db.session.query(CustInfo.cust_id).group_by(CustInfo.cust_id).count()
    total_loans = LoanApplicantInfo.query.count()
    
    # 승인 대기 중인 대출 (loan_account_id가 NULL인 경우)
    pending_loans = LoanApplicantInfo.query.filter(LoanApplicantInfo.loan_account_id.is_(None)).count()
    
    return render_template('loan/expert_dashboard.html', 
                           total_cust=total_cust, 
                           total_loans=total_loans, 
                           pending_loans=pending_loans)

# --- 1. 고객 정보 관리 (CustInfo CRUD) ---

@loan.route('/customers')
@login_required
def cust_list():
    check_expert_or_admin()
    
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 최신 CustInfo 레코드를 필터링하는 Subquery
    subquery = db.session.query(
        CustInfo.cust_id,
        func.max(CustInfo.base_dt).label('max_dt')
    ).group_by(CustInfo.cust_id).subquery()
    
    pagination = db.session.query(CustInfo, User) \
        .join(subquery, CustInfo.cust_id == subquery.c.cust_id) \
        .filter(CustInfo.base_dt == subquery.c.max_dt) \
        .join(User, CustInfo.cust_id == User.id) \
        .order_by(CustInfo.cust_id.asc()) \
        .paginate(page=page, per_page=per_page, error_out=False)
        
    return render_template('loan/cust_list.html', 
                           pagination=pagination,
                           endpoint='loan.cust_list',
                           filtered_args=request.args.to_dict(flat=True))

@loan.route('/customer/<int:user_id>/detail', methods=['GET'])
@login_required
def cust_detail(user_id):
    check_expert_or_admin()
    
    # 최신 고객 정보 하나만 가져오기
    latest_cust_info = CustInfo.query.filter_by(cust_id=user_id).order_by(CustInfo.base_dt.desc()).first_or_404()
    
    # 해당 고객의 모든 가족 정보 목록 (FamilyInfo는 base_dt 기준으로 최신 정보가 아닐 수 있으므로 전체 조회)
    family_members = FamilyInfo.query.filter_by(cust_id=user_id).order_by(FamilyInfo.base_dt.desc(), FamilyInfo.family_cust_id.asc()).all()
    
    return render_template('loan/cust_detail.html', 
                           cust_info=latest_cust_info, 
                           family_members=family_members)

# --- 1-2. 가족 정보 관리 (FamilyInfo CRUD - CustDetail 페이지 내에서 관리) ---

@loan.route('/customer/<int:user_id>/family/add', methods=['GET', 'POST'])
@login_required
def add_family_member(user_id):
    check_expert_or_admin()
    
    form = FamilyInfoForm()
    form.cust_id.data = user_id # Hidden field 설정
    
    if form.validate_on_submit():
        new_family = FamilyInfo(
            base_dt=form.base_dt.data,
            cust_id=user_id,
            family_cust_id=form.family_cust_id.data,
            living_together=form.living_together.data
        )
        try:
            db.session.add(new_family)
            db.session.commit()
            flash('새 가족 구성원 정보가 추가되었습니다.', 'success')
            return redirect(url_for('loan.cust_detail', user_id=user_id))
        except IntegrityError:
            db.session.rollback()
            flash('해당 기준일과 가족 ID로 이미 등록된 정보입니다.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'오류 발생: {e}', 'danger')

    return render_template('loan/family_form.html', form=form, title='가족 구성원 추가', user_id=user_id)

# --- 2. 대출 신청 관리 (Expert/Admin) ---

@loan.route('/applications')
@login_required
def loan_list():
    check_expert_or_admin()
    
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 모든 대출 신청 정보와 신청인(User) 정보를 조인하여 페이징
    pagination = db.session.query(LoanApplicantInfo, User) \
        .join(User, LoanApplicantInfo.cust_id == User.id) \
        .order_by(LoanApplicantInfo.applicant_date.desc(), LoanApplicantInfo.applicant_id.desc()) \
        .paginate(page=page, per_page=per_page, error_out=False)
        
    return render_template('loan/loan_list.html', 
                           pagination=pagination,
                           endpoint='loan.loan_list',
                           filtered_args=request.args.to_dict(flat=True))

@loan.route('/application/view/<string:applicant_id>', methods=['GET', 'POST'])
@login_required
def loan_detail(applicant_id):
    check_expert_or_admin()
    
    loan = LoanApplicantInfo.query.get_or_404(applicant_id)
    form = LoanApplicantInfoForm(obj=loan)
    
    # 연체 계좌 ID 선택지 채우기 (연체 정보가 있는 계좌만)
    form.loan_account_id.choices = [('', '--- 선택 안 함 ---')] + \
        [(a.loan_account_id, a.loan_account_id) for a in LoanDefaultAccount.query.all()]
        
    if form.validate_on_submit():
        # 승인 관리 로직
        loan.loan_account_id = form.loan_account_id.data if form.loan_account_id.data else None
        
        # 나머지 필드 업데이트
        loan.applicant_date = form.applicant_date.data
        loan.applicant_time = form.applicant_time.data
        loan.applicant_income = form.applicant_income.data
        loan.coapplicant_income = form.coapplicant_income.data
        loan.credit_history = form.credit_history.data
        loan.property_area = form.property_area.data
        loan.loan_amount = form.loan_amount.data
        loan.loan_amount_term = form.loan_amount_term.data
        
        try:
            db.session.commit()
            flash(f'대출 신청 ID {applicant_id} 정보 및 승인 상태가 업데이트되었습니다.', 'success')
            return redirect(url_for('loan.loan_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'업데이트 오류: {e}', 'danger')

    return render_template('loan/loan_detail.html', loan=loan, form=form, user=loan.applicant_user)

# --- 3. 연체 계좌 CRUD (LoanDefaultAccount CRUD) ---

@loan.route('/default_accounts')
@login_required
def default_account_list():
    check_expert_or_admin()
    
    page = request.args.get('page', 1, type=int)
    per_page = 20
    pagination = LoanDefaultAccount.query.order_by(LoanDefaultAccount.registration_date.desc()).paginate(page=page, per_page=per_page, error_out=False)
    
    return render_template('loan/default_account_list.html', 
                           pagination=pagination,
                           endpoint='loan.default_account_list',
                           filtered_args=request.args.to_dict(flat=True))

@loan.route('/default_account/add', methods=['GET', 'POST'])
@loan.route('/default_account/edit/<string:loan_account_id>', methods=['GET', 'POST'])
@login_required
def default_account_form(loan_account_id=None):
    check_expert_or_admin()
    
    if loan_account_id:
        account = LoanDefaultAccount.query.get_or_404(loan_account_id)
        form = LoanDefaultAccountForm(obj=account)
        title = '연체 계좌 수정'
    else:
        account = None
        form = LoanDefaultAccountForm()
        title = '새 연체 계좌 등록'
    
    if form.validate_on_submit():
        if account:
            # 수정
            form.populate_obj(account)
        else:
            # 등록
            account = LoanDefaultAccount()
            form.populate_obj(account)
            db.session.add(account)
            
        try:
            db.session.commit()
            flash(f'연체 계좌 ID {account.loan_account_id} 정보가 저장되었습니다.', 'success')
            return redirect(url_for('loan.default_account_list'))
        except IntegrityError:
            db.session.rollback()
            flash('해당 계좌 ID는 이미 존재합니다.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'저장 오류: {e}', 'danger')
    
    return render_template('loan/default_account_form.html', form=form, title=title)

@loan.route('/default_account/delete/<string:loan_account_id>', methods=['POST'])
@login_required
def delete_default_account(loan_account_id):
    check_expert_or_admin()
    
    account = LoanDefaultAccount.query.get_or_404(loan_account_id)
    
    try:
        db.session.delete(account)
        db.session.commit()
        flash(f'연체 계좌 ID {loan_account_id}가 삭제되었습니다.', 'success')
    except OperationalError:
        db.session.rollback()
        flash('이 계좌를 참조하는 대출 신청 정보가 있어 삭제할 수 없습니다.', 'danger')
    
    return redirect(url_for('loan.default_account_list'))


# --- 4. 학습 데이터 CRUD (Expert/Admin) ---
# feature_target_list는 기존 코드와 동일하므로 생략

@loan.route('/features_target', methods=['GET'])
@login_required
def feature_target_list():
    check_expert_or_admin()
    
    form = FeatureTargetQueryForm(request.args)
    page = request.args.get('page', 1, type=int)
    per_page = 50
    
    query = IneligibleLoanModelFeaturesTarget.query
    
    # 필터링 로직
    if form.base_ym.data:
        query = query.filter(IneligibleLoanModelFeaturesTarget.base_ym == form.base_ym.data)
    if form.loan_status.data:
        query = query.filter(IneligibleLoanModelFeaturesTarget.loan_status == form.loan_status.data)
        
    pagination = query.order_by(IneligibleLoanModelFeaturesTarget.base_ym.desc(), 
                                IneligibleLoanModelFeaturesTarget.applicant_id.asc()) \
                      .paginate(page=page, per_page=per_page, error_out=False)

    # 템플릿에 전달할 인자 준비
    filtered_args = request.args.to_dict(flat=True)
    if 'page' in filtered_args:
        del filtered_args['page'] # 페이징 매크로가 page를 재설정하므로 제거

    return render_template('loan/feature_target_list.html', 
                           pagination=pagination,
                           form=form,
                           endpoint='loan.feature_target_list',
                           filtered_args=filtered_args)

# -----------------------------------------------------
# B. 일반 사용자 (USER) 기능
# -----------------------------------------------------

@loan.route('/my_applications')
@login_required
def my_loan_list():
    if is_expert() or is_admin():
        return redirect(url_for('loan.expert_dashboard'))
        
    page = request.args.get('page', 1, type=int)
    per_page = 10
    
    # 현재 사용자의 대출 신청만 조회
    pagination = LoanApplicantInfo.query.filter_by(cust_id=current_user.id) \
        .order_by(LoanApplicantInfo.applicant_date.desc()) \
        .paginate(page=page, per_page=per_page, error_out=False)
        
    return render_template('loan/my_loan_list.html', 
                           pagination=pagination,
                           endpoint='loan.my_loan_list',
                           filtered_args=request.args.to_dict(flat=True))

@loan.route('/apply_loan', methods=['GET', 'POST'])
@login_required
def apply_loan():
    if is_expert() or is_admin():
        abort(403) # Expert는 신청 불가
        
    form = LoanApplicantInfoForm()
    
    # 폼 초기값 설정
    form.cust_id.data = current_user.id
    # 연체 계좌 ID는 일반 사용자가 선택할 필요 없음 (Hidden 처리되어야 함)
    form.loan_account_id.choices = [('', '--- 선택 안 함 ---')]
    
    if form.validate_on_submit():
        # 신청 ID는 YYYYMMDD + Sequence로 생성하는 로직이 필요하지만, 여기서는 임시로 생성
        # 실제 환경에서는 DB Trigger 또는 Sequence를 사용해야 함
        applicant_id_prefix = datetime.now().strftime('%Y%m%d')
        last_loan = LoanApplicantInfo.query.order_by(LoanApplicantInfo.applicant_id.desc()).first()
        if last_loan:
             # 임시 시퀀스 생성 (보안에 취약하므로 실제 환경에서는 사용 금지)
            try:
                last_seq = int(last_loan.applicant_id[-4:])
            except ValueError:
                 last_seq = 0
            new_seq = last_seq + 1
        else:
            new_seq = 1
            
        new_applicant_id = f"{applicant_id_prefix}{new_seq:04d}"

        new_loan = LoanApplicantInfo(
            applicant_id=new_applicant_id,
            applicant_date=form.applicant_date.data,
            applicant_time=form.applicant_time.data,
            cust_id=current_user.id,
            applicant_income=form.applicant_income.data,
            coapplicant_income=form.coapplicant_income.data,
            credit_history=form.credit_history.data,
            property_area=form.property_area.data,
            loan_amount=form.loan_amount.data,
            loan_amount_term=form.loan_amount_term.data,
            # 승인 계좌 ID는 신청 시에는 무조건 NULL
            loan_account_id=None 
        )
        
        try:
            db.session.add(new_loan)
            db.session.commit()
            flash(f'대출 신청 ID {new_applicant_id}가 성공적으로 접수되었습니다.', 'success')
            return redirect(url_for('loan.my_loan_list'))
        except Exception as e:
            db.session.rollback()
            flash(f'대출 신청 실패: {e}', 'danger')
            
    # 신청일 기본값 설정 (오늘 날짜)
    if request.method == 'GET' and not form.applicant_date.data:
        form.applicant_date.data = datetime.now().date()

    return render_template('loan/loan_applicant_form.html', form=form, title='대출 신청하기')