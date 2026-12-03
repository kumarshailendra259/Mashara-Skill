"""The supported portal reports, the ERP fields each one feeds and the order they load in.

Column titles published by SIDH / Sankalp / JSDMS are not available to us, so every
report here is marked `verified=False` ("Verification Required"): the aliases are
starting points for the mapping engine, never a fixed structure. A report format only
becomes verified once an administrator confirms its mapping once and it is saved as a
mapping rule. Nothing is ever imported from a guessed column.
"""

# masters a field can point at (resolved against live ERP masters, inside the user's scope)
MASTERS = ("company", "center", "project", "partner", "work_order", "job_role", "batch",
           "candidate", "fy", "state", "district")

MODULES = {
    "work_order": "Work Order Management",
    "target": "Target Allocation",
    "wo_target": "Target Allocation",
    "batch": "Batch Management",
    "candidate": "Candidate Management",
    "attendance": "Candidate Attendance",
    "assessment": "Assessment & Results",
    "certification": "Certification",
    "placement": "Placement & Retention",
    "milestone": "Income & Milestone Billing",
    "payment": "Payment Received & Outstanding",
    "bank_guarantee": "Bank Guarantee Management",
}

# Entities that only ever produce a reconciliation (never a direct financial posting).
FINANCIAL_ENTITIES = {"milestone", "payment"}


def F(key, label, typ="text", required=False, aliases=(), master=None, enum=(),
      example="", note=""):
    return {"key": key, "label": label, "type": typ, "required": required,
            "aliases": list(aliases), "master": master, "enum": list(enum),
            "example": example, "note": note}


# ----------------------------------------------------------------- shared field blocks
_EXT_BATCH = F("ext_batch_id", "Portal Batch ID", required=True, example="JH/2026/BT/00123",
               aliases=["batch id", "batch code", "batch no", "batch number", "sdms batch id",
                        "batch uid", "sip batch id", "smart batch id", "training batch id",
                        "batch reference", "batch"],
               note="The batch identifier exactly as it appears on the portal.")
_EXT_CAND = F("ext_candidate_id", "Portal Candidate ID", required=True, example="SIDH-TR-889211",
              aliases=["candidate id", "trainee id", "student id", "learner id", "beneficiary id",
                       "candidate code", "registration no", "registration number", "enrollment no",
                       "enrolment no", "enrollment id", "sdms candidate id", "reg no", "sip id"],
              note="The candidate identifier exactly as it appears on the portal.")
_CAND_NAME = F("candidate_name", "Candidate Name", aliases=[
    "candidate name", "trainee name", "student name", "learner name", "beneficiary name",
    "name of candidate", "name of the candidate", "full name", "name"], example="Rekha Devi")
_CENTER = F("center_code", "Center ID", master="center", aliases=[
    "center id", "centre id", "training centre id", "training center id", "tc id", "tc code",
    "center code", "centre code", "training centre code", "center name", "centre name",
    "training centre name", "training center name", "tc name"], example="CEN-00042",
    note="Matched to a Mashara training center you are mapped to. Unmatched values go to Pending Mapping.")
_JOB_ROLE = F("job_role", "Job Role", master="job_role", aliases=[
    "job role", "job role name", "qp code", "qp", "qualification pack", "qualification pack code",
    "qp nos code", "course", "course name", "trade", "sector job role"], example="Assistant Electrician")
_QP = F("qp_code", "QP Code", aliases=["qp code", "qp", "qpcode", "qp id", "nos code",
                                       "qualification pack code", "job role code"], example="ELE/Q0101")
_WORK_ORDER = F("work_order_no", "Work Order Number", master="work_order", required=True, aliases=[
    "work order number", "work order no", "wo number", "wo no", "sanction order number",
    "sanction order no", "sanction letter no", "award letter no", "work order"], example="JSDMS/WO/2026/118")
_REMARKS = F("remarks", "Remarks", aliases=["remarks", "remark", "comments", "note", "notes"])

ATT_STATUS = ["Present", "Absent", "Holiday"]
ASSESS_STATUS = ["present", "absent", "passed", "failed"]
PLACE_STATUS = ["placed", "not_placed", "self_employed", "higher_education", "dropped"]


