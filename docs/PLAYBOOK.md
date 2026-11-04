# MedAtlas Playbook

A practical guide to using the MedAtlas web application as it works today. It describes only what you
can do in the app right now. If something is not described here, it is not available.

Last updated for milestone: M12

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
documents, keeps every version exactly as uploaded, organises them by synthetic subject, can split a
version into sections and paragraphs so you can read it in the app, can ask a model to list the
conditions, measurements, medication statements, procedures, and events a version mentions, with the time each of
the last four is said to apply, lets a person review what the model found: verify it, correct it,
reject it, or reopen an earlier decision, can match the words of those facts to concepts of a coding system, which
a person then verifies or rejects, shows a subject's facts along time in a **Timeline**, shows where any fact came from (**Where this fact came from**),
checks that the evidence records are intact (**Data health**), can generate invented subjects and documents from a seed, with a known answer key
(**Synthetic data**), and can find the words of one subject's documents and facts (**Search**).

- The only medical information it extracts is a list of facts a model says a document mentions: conditions,
  observations (a measurement or finding with a value, such as a laboratory result), medication
  statements (what the document says about a medicine), procedures (what the document says was done, is planned,
  or was not done), and events (an admission, a discharge, a visit). Each one starts as an **AI-extracted** and
  **Unverified** suggestion, with the exact words it came from. It becomes **Verified**, **Corrected**, or
  **Rejected** only when a person decides so on the **Review** page; MedAtlas never decides that by itself.
  **Verified** means a reviewer confirmed it against the document. It does not mean the statement is true. A
  medication statement is information from a document: it is **Not an order**, and MedAtlas does not order,
  recommend, or check any medicine or dose. A procedure the document says is planned is information too:
  **Not an order**, and MedAtlas does not order, schedule, or recommend any procedure. MedAtlas does not otherwise analyse, interpret, or summarise your
  documents. Splitting a document into sections and paragraphs only
  follows the structure the file itself has: its blank lines and, for Markdown, its headings.
- Matching the words of a fact to a concept (**Match terms**) adds a meaning beside the fact's own words and never
  replaces them. A match is a suggestion, labelled with how it was found, until a person verifies or rejects it on the
  **Mapping review** page. The sample codes are invented for MedAtlas and stand for no standard: a match to them says
  what the sample file says, not that any standard code applies.
- It is not a clinical tool. It does not diagnose, recommend treatment, prescribe medication, or support any
  clinical decision, and nothing it shows may be used for those purposes.
- Everything it shows is an original document you uploaded (its text, when you read it, is exactly what
  the file says), a list of facts a model proposed from it (always labelled as such, even after a person has
  verified or corrected one), the concepts loaded from a terminology file and the matches of facts to them (a
  model may have suggested a match, and it says so), or something a person typed in: a label, a recorded sex, a birth date, a document
  type, a description, a document date, a subject assignment, or a reviewer's decision, reason, and correction.
  MedAtlas does not verify any of it except by a reviewer's decision, and a reviewer's decision is a person's
  judgment, not a check by MedAtlas.

What you can do today:

