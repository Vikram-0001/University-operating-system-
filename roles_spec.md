# Campus Intelligence AI System: Roles & Permissions Specification

This document details the access control, permissions, and features available to the three primary user roles: **Student**, **Faculty**, and **Admin**.

---

## 1. Role Definitions & Access Levels

| Feature / Resource | Student | Faculty | Admin | Details |
| :--- | :---: | :---: | :---: | :--- |
| **Authentication** | JWT | JWT | JWT | Role assigned upon signup/login. |
| **General Q&A Chat** | Read | Read | Read | Query calendar, placement rules, general notices, fee structures. |
| **Personal PDF Upload Q&A** | Read/Write | None | None | Student-only session-based QA on uploaded personal documents (e.g., resumes, private assignments). |
| **Custom Alerts Dashboard** | Read | Read | None | Alerts filtered by branch, semester, and personal interests. |
| **Admin Notice Upload** | None | None | Read/Write | Ability to upload university notices and documents to global store. |
| **System Settings & Config** | None | None | Read/Write | System parameters, analytics, logs, and database maintenance. |

---

## 2. Detailed Permissions Breakdown

### Student (Role: `student`)
- **Capabilities**:
  - Ask queries related to global campus documents (notices, calendar, clubs, placements).
  - Upload personal PDFs (e.g. syllabus, notes) for a temporary, session-bounded Q&A interaction.
  - Set profile parameters: `branch` (e.g., CSE, ECE), `semester` (e.g., 1 to 8), and `interests` (e.g., coding, sports, debating) to populate their personalized notification feed.
- **Data Isolation**: Can only access their own uploaded personal PDFs and their own chat history.

### Faculty (Role: `faculty`)
- **Capabilities**:
  - Access to global Q&A and general campus documents.
  - Access to specialized faculty queries (e.g., grading guidelines, research schemes, administrative rules).
  - Customize alert feeds using departmental/branch interest parameters.
- **Data Isolation**: Cannot access student private uploaded PDFs.

### Admin (Role: `admin`)
- **Capabilities**:
  - Upload new files (PDFs, text) to the global university document store (e.g., notices, academic calendars, fee structures).
  - Manage existing uploaded global files (delete, list, refresh index).
  - View system diagnostics (rate-limiting stats, cache performance logs).
- **Data Isolation**: Global administrative access to database ingestion and index structures. Cannot view private student document contents unless shared globally.

---

## 3. JWT Claims Specification

User tokens must contain the following claims:
- `sub`: User ID / Username / Email.
- `role`: One of `student`, `faculty`, `admin`.
- `branch`: Optional string (for Students/Faculty).
- `semester`: Optional integer (for Students).
- `interests`: Optional list of strings.
- `exp`: Token expiration timestamp.