REPORTS = [
    # ------------------------------------------------------------------ JSDMS (dependency roots)
    {
        "key": "jsdms_work_order", "portal": "jsdms", "file": "Work_Order.xlsx",
        "label": "Work Order", "entity": "work_order", "dep_order": 10,
        "hints": ["work_order", "work order", "workorder", "sanction_order", "sanction order", "wo_report"],
        "identity": ["work_order_no"],
        "fields": [
            dict(_WORK_ORDER, master=None, required=True,
                 note="Creates or updates the Work Order with this number."),
            F("loi_number", "Letter of Intent No.", aliases=["loi number", "loi no", "letter of intent",
                                                             "letter of intent no", "loi"]),
            F("project_code", "Project ID", master="project", required=True,
              aliases=["project id", "project", "project name", "scheme", "scheme name", "programme",
                       "program", "project code"], example="PRJ-0007"),
            dict(_CENTER, required=True),
            F("company_code", "Company ID", master="company", aliases=[
                "company id", "company", "company name", "organisation", "organization",
                "training provider", "training service provider", "tsp"]),
            F("fy", "Financial Year", master="fy", required=True, aliases=[
                "financial year", "fy", "f y", "fin year", "year"], example="2026-27"),
            F("issue_date", "Issue Date", "date", aliases=["issue date", "date of issue", "wo date",
                                                           "work order date", "sanction date", "award date"]),
            F("expiry_date", "Expiry Date", "date", aliases=["expiry date", "valid till", "validity",
                                                             "completion date", "end date"]),
            F("scheme", "Scheme", aliases=["scheme", "scheme name", "sub scheme"]),
            F("nature_of_training", "Nature of Training", aliases=["nature of training", "training type",
                                                                   "type of training", "mode"],
              enum=["STT", "RPL", "Fee Based", "Apprenticeship"]),
            F("district_block", "District / Block", master="district",
              aliases=["district", "district block", "block", "district name"]),
            F("work_order_value", "Work Order Value", "decimal", aliases=[
                "work order value", "wo value", "sanctioned amount", "sanction amount", "total value",
                "project cost", "total cost"]),
            F("pbg_percent", "PBG %", "decimal", aliases=["pbg", "pbg percent", "pbg %",
                                                          "performance bank guarantee percent", "bg percent"]),
            F("total_beneficiaries", "Sanctioned Beneficiaries", "int", aliases=[
                "sanctioned beneficiaries", "target", "total target", "no of candidates",
                "sanctioned strength", "beneficiaries"]),
            F("status", "Status", aliases=["status", "wo status", "current status"],
              enum=["active", "completed", "cancelled"]),
            _REMARKS,
        ],
    },
    {
        "key": "jsdms_wo_job_role", "portal": "jsdms", "file": "Work_Order_Job_Roles.xlsx",
        "label": "Work Order Job Roles & Targets", "entity": "wo_target", "dep_order": 20,
        "hints": ["job_role_target", "job role target", "job roles", "course wise target",
                  "trade wise target", "target breakup", "work order job role", "annexure",
                  "course details", "job role wise"],
        "identity": ["work_order_no", "job_role"],
        "fields": [
            dict(_WORK_ORDER, required=True,
                 note="The Work Order this job role belongs to. The centre, project and year are "
                      "taken from that Work Order — you do not fill them again here."),
            F("sector", "Sector", aliases=["sector", "sector name"], example="Apparel"),
            F("sub_sector", "Sub Sector", aliases=["sub sector", "subsector", "sub-sector"],
              example="Apparel"),
            F("job_role", "Job Role / Course", required=True, aliases=[
                "course", "course name", "job role", "job role name", "trade", "qualification pack",
                "sector job role"], example="Self Employed Tailor",
              note="Written exactly as the Work Order prints it. Use the same wording as the Job "
                   "Role master where one exists, so batches and targets line up."),
            dict(_QP, example="AMH/Q1947 v4.0"),
            F("category", "Category", aliases=["category", "course category", "cost category"],
              example="Category-I"),
            F("nsqf_level", "NSQF Level", aliases=["nsqf level", "nsqf", "level"], example="2.5"),
            F("course_hours", "Course Hours", "int", aliases=[
                "course hours", "training hours", "total hours", "duration hours", "hours"],
              example="300"),
            F("cost_per_hour", "Cost per Hour", "decimal", aliases=[
                "cost per hour", "cost hour", "cost/hour", "rate per hour", "per hour cost",
                "cost per hour a"], example="49"),
            F("boarding_cost_per_day", "Boarding Cost per Day", "decimal", aliases=[
                "boarding cost per day", "boarding cost day", "boarding cost/day", "boarding per day",
                "fooding cost per day", "residential cost per day", "boarding cost/day b"]),
            F("target_count", "Training Target (Beneficiaries)", "int", required=True, aliases=[
                "training target", "target", "target count", "beneficiaries", "no of beneficiaries",
                "number of beneficiaries", "sanctioned target", "no of candidates", "seats",
                "training target d"], example="150",
              note="How many beneficiaries this Work Order sanctions for this job role."),
            F("total_boarding_cost", "Total Boarding Cost", "decimal", aliases=[
                "total boarding cost", "boarding cost", "total boarding", "total boarding cost e"]),
            F("total_classroom_fee", "Total Classroom Fee", "decimal", aliases=[
                "total classroom fee", "classroom fee", "training fee", "total training fee",
                "total classroom fee f"]),
            F("total_fee", "Total Fee", "decimal", aliases=[
                "total fee", "total cost", "total amount", "grand total", "total fee g"],
              example="2205000"),
            _REMARKS,
        ],
    },
    {
        "key": "jsdms_batch", "portal": "jsdms", "file": "Batch_Details.xlsx",
        "label": "Batch Details", "entity": "batch", "dep_order": 30,
        "hints": ["batch_details", "batch details", "batchdetail", "jsdms_batch"],
        "identity": ["ext_batch_id"],
        "fields": [
            _EXT_BATCH,
            F("batch_name", "Batch Name", aliases=["batch name", "batch title", "name of batch"]),
            dict(_WORK_ORDER, required=False),
            F("project_code", "Project ID", master="project", aliases=[
                "project id", "project", "project name", "scheme", "scheme name"]),
            _CENTER, _JOB_ROLE, _QP,
            F("start_date", "Start Date", "date", required=True, aliases=[
                "batch start date", "start date", "training start date", "batch start", "from date"]),
            F("end_date", "End Date", "date", aliases=[
                "batch end date", "end date", "training end date", "batch end", "to date"]),
            F("batch_size", "Batch Size", "int", aliases=[
                "batch size", "size", "capacity", "batch capacity", "sanctioned strength", "intake",
                "approved strength", "target"]),
            F("enrolled_count", "Enrolled Count", "int", aliases=[
                "enrolled", "enrolled candidates", "total enrolled", "candidates enrolled",
                "no of candidates", "number of candidates", "total candidates", "trainee count"]),
            F("training_type", "Training Type", aliases=["training type", "nature of training", "mode"],
              enum=["STT", "RPL"]),
            F("batch_status", "Batch Status", aliases=["batch status", "status", "current status",
                                                       "batch stage", "stage"]),
            F("state", "State", master="state", aliases=["state", "state name"]),
            F("district", "District", master="district", aliases=["district", "district name"]),
            F("uniform_cost", "Uniform Cost per Candidate", "decimal",
              aliases=["uniform cost", "uniform rate", "uniform amount", "uniform per candidate"]),
            _REMARKS,
        ],
    },
    {
        "key": "jsdms_candidate", "portal": "jsdms", "file": "Candidate_Details.xlsx",
        "label": "Candidate Details", "entity": "candidate", "dep_order": 40,
        "hints": ["candidate_details", "candidate details", "trainee_details", "jsdms_candidate"],
        "identity": ["ext_candidate_id"],
        "fields": [
            _EXT_CAND, _EXT_BATCH, dict(_CAND_NAME, required=True),
            F("gender", "Gender", aliases=["gender", "sex"], enum=["Male", "Female", "Other"]),
            F("dob", "Date of Birth", "date", aliases=["dob", "date of birth", "birth date"]),
            F("mobile", "Mobile", "mobile", aliases=["mobile", "mobile no", "mobile number", "phone",
                                                     "phone no", "contact no", "contact number"]),
            F("email", "Email", "email", aliases=["email", "email id", "e mail", "email address"]),
            F("father_name", "Father's Name", aliases=["father name", "fathers name", "father s name",
                                                       "guardian name", "father husband name"]),
            F("address", "Address", aliases=["address", "full address", "residential address", "village"]),
            F("category", "Category", aliases=["category", "social category", "caste category"]),
            F("enrollment_date", "Enrollment Date", "date", aliases=[
                "enrollment date", "enrolment date", "date of enrollment", "enrolled on",
                "registration date", "admission date"]),
            F("enrollment_status", "Enrollment Status", aliases=[
                "enrollment status", "enrolment status", "candidate status", "trainee status", "status"]),
            _JOB_ROLE, _QP, _REMARKS,
        ],
    },
    {
        "key": "jsdms_milestone", "portal": "jsdms", "file": "Milestone_Report.xlsx",
        "label": "Milestone Report", "entity": "milestone", "dep_order": 100,
        "hints": ["milestone", "milestone_report", "milestone report", "installment", "instalment"],
        "identity": ["ext_batch_id", "milestone"],
        "fields": [
            _EXT_BATCH, dict(_WORK_ORDER, required=False),
            F("milestone", "Milestone", required=True, aliases=[
                "milestone", "milestone no", "installment", "instalment", "installment no", "tranche",
                "milestone name", "claim stage"], enum=["1st", "2nd", "3rd", "supplementary"],
              example="1st"),
            F("candidate_count", "Candidate Count", "int", aliases=[
                "candidate count", "no of candidates", "number of candidates", "beneficiaries",
                "trainees", "eligible candidates"]),
            F("claimed_amount", "Claimed Amount", "decimal", aliases=[
                "claimed amount", "claim amount", "amount claimed", "bill amount", "invoice amount",
                "gross amount"]),
            F("approved_amount", "Approved Amount", "decimal", aliases=[
                "approved amount", "sanctioned amount", "amount approved", "verified amount",
                "recommended amount"]),
            F("milestone_date", "Milestone Date", "date", aliases=[
                "milestone date", "claim date", "bill date", "submission date", "date"]),
            F("status", "Status", aliases=["status", "claim status", "milestone status"]),
            F("invoice_number", "Invoice Number", aliases=["invoice number", "invoice no", "bill no",
                                                           "bill number", "claim no"]),
            _REMARKS,
        ],
    },
    {
        "key": "jsdms_payment", "portal": "jsdms", "file": "Payment_Report.xlsx",
        "label": "Payment Report", "entity": "payment", "dep_order": 110,
        "hints": ["payment", "payment_report", "payment report", "disbursement", "utr", "receipt"],
        "identity": ["payment_reference"],
        "fields": [
            F("payment_reference", "Payment Reference / UTR", required=True, aliases=[
                "utr", "utr no", "utr number", "payment reference", "reference no", "transaction id",
                "transaction no", "cheque no", "voucher no", "payment id"], example="UTR0098123456"),
            dict(_WORK_ORDER, required=False),
            dict(_EXT_BATCH, required=False),
            F("payment_date", "Payment Date", "date", required=True, aliases=[
                "payment date", "date of payment", "disbursement date", "credit date", "value date",
                "transaction date", "date"]),
            F("amount_received", "Payment Received", "decimal", required=True, aliases=[
                "amount disbursed", "amount received", "payment received", "net paid", "paid amount",
                "disbursed amount", "credit amount", "amount"]),
            F("tds_deducted", "TDS Deducted", "decimal", aliases=[
                "tds", "tds deducted", "tds amount", "income tax deducted", "tax deducted"]),
            F("other_deduction", "Other Deduction", "decimal", aliases=[
                "deduction", "other deduction", "recovery", "penalty", "less amount"]),
            F("gross_amount", "Gross Amount", "decimal", aliases=[
                "gross amount", "bill amount", "claim amount", "total amount"]),
            F("milestone", "Milestone", aliases=["milestone", "installment", "instalment", "tranche"],
              enum=["1st", "2nd", "3rd", "supplementary"]),
            F("invoice_number", "Invoice Number", aliases=["invoice number", "invoice no", "bill no",
                                                           "bill number", "claim no"]),
            F("bank_name", "Bank", aliases=["bank", "bank name", "paying bank", "credited to"]),
            _REMARKS,
        ],
    },
    {
        "key": "jsdms_bg", "portal": "jsdms", "file": "BG_Report.xlsx",
        "label": "Bank Guarantee Report", "entity": "bank_guarantee", "dep_order": 120,
        "hints": ["bg_report", "bg report", "bank_guarantee", "bank guarantee", "pbg"],
        "identity": ["bg_number"],
        "fields": [
            F("bg_number", "Bank Guarantee Number", required=True, aliases=[
                "bg number", "bg no", "bank guarantee number", "bank guarantee no", "guarantee no",
                "pbg no", "pbg number"], example="BG/2026/00451"),
            _WORK_ORDER,
            F("issued_by", "Issued By", required=True, aliases=[
                "issued by", "issuing bank", "bank", "bank name", "issuer"]),
            F("amount", "BG Amount", "decimal", required=True, aliases=[
                "bg amount", "amount", "guarantee amount", "pbg amount", "value"]),
            F("date_of_issuance", "Date of Issuance", "date", required=True, aliases=[
                "date of issuance", "issue date", "issued on", "bg date", "date of issue"]),
            F("valid_till", "Valid Till", "date", required=True, aliases=[
                "valid till", "validity", "valid upto", "expiry date", "bg expiry"]),
            F("bg_claim_expiry_date", "BG Claim Expiry Date", "date", required=True, aliases=[
                "claim expiry", "bg claim expiry date", "claim period", "claim expiry date"]),
            F("applicant", "Applicant", aliases=["applicant", "on behalf of", "applicant name"]),
            F("in_favour_of", "In Favour Of", aliases=["in favour of", "in favor of", "beneficiary",
                                                       "favouring"]),
            F("location", "Location", aliases=["location", "branch", "place"]),
            _REMARKS,
        ],
    },
    # ------------------------------------------------------------------ SIDH
    {
        "key": "sidh_batch", "portal": "sidh", "file": "Batch_Report.xlsx",
        "label": "Batch Report", "entity": "batch", "dep_order": 30,
        "hints": ["batch_report", "batch report", "sidh_batch", "batchreport"],
        "identity": ["ext_batch_id"],
        "fields": [
            _EXT_BATCH,
            F("batch_name", "Batch Name", aliases=["batch name", "batch title", "name of batch"]),
            F("project_code", "Project ID", master="project", aliases=[
                "project id", "project", "project name", "scheme", "scheme name", "programme"]),
            _CENTER, _JOB_ROLE, _QP,
            F("start_date", "Start Date", "date", required=True, aliases=[
                "batch start date", "start date", "training start date", "batch start"]),
            F("end_date", "End Date", "date", aliases=["batch end date", "end date",
                                                       "training end date", "batch end"]),
            F("batch_size", "Batch Size", "int", aliases=[
                "batch size", "size", "capacity", "batch capacity", "sanctioned strength", "intake"]),
            F("enrolled_count", "Enrolled Count", "int", aliases=[
                "enrolled", "total enrolled", "candidates enrolled", "no of candidates",
                "total candidates"]),
            F("tp_name", "Training Partner", master="partner", aliases=[
                "training partner", "training partner name", "tp name", "partner name", "tp id"]),
            F("batch_status", "Batch Status", aliases=["batch status", "status", "batch stage", "stage"]),
            F("state", "State", master="state", aliases=["state", "state name"]),
            F("district", "District", master="district", aliases=["district", "district name"]),
            F("training_type", "Training Type", aliases=["training type", "scheme type", "mode"],
              enum=["STT", "RPL"]),
            _REMARKS,
        ],
    },
    {
        "key": "sidh_candidate", "portal": "sidh", "file": "Candidate_Report.xlsx",
        "label": "Candidate Report", "entity": "candidate", "dep_order": 40,
        "hints": ["candidate_report", "candidate report", "trainee_report", "sidh_candidate"],
        "identity": ["ext_candidate_id"],
        "fields": [
            _EXT_CAND, _EXT_BATCH, dict(_CAND_NAME, required=True),
            F("gender", "Gender", aliases=["gender", "sex"], enum=["Male", "Female", "Other"]),
            F("dob", "Date of Birth", "date", aliases=["dob", "date of birth", "birth date"]),
            F("mobile", "Mobile", "mobile", aliases=["mobile", "mobile no", "mobile number", "phone",
                                                     "contact no", "contact number"]),
            F("email", "Email", "email", aliases=["email", "email id", "e mail"]),
            F("father_name", "Father's Name", aliases=["father name", "fathers name", "guardian name"]),
            F("address", "Address", aliases=["address", "full address", "village", "residential address"]),
            F("category", "Category", aliases=["category", "social category", "caste category"]),
            F("enrollment_date", "Enrollment Date", "date", aliases=[
                "enrollment date", "enrolment date", "date of enrollment", "registration date"]),
            F("enrollment_status", "Enrollment Status", aliases=[
                "enrollment status", "candidate status", "trainee status", "status"]),
            _JOB_ROLE, _QP, _REMARKS,
        ],
    },
    {
        "key": "sidh_assessment", "portal": "sidh", "file": "Assessment_Report.xlsx",
        "label": "Assessment Report", "entity": "assessment", "dep_order": 70,
        "hints": ["assessment", "assessment_report", "assessment report", "result_report", "result"],
        "identity": ["ext_candidate_id"],
        "fields": [
            _EXT_CAND, dict(_EXT_BATCH, required=False), _CAND_NAME,
            F("assessment_status", "Assessment Result", required=True, aliases=[
                "result", "assessment result", "assessment status", "status", "pass fail",
                "final result", "outcome"], enum=ASSESS_STATUS,
              note="Pass / Fail / Absent as printed on the portal; mapped to Passed, Failed or Absent."),
            F("assessment_date", "Assessment Date", "date", aliases=[
                "assessment date", "date of assessment", "exam date", "assessed on", "date"]),
            F("marks", "Marks", "decimal", aliases=["marks", "score", "total marks", "marks obtained",
                                                    "percentage", "total score"]),
            F("assessment_agency", "Assessment Agency", aliases=[
                "assessment agency", "agency", "assessment body", "aa name", "awarding body"]),
            F("assessor_name", "Assessor", aliases=["assessor", "assessor name", "assessor id"]),
            _REMARKS,
        ],
    },
    {
        "key": "sidh_certification", "portal": "sidh", "file": "Certification_Report.xlsx",
        "label": "Certification Report", "entity": "certification", "dep_order": 80,
        "hints": ["certification", "certificate", "certification_report", "certificate_report"],
        "identity": ["ext_candidate_id"],
        "fields": [
            _EXT_CAND, dict(_EXT_BATCH, required=False), _CAND_NAME,
            F("certificate_number", "Certificate Number", required=True, aliases=[
                "certificate number", "certificate no", "cert no", "certificate id",
                "certification number"], example="SIDH/CERT/2026/00912"),
            F("certificate_date", "Certificate Date", "date", aliases=[
                "certificate date", "issue date", "date of issue", "certified on", "issued on"]),
            F("certification_status", "Certification Status", aliases=[
                "certification status", "status", "certified"]),
            F("grade", "Grade", aliases=["grade", "division", "class"]),
            _REMARKS,
        ],
    },
    {
        "key": "sidh_placement", "portal": "sidh", "file": "Placement_Report.xlsx",
        "label": "Placement Report", "entity": "placement", "dep_order": 90,
        "hints": ["placement", "placement_report", "placement report", "employment"],
        "identity": ["ext_candidate_id"],
        "fields": [
            _EXT_CAND, dict(_EXT_BATCH, required=False), _CAND_NAME,
            F("placement_status", "Placement Status", required=True, aliases=[
                "placement status", "status", "placed", "employment status", "outcome"],
              enum=PLACE_STATUS),
            F("employer_name", "Employer", aliases=["employer", "employer name", "company",
                                                    "company name", "organisation", "organization"]),
            F("designation", "Designation", aliases=["designation", "job title", "role", "post"]),
            F("monthly_salary", "Monthly Salary", "decimal", aliases=[
                "salary", "monthly salary", "ctc", "wage", "monthly wage", "gross salary"]),
            F("placement_date", "Placement Date", "date", aliases=[
                "placement date", "date of placement", "joining date", "date of joining", "placed on"]),
            F("placement_type", "Placement Type", aliases=["placement type", "type of placement",
                                                           "employment type"]),
            F("placement_state", "Placement State", master="state", aliases=["placement state",
                                                                             "work state", "state"]),
            F("retention_month_1", "Retention Month 1", aliases=["retention month 1", "month 1",
                                                                 "retention 1", "1st month"]),
            F("retention_month_2", "Retention Month 2", aliases=["retention month 2", "month 2",
                                                                 "retention 2", "2nd month"]),
            F("retention_month_3", "Retention Month 3", aliases=["retention month 3", "month 3",
                                                                 "retention 3", "3rd month"]),
            _REMARKS,
        ],
    },
    # ------------------------------------------------------------------ Sankalp
    {
        "key": "sankalp_target", "portal": "sankalp", "file": "Target_Report.xlsx",
        "label": "Target Report", "entity": "target", "dep_order": 20,
        "hints": ["target", "target_report", "target report", "allocation", "sanction_target"],
        "identity": ["project_code", "center_code", "target_year", "job_role"],
        "fields": [
            F("project_code", "Project ID", master="project", required=True, aliases=[
                "project id", "project", "project name", "scheme", "scheme name", "programme"]),
            dict(_CENTER, required=True),
            F("company_code", "Company ID", master="company", aliases=[
                "company id", "company", "company name", "organisation", "training provider"]),
            F("target_year", "Target Year", required=True, aliases=[
                "target year", "year", "financial year", "fy", "sanction year"], example="2026-27"),
            F("fy", "Financial Year", master="fy", aliases=["financial year", "fy", "fin year"]),
            F("training_type", "Training Type", aliases=["training type", "type", "mode"],
              enum=["STT", "RPL"]),
            dict(_JOB_ROLE, required=True),
            F("target_count", "Target Count", "int", required=True, aliases=[
                "target", "target count", "allocated target", "sanctioned target", "no of candidates",
                "number of candidates", "allocation", "seats"]),
            F("state", "State", master="state", aliases=["state", "state name"]),
            F("territory", "District / Territory", master="district", aliases=[
                "district", "territory", "district name", "block"]),
            _REMARKS,
        ],
    },
    {
        "key": "sankalp_training", "portal": "sankalp", "file": "Training_Report.xlsx",
        "label": "Training Report", "entity": "batch", "dep_order": 35,
        "hints": ["training_report", "training report", "training", "sankalp_training"],
        "identity": ["ext_batch_id"],
        "fields": [
            _EXT_BATCH,
            F("batch_name", "Batch Name", aliases=["batch name", "batch title", "training name"]),
            F("project_code", "Project ID", master="project", aliases=[
                "project id", "project", "project name", "scheme"]),
            _CENTER, _JOB_ROLE, _QP,
            F("start_date", "Start Date", "date", required=True, aliases=[
                "training start date", "start date", "batch start date", "from date"]),
            F("end_date", "End Date", "date", aliases=["training end date", "end date",
                                                       "batch end date", "to date"]),
            F("batch_size", "Batch Size", "int", aliases=["batch size", "capacity", "intake",
                                                          "sanctioned strength", "target"]),
            F("enrolled_count", "Enrolled Count", "int", aliases=[
                "enrolled", "total enrolled", "candidates enrolled", "no of candidates"]),
            F("training_hours", "Training Hours", "decimal", aliases=[
                "training hours", "hours", "total hours", "duration hours", "course hours"]),
            F("batch_status", "Training Status", aliases=["training status", "batch status", "status",
                                                          "stage"]),
            F("attendance_pct", "Attendance %", "decimal", aliases=[
                "attendance percentage", "attendance %", "average attendance", "attendance percent"]),
            _REMARKS,
        ],
    },
    {
        "key": "sankalp_attendance", "portal": "sankalp", "file": "Attendance_Report.xlsx",
        "label": "Attendance Report", "entity": "attendance", "dep_order": 60,
        "hints": ["attendance", "attendance_report", "attendance report", "biometric_attendance"],
        "identity": ["ext_candidate_id", "attendance_date"],
        "fields": [
            dict(_EXT_CAND, required=True), dict(_EXT_BATCH, required=False), _CAND_NAME,
            F("attendance_date", "Attendance Date", "date", required=True, aliases=[
                "attendance date", "date", "session date", "punch date", "day"],
              note="One row per candidate per day. A report with one column per date is expanded automatically."),
            F("attendance_status", "Attendance Status", required=True, aliases=[
                "attendance status", "attendance", "present absent", "p a", "status", "mark"],
              enum=ATT_STATUS,
              note="P / Present / 1 count as Present, A / Absent / 0 as Absent, H as Holiday."),
            F("in_time", "In Time", aliases=["in time", "punch in", "check in", "intime"]),
            F("out_time", "Out Time", aliases=["out time", "punch out", "check out", "outtime"]),
            _REMARKS,
        ],
    },
    {
        "key": "sankalp_placement", "portal": "sankalp", "file": "Placement_Report.xlsx",
        "label": "Placement Report", "entity": "placement", "dep_order": 90,
        "hints": ["placement", "placement_report", "placement report", "employment"],
        "identity": ["ext_candidate_id"],
        "fields": [
            _EXT_CAND, dict(_EXT_BATCH, required=False), _CAND_NAME,
            F("placement_status", "Placement Status", required=True, aliases=[
                "placement status", "status", "placed", "employment status", "outcome"],
              enum=PLACE_STATUS),
            F("employer_name", "Employer", aliases=["employer", "employer name", "company name"]),
            F("designation", "Designation", aliases=["designation", "job title", "role"]),
            F("monthly_salary", "Monthly Salary", "decimal", aliases=["salary", "monthly salary",
                                                                      "wage", "ctc"]),
            F("placement_date", "Placement Date", "date", aliases=[
                "placement date", "joining date", "date of joining", "placed on"]),
            F("placement_type", "Placement Type", aliases=["placement type", "employment type"]),
            F("retention_month_1", "Retention Month 1", aliases=["retention month 1", "month 1"]),
            F("retention_month_2", "Retention Month 2", aliases=["retention month 2", "month 2"]),
            F("retention_month_3", "Retention Month 3", aliases=["retention month 3", "month 3"]),
            _REMARKS,
        ],
    },
]

