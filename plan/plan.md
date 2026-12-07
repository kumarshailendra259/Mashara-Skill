# Mashara Documents Studio — Employer-Based Bulk PDF Generation

An Administration workspace where each employer's own blank letterhead PDFs become reusable templates: placeholders are positioned anywhere on the page, and one Excel upload produces personalised, print-ready PDFs for 50–1,000 people at a time.
One sheet can carry several employers at once, and each row is printed on that employer's approved template for the document being issued.

## Who it's for

Super Admins and authorised Company Admins who issue the same paperwork in bulk for several employers — Punit Creation, White House and any number of others — and today retype or mail-merge offer letters, appointment and joining letters, salary slips, experience and relieving letters, employment certificates and ID cards. Nobody else sees the menu, the templates or the files.

## Core features and experience

**Employer Master.** An independent list of employers, with no limit on how many. Each carries an employer ID, name, company address, logo, contact details, authorised signatory, the authorised letterhead files, its own set of document templates and an active/inactive status. It is deliberately separate from the ERP's Company Master: adding an employer here creates nothing anywhere else in the ERP, and nothing in the ERP's companies, candidates or HR data is read or changed by the Studio. Deactivating an employer keeps its history but stops new documents being issued on its name.

**Document Category Master.** Ships with Offer Letter, Salary Slip, Appointment Letter, Joining Letter, Experience Letter, Employment Certificate, Relieving Letter and Employee ID Card, and takes any number of custom categories. Categories can be created, renamed, activated and deactivated; each one says which placeholders it expects, which drives its Excel template.

**Employer-specific PDF template manager.** A template is the employer's genuine blank PDF — letterhead, borders, watermark, signature area and all — uploaded as the background, with placeholders drawn on top. The original page dimensions, background artwork and formatting are preserved exactly; the generated file is the employer's own stationery with real selectable text written onto it. Each employer and category may hold several named templates with version history, and one marked as the default. Publishing a new version never changes documents already generated.

**Visual drag-and-drop placeholder designer.** The uploaded PDF is shown page by page at true size, and placeholders are dragged anywhere onto it. Each placeholder has exact X and Y coordinates (typed or dragged), box width and height, font family, size and colour, bold, italic and underline, left/centre/right alignment, single or multiline text, and date or currency formatting. Image placeholders carry the candidate photo or a logo; a table placeholder grows down the page for salary breakdowns and annexures. Multi-page templates are supported, with different placeholders on each page. The canvas has zoom, grid snapping, alignment guides, undo and redo, duplicate, and a live preview filled with a real row from the uploaded data.

**Placeholders.** `{{candidate_id}}`, `{{candidate_name}}`, `{{father_name}}`, `{{candidate_address}}`, `{{employer_name}}`, `{{employee_id}}`, `{{designation}}`, `{{department}}`, `{{joining_date}}`, `{{offer_date}}`, `{{reference_no}}`, `{{monthly_salary}}`, `{{basic_salary}}`, `{{hra}}`, `{{gross_salary}}`, `{{total_deductions}}`, `{{net_salary}}`, `{{salary_month}}` and `{{candidate_photo}}` are built in. Any extra column in the sheet becomes a placeholder automatically, and custom placeholders can be named and mapped to a column by hand. Coordinates, formatting and column mapping are saved permanently with each template version, so a template reused next month needs no setup.

**Excel template and bulk upload.** A master Excel template can be downloaded, and so can a narrower one generated for a chosen category or a chosen employer, containing only the columns its templates actually use. XLSX, XLS and CSV are accepted. Columns are mapped automatically and can be re-pointed by hand; unknown columns are kept as custom placeholders. Before anything is generated the sheet is validated for missing mandatory fields, unparseable dates, non-numeric salary figures, duplicate candidate or employee IDs, and employer IDs that do not exist — reported row by row, with a downloadable validation report and a data preview. Missing values are never filled in silently, and no employment, salary or payment figure is ever invented.