- Check that the system is working ([System status](#system-status)).
- Create and browse synthetic subjects ([Subjects](#subjects)).
- Upload text and Markdown documents, with or without a subject, and add new versions ([Documents](#documents)).
- Download the original of any version.
- Assign a document to a subject, reassign it with a reason, and read its assignment history.
- Read a version in the app, split into sections and paragraphs ([Read a version](#read-a-version)), after asking
  for it to be parsed ([Parse a version](#parse-a-version)), and see every parse of it
  ([Choose which parse to read](#choose-which-parse-to-read)).
- Record the date of a document when you upload it ([Upload a document](#upload-a-document)).
- Ask for the facts a parsed version mentions ([Extract facts](#extract-facts)) and read them with the words
  they came from and the time they are said to apply ([Read the facts found](#read-the-facts-found)).
- Review them beside the document: verify, correct, reject, or reopen ([Review facts](#review-facts)).
- Match the words of the facts to concepts ([Match terms to concepts](#match-terms-to-concepts)), check each match against the
  document ([Review mappings](#review-mappings)), and look the concepts up ([Look up a concept](#look-up-a-concept)).
- Generate batches of invented subjects and documents from a seed ([Generate synthetic data](#generate-synthetic-data)).
- Prepare a parsed version for search ([Prepare a version for search](#prepare-a-version-for-search)) and search a subject's documents and facts for words ([Search a subject](#search-a-subject)).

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

*Generated data.* MedAtlas can also make invented subjects and documents itself ([Generate synthetic data](#generate-synthetic-data), or
`make synthetic`). A generated subject is labelled like `GEN-7-0001`, and every generated document says in its first lines that it is synthetic
test data and not a medical record.

## Getting around

- *Navigation.* The menu has **Documents**, **Review**, **Terminology**, **Subjects**, **Synthetic data**, **Data health**, and **System status**. On a wide screen it is on the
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

## Data health

*Start from:* **Data health** in the menu.

You will see **Data health** with its introduction: **Checks that the evidence and provenance records are intact: every quote is still the document’s own
words, nothing points at something missing, every fact has its source and its extraction, and every state matches the decisions behind it. It reads the
records and changes nothing.** The report runs when you open the page and again only when you press **Check again** (it says **Checking…** while it runs, and
the last report stays on the screen until the new one arrives).

- A banner at the top says one of three things. **All checks passed**: **Every check ran and found nothing wrong in the records it examined.** **Problems
  found**: for example **2 records break the checks. Something got past the database’s own rules. Nothing was changed.** **Some checks could not run**:
  **The checks that ran found nothing wrong, but a check that did not run is not a pass.** It also says when the report was made (for example **Checked Oct 22, 2026, 1:28 PM**).
- Under it are the checks, in four groups: **Quotes**, **Links**, **Completeness**, and **States and decisions**. Each check has a title (for example **Every
  quote is the document’s own words**), one line saying what it asserts, how many records it looked at (for example **95 spans examined**), and a result:
  **Passed**, **Not run** (with **The check failed to run** or **The check took too long**), or the number it found (**1 found**).
- A check that found something lists the records, each with its kind (**Span**, **Passage**, **Evidence link**, **Extraction**, **Decision**, **Model call**,
  or **Fact**) and its identifier, and **See where this fact came from** when the record belongs to a fact. At most 20 are listed for each check; when there
  are more it says so (**Showing 2 of 7**). The number found is always the whole count.
- If there was nothing to look at yet: **There were no records to examine yet, so this says nothing about any extraction.**
- **Not looked at by these checks** lists what the report does not cover: **Concept mappings and the decisions about them**, **The stored bytes of each
  document against its content hash**, **The text of each section against a fresh parse of the document**, and **Whether an extraction is right: a quote can be in the
  document and a fact can still misread it**.

If the database is not fully set up, the page says **The database schema is not up to date** with **The checks read tables that may not exist yet, so none
were run. Apply the pending migrations, then check again.** and shows no result. If the check cannot be made: **The check could not be made. Try again.**
While it waits: **Checking the records…**.

What this is not:

- A pass means the records satisfy what each check says, and nothing more. It does not say a fact is right: a quote can be in the document and the fact
  can still misread it.
- It reads and never repairs. A problem it finds is reported and left as it is.
- It shows identifiers and counts only, never a quote, a document's words, or anything a model said.

Whoever runs MedAtlas can run the same checks from the command line with `make integrity` (`python -m medatlas integrity check`). It ends with exit code 0
when every check ran and found nothing, 1 when a check found a violation, and 2 when something could not be checked (for example a database that is not
fully set up).

*Done when:* the banner says **All checks passed**, or you know which records are listed and which checks did not run.

## Generate synthetic data

*Start from:* **Synthetic data** in the menu.

You will see **Synthetic data** with its introduction: **Generate invented subjects and documents, with a known answer key, for testing and evaluation. Nothing here is a real
record, and the same settings always make the same data.** Below it are the batches, newest first. With none, the page says **No batches yet** (**Generate a batch to get
subjects and documents to work with.**). A batch is one set of invented subjects and their documents. The hand-written sample set (`make seed`) is a batch too, shown as **Hand-written sample files**.

### Generate a batch

1. Press **Generate a batch** in the page header. The form opens and keyboard focus moves to its first field.
2. Choose the settings:

   | Field | What it means |
   |---|---|
   | **Seed** | A whole number from 0 up. **The same seed and settings always make the same data, down to the byte.** |
   | **Subjects** | How many invented subjects: **1 to 25** |
   | **Documents per subject** | How many documents each subject gets: **1 to 8** |
   | **Noise level** | **0, clean**; **1, light**; **2, moderate**; **3, heavy**. **0 is clean. Higher levels add abbreviations, negated and unsure findings, family history, other units, and messier layout.** |
   | **Use** | **Evaluation: kept out of the usual lists** (the default), or **Research: shown beside your own subjects** |

3. Press **Generate** (it says **Generating…** while it works).

You will see: **Made batch generated-template-v1-seed7-3x2-noise2-evaluation: 3 subjects and 6 documents.** The batch appears at the top of the list. The form stays open, so you can generate another.

Asking again with the same settings makes nothing new: **Batch generated-template-v1-seed7-3x2-noise2-evaluation already exists in full, so nothing changed.** The same seed and numbers with the
other **Use** is another batch.

Restrictions:

- **Enter a seed: a whole number from 0 up.** (the seed is empty, negative, or not a whole number)
- **Enter a whole number from 1 to 25.** for **Subjects**, and **Enter a whole number from 1 to 8.** for **Documents per subject**.
- One request makes at most 25 subjects of at most 8 documents. Whoever runs MedAtlas can make more from the command line (`python -m medatlas synthetic generate --help`; up to 1,000 subjects of up to 50 documents).
- If the server cannot make a batch from the settings: **Those settings cannot be generated. Check the numbers and try again.**

*Done when:* the batch is in the list and says **Complete**.

### Read the list of batches

Each batch shows its name (made from the settings), what it is used for (**Used for evaluation** or **Used for research (demo)**), its settings (**Seed 7, noise level 2, 2 documents per subject**),
how much of it exists (**3 of 3 subjects, 6 of 6 documents**) with **Complete** or **Not finished: generate again with the same settings to finish it**, and when it was made. A batch can be unfinished if
the server stopped while making it; generating again with the same settings finishes it and never makes a subject twice. Press **View its subjects** to see the subjects it made.

### Evaluation subjects

An **evaluation** batch makes subjects for measuring a pipeline against a known answer key, often in large numbers. So that they do not bury the work you do, they are kept out of the lists you work from:

- **Subjects**, **Documents**, **Review**, and **Mapping review** show research subjects' records only. A batch made for **Research: shown beside your own subjects** appears in them as any subject does.
- **View its subjects** opens **Subjects** with **Showing the subjects of batch generated-template-v1-seed7-3x2-noise2-evaluation.** and **Show all subjects** (which returns to the usual list). Each evaluation
  subject is marked **Evaluation subject**.
- An evaluation subject's page is like any subject's, with its documents, its **Timeline**, its **Search**, and a note: **This subject belongs to an evaluation batch. Its documents were generated with it and cannot be moved to another
  subject, and no other document can be uploaded for it.** There is no **Upload document** button. A document of an evaluation subject cannot be reassigned, and a document cannot be assigned to one: **Documents are
  attached to an evaluation subject only by the generator that made it.** And **a document of an evaluation subject never gets a new version**, not even bytes it already has: its page says **This document belongs to
  an evaluation subject, so it cannot get a new version or be moved to another subject.** and offers no **New version** or **Subject assignment**; asked another way, MedAtlas answers **A document of an evaluation subject cannot get a new version.**
  The answer key of the batch describes the bytes it was made with, which is why they never change.
- A fact, its **Where this fact came from** page, a subject's **Timeline**, a subject's [**Search**](#search-a-subject), and **Data health** are not filtered: **Data health** checks every record, generated or not, and a search of an evaluation subject works like any other once you open the subject (it is always of that one subject).

What generated documents are, and are not:

- They are invented, in English, from short lists of terms and templates: a visit note, a laboratory report, a discharge summary, and a referral letter, with the kinds of wording real notes use (abbreviations,
  absent findings, unsure findings, a relative's condition, other units, messy layout). They are enough to exercise the workflows. They are **not** realistic records, say nothing about care, and no distribution in them
  comes from real data.
- Each batch has a known answer key (what each document states, in its own words), which MedAtlas never shows here and no pipeline can read. A developer scores it with `make eval-synthetic`.
- **Extract facts** on a generated document does not work with the default offline model: it only has recorded answers for the sample documents, so the run fails with **The recorded sample answers have none for this
  document, so nothing was extracted.** Extraction needs a real model to be configured (which sends the document's text off this machine, so use it only with synthetic documents).

*Done when:* you can tell an evaluation batch from the subjects you work with, and find its subjects from the batch.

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
yet**. Press **Load more** for further subjects. Press a label to open that subject. The list holds research subjects only: the subjects of an
evaluation batch are kept out of it ([Evaluation subjects](#evaluation-subjects)), and **View its subjects** on **Synthetic data** lists one batch's subjects, marked **Evaluation subject**.

### View a subject

*Start from:* a label in the **Subjects** list, or the subject link on a document.

You will see:

- The subject's label, the marker **Synthetic subject**, and **Recorded demographics** with the note **As
  recorded. These are not clinical facts.** The values are **Recorded sex**, **Birth date (as recorded)**, and
  **Created**.
- **Documents** assigned to this subject, in the same list as the **Documents** page but without a subject
  column. If there are none, the page says **No documents yet**.
- A **Timeline** button, which opens the subject's [timeline](#read-a-subjects-timeline).
- A **Search** button, which opens a [search](#search-a-subject) of this subject's documents and facts.
- An **Upload document** button. A document uploaded here belongs to this subject from the start, and no
  subject field is shown. An evaluation subject has none ([Evaluation subjects](#evaluation-subjects)) and shows a note instead.
- **All subjects** returns to the list.

If the subject does not exist, the page says **Subject not found**.

### Read a subject's timeline

*Start from:* **Timeline** on a subject's page.

The **Timeline** shows the facts found in all of a subject's documents, in the order of the time each says it happened. It
says what it is: **What the documents say happened, in the order they say it. The order shows when documents state that things
happened. It says nothing about cause, and nothing about care.** It does not diagnose, explain, or advise, and a fact that comes
before another is not said to cause it. **Back to SYN-0001** returns to the subject.

You will see, from the top:

- One row of filters, named **Narrow the timeline**. **Kinds**: a box for **Conditions**, **Observations**, **Medication statements**,
  **Procedures**, and **Events**; a checked kind is shown, and at least one stays checked. **Verification**: **All except rejected**
  (the usual view), **Verified or corrected**, **Unverified**, **Rejected**, or **All**. **From** and **To** keep the facts that have a
  date whose period overlaps those days, and the page says so: **Keeps the facts with a date whose period overlaps these days. A
  period with no stated end is treated as continuing after its start, because the document does not say it ended. Facts without a date
  are not affected.** So a fact that begins in 2019 and states no end is kept for any range from 2019 on; that is how the filter treats
  it, not a statement that the thing continued, and the fact itself still says **From 2019, no end stated**. **Clear filters** puts
  everything back. The filters are kept in the page's address, so you can
  bookmark a view or use the browser's back button. If the end date is before the start date, **The end date is before the start date, so
  the dates are not applied.**
- A count, such as **42 facts**. If there are more than 500 matching facts, the list is cut, and the page says so: **Showing the first
  500 of 812 facts. Narrow the filters to see the rest.**
- **Overview**: a picture of the facts that have a date, a lane for each kind that has one, along a time axis. **A day** is a dot. **A
  whole month or year** is a bar as long as the month or year the document names, so a year is never drawn as a day. **No end stated**
  is a bar followed by a dotted stub: the document gives a start and no end, and the picture does not give it one. A hollow mark is
  **Unverified**; a filled mark is **Verified or corrected**; a dashed mark is **Rejected**. Pointing at a mark names it under the
  picture and lights its entry in the list; pressing a mark moves to its entry. Marks that fall close together are stacked, and when
  there are too many to stack they overlap and the page says so: **Marks that fall close together are stacked or overlap. Narrow the
  dates to tell them apart.** The picture is an aid for the pointer and is hidden from screen readers; the list below has the same
  facts in words and is the way to read them with a keyboard or a screen reader. Choosing **From** and **To** zooms the axis to those
  days.
- **In order**: the facts that have a date, from the earliest to the latest, under a heading for each year. Facts that begin together
  are ordered by when they end. Each entry shows the date to the precision the document gave (**1989**, **March 2021**, **Mar 4,
  2024**; a week as **Mar 4, 2024 to Mar 10, 2024**; a start with no end as **From 2019, no end stated**), the kind, the words, what
  the document says about it, the three labels (**AI-extracted**, the verification label, the certainty), **View source**, **Open the
  document**, and **Review this fact**. A date worked out from a relative time says so (**Worked out from “two weeks ago” and the
  document date Mar 18, 2024**), and a date the document is unsure of says so. A procedure the document says is planned says **Not an
  order**.
- **Not placed in time**: the facts that have no place on the line, in groups that are never merged: **The document gives words that
  could not be placed** (the words are shown as written, **Time words: “on admission”**, and no date is guessed from them), **The
  document gives no time**, and **Not read for a time** (a condition is not read for a time yet, so a condition always appears here;
  the document may say when). Their order is only the order they were found in, and a date range does not apply to them.

What you see when there is nothing, or when something is wrong: **Loading the timeline…**; **The timeline could not be loaded. Try
again.** with **Try again**; **No facts for this subject yet** (extract facts from the subject's documents) with **See the subject’s
documents**; and **Nothing matches these filters** with **Clear filters**. While a changed filter loads, the previous list stays,
dimmed, with **Updating the timeline…**.

What the timeline is not: it does not say that one thing caused or explains another, and it does not say what should be done. A
fact that sits where it does only because the document says so can be wrong: **Verified** means a reviewer confirmed it against the
document, not that it is true. A time cannot be corrected (see [Review facts](#review-facts)); if a date is wrong, reject the fact.

*Done when:* the facts you wanted are listed in order, each with its date or the reason it has none.

### Search a subject

*Start from:* **Search** on a subject's page, or **Search this subject** on a version you have prepared ([Prepare a version for search](#prepare-a-version-for-search)). **Back to SYN-0001** returns to the subject.

**Search** finds words. It says: **Find the words of this subject’s documents and facts. A match means the words are there. It does not say that the thing is present or true, and each fact shows what its document says about it. Nothing here is advice.** A search is always inside the one subject you opened: there is no search across subjects and no search in the menu. A subject of an evaluation batch can be searched the same way once you open it ([Evaluation subjects](#evaluation-subjects)).

You will see, from the top:

- **How to search**: **By words** (the default), **By meaning (test-only)**, or **By words and meaning (test-only)**, a choice kept in the page's address. By words is everything described below. **By meaning** compares the patterns of characters of your phrase with those of every passage that has been embedded ([Embed a version for search by meaning](#embed-a-version-for-search-by-meaning)); see the end of this section.
- **Words to look for**, with the hint **Whole words, in any case, all present. Put words in quotes to keep them together, write “or” between words to allow either, and put a minus before a word to leave it out. There is no stemming and no synonym: HTN does not find hypertension.** Type some words and press **Search** (or the Enter key). A word counts only as a whole word: “pain” does not find “painful”, and a word you did not type is never added. At most 200 characters. The words are kept in the page's address, so you can bookmark a search or use the browser's back button. Before you search, the page says **Search this subject** and **Type some words above to look in this subject’s documents and facts.**
- One row of filters, named **Narrow the search**. **Document types**: a box for each type of document; a checked type is searched, and at least one stays checked. **Facts**: **All except rejected** (the usual view), **Verified or corrected**, **Unverified**, **Rejected**, or **All**; it chooses which facts are listed, and passages are not affected by it. **From** and **To** keep the passages of versions whose document date overlaps those days, and the facts whose stated period does, and the page says so: **Keeps the passages of versions whose document date overlaps these days, and the facts whose stated period does. A period with no stated end is treated as continuing after its start, because the document does not say it ended. A version or a fact with no date is not removed.** **Clear filters** puts everything back. If the end date is before the start date, **The end date is before the start date, so the dates are not applied.**
- A count, such as **1 passage · 1 fact**, and then two lists that are never merged:
  - **In the documents**: pieces of the documents' own text, exactly as written, with the words that matched marked. Each says which file (**From discharge-summary.txt**), which version (**Version 1**), where in it (**Location p5**, the label of the part, as on the version page), and the version's document date when one was recorded (**Document date Mar 9, 2024**). **Open in the document** opens the version at that passage, which is marked **Found by your search** ([Read a version](#read-a-version)). **Why it matched** opens to **Found by keyword: whole words, no stemming.**, a **Score**, and the **Words matched**. The score only orders the passages of this one list; it is not a probability and not a measure of importance.
  - **Facts**: what a model found in the documents, each with its state, shown as everywhere else (**Condition**, the words, what the document says about it such as **Affirmed · About the subject · Current** or **Negated**, **AI-extracted**, **Unverified**, the certainty), then **Matched in** and the part of the fact that matched (for example **Condition**, **What was measured**, **Medicine**), with the words marked, **Open the document**, **Review this fact**, and **Why it matched**. A fact is matched on its own current words only: not the words of its quote, its time, or a concept it was matched to, and not the words a reviewer corrected it from (those are in its history; see [See where a fact came from](#see-where-a-fact-came-from)). A fact that the document says is absent still matches the words of what it says is absent: read what it says about it.
- If a list is cut, it says so: **Showing the first 20 of 57 passages. Narrow the search to see the rest.**

What you see when there is nothing, or when something is wrong: **Searching…**; **The search could not be made. Try again.** with **Try again**; **Nothing found** with **No passage or fact has all of these words. Try fewer words, or check that the versions have been prepared for search.** (or, with filters on, **No passage or fact has all of these words with these filters. Change or clear the filters to see more.** and **Clear filters**); **Enter at least one word to look for. A phrase made only of exclusions or punctuation, or one over 200 characters, is not searched.**; and, in a list, **No passage has these words. Only versions that have been prepared for search are searched.** or **No fact has these words.** While a changed search loads, the previous results stay, dimmed, with **Updating the results…**.

What search is not: it does not understand the words. It does not find a synonym or an abbreviation, a different ending, or a misspelling, and it does not say whether a finding is present, true, or relevant. It is not a diagnosis, a recommendation, or advice. A version's passages are searched only after it has been prepared; its facts are searched once extracted ([Current limitations](#current-limitations) lists what else it does not do).

**By meaning (test-only).** The passages are ranked by a *fake, test-only embedder that compares patterns of characters*; it does not understand words, languages, or medicine, and **a similarity is not a probability, a clinical measurement, or evidence of relevance**. The page says so above the passages, names the embedder (**Embedder: fake-char-pattern@1 (fake-embedding)** · **Test-only**), and counts the passages in scope (**Passages in scope: 12 embedded, 3 not embedded.**): a passage that is not embedded is not compared, and the page says to embed its version. No word is marked, because no word found a passage; **Why it matched** says **Found by a likeness of character patterns, not by words** and gives **Similarity 0.912345**. Every passage in scope is listed in order of similarity (there is no cut-off), up to the first 20, and the count is the number of embedded passages. The facts are still found by words, as in the other mode. This mode does not accept search operators: a phrase with a quotation mark, the word “or”, or a minus before a word is refused with **Search by meaning does not support search operators…** (nothing is searched); a phrase that cannot be compared is refused with **This phrase cannot be searched by meaning with the test-only embedder. Try different words.**; and if the embedder cannot answer, **The embedder could not give a usable answer. Try again in a moment.** with **Try again**. At least one word is still needed. The Thai texts of this mode have not been reviewed by a native reader.

**By words and meaning (test-only).** The page combines two lists: the passages that contain your words, in the order *By words* gives, and the passages ranked by the test-only embedder, in the order *By meaning* gives, taking the first 100 of each, and orders the passages by a **combined score** that adds one term for each list that placed a passage (a passage high in both lists comes first; a passage first in only one list can still beat one last in both). It says first that it combined two lists and that the embedder is a *fake, test-only one that does not understand words, languages, or medicine*, and that **a similarity and a combined score are not a probability, a clinical measurement, or evidence of relevance**; it names the embedder and counts the passages in scope as *By meaning* does. The count is **N passages considered**: the passages that either list placed (at most 200), not the number of passages that contain the words, and a cut list says **Showing the first 20 of 57 passages that either list placed. Narrow the search to see the rest.** **Why it matched** says **Found by combining two lists…**, gives the **Combined score** (nine decimals, so that two scores that differ never look the same), and **Placed by**, a line for each list that placed the passage: **Words: rank 3, score 0.42** and/or **Meaning: rank 1, similarity 0.912345**, each the rank and the score that list gives by itself. The words that matched are marked, and listed under **Words matched**, **only in a passage that the words found**; a passage that only the embedder placed shows its text with no word marked and no such list, because no word found it. The answer is still given in this mode when one list has nothing: if no passage is embedded the page says **only the words found passages** and the list is the one *By words* gives; if no passage has the words, the list is the one *By meaning* gives; if neither list places anything it says **Neither list placed a passage…**. The facts are found by words, as in the other modes. Search operators are refused as in *By meaning*, with the same messages, and so are a phrase that cannot be compared and an embedder that cannot answer (**The embedder could not give a usable answer. Try again in a moment.** with **Try again**); the page never shows another mode's answer instead. What this mode is not: the combination is a rule on ranks, not a judgement of relevance; the embedder compares patterns of characters; no speed or size limit has been measured; and the Thai texts of this mode have not been reviewed by a native reader.

*Done when:* the passages and facts you wanted are listed, each with where it is and why it matched.

### Prepare a version for search

*Start from:* an open version ([Read a version](#read-a-version)), in the panel named **Search**, below **Terms matched to concepts** and above **Text**.

Preparing splits the version's parsed text into passages that a search can find: **Preparing a version splits its parsed text into passages that a search can find. It changes nothing in the document and calls no model.** It runs in the background, in the same separate worker that parses, and it needs two things first: a parse (**Parse this version first. Search reads the parsed text.**) and a subject for the document (**Assign this document to a subject first. A search is always inside one subject.** with **Go to the document to assign a subject**). Until both exist, the button is off.

1. Press **Prepare for search**. The status becomes **Waiting for the worker** (with **A background worker picks this up. If the status does not change, the worker may not be running.**), then **Preparing…**, then **Prepared for search**, with the time it finished. The page checks every few seconds and stops when it is done.
2. Press **Search this subject** to search the subject.

If it fails, the status is **Preparing failed** with a line that says why in words, and the button is **Try preparing again**; **Attempt 2** shows it is a retry. **Prepare again** repeats it for the same parse; nothing changes, and **This version is already prepared for search. Nothing changed.** says so.

**Once a version is prepared, this document’s subject can no longer be changed.** The panel says so before you prepare. Reassigning a prepared document is refused with **This document has been prepared for search, so its subject can no longer be changed.** If a document was assigned wrongly after it was prepared, upload the file again as a new document under the right subject, as with extracted facts. Preparing a version never changes the document, its facts, or any decision.

*Done when:* the panel says **Prepared for search** and a search of the subject finds words of the version.

### Embed a version for search by meaning

*Start from:* an open version that has been prepared for search, in the panel named **Search by meaning**, below **Search**.

Embedding turns each passage of the version into a vector, with a fake, test-only embedder that compares patterns of characters: **it does not understand words, languages, or medicine, it changes nothing in the document, and it calls no model.** It runs in the background, in the worker, and needs a preparation for search first (**Prepare this version for search first. Embedding reads its passages.**) and a subject. Press **Embed for search by meaning**: the status becomes **Waiting for the worker**, then **Embedding…**, then **Embedded**, with the embedder (**Embedder: fake-char-pattern@1 (fake-embedding)**) and the time it finished. **Search this subject** then opens the search already set to **By meaning**.

If the version was prepared again after it was embedded, the panel says **These vectors were made from an earlier preparation of this version for search, so a search by meaning does not read them. Embed again to include the current passages.**, and **Embed again** is the main action. If it fails, the status is **Embedding failed** with a line that says why, and the button is **Try embedding again**. **This version is already embedded. Nothing changed.** says that asking again changed nothing. **Once a version is embedded, this document’s subject can no longer be changed** (**This document has been embedded, so its subject can no longer be changed.**). The panel does not say whether the embedder is still the one the server now uses; that is not shown.

*Done when:* the panel says **Embedded** and a search of the subject, by meaning, lists passages of the version.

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
6. Optionally record the **Document date (optional)**: the date of the document, as you record it. Choose a
   **Precision** (**Not recorded**, **Year only**, **Year and month**, or **Full date**), then enter the date that
   appears. The form says **The date of the document, as you record it. Nothing checks it. It is the only date
   MedAtlas uses to work out times such as “two weeks ago”.**
7. Press **Upload**.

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
- The document date is optional. If you choose a precision you must enter a date: **Enter the document date, or
  choose “Not recorded”.** It must be a real date that is not in the future: **The document date is not valid.
  Enter a real date that is not in the future.** A year-only date is kept as a year, and a year and month as a
  month, never as a specific day.
- MedAtlas never fills in a document date: not from the time you upload, and not from the text of the document.
  A document uploaded without one has none.
- The date belongs to the version you upload it with. It cannot be added, changed, or removed afterwards (see
  [Add a new version](#add-a-new-version)), and the form does not carry it over to your next upload.

*Done when:* **Uploaded note.txt.** appears and the document is in the list.

### Browse and filter documents

*Start from:* **Documents** in the menu.

You will see a list, newest first, with **Document** (file name of the latest version, and the description if
there is one), **Subject**, **Type**, **Versions** (for example **2 versions**), and **Latest version added**.
A document with no subject shows **Unassigned** in the **Subject** column. Press a file name to open the
document, or a subject to open that subject.

The list holds the documents of research subjects and those with no subject; the documents of an evaluation subject are listed on that subject's page
([Evaluation subjects](#evaluation-subjects)).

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
  its **Document date** (or **Not recorded**), and its SHA-256 content hash, with **Read** and **Download**
  buttons.
- **Subject assignment**: the form to assign or reassign.
- **Assignment history**: every assignment so far.

A document of an evaluation subject has neither **New version** nor the **Subject assignment** form, and says why: **This document belongs to an evaluation subject, so it cannot get a new version or be moved to
another subject.** ([Evaluation subjects](#evaluation-subjects)). It can still be read, downloaded, and listed.

**All documents** returns to the list. If the document does not exist, the page says **Document not found**.

The SHA-256 hash is a fingerprint of the file's exact bytes. The page shows its first 12 characters (a screen
reader reads the whole hash). Two files with the same hash have identical contents.

### Add a new version

*Start from:* an open document, then **New version** next to **Versions**.

1. Choose a **File** (same rules as an upload).
2. Optionally record the **Document date (optional)** of this version, the same way as for an upload.
3. Press **Add version**.

You will see **Added version 2.** and the version appears at the bottom of the list. Earlier versions are not
changed and stay downloadable. The form stays open, and a note on the page says **Original files are never
changed. A new version is new bytes.**

Restrictions:

- A new version is new bytes. If any version of this document already has exactly these bytes, nothing is
  added: **These exact bytes are already stored as version 1. Nothing was added.**
- Each version has its own document date. A new version does not borrow the previous version's, and a version
  keeps the date it was uploaded with. So if you also entered a date for bytes that are already stored, it is
  not applied, and the page says so: **These exact bytes are already stored as version 1. Nothing was added, and
  the date you entered was not applied: a version keeps the date it was recorded with.**
- Adding a version does not change the document's type, description, or subject. The page title follows the
  latest version's file name.
- The same file rules apply as for an upload (file required, UTF-8 text or Markdown, not empty, size limit).
- A document of an evaluation subject never gets a new version, not even bytes it already has: the page offers no **New version**, and a request made another way is refused with **A document of an evaluation subject
  cannot get a new version.** ([Evaluation subjects](#evaluation-subjects)). A document of an ordinary subject, or with no subject, gets versions as described here.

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
- The version's document date, as a line above the parse status: **Document date as recorded: Mar 18, 2024. Times
  such as “two weeks ago” are worked out from it.** When none was recorded, the line says **No document date was
  recorded for this version, so times such as “two weeks ago” are kept as written and not worked out.**
- **Parsing**: where the latest parse of this version stands, with the one button that fits
  (see [Parse a version](#parse-a-version)).
- **Extraction** and **Facts found**, between the parsing status and the text
  (see [Extract facts](#extract-facts) and [Read the facts found](#read-the-facts-found)), and **Search**, the preparation of the version for search
  (see [Prepare a version for search](#prepare-a-version-for-search)).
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
- When you arrive from **Open in the document** in a [search](#search-a-subject), the passage you were sent to is brought into view, ruled off
  at its side, and labelled **Found by your search**. If it is far down a long document, the page loads the further pages until it reaches it. It marks the
  passage's whole part, not the words, and if that part is not in the text shown, nothing is marked.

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

### Extract facts

*Start from:* **Read** on a version, in the **Extraction** panel.

A model reads the parsed text and lists the conditions, measurements, medication statements, procedures, and events it
mentions. The panel says so: **A model reads the parsed text and lists the conditions, measurements, medication statements,
procedures, and events it mentions. Each result starts as an unverified suggestion with the exact words it came from. Only a person can verify,
correct, or reject one, on the Review page; MedAtlas never does. Nothing here is advice.** Like parsing, it runs in the
background in the worker, so the worker must be running. The facts listed below the panel can already have been decided
by a person, and each says so in its own label.

Before you can start:

- The version must be parsed. If it is not, the panel says **Parse this version first. Extraction reads the parsed
  text.** and the button is off.
- The document must have a subject, because every fact belongs to a subject. If it has none, the panel says **Assign
  this document to a subject first. Every fact belongs to a subject.** with a link, **Go to the document to assign a
  subject**, and the button is off.

1. Press **Extract facts**.
2. The status changes to **Waiting for the worker**, then **Extracting…**, then **Extracted**. The page checks by
   itself every two seconds.

| Status | Meaning | What to do |
|---|---|---|
| **Not extracted yet** | Nobody has asked for this version to be extracted | Press **Extract facts** |
| **Waiting for the worker** | The request is queued | Wait; if it never changes, ask whoever runs MedAtlas to start the worker |
| **Extracting…** | The worker is working on it | Wait |
| **Extracted** | The facts are listed under **Facts found** | Read them. **Extract again** is offered |
| **Extraction failed** | It did not work, and the page says why | Read the reason, then press **Try extracting again** |

After a run you see the **Model** (for example `replay · recorded-model-1`), when it was **Finished**, and three
counts: **Accepted** (proposals that passed every check), **Already known** (of those, how many matched a fact an
earlier extraction had already found, so nothing new was added), and **Rejected**. Rejected proposals quoted words that
are not in the document exactly once, or could not be used; the page says **Rejected proposals quoted words that are
not in the document exactly once, or could not be used. They were not saved.** A proposal is also rejected when it
states a value, unit, dose, status, or time that the words it quotes do not contain: MedAtlas never accepts a converted
value, a calculated dose, a status the document does not state, or a time the document does not contain. A rejected
proposal is never shown as a fact.

If the model's provider is `replay`, the page adds **This run used recorded sample answers, not a live model.** That is the
default: MedAtlas answers from a file of sample answers written for the sample documents, and a document that is not
in it fails with **The recorded sample answers have none for this document, so nothing was extracted.** A live model
is optional and has to be set up by whoever runs MedAtlas; its use sends the document's text off the computer, so
use it only with synthetic documents.

Why an extraction can fail, and what the page says:

| What the page says | What it means |
|---|---|
| **The document could not be read for extraction, or it no longer has a subject, so nothing was extracted.** | The stored text could not be read, or the document's subject changed while it ran (that case is tried again by itself) |
| **The document is too large to extract in one run.** | A section is over 20,000 characters or the document needs more than 40 passes. It is not cut. Not retried |
| **The model or prompt this run was queued for is not the one the worker has now.** | MedAtlas was reconfigured or updated after the request, for example while a request from an earlier version of MedAtlas was still waiting. Press **Try extracting again** |
| **The worker stopped before it finished.** | Make sure the worker is running, then press **Try extracting again** |
| **Something went wrong during extraction.** | An unexpected problem on every attempt. Try again later, or ask whoever runs MedAtlas |
| **The model service could not be used, so nothing was extracted.** | The service was unavailable or refused the request. Tried again by itself unless the key was refused |
| **The recorded sample answers have none for this document, so nothing was extracted.** | See above. Not retried |
| **The model declined to answer, so nothing was extracted.** | Not retried |
| **The model's answer could not be used, so nothing was extracted.** | The answer was not in the required form on every attempt |

*Extracting again.* Asking for an extraction again after MedAtlas or its instructions to the model have changed (for example, since procedures
and events were added) makes a **new** extraction beside the earlier one; the earlier one is kept. A result the model gives again unchanged is
not added a second time, it counts as **Already known**, and nothing a person decided about it changes (a verified fact stays verified, a
corrected one keeps the reviewer's wording, a rejected one stays rejected). Results of a kind the earlier extraction did not list are new facts.
**If the model words the same sentence differently the second time (for example, with a different certainty), the result appears as a new fact
beside the earlier one, not as a change to it**, and each is reviewed on its own. Only recorded sample answers have been used to check this; it
has not been checked with a live model.

A failed or partly failed extraction never leaves some facts behind: a run stores all of its facts or none.

**Extract again** is offered once a version is extracted. Asking again with the same model changes nothing: **This
version has already been extracted with this model. Nothing changed.** A different model (or a changed parse) is a new
extraction; facts it finds again are not duplicated, the earlier fact simply gains the new run as further
evidence (**Found by 2 extractions**). A version that was extracted before measurements and medication statements were
listed can be extracted again: its conditions are recognised and not duplicated, and the measurements and medication
statements are added. A fact's time is kept as it was first read: extracting again never changes it. Extracting again
never changes a decision either: a fact a person has verified, corrected, or rejected keeps its state, a rejected fact is
not brought back, and a fact that was decided and is found again only gains the new extraction as further evidence.

If no model is set up: **No AI model is configured, so extraction is not available.**

*Done when:* the status says **Extracted** and the facts appear under **Facts found**.

### Read the facts found

*Start from:* **Facts found**, below the **Extraction** panel.

**Facts found** lists what the extraction found, in the order it found them, under **Each fact is a suggestion from a
model, with the words in the document it points to. The label on each says whether a person has verified, corrected, or
rejected it. A medication statement or a planned procedure only reports what the document says: it is not an order.** Facts a
reviewer rejected are left out of this list, unless you tick **Include rejected facts** (they then show as **Rejected**). Once
an extraction has finished, a row of
buttons, **Show**, limits the list: **All**, **Conditions**, **Observations**, **Medication statements**, **Procedures**, or
**Events**. The chosen one is marked as pressed, and the buttons work from the keyboard. Each entry shows what kind of fact it is
(**Condition**, **Observation**, **Medication statement**, **Procedure**, or **Event**) and then:

- The condition, measurement, medicine, procedure, or event, worded as the document words it (abbreviations are not expanded, and
  nothing is converted).
- For an **observation**, the value and unit exactly as the document writes them (for example `118` and `g/L`, or `148/92`
  and `mmHg`, or `no growth` with no unit), and, when the document gives them, the **Reference range as stated** and the
  **Flag as stated**. MedAtlas does not convert units, does not decide whether a value is high or low, and does not read
  a range.
- For a **medication statement**, **Not an order.** followed by **A statement the document makes about a medicine. MedAtlas
  does not order, recommend, or check any medicine or dose.**, and the **Dose as stated**, **Route as stated**, and
  **Frequency as stated** when the document gives them, exactly as written. **Use as stated** says what the document
  says about taking the medicine, with the words that say it: for example **Taking, from the words “resumed”**,
  **Stopped, from the words “held”**, or **Planned, from the words “to start”**. When the document does not say
  whether a medicine is being taken, it says **The document does not say whether it is being taken**: a medicine that is
  only listed is not shown as taken.
- For a **procedure**, the words as written, and what the document says about it: **Past** for one the document presents as part of
  the person's past, **Planned** for one it says is to be done (with **Not an order.** followed by **A statement the document makes
  about a procedure that is planned. MedAtlas does not order, schedule, or recommend any procedure.**), **Negated** for one it says was
  not done or was declined, **Hypothetical** for one that is only possible. Whether it was done or is planned is that line, not a
  separate field. For an **event** (an admission, a discharge, a visit), the words as written. Neither has a kind or a place beyond
  the words.
- A line of what the document says about it, such as **Affirmed · About the subject · Current** or **Negated · About a
  family member · Past**. **Negated** means the document says it is absent or ruled out. The others are
  **Affirmed**; **About the subject**, **About a family member**, **About someone else**; **Current**, **Past**,
  **Planned**, **Hypothetical**.
- Three labels that are always present and mean different things: **AI-extracted** (a model proposed it, and it stays
  so after a person has decided about it), the verification label (**Unverified**: no person has checked it;
  **Verified**: a reviewer confirmed it against the document, which does not mean it is true; **Corrected**: a reviewer
  corrected it and the model's original is kept; **Rejected**: a reviewer rejected it and it is kept for the record),
  and the document's own certainty: **Stated**, **Hedged** (the document itself is unsure, for example “possible”), or
  **Unclear**. A fact a reviewer corrected also says **Revision 2. A reviewer corrected this fact. What it said when the
  model found it is kept in its history.** and shows what the reviewer wrote.
- **From the document:** the exact words it came from.
- For every kind but a condition, **When:**, the time it is said to apply (see below).
- **Review this fact**, a link to the fact on the [Review page](#review-facts), where a person decides about it.
- **View source**, which opens the paragraph with those words marked in place, where they are (**Location s1/p2**),
  **Where the time is stated** (the paragraph that gives the time, with those words marked, which may be a different
  paragraph, such as a **Collected** line above a table), the **Method** and **Model** that found it, when it was
  **Extracted**, and a one-line explanation of each label, and **See its full provenance**, a link to
  [where the fact came from](#see-where-a-fact-came-from). **Hide source** closes it. It also opens with the keyboard
  (Tab to it, then Enter or Space).

*The time.* A condition has no time. Every other kind shows **When:** and one of these, and they
are never merged:

| What it says | What it means |
|---|---|
| **Not stated in the document** | The document gives no time for it |
| A date, such as **Mar 4, 2024**, with **Date words, as the model gave them: “2024-03-04”** | The document states a date. It is shown to the precision it has: a year is shown as a year (**2023**) and a month as a month (**March 2024**), never as a made-up day. A span shows as **Mar 4, 2024 to Mar 10, 2024**, and “since 2019” as **From 2019, no end stated** |
| A date with **Worked out from “two weeks ago” and the document date Mar 18, 2024** | The document gives a relative time (for example “yesterday”, “two weeks ago”, “last month”, “last year”), and MedAtlas worked it out from the document date you recorded at upload. It shows the words and the date it used. A relative time covers the whole unit it names: a day, a week (Monday to Sunday), a month, or a year |
| **The model gave the time words “two weeks ago”, which MedAtlas could not turn into a date** | The document gives a time MedAtlas cannot place: a relative time with no recorded document date (or one too coarse for it, such as a month-only date and “yesterday”), a date that could mean two things (such as 03/04/2024), a season, a month with no year, another event (“on admission”, “after the surgery”), a length of time, or a date in another language. The model's wording of those words is kept (the document's own words are in the passage under **View source**) and nothing is guessed |

MedAtlas never uses the time you upload a document, or today's date, to work out a time. If the document is unsure of a
time, the entry says **The document is unsure of this time**; if it does not make a time clear, **The document does not
make this time clear**.

What you see when there are none, or when something is wrong:

- Never extracted: **No facts yet** with **Extract this version to list the conditions, measurements, and medication
  statements it mentions.**
- Extracted, but nothing found: **No facts found** with **The extraction ran and found nothing it could point to in the
  document.** This is a real result, not a failure.
- A kind is chosen and none of it was found: **None of this kind** with **The extraction found no fact of this kind in this
  version.** The buttons stay, so you can go back to **All**.
- Waiting or running: **The facts will appear here when extraction has finished.** If earlier facts exist, they
  stay and the page adds **A new extraction is running. This list updates when it finishes.**
- Loading: **Loading facts…**. If they cannot be loaded: **The facts could not be loaded. Try again.**
- A long list is loaded in pages: press **Load more**. With a kind chosen, the pages count only that kind.

What these facts are not:

- They are not diagnoses, and MedAtlas does not say what to do about any of them. A medication statement is never an
  order, a recommendation, or a check of a dose. A fact marked **Verified** is one a person confirmed against the
  document; it is still not a statement that the thing is true.
- A model can be wrong in ways nothing checks: it can mark a negated condition as present, miss a fact, list
  something that is not a condition, give a medicine a status the words only seem to suggest, attach a time to the wrong
  measurement, or repeat an order written inside the document. The checks only guarantee that the quoted words really are
  in the document, exactly once, and that a value, unit, dose, status, and time are words the quote contains. Always read
  the source. A person who verifies a fact has checked it against the document; MedAtlas does not check the person.
- The same words in one version are one fact, however many places say them. If a note repeats them (for example
  **no chest pain** in two paragraphs), you see one entry, and **View source** shows each place (**Found in 2 places in
  this version**). The exception is a measurement or medication statement with a different time: the same result under two
  collection dates is two entries, each with its own date. Another document of the same subject, or a later version of the
  same document, gets its own entry, even with the same words.

*Done when:* you can see each fact, its labels, its time where it has one, and the words in the document it points to.

### Review facts

*Start from:* **Review** in the menu, or **Review this fact** on any fact in [Read the facts found](#read-the-facts-found).

The **Review** page is where a person decides about what a model found. It says so: **Check what a model found against
the words in the document. You can verify a fact, correct it, reject it, or reopen an earlier decision, and every decision is
kept with your reason. Verified means you confirmed it against the document. It does not mean the statement is true, and
nothing here is advice.** Nothing is decided by opening a fact, reading it, or moving between facts: a decision is made only
when you press a button (or its key) and, for a correction or a rejection, give a reason. MedAtlas never verifies, corrects,
or rejects a fact by itself.

The queue lists the facts of research subjects. The facts of an evaluation subject are not in it ([Evaluation subjects](#evaluation-subjects)); open one from its subject's page.

You will see:

- **Show**: **To review**, **Verified**, **Corrected**, and **Rejected**, and **Kind**: **All**, **Conditions**,
  **Observations**, **Medication statements**, **Procedures**, and **Events**. The one chosen is marked as pressed. The choice is kept in the page's
  address, so you can bookmark it or use the browser's back button.
- A list of **Facts**, under **Facts the document itself is unsure of, or whose time could not be placed, come first.** Each
  entry shows the kind, the words, **From note.txt · SYN-0001**, and, when there is one, why it may deserve a closer look:
  **The document itself is unsure**, **The document does not make it clear**, **Its time could not be placed**, or **Its time
  is doubtful**. These come from the stored record, never from a score the model gave. In **To review**, entries with such a
  reason come first and the rest follow in the order they were extracted; in the other lists, in the order extracted. Press
  **Load more** for further entries.
- The first fact opens beside the list (below it on a phone). Under its title and **From note.txt, SYN-0001**, with **Open the
  document**, you see **Previous fact** and **Next fact**, the three labels (**AI-extracted**, the verification label, and the
  certainty) and any reasons, then two panes side by side when there is room: **What the model found** (marked **As the model
  found it**, or **As a reviewer corrected it (revision 2)**) and **In the document**, the paragraph the fact points to with the
  cited words marked, and, for every kind but a condition, **Where the time is stated**. **How it was found** opens the
  **Method** (the step that found it, with its version), the **Prompt** (the name and version of the instructions the model was
  given: its words are not shown), the **Model**, and when it was extracted; the three are different things, even when two
  of them have similar names. The facts page shows the method and the model but not the prompt. Then **Your decision** and
  **History**.
- Choosing a different fact moves the keyboard focus to its title.

**Verify.** Compare the fact with the words and press **Verify**. You see **Verified.** and the next fact opens. Press **Undo**
next to the message to reopen the fact you just decided.

**Reject.** Press **Reject…**, say why under **Reason** (**Say why, in a few words. It is kept with your decision.**), and press
**Reject fact**. A reason is required: **Give a reason.** You see **Rejected. It is kept for the record.** A rejected fact is
kept, shown under **Rejected**, left out of the facts of a version unless you tick **Include rejected facts**, and can be
reopened. Escape or **Cancel** closes the form without saving.

**Correct.** Press **Correct…**. The form **Correct this fact** starts from what the fact says now. Write what the document says:
for a condition, **Condition**; for a measurement, **What was measured**, **Value as written**, **Unit as written**, **Reference
range as stated**, and **Flag as stated**; for a medication statement, **Medicine**, **Dose as stated**, **Route as stated**,
**Frequency as stated**, and **Use as stated** (**The document does not say**, **Taking**, **Stopped**, or **Planned**, with
**Words that state it** whenever a status is chosen); for a procedure, **Procedure**; for an event, **Event**. Under **What the document says about it** you can change **Present or
absent**, **About whom**, **When**, and **How sure the document is**. Give a **Reason**, then press **Save correction**. You see
**Corrected. The model’s original is kept.** The reviewer's wording is saved as a new revision beside the model's original; the
quoted words and the time are not editable, and the form says so: **The time stays as it was read. If it is wrong, reject the
fact.** MedAtlas does not convert, calculate, or complete anything you write.

**Reopen.** A verified, corrected, or rejected fact offers only **Reopen** (it cannot be verified, corrected, or rejected again
until it is reopened). Press it and you see **Reopened. It is unverified again.** The fact returns to **To review**, and the
earlier decision stays in its history. A corrected fact keeps the reviewer's wording after it is reopened, and can be corrected
again.

**History.** Under **History** you see each decision (**Verified**, **Corrected**, **Rejected**, or **Reopened**) with who made
it (**Local user**, because MedAtlas has no sign-in), when, and the **Reason**. Once a fact has been corrected you also see
**Revisions**: **Revision 1, found by the model** and **Revision 2, written by a reviewer**, each with its words. Nothing in the
history can be edited or deleted.

**Keyboard shortcuts.** Open **Keyboard shortcuts** at the bottom of the page to see them: **J** next fact, **K** previous fact, **V** verify, **C**
correct, **R** reject, and **O** reopen. They work only when no text field is selected, do not work with Ctrl, Alt, Shift, or the
Command key held, and follow the physical key, so they work on a Thai keyboard layout. Every action also has a button.

If someone else decided the fact after you opened it, your decision is not saved: **This fact was decided somewhere else after
you opened it. The latest version is shown.** Look at the fact again and decide if you still want to. Pressing the same button
twice, or sending the same decision again, records it once.

What you see when there is nothing, or when something is wrong:

- **To review** with nothing in it: **Nothing left to review** with **Every fact found so far has been decided. New facts appear
  here after a version is extracted.** The other lists say **No verified facts**, **No corrected facts**, or **No rejected
  facts**, and a kind with none says **None of this kind**. With no fact chosen: **Choose a fact from the list to review it.**
- Loading: **Loading facts…**, **Loading the fact…**, **Loading the history…**. If one cannot be loaded: **The facts could not be
  loaded. Try again.**, **The fact could not be loaded. Try again.**, or **The history could not be loaded. Try again.**
- A decision that cannot be saved is explained in words: see [Messages and what to do](#messages-and-what-to-do).

What review is not:

- It is not a check by MedAtlas. A reviewer who verifies a fact says that, to their reading, the document says what the fact
  says. MedAtlas does not check the reviewer, does not say whether the statement is true, and gives no advice.
- A time cannot be corrected here. If the time of a measurement, medication statement, procedure, or event is wrong, reject the fact.
- There are no roles and no second opinion: whoever opens MedAtlas can decide, as the one local user.

*Done when:* the fact shows the label you chose (**Verified**, **Corrected**, or **Rejected**), or is back under **To review**
after a reopening, and **History** lists your decision.

### See where a fact came from

*Start from:* **See its full provenance**, the last line of the details that **View source** opens on a fact (on the facts of a version, on the
[Review page](#review-facts), and on the **Timeline**), or **See where this fact came from** on the [Data health](#data-health) page.

You will see **Where this fact came from**, with **The document it was found in, the words that support it, how it was found, and what people decided about
it. This page shows the record and changes nothing.** Under **On this page** are links that jump to each part. The parts are:

- **The fact**: what it says, with the three labels (**AI-extracted**, the verification label, and the document's certainty), **What the labels mean**, and
  **Review this fact**.
- **Source document**: the **File**, the **Version**, the **Type**, when it was **Added**, and the **Content hash (SHA-256)** with **Identifies the exact bytes of
  this version. A version never changes.** **Open this version** goes to the document.
- **Evidence**: each piece of the document's words the fact rests on, in the paragraph it is in with those words marked. Each says **Supports the fact** or
  **Where its time is stated**, where in the paragraph the words are (**Characters 17 to 40 of that passage**), and which extraction found them (**Found by**
  **Extraction 1**, a link to that extraction below). **The words in the document that this fact rests on. The application found each one in the document by searching; the model never gave a position.**
- **How it was found**: each extraction that found the fact, the one that created it first (**Extraction 1: created this fact**) and any later one
  (**Extraction 2: found it again**). Each shows the **Method** (for example `extract_facts 2`), the **Prompt** and **Model**, the **Status** (**Waiting**,
  **Running**, **Succeeded**, or **Failed** with an **Error code**), when it **Started** and **Finished**, its **Result** (for example **24 passed the checks (0
  matched facts already stored), 0 rejected**), and the **Document read** (the parse it read).
- Under each extraction, **Model calls given this passage**: the recorded calls that were given a paragraph the fact quotes, for example **1 of 3 calls in this
  extraction**. **These calls were given a paragraph this fact quotes. The record shows which calls saw the passage, not which one produced the fact.** Each
  shows **Attempt 1**, what happened (**Answered**, **The reply could not be read**, **The reply did not fit the expected format**, **The reply was read; some
  proposals were rejected**, **The model declined**, **The reply was too large to keep**, or **The provider failed**), **Reason codes**, **Tokens**, **Time taken**,
  when it was **Recorded**, and **The model’s reply**, which says **Kept for developers; never shown here**, **Cleared**, or **None was kept**. A retry says **A retry
  of the call before it**. If no call saw the passage: **No recorded call in this extraction was given this passage.**; if the extraction made none: **This extraction
  made no recorded calls.**
- **Review history**: each decision (who, when, the reason) and, once the fact was corrected, each revision, as on the Review page. **Nobody has decided this fact yet.**
  when nobody has.

You can open a fact in any state, a rejected one included. If the address is wrong, you see **This fact was not found**; if the record cannot be read, **The record
could not be loaded. Try again.**; while it waits, **Loading the record…**.

What this page is not:

- It does not say the fact is true or right, and it shows no advice. **Verified** still means a reviewer confirmed it against the document.
- It never shows what a model was given or answered, and no prompt text: only a record that a call was made and how it went. A model's reply is kept for
  developers and is not shown anywhere in the app.
- It cannot say which call produced a fact, because that is not recorded; it says which calls were given the paragraph.

*Done when:* you can say which document, which words, which extraction and model, and which decisions are behind the fact.

### Match terms to concepts

*Start from:* **Read** on a version, in the **Matching terms to concepts** panel, below **Facts found**.

The panel says: **For each wording in this version’s facts, MedAtlas first looks for a concept with the same words, or a synonym the
loaded terminology lists. Only the wordings left over are put to a model, which may choose only from the concepts it is shown; anything
it names that is not in that list is discarded. Every match starts as an unverified suggestion, and the fact’s own words are never
changed. Nothing here is advice.** Like parsing and extraction, it runs in the background in the worker, so the worker must be running.

Before you can start, the version must have facts and the terminology must be loaded (whoever runs MedAtlas loads it with `make
terminology`; see the [README](../README.md#first-run)). If it is not loaded the page says **No terminology is loaded yet, so there is
nothing to match to. Load it first (see the README).**, and a version with no facts says **This version has no facts to match yet. Extract
it first.** A document with no subject says **Assign this document to a subject first. Every fact belongs to a subject.**

1. Press **Match terms**.
2. The status changes to **Waiting for the worker**, then **Matching…**, then **Matched**. The page checks by itself every two seconds.

| Status | Meaning | What to do |
|---|---|---|
| **Not matched yet** | Nobody has asked for this version's terms to be matched | Press **Match terms** |
| **Waiting for the worker** | The request is queued | Wait; if it never changes, ask whoever runs MedAtlas to start the worker |
| **Matching…** | The worker is working on it | Wait |
| **Matched** | The matches are listed under **Terms matched to concepts** | Read them. **Match again** is offered |
| **Matching failed** | It did not work, and the page says why | Read the reason, then press **Try matching again** |

After a run you see the **Model** (for example `replay · recorded-model-1`), when it was **Finished**, and three counts: **Wordings
matched**, **Already mapped** (matches that already existed when the run finished, so nothing new was added), and **Discarded**
(suggestions the model made that were not in the list it was shown; the page says **Discarded suggestions named a concept that is not in
the list the model was shown. They were not saved.**). If the model's provider is `replay`, the page adds **This run used recorded sample
answers, not a live model.** The recorded answers exist for the sample documents only; for any other document, wordings the rules do not
match are put to the recorded answers, find none, and the run fails (below).

Why matching can fail, and what the page says:

| What the page says | What it means |
|---|---|
| **The document could not be read, or it no longer has a subject, so nothing was matched.** | The stored text could not be read, or the document's subject changed while it ran |
| **There are too many concepts to show a model at once, so nothing was matched.** | More than 300 concepts of one kind are loaded. Not retried |
| **The model, prompt, terminology, or facts have changed since this run was queued, so nothing was matched.** | Something the run depended on changed after the request: MedAtlas was reconfigured or updated (another model, prompt, or version), more terminology was loaded, or a fact of this version was corrected, rejected, reopened, or added. Nothing was stored. **Try matching again** queues a new run with what exists now; it can still fail for another reason |
| **The worker stopped before it finished.** | Make sure the worker is running, then press **Try matching again** |
| **Something went wrong while matching.** | An unexpected problem on every attempt. Try again later, or ask whoever runs MedAtlas |
| **The model service could not be used, so nothing was matched.** | The service was unavailable or refused the request |
| **The recorded sample answers have none for this request, so nothing was matched.** | See above. Not retried |
| **The model declined to answer, so nothing was matched.** | Not retried |
| **The model’s answer could not be used, so nothing was matched.** | The answer was not in the required form on every attempt |

A failed run stores no matches at all, not even the ones the rules could make. **Match again** with the same model changes nothing when
nothing has changed: **This version has already been matched with this model. Nothing changed.** If more terminology has been loaded since,
or a fact was corrected (or a rejected fact reopened), pressing it does new work: it matches only the wordings that have no match yet,
and the corrected fact's new words are among them. A decision is never changed by matching again, and a wording whose match you rejected is
not matched again (see [Review mappings](#review-mappings)). The recorded sample answers are keyed to the exact request, so after a
correction the run can fail with **The recorded sample answers have none for this request, so nothing was matched.** when other wordings
are still unmatched; a live model has no such limit.

*Terms matched to concepts.* Under the panel, the list **Terms matched to concepts** shows each match: the kind of wording (**Condition**,
**Measurement**, **Unit**, or **Medicine**), the fact's own words in quotes, the **Matched concept** with its name, its code, and its coding
system and version, and whether that system is a **Local sample, not a standard** or a **Subset of an external standard**. Beside them are
how it was found (**Same words as the concept**, **Listed synonym**, or **Suggested by AI**) and the verification label (**Unverified**,
**Verified**, or **Rejected**).

*Converted numbers.* A match to a unit the table knows may add a line such as **Computed: 90 mg/dL = 0.9 g/L. The stated number converted to
the standard unit of its kind. The stated number and unit stay as written; this is not stored and is only as reliable as the unit match.**
It shows the number and the unit it was computed from, then the result; the fact's own number and unit are not changed, and nothing is
saved. It never converts between kinds (it will not turn mg/dL into mmol/L). There is no such line when the unit is already the standard
one (g/L), when the table does not know the unit (for example mmol/mol, or a percentage), when the number is not a plain number (such as
a range), or when you rejected the match of that unit. A line that is there is only as reliable as the match beside it: while the
label says **Unverified**, it rests on a suggestion.

*Revisions.* A match belongs to the revision of the fact it was made for. If the fact was corrected after the match was made, the match is
kept as it was and is marked: **Earlier revision**, then **Made for revision 1 of the fact. The fact has since been corrected (now revision
2), so these words may differ from the fact as it stands. This mapping is kept as it was; it is not moved to the new words.** The match
made for the corrected fact says **For revision 2 of the fact, as a reviewer corrected it.** Both are listed, each against its own words.

Matches a reviewer rejected, and those of rejected facts, are left out unless you tick **Include rejected mappings**.
**Review this mapping** opens it on the Mapping review page. **Load more** shows further matches.

When there is nothing: **Nothing matched yet** (nothing has been asked for), **No wording was matched** (a run finished and no wording matched
a concept, or the model chose none; the facts are unchanged), or, while the worker is busy, **Matching is in progress. Results appear
here when it finishes.**

What matching is not:

- It is not a diagnosis and not a claim that anything is true. A concept is a code with a name; a match says the words and the concept
  seem to mean the same thing.
- It does not use the standard codes of any real vocabulary: the sample codes are invented for MedAtlas.
- A wording that is more general or more specific than every loaded concept stays unmatched, unless a model chooses one; and a model's
  choice is only a suggestion. A wording two concepts claim equally is left unmatched, never guessed.
- A unit is never put to a model; only the same spelling or a listed spelling matches.

*Done when:* the status says **Matched** and the matches appear under **Terms matched to concepts**.

### Review mappings

*Start from:* **Terminology** in the menu, then **Mapping review**, or **Review this mapping** on a match.

The **Mapping review** page says: **Check each match of a wording to a concept against the words in the document. Verify only what the
document supports; reject a match that does not fit. Nothing is verified for you.** Nothing is decided by opening a match or moving between
them: a decision is made only when you press a button and, for a rejection, give a reason. The list holds the matches of research subjects' facts; those of an evaluation subject are
not in it ([Evaluation subjects](#evaluation-subjects)).

You will see:

- **Show**: **To review**, **Verified**, and **Rejected**, and **Wording**: **All**, **Condition**, **Measurement**, **Unit**, and
  **Medicine**. The one chosen is marked as pressed, and is kept in the page's address.
- A list of **Mappings**, under **What a model suggested comes first, then what a listed synonym matched, then what matched the concept’s own
  words.** Each entry shows the kind, the fact's words, **Matched to Hypertension** (for example), how it was found, and **From
  note.txt · SYN-0001**.
- The first match opens beside the list (below it on a phone), with **Previous mapping** and **Next mapping**, and the title the fact's
  words. Under it: **The fact** (the fact as it was found, with its labels), **Matched concept** (the concept, its code and system, and
  one sentence on how it was found: no model took part, or **Nothing matched by rule, so a model chose this concept from the list it was
  shown. It is a suggestion: check it against the document.**), and **In the document**, the paragraph the fact points to with the cited
  words marked. **How it was found** opens the **Method**, the **Model**, and, for a model's suggestion, the **Prompt** (its name and
  version; its words are not shown). If the fact was corrected after the match was made, the page marks it **Earlier revision** with the
  sentence above, and the list shows the same mark beside the match, so a match of old words is not taken for a match of the fact as it
  stands.
- Then **Your decision** and **History**. Choosing a different match moves the keyboard focus to its title.

**Verify.** Compare the concept with the words and press **Verify**. You see **Verified.** and the next match opens. **Undo** reopens the
one you just decided.

**Reject.** Press **Reject…**, say why under **Reason**, and press **Reject mapping**. A reason is required: **Give a reason.** You see
**Rejected. It is kept for the record.** A rejected match is kept, shown under **Rejected**, left out of the usual lists, and the wording
stays unmatched. Escape or **Cancel** closes the form without saving.

The form says so: **A rejected mapping is kept for the record and left out of the usual lists. The wording stays unmapped, and it is not matched again for this revision of the fact: only correcting the fact gives it a new match. You can reopen the mapping.**

*Know this before you reject.* There is one match for each wording of each revision of a fact, and a rejected match still counts as
that wording's match. So after you reject a match, that wording of that revision is not matched again: pressing **Match again**
changes nothing for it, with the same model or another, and with more terminology loaded. There is no way to pick another concept for it
(below). The one way to a new match is a new revision of the fact: correct the fact's own words in **Review**, then press **Match
again** on the version. The new words get their own match, and the rejected one stays, marked **Earlier revision**. **Reopen** returns a
rejected match to **Unverified** with the same concept; it never changes it.

**Reopen.** A verified or rejected match offers only **Reopen**: **Reopened. It is unverified again.** The earlier decision stays in its
history.

A match cannot be corrected. Above the buttons the page says **Compare the concept with the words in the document. Verify only a concept that fits; if it does not, reject it. There is no way to pick another concept here.**

**History.** Under **History** you see each decision (**Verified**, **Rejected**, or **Reopened**) with who made it (**Local user**), when,
and the **Reason**. Nothing in it can be edited or deleted.

If someone else decided the match after you opened it, your decision is not saved: **This mapping was decided somewhere else after you
opened it. The latest version is shown.** Pressing the same button twice records the decision once.

When there is nothing: **Nothing left to review** (**Every mapping found so far has been decided. New ones appear here after a version’s terms are
matched.**), **No verified mappings**, **No rejected mappings**, or **None of this kind**. With none chosen: **Choose a mapping from the list to review it.**

What review is not: it is not a check by MedAtlas. A reviewer who verifies a match says that, to their reading, the concept fits the words
in the document. It does not say the statement is true, and it gives no advice. There are no roles and no second opinion, as for facts.
Deciding a match never changes the fact it is about: the fact keeps its own state and still waits for its own review.

*Done when:* the match shows the label you chose, or is back under **To review** after a reopening, and **History** lists your decision.

### Look up a concept

*Start from:* **Terminology** in the menu.

The page **Terminology** says what is loaded and lets you look a concept up: **The coding systems loaded for matching, and a way to look up
their concepts. A concept is a code with a name. Matching a wording to one is a suggestion until a person verifies it, and a local sample
is not a standard.** Two links above the page, **Concepts** and **Mapping review**, move between its two pages.

**Loaded systems** lists each system by name, with its code and version, whether it is a **Local sample, not a standard** or a **Subset of
an external standard**, how many concepts it holds (**47 concepts**), and its **Licence**. For the units (UCUM) the licence line carries the
copyright notice and the link to the UCUM licence, says an AI agent wrote the codes and names, that the codes were checked against the parts
of the official table (not against UCUM's full grammar) and that no person has reviewed them, and says that whether the file may be shared
is not settled. With nothing loaded you see **No terminology is
loaded** and how to load it.

Under **Look up a concept** type in **Search by name, synonym, or code**; narrow it with **Kind** (**Condition**, **Measurement**, **Medicine**,
or **Unit**) and **System**. Each result shows the concept's name, code, system, kind, and **Also written:** its listed synonyms. The
count is shown (**3 shown**), with **Load more** for further results. With nothing found you see **No concept matches** (**Try other
words, or remove a filter.**). This only lists what is loaded: it chooses nothing and matches nothing.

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
- The panel states that reassigning is only possible while nothing has been derived from the document. Extracting
  facts derives something: once a document has any fact (a condition, an observation, or a medication statement),
  reassigning it is refused with **This document already has extracted facts, so its subject can no longer be
  changed.** A rejected fact counts: rejecting a fact does not make the document free to reassign. Preparing a version for search stops it too: **This document has been
  prepared for search, so its subject can no longer be changed.** ([Prepare a version for search](#prepare-a-version-for-search)). Parsing alone does not stop
  a reassignment. If a document was assigned wrongly after facts were extracted,
  upload the file again as a new document under the right subject.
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
| **This document already has extracted facts, so its subject can no longer be changed.** | Reassigning a document that has facts | Upload the file again as a new document under the right subject |
| **This document has been prepared for search, so its subject can no longer be changed.** | Reassigning a document of which a version has been prepared for search | Upload the file again as a new document under the right subject |
| **Enter at least one word to look for. A phrase made only of exclusions or punctuation, or one over 200 characters, is not searched.** | Searching for words that contain no word to find | Type at least one word, without only a minus or punctuation |
| **The search could not be made. Try again.** | The search failed | Press **Try again** |
| **Parse this version first. Search reads the parsed text.** and **Assign this document to a subject first. A search is always inside one subject.** | Preparing a version that has no parse, or a document that has no subject | Parse the version, or assign the document |
| **Documents are attached to an evaluation subject only by the generator that made it.** | Uploading for, assigning to, or moving a document from an evaluation subject | Use a research subject |
| **A document of an evaluation subject cannot get a new version.** | A new version was requested for a document of an evaluation subject (the page does not offer it; this is the answer to a request made another way) | Use a research subject's document, or generate another batch |
| **Enter a seed: a whole number from 0 up.** | **Generate** with a seed that is empty, negative, or not a whole number | Enter a whole number from 0 up |
| **Enter a whole number from 1 to 25.** | **Generate** with **Subjects** outside 1 to 25 (**Documents per subject** says **1 to 8**) | Enter a number in range |
| **Those settings cannot be generated. Check the numbers and try again.** | The server refused the settings | Check the numbers |
| **The generator no longer makes the set this batch was made from, so the batch was not extended.** | A batch exists under the same settings but the generator has changed since | Choose another seed; ask whoever runs MedAtlas |
| **That batch no longer exists.** | The batch is gone | Return to **Synthetic data** |
| **Enter the document date, or choose “Not recorded”.** | **Upload** or **Add version** with a precision chosen and no date entered | Enter the date, or set **Precision** to **Not recorded** |
| **The document date is not valid. Enter a real date that is not in the future.** | The date does not fit its precision, is not a real date, or is in the future | Use a year as four digits, a month, or a full date, not in the future |
| **Parse this version first. Extraction reads the parsed text.** | Extracting a version that is not parsed | Parse it first |
| **Assign this document to a subject first. Every fact belongs to a subject.** | Extracting a document with no subject | Assign a subject on the document page |
| **No AI model is configured, so extraction is not available.** | Extraction was requested but MedAtlas has no model set up | Ask whoever runs MedAtlas |
| **This fact was decided somewhere else after you opened it. The latest version is shown.** | Someone decided the fact after you opened it | Read the fact as it is now and decide again if you still want to |
| **That decision is not possible for the fact as it is now.** | A decision the fact's state does not allow (for example verifying a fact that is already verified) | Read the fact as it is now; a decided fact must be reopened first |
| **Give a reason.** | **Reject fact** or **Save correction** with an empty reason | Say why, in a few words |
| **The correction changes nothing. Change something first.** | A correction the server finds identical to what the fact says now | Change something, or cancel |
| **Nothing has changed yet. Change something, or cancel.** | **Save correction** before anything was changed | Change something, or press **Cancel** |
| **Fill this in.** / **This is too long.** | A correction field that is required and empty, or longer than it may be | Fill it in, or shorten it |
| **Give the words that state it, or choose “The document does not say”.** | A medication status with no words that state it | Give the words, or choose **The document does not say** |
| **A correction needs its content.** / **Only a correction carries content.** / **The correction is for another kind of fact.** | A request the page does not make; shown if the server refuses one | Reload the page and try again |
| **The reason cannot be saved. Shorten it or remove unusual characters.** | A reason over 1000 characters or with a control character | Shorten it |
| **That fact no longer exists.** | The fact in the address does not exist | Go back to **Review** |
| **This fact was not found** | The fact in the address of **Where this fact came from** does not exist | Go back to the documents |
| **The record could not be loaded. Try again.** | The provenance of a fact could not be read | Press **Try again** |
| **The check could not be made. Try again.** | **Data health** could not run its checks | Press **Try again** |
| **The database schema is not up to date** | **Data health** while a migration has not been applied | Ask whoever runs MedAtlas to apply the pending migrations (`make migrate`) |
| **The timeline could not be loaded. Try again.** | The timeline could not be read | Press **Try again** |
| **The end date is before the start date, so the dates are not applied.** / **The date range ends before it starts.** | **From** is after **To** | Choose a **To** that is not before **From**, or **Clear filters** |
| **No terminology is loaded yet, so there is nothing to match to. Load it first (see the README).** | **Match terms** with no terminology loaded | Ask whoever runs MedAtlas to load it (`make terminology`) |
| **This version has no facts to match yet. Extract it first.** | **Match terms** on a version with no facts | Extract the version first |
| **This mapping was decided somewhere else after you opened it. The latest version is shown.** | Someone decided the match after you opened it | Read the match as it is now and decide again if you still want to |
| **That decision is not possible for the mapping as it is now.** | A decision the match's state does not allow | Read the match as it is now; a decided match must be reopened first |
| **That mapping no longer exists.** | The match in the address does not exist | Go back to **Mapping review** |
| **Some of the information is not valid. Check the fields and try again.** | The server rejected the request for another reason | Check the fields |
| **The server could not be reached. Check that the backend is running, then try again.** | Your browser got no response at all, for example because the connection dropped | Check your connection and that MedAtlas is running, then try again |
| **The request could not be completed. Try again.** | Any other failure, including a save attempted while the web app is running but its backend is stopped | Try again; if it keeps happening, check that the backend is running |
| **Subjects could not be loaded**, **Documents could not be loaded**, **The document could not be loaded**, **The version could not be loaded** | A list or page failed to load | Press **Try again** |
| **Something went wrong** with a line such as **The versions could not be loaded. Try again.**, **The history could not be loaded. Try again.**, or **The subjects could not be loaded. Try again.** | Part of a page (the versions, the history, or the subject list in an assignment form) failed to load | Press **Try again** |

Messages about parsing are explained in [Parse a version](#parse-a-version), messages about extraction in
[Extract facts](#extract-facts) and [Read the facts found](#read-the-facts-found), messages about matching terms in
[Match terms to concepts](#match-terms-to-concepts), and messages about search in [Search a subject](#search-a-subject) and
[Prepare a version for search](#prepare-a-version-for-search).

Nothing you enter is lost when an upload or save fails; correct the problem and press the button again.

## Current limitations

- *File types:* only UTF-8 text and Markdown. No PDFs, images, scans, or Word files.
- *Five kinds of fact:* MedAtlas lists the conditions, measurements (observations), medication statements,
  procedures, and events a model says a document mentions, with the time of each kind but a condition. It does not
  calculate doses, does not give a procedure a body site, an event kind, or a place, and does not summarise or interpret documents. It can match
  their words to concepts (see below), but only the sample codes and units that are loaded, and it never changes the
  fact's own words. Everything it lists starts unverified, and only a person can change that on the
  **Review** page. A condition has no time, so on the **Timeline** it is always under **Not placed in time**.
- *The timeline:* it shows at most 500 facts at once and says when it has cut the list. A time cannot be corrected, so a
  fact whose date is wrong can only be rejected. A time that looks forward (“in six weeks”), a range (“from 2019 to 2021”), and
  one that names another event stay as written under **Not placed in time**, so a planned procedure usually sits there. The
  picture is a pointer aid; the list is the full reading.
- *Times:* MedAtlas works out only the English date forms it lists above, and a relative time only from a document date
  recorded at upload. Everything else (an ambiguous numeric date, a season, a month with no year, another event, a Thai
  date) is kept as the document writes it and not worked out. A time given in a different paragraph than the result can
  be missed when that paragraph falls in a different pass of a long document, and then the whole entry is rejected.
- *The document date:* it is optional, as you record it, and nothing checks it. It can be entered only when a version
  is uploaded and cannot be added, changed, or removed afterwards. Versions uploaded before it existed, and versions
  uploaded without one, have none.
- *Extraction needs the worker, a parsed version, and a subject:* it runs only when you ask. By default it uses
  recorded sample answers that exist only for the sample documents; any other document needs a live model set up
  by whoever runs MedAtlas, which sends the text off the computer.
- *Parsing needs the worker:* a version is parsed only when you ask, and only while a worker is running. It is
  not done automatically on upload.
- *Reading is exact, not tidy:* Markdown is shown as typed, not rendered, and the line breaks of the original
  are kept. A file that was hard-wrapped at about 100 characters therefore shows ragged lines on a narrow
  screen. Plain-text documents have no sections.
- *No editing or deleting:* subjects, documents, versions, history entries, and parses cannot be edited or
  removed.
  To correct a subject's label or demographics, create a new subject and reassign documents to it.
- *Lists:* newest first only. The only filter is **All** / **Unassigned** / **Assigned** on the
  **Documents** page; the lists have no search or sorting (the [**Search**](#search-a-subject) of a subject looks inside its documents and facts), and subjects cannot be filtered.
- *Subject pickers* list only the 100 newest subjects. To put a document on an older subject, upload it
  from that subject's page.
- *Review is by one local user:* there is no sign-in, no role, and no second reviewer. Every decision is recorded as made by
  **Local user**, so the history cannot tell two people apart, and nothing stops the same person verifying their own
  correction. The assignment history does not record who acted.
- *Review cannot correct a time or the quoted words:* a correction changes the wording and what the document says about a fact,
  not the time or the words it points to. A fact with a wrong time can only be rejected. A decision cannot be deleted; reopen
  the fact and decide again, and the history keeps both. There is no review of document types, subject assignments, or
  anything but facts and the matches of their words to concepts.
- *Matching terms needs the worker, facts, a subject, and loaded terminology:* it runs only when you ask. The terminology is
  loaded by whoever runs MedAtlas (`make terminology`); until then nothing can be matched. What is loaded is a local sample whose
  codes are invented (not a standard) and a subset of common units: no SNOMED CT, LOINC, RxNorm, or ICD codes, and no hierarchies or
  links between concepts. By default the model is the recorded sample answers, which exist for the sample documents only.
- *Matches are exact, or by a listed synonym, or a model's suggestion:* a more specific or more general wording stays unmatched, a
  wording two concepts claim equally is left unmatched, and a suggestion can be a valid concept that is still the wrong one, which is
  why a person checks it. A unit is never put to a model.
- *Converted numbers* are shown only for the units in a fixed table, within one kind (never mg/dL to mmol/L), are not saved, are not
  shown for a unit match you rejected, and are only as reliable as the unit match. The stated number and unit are always kept as written.
- *A match cannot be corrected:* you can verify, reject, or reopen it, but not choose another concept. A rejected match blocks its
  wording for that revision of the fact for good; only a correction of the fact (a new revision) lets its new words be matched. A fact
  corrected after it was matched keeps the old match against its old words, marked **Earlier revision**, and its new words are matched the
  next time you press **Match again**.
- *The UCUM unit codes are licensed by someone else:* the units MedAtlas loads are a subset of UCUM, which is © Regenstrief Institute, Inc.
  and has its own licence. The **Licence** line on the **Terminology** page carries the notice and the link. Whether the subset may be
  shared beyond this project has not been settled, so treat this copy of MedAtlas as an internal project's. The codes were written by an
  AI agent and checked against the parts of the official table (not against UCUM's full grammar); they have had no review by a person.
- *Provenance and data health:* **Where this fact came from** shows the record and never what a model said; it says which recorded calls were given the
  paragraph a fact quotes, not which one produced it. **Data health** looks at the evidence and provenance records only, not at concept mappings, the stored
  bytes of a document, or whether an extraction is right, and says so on the page. It reads everything each time you ask, so it suits a small collection
  of documents. It reports and never repairs. A fact page shows the words in the document at the recorded position; a changed stored quote is found by **Data health**,
  not marked on the fact page.
- *Synthetic data:* generated documents are English, template-based, and invented; they are not realistic records and no model has been measured on them. An evaluation subject's documents cannot be moved or given a new version,
  and nothing can be added to its subject through the app (these rules are held by the application, and the database does not enforce them). **Extract facts** does not work on a generated document with the default offline model (it has recorded answers for the sample documents only).
  A request makes at most 25 subjects of at most 8 documents, and there is no limit on how many requests you make: there is no sign-in to say who may.
- *Search:* **By words** finds whole words, exactly: no stemming, no synonym or abbreviation, no spelling correction, and no meaning (“HTN” does not find “hypertension”). Capital and small letters count the same only for the
  letters of the Latin alphabet without marks, in the database as this project sets it up, so “CAFÉ” does not find “café”. Thai text is not cut into words: a Thai phrase is found only as the whole run of letters written between spaces
  or punctuation, so a search for “ไข้” does not find “มีไข้”. Punctuation decides what a word is: “chest-pain” is found by “chest”, “pain”, and “chest-pain”, but “chest/pain” is one word and a date such as
  “12-3-2024” is not read as a date. Only versions that have been prepared are searched for passages, and only the facts that exist: nothing is searched for you. A search lists the first 20 passages and the first 20 facts that match, and says when it has cut a list. A passage's link opens the latest parse of the version. A match is not an answer: it says nothing about whether a finding is present, true, or relevant, and what the
  search page's scores mean is only the order of one list. The measured quality of search is for invented, English documents and for the exact words a key gives (see *Retrieval baseline* in `docs/EVALUATION.md`) and says nothing about real records. **By meaning (test-only)** and **By words and meaning (test-only)** rank passages with a fake embedder that compares patterns of characters and does not understand words, languages, or medicine, so they do not remove the limits above, and what they print is not a probability, a clinical measurement, or evidence of relevance.
- *The development database of this copy (as recorded on 2026-11-04):* migrations 0015 to 0020 have been applied to it, and the sample set (`make seed`) was already loaded. A worker was run, and one invented
  document was prepared for search and embedded with the fake embedder; its subject was then searched with **By words**, **By meaning (test-only)**, and **By words and meaning (test-only)**. These were checks on
  invented data with a test-only embedder: they say nothing about a real model, about how good any search is, or about readiness for anything beyond local development. No terminology is loaded (`make terminology`
  has not been run, and whether the UCUM units may be loaded is the owner's decision), so nothing can be matched until it is, and no fact has been extracted in this database. The record is section 12 of
  `docs/runbooks/dev-db-m7-migration.md`. The worker, the API, and the web app are not left running: development has been on hold since 2026-11-04 (`docs/ROADMAP.md`, section 8), and each is started on
  purpose with `make worker`, `make api`, and `make web`; until a worker runs, a request that needs one stays at **Waiting for the worker**.
- *No accounts:* there is no sign-in. MedAtlas runs on one computer for one person.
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
| Extraction | การสกัดข้อมูล |
| Extract facts | สกัดข้อเท็จจริง |
| Facts found | ข้อเท็จจริงที่พบ |
| Condition | ภาวะ |
| Observation | ผลการวัดหรือการตรวจ |
| Medication statement | ข้อความเกี่ยวกับยา |
| Procedure | หัตถการ |
| Event | เหตุการณ์ |
| Not an order | ไม่ใช่คำสั่งใช้ยา (ยา); ไม่ใช่คำสั่ง (หัตถการ) |
| Timeline | ไทม์ไลน์ |
| Overview | ภาพรวม |
| In order | ตามลำดับเวลา |
| Search | ค้นหา |
| Search this subject | ค้นหาในบุคคลนี้ |
| In the documents | ในเอกสาร |
| Why it matched | เหตุที่ตรง |
| Prepare for search | เตรียมสำหรับการค้นหา |
| Prepared for search | เตรียมสำหรับการค้นหาแล้ว |
| Found by your search | พบจากการค้นหาของคุณ |
| Not placed in time | ยังไม่มีตำแหน่งในเวลา |
| Document date | วันที่ของเอกสาร |
| When | เมื่อ |
| Taking; Stopped; Planned | กำลังใช้; หยุดใช้; วางแผนจะใช้ |
| AI-extracted | สกัดโดย AI |
| Unverified | ยังไม่ได้ตรวจสอบ |
| Verified | ตรวจสอบแล้ว |
| Corrected | แก้ไขแล้ว |
| Rejected | ปฏิเสธแล้ว |
| Review | ตรวจทาน |
| Terminology | ศัพท์และรหัส |
| Concepts | แนวคิด |
| Mapping review | ตรวจทานการจับคู่ |
| Match terms | จับคู่ศัพท์ |
| Matched concept | แนวคิดที่จับคู่ |
| Measurement; Unit; Medicine | ผลการวัด; หน่วย; ยา |
| Local sample, not a standard | ชุดตัวอย่างในเครื่อง ไม่ใช่มาตรฐาน |
| Earlier revision | ฉบับแก้ไขก่อนหน้า |
| Computed: … | คำนวณได้: … |
| Same words as the concept | ใช้ถ้อยคำเดียวกับแนวคิด |
| Listed synonym | คำพ้องที่ระบุไว้ |
| Suggested by AI | เสนอโดย AI |
| To review | รอตรวจ |
| Verify | ยืนยัน |
| Correct… | แก้ไข… |
| Reject… | ปฏิเสธ… |
| Reopen | เปิดใหม่ |
| Undo | เลิกทำ |
| Your decision | การตัดสินของคุณ |
| History | ประวัติ |
| Stated; Hedged; Unclear | ระบุชัดเจน; ไม่แน่ใจ; ไม่ชัดเจน |
| View source | ดูต้นฉบับ |
| Affirmed; Negated | ยืนยันว่ามี; ปฏิเสธว่าไม่มี |
| Refresh | รีเฟรช |
| Load more | โหลดเพิ่มเติม |
| Try again | ลองอีกครั้ง |
| Data health | ความสมบูรณ์ของข้อมูล |
| Check again | ตรวจอีกครั้ง |
| All checks passed; Problems found | ผ่านการตรวจทั้งหมด; พบปัญหา |
| Where this fact came from | ที่มาของข้อเท็จจริงนี้ |
| Source document | เอกสารต้นฉบับ |
| Evidence | หลักฐาน |
| How it was found | วิธีที่พบ |
| Review history | ประวัติการตรวจสอบ |
| Synthetic data | ข้อมูลสังเคราะห์ |
| Generate a batch | สร้างชุดข้อมูล |
| Batch | ชุดข้อมูล |
| Seed | ค่า seed |
| Noise level | ระดับสัญญาณรบกวน |
| Evaluation subject | บุคคลสำหรับการประเมินผล |
| Complete | ครบถ้วน |

A subject is a synthetic person. In Thai the interface calls a subject “บุคคล” (person). A document is
assigned when a person has linked it to a subject.