BY_KEY = {r["key"]: r for r in REPORTS}

# A report whose template carries a second data sheet: {main report: (companion, sheet name)}.
COMPANION = {"jsdms_work_order": ("jsdms_wo_job_role", "Job Role Targets")}
COMPANION_SHEETS = {v[1]: v[0] for v in COMPANION.values()}


def for_portal(portal: str) -> list:
    return [r for r in REPORTS if r["portal"] == portal]


def fields_of(report_key: str) -> list:
    return BY_KEY[report_key]["fields"]


def field_map(report_key: str) -> dict:
    return {f["key"]: f for f in BY_KEY[report_key]["fields"]}


def required_fields(report_key: str) -> list:
    return [f["key"] for f in BY_KEY[report_key]["fields"] if f["required"]]


def masters_used(report_key: str) -> list:
    seen = []
    for f in BY_KEY[report_key]["fields"]:
        if f["master"] and f["master"] not in seen:
            seen.append(f["master"])
    return seen


def catalog_view() -> list:
    """Report catalog for the UI (no internals)."""
    return [{
        "key": r["key"], "portal": r["portal"], "file": r["file"], "label": r["label"],
        "entity": r["entity"], "module": MODULES.get(r["entity"], r["entity"]),
        "dep_order": r["dep_order"], "verified": False,
        "companion": COMPANION.get(r["key"], ("", ""))[1],
        "financial": r["entity"] in FINANCIAL_ENTITIES,
        "fields": [{"key": f["key"], "label": f["label"], "type": f["type"],
                    "required": f["required"], "master": f["master"], "enum": f["enum"],
                    "example": f["example"], "note": f["note"]} for f in r["fields"]],
    } for r in REPORTS]