**Bulk PDF Generator.** One page, seven steps: upload the Excel data, choose the document category, choose the employer, choose the saved template, validate and preview, generate, and watch the finished PDFs appear underneath the form. Two modes:

- *Manual employer selection* — every row is printed on one chosen employer's chosen template.
- *Automatic employer selection* — each row's own employer ID and document category decide which published template is used, so a single sheet covering many employers is processed in one run. A row whose employer or category has no published template fails with that reason stated; nothing is substituted.

**Salary slips in Phase 1.** Salary slips are ordinary templates with earnings, deductions, gross, net, salary month and employee details placed on the employer's payslip stationery, and they are filled from the uploaded sheet. Totals are re-added and checked against the gross, deductions and net in the sheet, and a mismatch fails the row rather than printing a wrong figure. Before final slips can be issued, the Admin ticks a confirmation at upload naming the employer contact who authorised the figures; that tick is stored with the run and in the audit log. Without it, every slip is produced as a preview watermarked **DRAFT – NOT FOR ISSUE** on every page. The existing HRMS salary slip module under HR Settings keeps working exactly as it does today; the Studio neither reads nor changes payroll.

**Generated results, under the form.** When a run finishes the page does not navigate away: the documents appear in a table below with candidate name, candidate ID, employer, category, template name, PDF file name, generation status, approval status and generation date, each with preview, download and regenerate. The table has search, filters by employer, category and status, pagination and bulk selection, above counters for total records, generated, failed and pending approval.

**Preview and approval.** Any document opens full size in the browser before it is issued. A run is approved by an authorised Admin, and bulk download stays locked until then; the requirement can be switched off per company in Settings. Rejection records a reason and allows a fresh run once the data or template is corrected.

**Downloads.** A single PDF, the ticked selection, everything for one employer, everything for one candidate, everything of one category, or the entire run as one ZIP — large ones prepared in the background. File names follow a configurable pattern, `CandidateID_CandidateName_Employer_DocumentType.pdf` by default.

**Background processing.** Generation runs as a background job with live progress: how many are done, how many failed, and how far along the run is. Closing or refreshing the page does not interrupt it, and reopening the generator shows the run still moving. Failed rows are retried on their own, leaving successful documents untouched.

**Photo Manager.** Candidate photographs are uploaded in bulk, matched to people by the candidate or employee ID in the file name, with matched, unmatched and oversized files listed separately and manual attachment available. They feed `{{candidate_photo}}` and ID card templates.

**Original Document Manager.** Genuine Aadhaar and bank statement PDFs are uploaded, mapped to a person and kept in private storage that only an Admin can open, through links that expire, with every view and download logged. The Studio never generates or alters an identity or banking document; a sample file shipped for demonstration is watermarked SAMPLE – NOT VALID on every page.

**Security and audit.** The menu is restricted to Super Admin and authorised Company Admin and is invisible to every other role. Isolation is enforced on the server, in every query, in file storage and on every download link: a Company Admin cannot reach another company's employers, templates, uploaded sheets, photos, vault documents or generated PDFs, even with a direct link. Template edits and publishes, authorisation ticks, approvals, rejections, regenerations, downloads and vault access are all written to an audit trail that cannot be edited. Existing ERP permissions and behaviour are left untouched.

## User flow

1. Open **Administration → Documents Studio** and add the employers — ID, name, address, logo, contact, signatory — then upload each one's blank letterhead PDFs.
2. For an employer and a category, open the **designer**, drag the placeholders onto the page, format them, preview, and publish the template as the default.
3. Download the **Excel template** for that category or employer, fill 50–1,000 rows, and upload it. Review the mapping and the validation report, fix what it flags, and preview the data. For salary slips, tick the authorisation confirmation if the figures are employer-approved.
4. On the **Bulk PDF Generator**, choose manual or automatic employer selection, check a sample document, and start the run.
5. Watch progress; **generated PDFs list underneath** with their status. Retry anything that failed.
6. Preview and **approve**, then download individually, by selection, by employer, by candidate, by category, or as one ZIP.
7. **Generation History** keeps every run for re-download and for proof of who issued what, and when.

