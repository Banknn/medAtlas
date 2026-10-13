# MedAtlas Playbook

A practical guide to using the MedAtlas web application as it works today. It describes only what you
can do in the app right now. If something is not described here, it is not available.

Last updated for milestone: M3

<!--
Maintainer notes (not shown to readers):
- Describe current behaviour only. No planned features, no implementation detail a user does not need.
- Text in bold is text the interface shows, copied exactly from web/src/core/i18n/locales/en.json
  (messages that include a name or number are shown with an example value). Do not use bold for emphasis.
- Keep the headings below stable so a milestone can edit one section instead of rewriting the guide.
- Update "Last updated for milestone" whenever this file changes for a milestone.
-->

## What MedAtlas is for

MedAtlas is a research platform for working with medical documents. In its current version it stores
documents, keeps every version exactly as uploaded, organises them by synthetic subject, and can split a
version into sections and paragraphs so you can read it in the app. That is all it does today.

- It does not analyse, interpret, summarise, or extract medical information from your documents. Splitting a
  document into sections and paragraphs only follows the structure the file itself has: its blank lines and,
  for Markdown, its headings.
- It is not a clinical tool. It does not diagnose, recommend treatment, prescribe medication, or support any
  clinical decision, and nothing it shows may be used for those purposes.
- Everything it shows is either an original document you uploaded (its text, when you read it, is exactly what
  the file says) or something a person typed in: a label, a recorded sex, a birth date, a document type, a
  description, or a subject assignment. MedAtlas does not verify any of it.

What you can do today:

