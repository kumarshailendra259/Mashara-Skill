# Builds disposable spreadsheets for Portal Import UI testing (PITEST prefix)
import openpyxl, os
os.makedirs("/tmp/pitest", exist_ok=True)

wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Sheet1"
ws.append(['Sl No', 'Trainee ID', 'Batch Code', 'Candidate Name', 'Sex', 'Date of Birth', 'Mobile Number', 'Father Name', 'Enrolment Date', 'Candidate Status'])
ws.append([1, 'PITEST-TR-0001', 'PITEST-BATCH-001', 'PITEST Ramesh Kumar', 'Male', '2001-04-12', '9000000001', 'PITEST Father One', '2026-06-01', 'Enrolled'])
ws.append([2, 'PITEST-TR-0002', 'PITEST-BATCH-001', 'PITEST Sita Devi', 'Female', '2002-08-23', '9000000002', 'PITEST Father Two', '2026-06-01', 'Enrolled'])
wb.save("/tmp/pitest/PITEST_jsdms_candidates.xlsx")

wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Data"
ws.append(['Col A', 'Col B', 'Col C', 'Zeta'])
ws.append(['PITEST-X1', 'foo', '12', 'bar'])
ws.append(['PITEST-X2', 'baz', '13', 'qux'])
wb.save("/tmp/pitest/PITEST_unknown.xlsx")

wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Payments"
ws.append(['Payment ID', 'Work Order No', 'Milestone', 'Gross Amount', 'TDS', 'Net Amount', 'Payment Date', 'UTR No'])
ws.append(['PITEST-PAY-1', 'PITEST-WO-1', 'M1', 100000, 2000, 98000, '2026-07-01', 'PITESTUTR1'])
wb.save("/tmp/pitest/PITEST_jsdms_payment.xlsx")
print("ok", os.listdir("/tmp/pitest"))