## UI/UX feel

The Studio opens as its own workspace inside Administration, with a left sub-menu for Dashboard, Employer Master, Document Categories, Template Manager, Designer, Excel Upload, Bulk Generator, Photo Manager, Original Documents, Download Center, Generation History and Settings. The look follows the rest of the ERP — flat square cards, the existing green accent, dense tables, uppercase micro-labels — so it reads as one product. The designer is the exception: a dark working surface with the white page floating on it, a placeholder list on the left, properties on the right, a zoom and page strip at the bottom, and snapping guides while dragging. The generator is a single scrolling page: steps at the top, progress in the middle, results below. Tables, upload screens and the generator work down to tablet width; the designer declares itself a desktop screen on a phone.

## Implementation phases

**Phase 1 — built now.** Everything described above: Employer Master, Document Category Master, employer-specific template manager with versions and defaults, the free-positioning visual designer over uploaded blank PDFs including images, tables and multi-page templates, master and category- and employer-specific Excel templates, upload with automatic and manual mapping and full validation, the seven-step bulk generator with manual and automatic employer selection, salary slips from the sheet with the authorisation tick and DRAFT watermark, results listed under the form with counters and filters, preview and approval, all six download options with configurable naming, background processing with live progress and retry, Photo Manager, the secure vault for genuine originals, Settings, role restriction, company isolation and the audit trail.

**Phase 2 — next.** Connecting the HRMS salary slip module under HR Settings so approved payroll can be printed on these employer templates; emailing documents straight to each person; a signature image library per employer with multiple signatories; a verification QR code on issued documents with a page that confirms authenticity; bilingual Hindi–English documents; and a maker–checker step on templates themselves before they can be published.

**Phase 3 — later.** Scheduled and recurring runs, a private link each person uses to download only their own documents, e-sign and DigiLocker, a print queue for bulk physical printing, issuance analytics by employer and category, reading data out of vault documents to pre-fill fields, and an internal interface so other ERP modules can request a document without opening the Studio.

## Assumptions

- Visible to Super Admin and authorised Company Admin only. Each employer, template, sheet, photo, vault file and generated PDF belongs to the ERP company that created it; a Super Admin sees everything, a Company Admin only their own.
- The Employer Master is independent of the ERP Company Master, and the Studio's list of people comes only from uploaded sheets. The Studio does not read or write Candidate Management, HRMS or payroll.
- Salary figures come from the uploaded sheet. The Admin's tick at upload, naming the authorising employer contact, is what makes slips final; without it they carry a DRAFT – NOT FOR ISSUE watermark. Both the tick and the name are recorded.
- Blank templates are the employer's genuine letterhead PDFs, uploaded by an Admin who confirms they are authorised to use them, along with logos and signature images.
- Scanned, image-only PDFs are accepted as backgrounds; the text placed on top is still real selectable text.
- Automatic mode matches a row on its employer ID, falling back to an exact employer name; with several templates for that employer and category it uses the one marked default. No match means the row fails with the reason shown — never a different employer's stationery.
- Every column in the sheet becomes a placeholder automatically; a template only prints the ones it was given a position for.
- A single run handles 1,000 records comfortably and keeps working beyond that in batches; very large sheets are split into runs, and the screen says so rather than failing quietly.
- Generated files and ZIPs are kept for a retention period set in Settings, 90 days by default, and can be regenerated from history afterwards.
- Approval before bulk download is on by default and can be switched off per company.
- Documents are generated in English, in whatever page size the uploaded PDF already uses, with Indian number formatting for amounts and dates printed in the format chosen per placeholder.
- No email is sent from the Studio in Phase 1; documents are downloaded from the app.
- The Studio never creates or edits an Aadhaar, PAN, bank statement or any other official identity or banking record. Only genuine files are stored, under admin-only access.