- Check that the system is working ([System status](#system-status)).
- Create and browse synthetic subjects ([Subjects](#subjects)).
- Upload text and Markdown documents, with or without a subject, and add new versions ([Documents](#documents)).
- Download the original of any version.
- Assign a document to a subject, reassign it with a reason, and read its assignment history.
- Read a version in the app, split into sections and paragraphs ([Read a version](#read-a-version)), after asking
  for it to be parsed ([Parse a version](#parse-a-version)), and see every parse of it
  ([Choose which parse to read](#choose-which-parse-to-read)).

## Synthetic data only

- Use invented (synthetic) data only. Never upload a real patient's document, and never type a real person's
  name, identifier, or birth date.
- MedAtlas cannot tell real data from synthetic data. Keeping real data out is your responsibility.
- Every subject and document is recorded as synthetic, and there is no setting that says otherwise. The marker
  **Synthetic data only** is in the header of every page. Subject pages show **Synthetic subject**, and the
  **Synthetic document** row on a document page shows the same marker.
- A subject's **Label** is a pseudonym such as `SYN-0042`, never a real name.
- A footer on every page repeats the rule: **MedAtlas is a research platform and uses synthetic data only. It
  is not a clinical tool and must not be used for diagnosis, treatment, or any clinical decision.**

*Sample data.* Whoever runs MedAtlas can load a ready-made synthetic set (`make seed`; see the
[README](../README.md#first-run)). It adds three subjects (`SYN-0001` to `SYN-0003`) and six documents. One
document is deliberately left **Unassigned**. Loading the set again changes nothing.

## Getting around

- *Navigation.* The menu has **Documents**, **Subjects**, and **System status**. On a wide screen it is on the
  left. On a phone, press **Menu**; the Escape key closes it. The app opens on **System status**. A **Skip to
  main content** link is available to keyboard users.
- *Language.* Press **TH** or **EN** in the header (inside **Menu** on a phone). The interface is in Thai
  until you choose otherwise, and your choice is remembered in this browser. Only the interface changes:
  labels, descriptions, and file names you entered, and document contents, are never translated. See
  [Terms](#terms) for the Thai wording of the main labels.
- *Dates, times, and numbers* follow your browser's language and region settings, not the TH/EN choice, and
  times use your browser's time zone. A browser set to a Thai region shows Buddhist Era years.
- *Forms* open from a button at the top of a page (**New subject**, **Upload document**, **New version**).
  Press the button again to close the form. Keyboard focus moves to the first field when it opens.
- *Lists* show the newest first. If there are more, press **Load more**.
- *Loading and errors.* A page shows a loading message while it waits. If a page or list cannot be loaded, it
  says so and offers **Try again**.
- *Unknown address.* A page that does not exist shows **Page not found** and a **Go to system status** button.

## System status

*Start from:* **System status** in the menu. It is also the page the app opens on.

You will see:

- A heading, **The service is available** with **OK**, or **The service is not fully available** with
  **Failed**.
- Under **Checks**, two lines, each marked **OK** or **Failed**: **Database connection** and **Database schema
  is up to date**.
- The application **Version** and **Last checked**.

Press **Refresh** to check again. The check runs when you open the page and when you press **Refresh**; it does
not repeat on its own.

If the web app cannot get a working answer from the backend (for example, the backend is stopped), you see
**Cannot reach the server** with **Try again**.

*Done when:* the heading says **The service is available**. If it does not, the database is unreachable or its
setup is out of date; ask whoever runs MedAtlas, or follow the [README](../README.md#first-run) if that is you.

## Subjects

A subject is a synthetic person that documents can belong to. A subject holds only a label and, optionally, a
recorded sex and a recorded birth date. These are recorded values, not clinical facts.

### Create a synthetic subject

*Start from:* **Subjects** in the menu, then **New subject** in the page header.

1. Type a **Label**, for example `SYN-0042`. It is required, up to 120 characters. Use a pseudonym, never a real
   name.
2. Optionally choose **Recorded sex**: **Not recorded**, **Female**, **Male**, **Other**, or **Unknown**.
3. Optionally record a birth date. Under **Birth date as recorded**, choose a **Precision** and then enter the
   **Birth date** that appears:

   | Precision | What you enter | Example |
   |---|---|---|
   | **Not recorded** | nothing | |
   | **Year only** | a four-digit year | 1984 |
   | **Year and month** | a month picker | March 1984 |
   | **Full date** | a date picker | 14 March 1984 |

4. Press **Create subject**.

You will see: **Created subject SYN-0042.** The form clears but stays open, ready for another subject, and the new
subject appears at the top of the list.

Restrictions:

- A label is required: **Enter a label for the subject.**
- If you choose a precision you must enter a date: **Enter the birth date, or choose “Not recorded”.**
- The date must fit its precision and must not be in the future; otherwise: **The birth date is not valid.**
- A birth date is shown only to the precision you gave. A year-only date is shown as a year, never as a
  specific day.
- Labels do not have to be unique. Two subjects can have the same label, and pickers show only labels, so
  give each subject a distinct one.
- There is no way to edit or delete a subject (see [Current limitations](#current-limitations)). Check the
  label before you press **Create subject**.

*Done when:* the success message appears and the subject is at the top of the **Subjects** list.

### Browse subjects

*Start from:* **Subjects** in the menu.

You will see a list, newest first, with **Label**, **Recorded sex**, **Birth date (as recorded)**, and
**Created**. A value that was not entered shows **Not recorded**. With no subjects, the page says **No subjects
yet**. Press **Load more** for further subjects. Press a label to open that subject.

### View a subject

*Start from:* a label in the **Subjects** list, or the subject link on a document.

You will see:

- The subject's label, the marker **Synthetic subject**, and **Recorded demographics** with the note **As
  recorded. These are not clinical facts.** The values are **Recorded sex**, **Birth date (as recorded)**, and
  **Created**.
- **Documents** assigned to this subject, in the same list as the **Documents** page but without a subject
  column. If there are none, the page says **No documents yet**.
- An **Upload document** button. A document uploaded here belongs to this subject from the start, and no
  subject field is shown.
- **All subjects** returns to the list.

If the subject does not exist, the page says **Subject not found**.

## Documents

A document is one source file plus its versions. The original bytes of every version are kept exactly as
uploaded and are never changed.

### Upload a document

*Start from:* **Documents** in the menu, then **Upload document**. To upload straight to a subject, start from
that subject's page instead (see [View a subject](#view-a-subject)).

1. Read the reminder: **Upload synthetic documents only. MedAtlas must never receive real patient data.**
2. Choose a **File**: UTF-8 text (`.txt`) or Markdown (`.md`).
3. Choose a **Document type**: **Discharge summary**, **Laboratory report**, **Note**, **Letter**, or **Other**
   (the default).
4. Optionally add a **Description (optional)**, up to 500 characters, for example where the document came from.
5. Optionally choose a **Subject (optional)**. The default is **No subject yet (assign later)**. This field is
   not shown when you upload from a subject's page.
6. Press **Upload**.

You will see a progress bar, then **Uploaded note.txt.** with an **Open document** link. The document is at the
top of the **Documents** list. The form stays open with the file cleared, ready for another upload.

- *With a subject:* the document is **Assigned** straight away, and its history starts with
  **Assigned to SYN-0001**.
- *Without a subject:* the document is **Unassigned**. It is kept like any other document: you can open it,
  add versions, and download it. The page explains that it cannot be used for subject-specific work until a
  person assigns it. MedAtlas never suggests or guesses a subject; assigning is always your explicit action
  (see [Assign a document to a subject](#assign-a-document-to-a-subject)).

Restrictions:

- A file is required: **Choose a file to upload.**
- Plain-text and Markdown files are accepted (the file chooser offers `.txt`, `.md`, and `.markdown`). The
  content must be valid UTF-8 text with no binary data, so a PDF, an image, or a Word file is refused, even if
  renamed to `.txt`: **Only UTF-8 text (.txt) and Markdown (.md) files are accepted.**
- An empty file is refused: **The file is empty.**
- The default size limit is 10 MiB; whoever runs MedAtlas can change it. A larger file is refused only after
  it has been sent: **The file is larger than the allowed size.**
- The file name is kept for display, without any folder path.
- Uploading a file whose contents already exist in another document creates a separate, new document. It does
  not merge with the existing one.
- The **Subject (optional)** list shows the 100 newest subjects. To put a document on an older subject, upload
  it from that subject's page.

*Done when:* **Uploaded note.txt.** appears and the document is in the list.

### Browse and filter documents

*Start from:* **Documents** in the menu.

You will see a list, newest first, with **Document** (file name of the latest version, and the description if
there is one), **Subject**, **Type**, **Versions** (for example **2 versions**), and **Latest version added**.
A document with no subject shows **Unassigned** in the **Subject** column. Press a file name to open the
document, or a subject to open that subject.

Above the list, choose **All**, **Unassigned**, or **Assigned** to filter by subject state. With nothing to
show, the page says **No documents yet**, **No unassigned documents** (**Every document has a subject.**), or
**No assigned documents**. Press **Load more** for further documents.

### Open a document

*Start from:* a file name in any document list, or the **Open document** link after an upload.

The page title is the file name of the latest version. You will see:

- **Overview**: **Document type**, **Description** (**Not recorded** if none), **Subject state**
  (**Assigned** or **Unassigned**), **Subject** (a link, or **No subject**), **Created**, and
  **Synthetic document**.
- **Versions**: every version, oldest first. Each shows its number, file name, type, size, when it was added,
  and its SHA-256 content hash, with **Read** and **Download** buttons.
- **Subject assignment**: the form to assign or reassign.
- **Assignment history**: every assignment so far.

**All documents** returns to the list. If the document does not exist, the page says **Document not found**.

The SHA-256 hash is a fingerprint of the file's exact bytes. The page shows its first 12 characters (a screen
reader reads the whole hash). Two files with the same hash have identical contents.

### Add a new version

*Start from:* an open document, then **New version** next to **Versions**.

1. Choose a **File** (same rules as an upload).
2. Press **Add version**.

You will see **Added version 2.** and the version appears at the bottom of the list. Earlier versions are not
changed and stay downloadable. The form stays open, and a note on the page says **Original files are never
changed. A new version is new bytes.**

Restrictions:

- A new version is new bytes. If any version of this document already has exactly these bytes, nothing is
  added: **These exact bytes are already stored as version 1. Nothing was added.**
- Adding a version does not change the document's type, description, or subject. The page title follows the
  latest version's file name.
- The same file rules apply as for an upload (file required, UTF-8 text or Markdown, not empty, size limit).

*Done when:* **Added version 2.** appears and the list has one more version.

### Download an original

*Start from:* an open document, then **Download** on the version you want.

Your browser saves the file under its original file name. The bytes are exactly the ones that were uploaded.
You can compare the first 12 characters of the SHA-256 hash shown for the version with the hash of the
downloaded file.

Before sending a file, MedAtlas checks it against the hash recorded when it was uploaded. If the stored file
is missing or does not match, MedAtlas does not send it and the download does not complete.

To read a version in the app instead, see [Read a version](#read-a-version).

### Read a version

*Start from:* an open document, then **Read** next to the version you want. **Back to document** returns to it.

You will see:

- The file name as the page title, and the line **Version 1, read as sections and paragraphs. The text is shown
  as written in the original file; nothing is interpreted or added.**
- **Parsing**: where the latest parse of this version stands, with the one button that fits
  (see [Parse a version](#parse-a-version)).
- **Text**: the version's text as sections and paragraphs, once it has been parsed. A line such as **Parsed with
  markdown 1, finished Oct 13, 2026, 1:48:09 AM GMT+7.** says which parser produced it and when.
- **Parse history**, on the right (below the text on a phone). See
  [Choose which parse to read](#choose-which-parse-to-read).

How the text is shown:

- A section is a heading, and the paragraphs in it are indented under it. A section inside a section is indented
  further. Markdown documents have sections (from their `#` headings); plain-text documents have paragraphs only,
  because plain text has no headings to follow.
- Each part carries a small label such as `s1/p2` (the second paragraph of the first section). It is the part's
  location in the document.
- The text is exactly what the file says. Markdown is not rendered, so `**bold**` appears as typed. Lines break
  where the file broke them, and nothing is added, corrected, or interpreted.
- A long document is loaded in pages: press **Load more**.

What you see when there is no text yet:

- Not parsed yet: **Nothing to read yet** and **Parse this version to read it here as sections and paragraphs.**
- Parsing waiting or running: **The text will appear here when parsing has finished.**
- A file with only blank lines: **This parse found no text**, with **The file has no text other than blank lines,
  so there are no sections or paragraphs to show.**
- If the text cannot be loaded: **The text could not be loaded. Try again.** with **Try again**.
- If the version does not exist: **Version not found** and **This version does not exist.**

*Done when:* the text appears under **Text**.

### Parse a version

*Start from:* **Read** on a version.

Parsing splits the original file into sections and paragraphs so it can be read here. It runs in the
background, in a separate program called the worker, and it never changes the original file. Nothing happens
until a worker picks the request up, so whoever runs MedAtlas must have the worker running (see the
[README](../README.md#first-run)). Parsing works for an unassigned document too, and does not affect which
subject a document belongs to.

1. Press **Parse this version**.
2. The status changes to **Waiting for the worker**, then **Parsing…**, then **Parsed**. The page checks by
   itself every two seconds; you do not need to reload it.

What each status means:

| Status | Meaning | What to do |
|---|---|---|
| **Not parsed yet** | Nobody has asked for this version to be parsed | Press **Parse this version** |
| **Waiting for the worker** | The request is queued. The page adds **A background worker picks this up. If the status does not change, the worker may not be running.** | Wait; if it never changes, ask whoever runs MedAtlas to start the worker |
| **Parsing…** | The worker is working on it | Wait |
| **Parsed** | The text is ready, under **Text** | Read it. **Parse again** is offered |
| **Parsing failed** | It did not work, and the page says why | Read the reason, then press **Try parsing again** |

Next to the status you see the **Parser** that did the work (for example `markdown 1`) and, once it has
finished, when (**Finished**). If a parse fails in a way that might be temporary, the worker tries again by
itself, up to three attempts in all. A retry shows as **Attempt 2** (or 3), and every attempt is listed in the
history.

Why a parse can fail, and what the page says:

| What the page says | What it means |
|---|---|
| **The stored file could not be read, or it no longer matches its recorded content hash, so it was not parsed.** | The stored original is missing or has changed since it was uploaded. This is not retried |
| **The file has more sections and paragraphs than one parse can hold.** | The file is far larger in structure than a document should be (the limit is 50,000 parts). This is not retried |
| **The parser this run was queued for is no longer available.** | MedAtlas was updated after the request was made. Press **Try parsing again** |
| **The worker stopped before it finished.** | The worker was stopped or crashed during every attempt (each is retried by itself first). Make sure the worker is running, then press **Try parsing again** |
| **Something went wrong while parsing.** | An unexpected problem that happened on every attempt (each is retried by itself first). Press **Try parsing again** later, or ask whoever runs MedAtlas |

A failed parse never leaves partial text behind.

**Parse again** is offered once a version is parsed. Parsing the same version with the same parser always gives
the same result, so MedAtlas does not repeat it: you see **This version is already parsed with the current
parser. Nothing changed.** A new parse appears only when MedAtlas itself has a newer version of its parser.
Earlier parses are kept and stay readable.

If you ask for a version that no longer exists to be parsed: **That version no longer exists.**

*Done when:* the status says **Parsed** and the text appears under **Text**.

### Choose which parse to read

*Start from:* **Parse history** on a version's page.

Every attempt to parse the version is listed, newest first, with its status, the parser (for example
`plain_text 1`), and when it finished. A retry after a failure is its own entry (**Attempt 2**). A failed entry
shows its reason.

- The parse whose text is on screen is marked **Showing**.
- Any other successful parse has **Show this parse**. Pressing it shows that parse's text, and the line **This is
  not the most recent successful parse.** appears under **Text** if it is not the newest.
- The choice is kept in the page's address, so you can bookmark it or use the browser's back button.
- If an address names a parse that does not exist (or belongs to another version), the page says **That parse was
  not found**.
- A version that has never been parsed says **This version has not been parsed yet.**

*Done when:* the line under **Text** names the parser and time you chose.

### Assign a document to a subject

*Start from:* an open **Unassigned** document, in the **Subject assignment** panel.

1. Choose a **Subject**.
2. Optionally enter a **Reason (optional)**, up to 1000 characters.
3. Press **Assign document**.

You will see **Assignment recorded.** The state changes to **Assigned**, the **Subject** row shows the subject,
and **Assignment history** gains **Assigned to SYN-0001**.

Restrictions:

- You must choose a subject: **Choose a subject.**
- The list holds the 100 newest subjects. If there are more: **Only the first 100 subjects are listed.**
- If there are no subjects, the panel says **There are no subjects yet.** and offers **Create a subject**.
- If someone else assigned the document after you opened the page: **This document already has a subject.
  Reassign it instead.** Reload the page.

*Done when:* **Assignment recorded.** appears and the document shows as **Assigned**.

### Reassign a document

*Start from:* an open **Assigned** document, in the **Subject assignment** panel.

1. Choose a different **Subject**. The document's current subject is not offered.
2. Enter a **Reason**. It is required, up to 1000 characters.
3. Press **Reassign document**.

You will see **Assignment recorded.** The **Subject** row shows the new subject, and **Assignment history** gains
**Reassigned from SYN-0001 to SYN-0002** with your reason.

Restrictions:

- A subject and a reason are both required: **Choose a subject.** and **Give a reason for reassigning this
  document.**
- The previous assignment is never removed. It stays in the history.
- The panel states that reassigning is only possible while nothing has been derived from the document.
  MedAtlas currently derives nothing from documents, so this does not stop a reassignment today.
- If the document's current subject is the only subject that exists, there is nothing to choose, and the panel
  says **There are no subjects yet.** with **Create a subject**. Create another subject first.
- If the page is out of date: **The document already belongs to that subject.** or **This document has no
  subject yet. Assign it instead.** Reload the page.

*Done when:* **Assignment recorded.** appears and the history shows the reassignment with its reason.

### Read the assignment history

*Start from:* an open document, **Assignment history**.

Entries are listed oldest first. Each says **Assigned to SYN-0001** or **Reassigned from SYN-0001 to
SYN-0002**, shows the date and time, and shows the reason if one was given. A document that was uploaded with a
subject starts with an entry such as **Assigned to SYN-0001** that has no reason. A document that has never been
assigned says **This document has never been assigned.**

Entries cannot be edited or deleted. The history does not show who made a change.

## Messages and what to do

| Message | When you see it | What to do |
|---|---|---|
| **Enter a label for the subject.** | **Create subject** with an empty label | Type a label |
| **Enter the birth date, or choose “Not recorded”.** | A precision is chosen but no date entered | Enter the date, or set **Precision** to **Not recorded** |
| **The birth date is not valid.** | The date does not fit its precision, or is in the future | Use a year as four digits, a month, or a full date, not in the future |
| **Choose a file to upload.** | **Upload** or **Add version** with no file | Choose a file |
| **Only UTF-8 text (.txt) and Markdown (.md) files are accepted.** | Wrong kind of file, or content that is not UTF-8 text | Save the document as UTF-8 `.txt` or `.md` |
| **The file is empty.** | The file has no content | Choose another file |
| **The file is larger than the allowed size.** | The file is over the size limit | Use a smaller file |
| **Choose a subject.** | Assigning or reassigning with no subject chosen | Choose one |
| **Give a reason for reassigning this document.** | Reassigning with an empty reason | Type a reason |
| **This document already has a subject. Reassign it instead.** | The document was assigned since you opened it | Reload the page |
| **This document has no subject yet. Assign it instead.** | The document has no subject | Reload the page and assign it |
| **The document already belongs to that subject.** | You chose the document's current subject | Reload the page and choose another subject |
| **That subject no longer exists.** | The subject is gone | Choose another subject |
| **That document no longer exists.** | The document is gone | Return to **Documents** |
| **Some of the information is not valid. Check the fields and try again.** | The server rejected the request for another reason | Check the fields |
| **The server could not be reached. Check that the backend is running, then try again.** | Your browser got no response at all, for example because the connection dropped | Check your connection and that MedAtlas is running, then try again |
| **The request could not be completed. Try again.** | Any other failure, including a save attempted while the web app is running but its backend is stopped | Try again; if it keeps happening, check that the backend is running |
| **Subjects could not be loaded**, **Documents could not be loaded**, **The document could not be loaded**, **The version could not be loaded** | A list or page failed to load | Press **Try again** |
| **Something went wrong** with a line such as **The versions could not be loaded. Try again.**, **The history could not be loaded. Try again.**, or **The subjects could not be loaded. Try again.** | Part of a page (the versions, the history, or the subject list in an assignment form) failed to load | Press **Try again** |

Messages about parsing are explained in [Parse a version](#parse-a-version).

Nothing you enter is lost when an upload or save fails; correct the problem and press the button again.

## Current limitations

- *File types:* only UTF-8 text and Markdown. No PDFs, images, scans, or Word files.
- *No interpretation:* MedAtlas splits a document into sections and paragraphs and shows them as written. It
  does not search, summarise, or extract medical information from documents, and shows nothing derived from
  them beyond that structure.
- *Parsing needs the worker:* a version is parsed only when you ask, and only while a worker is running. It is
  not done automatically on upload.
- *Reading is exact, not tidy:* Markdown is shown as typed, not rendered, and the line breaks of the original
  are kept. A file that was hard-wrapped at about 100 characters therefore shows ragged lines on a narrow
  screen. Plain-text documents have no sections.
- *No editing or deleting:* subjects, documents, versions, history entries, and parses cannot be edited or
  removed.
  To correct a subject's label or demographics, create a new subject and reassign documents to it.
- *Lists:* newest first only. The only filter is **All** / **Unassigned** / **Assigned** on the
  **Documents** page; there is no search or sorting, and subjects cannot be filtered.
- *Subject pickers* list only the 100 newest subjects. To put a document on an older subject, upload it
  from that subject's page.
- *No accounts:* there is no sign-in. MedAtlas runs on one computer for one person, and the history does not
  record who acted.
- *Local storage:* uploaded files are kept on the computer that runs MedAtlas, with the database.
- *Languages:* the interface is available in Thai and English. Documents are never translated. The file
  chooser window uses your browser's language.
- *Subject labels* are not checked for uniqueness.

## Terms

The interface is in Thai until you switch to **EN**. The main labels in both languages:

| English | ไทย |
|---|---|
| System status | สถานะระบบ |
| Documents | เอกสาร |
| Subjects | บุคคล; บุคคลสังเคราะห์ |
| Synthetic data only | ข้อมูลสังเคราะห์เท่านั้น |
| New subject | สร้างบุคคลใหม่ |
| Create subject | สร้างบุคคล |
| Label | ป้ายชื่อ |
| Recorded sex | เพศที่บันทึกไว้ |
| Precision | ความละเอียด |
| Not recorded | ไม่ได้บันทึกไว้ |
| Upload document | อัปโหลดเอกสาร |
| Document type | ประเภทเอกสาร |
| Unassigned | ยังไม่กำหนดบุคคล |
| Assigned | กำหนดบุคคลแล้ว |
| Subject assignment | การกำหนดบุคคลให้เอกสาร |
| Assign document | กำหนดบุคคลให้เอกสาร |
| Reassign document | เปลี่ยนบุคคลของเอกสาร |
| Reason | เหตุผล |
| Assignment history | ประวัติการกำหนดบุคคล |
| Versions | เวอร์ชัน |
| New version | เวอร์ชันใหม่ |
| Add version | เพิ่มเวอร์ชัน |
| Download | ดาวน์โหลด |
| Read | อ่าน |
| Parsing | การแยกโครงสร้าง |
| Parse this version | แยกโครงสร้างเวอร์ชันนี้ |
| Parsed | แยกโครงสร้างแล้ว |
| Parse history | ประวัติการแยกโครงสร้าง |
| Text | ข้อความ |
| Refresh | รีเฟรช |
| Load more | โหลดเพิ่มเติม |
| Try again | ลองอีกครั้ง |

A subject is a synthetic person. In Thai the interface calls a subject “บุคคล” (person). A document is
assigned when a person has linked it to a subject.
