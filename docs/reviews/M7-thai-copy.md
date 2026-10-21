# M7 Thai copy: a checklist for a native-speaker review

**Status: NOT REVIEWED by a native Thai speaker.** Every Thai string below was written by an AI agent while M7 was built (three were edited by an agent afterwards: section 1). It was seen to
render in a real browser (Thai in light mode at 1280 px and in dark mode at 375 px) and was not read for naturalness, tone, or accuracy by anyone who reads Thai as a first
language. **Nothing here has been changed to make it look reviewed**: the tables are the current text, copied from
`web/src/core/i18n/locales/th.json` and `en.json` by a script. Apart from the three strings listed in section 1, no replacement Thai is proposed: writing it is the reviewer's job.

**Scope:** the 163 strings M7 added (every key that did not exist before M7; no earlier string was changed). They are the screens for
matching terms, the mappings of a version, the Terminology page and concept lookup, mapping review (verify, reject, reopen, history), the
earlier-revision mark, the converted number, and three error messages. The strings of the facts and review pages (M6) are not in scope
here, but M7 reuses their vocabulary (section 3), so a change to a shared word should be made in both places.

**Not clinical text.** MedAtlas is a research platform; none of this is advice. The review is about whether a reader understands what the
screen says and does not take a suggestion for a finding, a mapping for a diagnosis, or a computed number for a clinical value.

## What has been checked, and by whom

Automated checks are scripts and an agent's reading. **They are not a language review and do not replace one.**

| Check | By | State |
|---|---|---|
| Every key exists in `en.json` and `th.json`; placeholders and tags match | Script | Done (section 5) |
| This inventory equals the locale files, key by key, English and Thai exactly; and equals the set of keys M7 added | Script | Done (section 5) |
| Every key is used by a component | Script and reading | Done (section 5) |
| Search of all 163 strings for wording that promises a future feature or a guaranteed outcome ("yet", "will", "until", the Thai equivalents) | Script and an agent's reading | Done; two Thai strings were wrong against the accepted behaviour and were edited (section 1); the rest mirror an English "yet", "will", or "when" |
| The strings render in Thai in a real browser (light 1280 px, dark 375 px) | Agent, in M7 | Done; a look at layout, not at language |
| Targeted web tests pin the three edited strings and fail on the old ones | Agent | Done (section 5) |
| **Read by a person who reads Thai as a first language** | A person | **Not done** |
| **Native-speaker review and sign-off** | A person | **Not done** (the sign-off table below is empty) |

## How to use this

1. Read section 2 first: the strings whose wording matters most (★ in the tables).
2. Go through section 4 screen by screen. For each row write **OK**, or write what is wrong and the wording you would use. If a string is
   unclear without seeing the screen, run the application in Thai (the language switch, labelled Language) and open the page named under the
   table heading; `docs/PLAYBOOK.md` describes each of these pages in English.
3. Section 3 lists the Thai words M7 uses for the project's terms and how often. Say whether each word is right, and where two words are
   too alike to tell apart.
4. When you are done, fill in the sign-off and hand the table back. An agent then edits `th.json` (and `en.json` if the English changes),
   runs the web tests, and records the review in the milestone report. **Until the sign-off is filled in by a person, no document may say
   the Thai copy was reviewed.**

**Sign-off (to be filled in by the reviewer, not by an agent)**

| Reviewer | Date | Scope reviewed (whole document, or which sections) | Outcome |
|---|---|---|---|
| _not filled in_ | _not filled in_ | _not filled in_ | _not reviewed_ |

## 1. Strings an agent changed after M7 closed (not natively reviewed)

The post-M7 audit of 2026-10-21 found three strings that said something different from the accepted behaviour. An agent edited them,
minimally, and added tests that fail on the old text. **The Thai of all three is agent-written and unreviewed**, like the rest. To undo
one, put its `Before` text back in `web/src/core/i18n/locales/`; nothing else depends on the wording.

| Key | Before (M7 as committed) | After (now) | Why |
|---|---|---|---|
| `normalization.error.component_unavailable` | EN: The model or prompt this run was queued for is not the one the worker has now.<br>TH: โมเดลหรือพรอมต์ที่งานนี้รออยู่ไม่ตรงกับที่ตัวประมวลผลใช้อยู่ในตอนนี้ | EN: The model, prompt, terminology, or facts have changed since this run was queued, so nothing was matched.<br>TH: โมเดล พรอมต์ คลังศัพท์ หรือข้อเท็จจริงเปลี่ยนไปในระหว่างที่งานนี้รออยู่ จึงไม่ได้จับคู่ | The message named only the model and prompt. A queued run is also refused, before any model call, when terminology was loaded or a fact of the version was corrected, rejected, reopened, or added after the request, or when MedAtlas was updated (ADR-0020, *What asking again means*). The English now names the four things a reader can have changed, blames no component, and does not promise that trying again works. The Thai reuses the project's own words (the model, prompt, terminology, facts, "waiting", "so nothing was matched") |
| `mappingReview.decision.hintUnverified` | EN: Compare the concept with the words in the document. Verify only a concept that fits; if it does not, reject it. There is no way to pick another concept here.<br>TH: เทียบแนวคิดกับถ้อยคำในเอกสาร ยืนยันเฉพาะแนวคิดที่เหมาะสม ถ้าไม่เหมาะให้ปฏิเสธ ที่นี่ยังเลือกแนวคิดอื่นแทนไม่ได้ | EN: Compare the concept with the words in the document. Verify only a concept that fits; if it does not, reject it. There is no way to pick another concept here.<br>TH: เทียบแนวคิดกับถ้อยคำในเอกสาร ยืนยันเฉพาะแนวคิดที่เหมาะสม ถ้าไม่เหมาะให้ปฏิเสธ ที่นี่เลือกแนวคิดอื่นแทนไม่ได้ | The English says there is no way to choose another concept here; the Thai added a word meaning "not yet", which promises a feature the owner decided (D1) not to build. One word was removed |
| `mappingReview.decision.rejectNote` | EN: A rejected mapping is kept for the record and left out of the usual lists. The wording stays unmapped, and it is not matched again for this revision of the fact: only correcting the fact gives it a new match. You can reopen the mapping.<br>TH: การจับคู่ที่ปฏิเสธจะเก็บไว้เป็นบันทึกและไม่แสดงในรายการทั่วไป ถ้อยคำจะอยู่โดยไม่มีการจับคู่ และจะไม่ถูกจับคู่อีกสำหรับฉบับแก้ไขนี้ของข้อเท็จจริง ต้องแก้ไขข้อเท็จจริงจึงจะได้การจับคู่ใหม่ เปิดการจับคู่ใหม่ได้ | EN: A rejected mapping is kept for the record and left out of the usual lists. The wording stays unmapped, and it is not matched again for this revision of the fact: only correcting the fact gives it a new match. You can reopen the mapping.<br>TH: การจับคู่ที่ปฏิเสธจะเก็บไว้เป็นบันทึกและไม่แสดงในรายการทั่วไป ถ้อยคำจะอยู่โดยไม่มีการจับคู่ และจะไม่ถูกจับคู่อีกสำหรับฉบับแก้ไขนี้ของข้อเท็จจริง ต้องแก้ไขข้อเท็จจริงจึงจะได้การจับคู่ใหม่ เปิดการจับคู่นี้ใหม่ได้ | The last Thai sentence, right after "only correcting the fact gives a new match", could be read as "open a new mapping", which contradicts it. One demonstrative ("this") was added so it can only mean reopening this mapping |

**`component_unavailable`: the recommended pair and an alternative.**

Where it can occur: the same error code is used by three stages for their own reasons, and each stage has its own message. A *parse* run
fails it when its parser is gone ("The parser this run was queued for is no longer available."); an *extract* run when its model, prompt, or
code version differs ("The model or prompt this run was queued for is not the one the worker has now.", accurate for what a person can
change there, and left as it is); a *normalize* run for the reasons in the first row above, which is why only that message was rewritten.

| | English | Thai | Notes |
|---|---|---|---|
| **Recommended (now in the interface)** | The model, prompt, terminology, or facts have changed since this run was queued, so nothing was matched. | โมเดล พรอมต์ คลังศัพท์ หรือข้อเท็จจริงเปลี่ยนไปในระหว่างที่งานนี้รออยู่ จึงไม่ได้จับคู่ | Specific: a reader knows what to look at. Costs a longer sentence, and has to be extended if a sixth thing can ever change |
| Alternative, not in the interface | This run is out of date: something it depended on changed after it was queued, so nothing was matched. | สิ่งที่งานนี้ใช้เปลี่ยนไปในระหว่างที่รออยู่ จึงไม่ได้จับคู่ | Shorter and stays true when more is added; says less about what to check (the Playbook says it). The Thai is an unreviewed draft in the same vocabulary |

Neither wording says that **Try matching again** will work: it queues a new run under what exists then, which can fail for another reason.
Whether to keep the recommended pair, take the alternative, or write something else is the owner's and the reviewer's decision.

## 2. Look at these first

Strings where a misreading has a consequence: what a rejection does, what "verified" means, which revision a mapping belongs to, what a
converted number is, who made a suggestion. Each is marked ★ in section 4.

| Key | English | Thai (current) | What to check |
|---|---|---|---|
| ★ `mappingReview.decision.rejectNote` | A rejected mapping is kept for the record and left out of the usual lists. The wording stays unmapped, and it is not matched again for this revision of the fact: only correcting the fact gives it a new match. You can reopen the mapping. | การจับคู่ที่ปฏิเสธจะเก็บไว้เป็นบันทึกและไม่แสดงในรายการทั่วไป ถ้อยคำจะอยู่โดยไม่มีการจับคู่ และจะไม่ถูกจับคู่อีกสำหรับฉบับแก้ไขนี้ของข้อเท็จจริง ต้องแก้ไขข้อเท็จจริงจึงจะได้การจับคู่ใหม่ เปิดการจับคู่นี้ใหม่ได้ | **Edited in the post-M7 audit (section 1).** States the limitation the owner decided to keep (D1). Three things must come across and not blur: a rejected mapping is not matched again for this revision; only correcting the fact gives a new match; the rejected mapping itself can be reopened. Before, the last Thai sentence could be read as "open a new mapping" as well as "reopen the mapping", straight after a sentence saying a new match needs a correction; the audit added one word so that it points at *this* mapping. Does it now say only "reopen"? |
| ★ `mappingReview.decision.hintUnverified` | Compare the concept with the words in the document. Verify only a concept that fits; if it does not, reject it. There is no way to pick another concept here. | เทียบแนวคิดกับถ้อยคำในเอกสาร ยืนยันเฉพาะแนวคิดที่เหมาะสม ถ้าไม่เหมาะให้ปฏิเสธ ที่นี่เลือกแนวคิดอื่นแทนไม่ได้ | **Edited in the post-M7 audit (section 1).** The English says flatly that there is no way to choose another concept here, and the owner decided that this is not built and not planned (D1). Before, the Thai added a word meaning "not yet", which promises a feature; the audit removed that one word. Does the Thai now say it cannot be done here, without "yet" and without "never"? |
| ★ `mappings.earlier.badge` | Earlier revision | ฉบับแก้ไขก่อนหน้า | The mark for a mapping made for words the fact has since been corrected away from (D2). It must read as "an earlier *revision of the fact*", not as "an earlier correction of the mapping". |
| ★ `mappings.earlier.text` | Made for revision {{made}} of the fact. The fact has since been corrected (now revision {{current}}), so these words may differ from the fact as it stands. This mapping is kept as it was; it is not moved to the new words. | ทำไว้สำหรับฉบับแก้ไขที่ {{made}} ของข้อเท็จจริง ต่อมาข้อเท็จจริงถูกแก้ไขแล้ว (ตอนนี้เป็นฉบับที่ {{current}}) ถ้อยคำเหล่านี้จึงอาจต่างจากข้อเท็จจริงในปัจจุบัน การจับคู่นี้คงอยู่ตามเดิม ไม่ได้ย้ายไปยังถ้อยคำใหม่ | Explains the badge. Check that "kept as it was, not moved to the new words" is unambiguous and that "revision" here is the revision of the fact, in the same sense as on the facts and review pages. |
| ★ `mappings.revision` | For revision {{number}} of the fact, as a reviewer corrected it. | สำหรับฉบับแก้ไขที่ {{number}} ของข้อเท็จจริง ตามที่ผู้ตรวจสอบแก้ไข | Shown only for revision 2 and later. The Thai word for "revision" is the one the facts and review pages (M6) already use, which literally suggests a revised edition; revision 1 is the original reading and was not revised. Does "as a reviewer corrected it" read correctly? |
| ★ `mappings.quantity` | Computed: {{sourceValue}} {{sourceUnit}} = {{value}} {{unit}}. The stated number converted to the standard unit of its kind. The stated number and unit stay as written; this is not stored and is only as reliable as the unit match. | คำนวณได้: {{sourceValue}} {{sourceUnit}} = {{value}} {{unit}} คือตัวเลขที่ระบุไว้แปลงเป็นหน่วยมาตรฐานของประเภทนั้น ตัวเลขและหน่วยที่ระบุยังคงตามที่เขียนไว้ ค่านี้ไม่ได้บันทึกไว้ และเชื่อถือได้เท่ากับการจับคู่หน่วยเท่านั้น | A converted number, computed and not stored. In English it is two sentences; the Thai runs the equation into the next clause. It must read as "the number as stated, converted", must not read as a clinical statement, and must say that it is only as reliable as the unit match. |
| ★ `mappingReview.decision.verify` | Verify | ยืนยัน | "Verify" (the button) and "Verified" (the state) use two different Thai words, as on the facts review pages (M6). "Verified" here means only that a reviewer confirmed the concept fits the wording; it never means the statement is true. Do the two words together say "a person decided" without suggesting "correct" or "clinically validated"? |
| ★ `mappings.intro` | A wording a fact uses (a condition, a measurement and its unit, a medicine) can be matched to a concept in a loaded coding system. The fact’s own words stay as they are; a match adds a meaning beside them. Every match starts as a suggestion. Only a person can verify or reject one, on the Mapping review page; MedAtlas never does. | ถ้อยคำที่ข้อเท็จจริงใช้ (ภาวะ ผลการวัดและหน่วย หรือยา) จับคู่กับแนวคิดในระบบรหัสที่โหลดไว้ได้ ถ้อยคำเดิมของข้อเท็จจริงยังคงอยู่ตามเดิม การจับคู่เพียงเพิ่มความหมายไว้ข้างๆ การจับคู่ทุกรายการเริ่มต้นเป็นข้อเสนอ มีเพียงบุคคลเท่านั้นที่ยืนยันหรือปฏิเสธได้ ในหน้า “ตรวจทานการจับคู่” โดย MedAtlas ไม่ทำเอง | Says that only a person can verify or reject a match and that MedAtlas never does. Check the last clause (the name of the page, and "MedAtlas does not do it itself"). |
| ★ `mappingReview.decision.hintDecided` | This mapping has been decided. Reopen it to decide again; the earlier decision is kept. | การจับคู่นี้ได้รับการตัดสินแล้ว เปิดใหม่เพื่อตัดสินอีกครั้ง การตัดสินก่อนหน้ายังเก็บไว้ | Says the earlier decision is kept when a mapping is reopened. Check that it does not read as "the decision is deleted". |
| ★ `mappings.method.ai_suggested` | Suggested by AI | เสนอโดย AI | How a match was found: suggested by AI. It must read as a suggestion to be checked, not as a finding. |
| ★ `mappingReview.detail.how.ai_suggested` | Nothing matched by rule, so a model chose this concept from the list it was shown. It is a suggestion: check it against the document. | ไม่มีสิ่งใดตรงตามกฎ โมเดลจึงเลือกแนวคิดนี้จากรายการที่แสดงให้ดู นี่เป็นข้อเสนอ โปรดเทียบกับเอกสาร | Explains an AI-suggested match: "nothing matched by rule, so a model chose this concept from the list it was shown. It is a suggestion: check it against the document." |
| ★ `terminology.systems.licence` | Licence | สิทธิ์การใช้ | The label of the line that carries the UCUM copyright notice and licence link. The Thai word may read as "usage rights" rather than "licence"; is it right for a legal notice? |
| ★ `terminology.kind.local_sample` | Local sample, not a standard | ชุดตัวอย่างในเครื่อง ไม่ใช่มาตรฐาน | "Local sample, not a standard": a sample *invented by MedAtlas*. The Thai wording may read as "a sample stored on this machine". Does it say the codes are invented for the project? |
| ★ `normalization.discarded` | Discarded | ทิ้ง | A label beside a count: how many AI answers were thrown away because they named a concept that was not in the list. The Thai is a bare verb; does it work as a label, and does it say "were discarded"? |
| ★ `normalization.error.component_unavailable` | The model, prompt, terminology, or facts have changed since this run was queued, so nothing was matched. | โมเดล พรอมต์ คลังศัพท์ หรือข้อเท็จจริงเปลี่ยนไปในระหว่างที่งานนี้รออยู่ จึงไม่ได้จับคู่ | **Rewritten in the post-M7 audit (section 1).** It used to name only the model and prompt. Check that it names everything that can change, does not blame the worker, and does not promise that trying again will work. |
| ★ `mappingReview.detail.from` | From {{file}}, {{subject}} | จาก {{file}} {{subject}} | The English separates the file and the subject with a comma; the Thai has no separator. Does "file subject" run together? |
| ★ `mappings.field.condition_text` | Condition | ภาวะ | A word used as a filter and a label for the four kinds of wording (condition, measurement, unit, medicine). |
| ★ `terminology.intro` | The coding systems loaded for matching, and a way to look up their concepts. A concept is a code with a name. Matching a wording to one is a suggestion until a person verifies it, and a local sample is not a standard. | ระบบรหัสที่โหลดไว้สำหรับจับคู่ และวิธีค้นหาแนวคิดในระบบเหล่านั้น แนวคิดคือรหัสที่มีชื่อ การจับคู่ถ้อยคำกับแนวคิดเป็นเพียงข้อเสนอจนกว่าบุคคลจะยืนยัน และชุดตัวอย่างในเครื่องไม่ใช่มาตรฐาน | Introduces "concept" (a code with a name) and says a local sample is not a standard. Check the Thai word for "concept" in this setting and the last clause. |
| ★ `normalization.intro` | For each wording in this version’s facts, MedAtlas first looks for a concept with the same words, or a synonym the loaded terminology lists. Only the wordings left over are put to a model, which may choose only from the concepts it is shown; anything it names that is not in that list is discarded. Every match starts as an unverified suggestion, and the fact’s own words are never changed. Nothing here is advice. | สำหรับถ้อยคำแต่ละรายการในข้อเท็จจริงของเวอร์ชันนี้ MedAtlas จะหาแนวคิดที่ใช้ถ้อยคำเดียวกัน หรือคำพ้องที่คลังศัพท์ที่โหลดไว้ระบุก่อน เฉพาะถ้อยคำที่เหลือเท่านั้นที่ส่งให้โมเดล ซึ่งเลือกได้จากแนวคิดที่แสดงให้ดูเท่านั้น สิ่งที่โมเดลระบุนอกรายการนั้นจะถูกทิ้ง การจับคู่ทุกรายการเริ่มต้นเป็นข้อเสนอที่ยังไม่ได้ตรวจสอบ และถ้อยคำเดิมของข้อเท็จจริงจะไม่ถูกเปลี่ยน ไม่มีสิ่งใดที่นี่เป็นคำแนะนำ | The longest explanatory text. Says rules first, then a model that may only choose from a shown list, that anything outside the list is discarded, and that nothing is advice. |
| ★ `mappingReview.empty.rejected.description` | Mappings you reject are kept here for the record, where you can reopen them. | การจับคู่ที่คุณปฏิเสธจะเก็บไว้ที่นี่เป็นบันทึก และเปิดใหม่ได้ | Says rejected mappings are kept for the record and can be reopened. |

## 3. The project's terms in Thai, as used

A count of how many of the 163 M7 strings contain each Thai word, and how many of the other (earlier) strings do. A word that is also used
by earlier milestones was chosen there first; M7 followed it.

| Thai word | Meaning it carries | M7 strings | Earlier strings |
|---|---|---|---|
| จับคู่ | match / mapping (the process and the result) | 68 | 0 |
| แนวคิด | concept | 29 | 0 |
| ถ้อยคำ | wording | 17 | 10 |
| ข้อเท็จจริง | fact | 10 | 48 |
| ฉบับแก้ไข | revision | 4 | 5 |
| ยืนยัน | verify (the action); also "confirm" | 6 | 8 |
| ตรวจสอบ | verified / unverified (the state) | 6 | 28 |
| ตรวจทาน | review (the page's name) | 5 | 5 |
| ปฏิเสธ | reject | 12 | 21 |
| เปิดใหม่ | reopen | 6 | 9 |
| ตัวประมวลผล | worker | 3 | 8 |
| โมเดล | model | 16 | 25 |
| พรอมต์ | prompt | 2 | 2 |
| คลังศัพท์ | terminology (the loaded set) | 7 | 0 |
| ระบบรหัส | coding system | 5 | 0 |
| คำพ้อง | synonym | 6 | 0 |
| ข้อเสนอ | suggestion | 5 | 3 |
| ทิ้ง | discard | 3 | 0 |

Points for the reviewer, from the table (facts, not judgments):

- **Words with no earlier use are new in M7 and have no precedent to match:** the words for match/mapping, concept, terminology (the loaded
  set), coding system, synonym, and discard (the rows above with 0 earlier strings). These deserve the closest look.
- **One Thai word covers two English ideas.** "Match" (running the matching, the button **Match terms**) and "mapping" (the result, each
  row of the list) are both rendered with the same word. Can a reader tell the process from the result?
- **Three near neighbours are used for three jobs:** the verb for **Verify** (the button), a different word for **Verified** (the state, as on
  the review pages of facts), and a third for **review** (the page's name). Are they too alike?
- **The word for "revision"** is the one used on the facts pages for "Revision 1", "Revision 2"; M7 follows it.
- **The word for "worker"** (the background process) is the one already used on the processing pages.
- **"Concept"** is rendered with one word throughout. Is it the word a Thai reader of medical terminology would expect?

## 4. Every string, by screen

★ = also listed in section 2. The line under each heading names the screen; the keys are for whoever edits the file. **Verdict** is for the reviewer.

### Navigation

The top navigation bar.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `nav.terminology` | Terminology | ศัพท์และรหัส | |

### Matching terms (version page)

A document's version page, the section "Matching terms to concepts" with the button **Match terms**.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `normalization.heading` | Matching terms to concepts | การจับคู่ศัพท์กับแนวคิด | |
| ★ | `normalization.intro` | For each wording in this version’s facts, MedAtlas first looks for a concept with the same words, or a synonym the loaded terminology lists. Only the wordings left over are put to a model, which may choose only from the concepts it is shown; anything it names that is not in that list is discarded. Every match starts as an unverified suggestion, and the fact’s own words are never changed. Nothing here is advice. | สำหรับถ้อยคำแต่ละรายการในข้อเท็จจริงของเวอร์ชันนี้ MedAtlas จะหาแนวคิดที่ใช้ถ้อยคำเดียวกัน หรือคำพ้องที่คลังศัพท์ที่โหลดไว้ระบุก่อน เฉพาะถ้อยคำที่เหลือเท่านั้นที่ส่งให้โมเดล ซึ่งเลือกได้จากแนวคิดที่แสดงให้ดูเท่านั้น สิ่งที่โมเดลระบุนอกรายการนั้นจะถูกทิ้ง การจับคู่ทุกรายการเริ่มต้นเป็นข้อเสนอที่ยังไม่ได้ตรวจสอบ และถ้อยคำเดิมของข้อเท็จจริงจะไม่ถูกเปลี่ยน ไม่มีสิ่งใดที่นี่เป็นคำแนะนำ | |
|  | `normalization.status.none` | Not matched yet | ยังไม่ได้จับคู่ | |
|  | `normalization.status.queued` | Waiting for the worker | รอตัวประมวลผล | |
|  | `normalization.status.running` | Matching… | กำลังจับคู่… | |
|  | `normalization.status.succeeded` | Matched | จับคู่แล้ว | |
|  | `normalization.status.failed` | Matching failed | จับคู่ไม่สำเร็จ | |
|  | `normalization.attempt` | Attempt {{number}} | ครั้งที่ {{number}} | |
|  | `normalization.queuedHint` | A background worker picks this up. If the status does not change, the worker may not be running. | ตัวประมวลผลเบื้องหลังจะรับงานนี้ หากสถานะไม่เปลี่ยน ตัวประมวลผลอาจไม่ได้ทำงานอยู่ | |
|  | `normalization.model` | Model | โมเดล | |
|  | `normalization.finished` | Finished | เสร็จเมื่อ | |
|  | `normalization.matched` | Wordings matched | ถ้อยคำที่จับคู่ได้ | |
|  | `normalization.alreadyMapped` | Already mapped | มีการจับคู่อยู่แล้ว | |
| ★ | `normalization.discarded` | Discarded | ทิ้ง | |
|  | `normalization.discardedHint` | Discarded suggestions named a concept that is not in the list the model was shown. They were not saved. | ข้อเสนอที่ถูกทิ้งระบุแนวคิดที่ไม่อยู่ในรายการที่แสดงให้โมเดลดู จึงไม่ได้บันทึกไว้ | |
|  | `normalization.recordedNote` | This run used recorded sample answers, not a live model. | การจับคู่ครั้งนี้ใช้คำตอบตัวอย่างที่บันทึกไว้ ไม่ได้ใช้โมเดลจริง | |
|  | `normalization.start` | Match terms | จับคู่ศัพท์ | |
|  | `normalization.again` | Match again | จับคู่อีกครั้ง | |
|  | `normalization.retry` | Try matching again | ลองจับคู่อีกครั้ง | |
|  | `normalization.starting` | Starting… | กำลังเริ่ม… | |
|  | `normalization.alreadyDone` | This version has already been matched with this model. Nothing changed. | เวอร์ชันนี้ถูกจับคู่ด้วยโมเดลนี้แล้ว ไม่มีอะไรเปลี่ยนแปลง | |
|  | `normalization.loading` | Loading… | กำลังโหลด… | |
|  | `normalization.loadError` | The matching status could not be loaded. Try again. | โหลดสถานะการจับคู่ไม่ได้ ลองอีกครั้ง | |
|  | `normalization.error.source_unavailable` | The document could not be read, or it no longer has a subject, so nothing was matched. | อ่านเอกสารไม่ได้ หรือเอกสารไม่มีบุคคลแล้ว จึงไม่ได้จับคู่ | |
|  | `normalization.error.limit_exceeded` | There are too many concepts to show a model at once, so nothing was matched. | มีแนวคิดมากเกินกว่าจะแสดงให้โมเดลดูในครั้งเดียว จึงไม่ได้จับคู่ | |
| ★ | `normalization.error.component_unavailable` | The model, prompt, terminology, or facts have changed since this run was queued, so nothing was matched. | โมเดล พรอมต์ คลังศัพท์ หรือข้อเท็จจริงเปลี่ยนไปในระหว่างที่งานนี้รออยู่ จึงไม่ได้จับคู่ | |
|  | `normalization.error.worker_lost` | The worker stopped before it finished. | ตัวประมวลผลหยุดทำงานก่อนที่จะเสร็จ | |
|  | `normalization.error.internal_error` | Something went wrong while matching. | เกิดข้อผิดพลาดระหว่างจับคู่ | |
|  | `normalization.error.provider_unavailable` | The model service could not be used, so nothing was matched. | ใช้บริการโมเดลไม่ได้ จึงไม่ได้จับคู่ | |
|  | `normalization.error.no_recorded_response` | The recorded sample answers have none for this request, so nothing was matched. | คำตอบตัวอย่างที่บันทึกไว้ไม่มีคำตอบสำหรับคำขอนี้ จึงไม่ได้จับคู่ | |
|  | `normalization.error.model_refused` | The model declined to answer, so nothing was matched. | โมเดลปฏิเสธที่จะตอบ จึงไม่ได้จับคู่ | |
|  | `normalization.error.model_output_invalid` | The model’s answer could not be used, so nothing was matched. | นำคำตอบของโมเดลไปใช้ไม่ได้ จึงไม่ได้จับคู่ | |

### Mappings on a version

A document's version page, the list "Terms matched to concepts" (each row is one mapping).

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `mappings.heading` | Terms matched to concepts | ศัพท์ที่จับคู่กับแนวคิด | |
| ★ | `mappings.intro` | A wording a fact uses (a condition, a measurement and its unit, a medicine) can be matched to a concept in a loaded coding system. The fact’s own words stay as they are; a match adds a meaning beside them. Every match starts as a suggestion. Only a person can verify or reject one, on the Mapping review page; MedAtlas never does. | ถ้อยคำที่ข้อเท็จจริงใช้ (ภาวะ ผลการวัดและหน่วย หรือยา) จับคู่กับแนวคิดในระบบรหัสที่โหลดไว้ได้ ถ้อยคำเดิมของข้อเท็จจริงยังคงอยู่ตามเดิม การจับคู่เพียงเพิ่มความหมายไว้ข้างๆ การจับคู่ทุกรายการเริ่มต้นเป็นข้อเสนอ มีเพียงบุคคลเท่านั้นที่ยืนยันหรือปฏิเสธได้ ในหน้า “ตรวจทานการจับคู่” โดย MedAtlas ไม่ทำเอง | |
|  | `mappings.caption` | Mappings of this version | การจับคู่ของเวอร์ชันนี้ | |
|  | `mappings.includeRejected` | Include rejected mappings | รวมการจับคู่ที่ถูกปฏิเสธ | |
|  | `mappings.loading` | Loading mappings… | กำลังโหลดการจับคู่… | |
|  | `mappings.error` | The mappings could not be loaded. Try again. | โหลดการจับคู่ไม่ได้ ลองอีกครั้ง | |
|  | `mappings.pending` | Matching is in progress. Results appear here when it finishes. | กำลังจับคู่ ผลจะแสดงที่นี่เมื่อเสร็จ | |
|  | `mappings.updating` | Matching is in progress. This list updates when it finishes. | กำลังจับคู่ รายการนี้จะอัปเดตเมื่อเสร็จ | |
|  | `mappings.empty.title` | Nothing matched yet | ยังไม่มีการจับคู่ | |
|  | `mappings.empty.description` | Once terminology is loaded, use the button above to match the wordings of this version’s facts to concepts. | เมื่อโหลดคลังศัพท์แล้ว ใช้ปุ่มด้านบนเพื่อจับคู่ถ้อยคำของข้อเท็จจริงในเวอร์ชันนี้กับแนวคิด | |
|  | `mappings.emptyAfterRun.title` | No wording was matched | ไม่มีถ้อยคำที่จับคู่ได้ | |
|  | `mappings.emptyAfterRun.description` | No wording of this version’s facts matched a concept in the loaded terminology, or the model chose none. The facts are unchanged. | ไม่มีถ้อยคำของข้อเท็จจริงในเวอร์ชันนี้ที่ตรงกับแนวคิดในคลังศัพท์ที่โหลดไว้ หรือโมเดลไม่เลือกรายการใด ข้อเท็จจริงไม่เปลี่ยนแปลง | |
| ★ | `mappings.field.condition_text` | Condition | ภาวะ | |
|  | `mappings.field.observation_name` | Measurement | ผลการวัด | |
|  | `mappings.field.observation_unit` | Unit | หน่วย | |
|  | `mappings.field.medication_substance` | Medicine | ยา | |
|  | `mappings.concept` | Matched concept | แนวคิดที่จับคู่ | |
| ★ | `mappings.revision` | For revision {{number}} of the fact, as a reviewer corrected it. | สำหรับฉบับแก้ไขที่ {{number}} ของข้อเท็จจริง ตามที่ผู้ตรวจสอบแก้ไข | |
| ★ | `mappings.quantity` | Computed: {{sourceValue}} {{sourceUnit}} = {{value}} {{unit}}. The stated number converted to the standard unit of its kind. The stated number and unit stay as written; this is not stored and is only as reliable as the unit match. | คำนวณได้: {{sourceValue}} {{sourceUnit}} = {{value}} {{unit}} คือตัวเลขที่ระบุไว้แปลงเป็นหน่วยมาตรฐานของประเภทนั้น ตัวเลขและหน่วยที่ระบุยังคงตามที่เขียนไว้ ค่านี้ไม่ได้บันทึกไว้ และเชื่อถือได้เท่ากับการจับคู่หน่วยเท่านั้น | |
| ★ | `mappings.earlier.badge` | Earlier revision | ฉบับแก้ไขก่อนหน้า | |
| ★ | `mappings.earlier.text` | Made for revision {{made}} of the fact. The fact has since been corrected (now revision {{current}}), so these words may differ from the fact as it stands. This mapping is kept as it was; it is not moved to the new words. | ทำไว้สำหรับฉบับแก้ไขที่ {{made}} ของข้อเท็จจริง ต่อมาข้อเท็จจริงถูกแก้ไขแล้ว (ตอนนี้เป็นฉบับที่ {{current}}) ถ้อยคำเหล่านี้จึงอาจต่างจากข้อเท็จจริงในปัจจุบัน การจับคู่นี้คงอยู่ตามเดิม ไม่ได้ย้ายไปยังถ้อยคำใหม่ | |
|  | `mappings.reviewLink` | Review this mapping | ตรวจทานการจับคู่นี้ | |
|  | `mappings.method.label` | How it was found | พบได้อย่างไร | |
|  | `mappings.method.exact` | Same words as the concept | ใช้ถ้อยคำเดียวกับแนวคิด | |
|  | `mappings.method.rule` | Listed synonym | คำพ้องที่ระบุไว้ | |
| ★ | `mappings.method.ai_suggested` | Suggested by AI | เสนอโดย AI | |

### Terminology page

The page **Terminology**: loaded systems and **Look up a concept**.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `terminology.heading` | Terminology | ศัพท์และรหัส | |
| ★ | `terminology.intro` | The coding systems loaded for matching, and a way to look up their concepts. A concept is a code with a name. Matching a wording to one is a suggestion until a person verifies it, and a local sample is not a standard. | ระบบรหัสที่โหลดไว้สำหรับจับคู่ และวิธีค้นหาแนวคิดในระบบเหล่านั้น แนวคิดคือรหัสที่มีชื่อ การจับคู่ถ้อยคำกับแนวคิดเป็นเพียงข้อเสนอจนกว่าบุคคลจะยืนยัน และชุดตัวอย่างในเครื่องไม่ใช่มาตรฐาน | |
|  | `terminology.nav.label` | Terminology pages | หน้าเกี่ยวกับศัพท์และรหัส | |
|  | `terminology.nav.concepts` | Concepts | แนวคิด | |
|  | `terminology.nav.review` | Mapping review | ตรวจทานการจับคู่ | |
|  | `terminology.system` | {{name}} version {{version}} | {{name}} เวอร์ชัน {{version}} | |
| ★ | `terminology.kind.local_sample` | Local sample, not a standard | ชุดตัวอย่างในเครื่อง ไม่ใช่มาตรฐาน | |
|  | `terminology.kind.external_subset` | Subset of an external standard | ส่วนย่อยของมาตรฐานภายนอก | |
|  | `terminology.domain.condition` | Condition | ภาวะ | |
|  | `terminology.domain.observation` | Measurement | ผลการวัด | |
|  | `terminology.domain.substance` | Medicine | ยา | |
|  | `terminology.domain.unit` | Unit | หน่วย | |
|  | `terminology.systems.heading` | Loaded systems | ระบบรหัสที่โหลดไว้ | |
|  | `terminology.systems.loading` | Loading the systems… | กำลังโหลดระบบรหัส… | |
|  | `terminology.systems.error` | The systems could not be loaded. Try again. | โหลดระบบรหัสไม่ได้ ลองอีกครั้ง | |
|  | `terminology.systems.empty.title` | No terminology is loaded | ยังไม่ได้โหลดคลังศัพท์ | |
|  | `terminology.systems.empty.description` | Load the sample concepts and units with “make terminology”, then reload this page. | โหลดแนวคิดตัวอย่างและหน่วยด้วยคำสั่ง “make terminology” แล้วโหลดหน้านี้ใหม่ | |
|  | `terminology.systems.concepts_one` | {{count}} concept | {{count}} แนวคิด | |
|  | `terminology.systems.concepts_other` | {{count}} concepts | {{count}} แนวคิด | |
| ★ | `terminology.systems.licence` | Licence | สิทธิ์การใช้ | |
|  | `terminology.concepts.heading` | Look up a concept | ค้นหาแนวคิด | |
|  | `terminology.concepts.intro` | Search by a concept’s name, a synonym, or its code. This only lists what is loaded; it chooses nothing and maps nothing. | ค้นหาจากชื่อแนวคิด คำพ้อง หรือรหัส หน้านี้แสดงรายการที่โหลดไว้เท่านั้น ไม่ได้เลือกหรือจับคู่อะไร | |
|  | `terminology.concepts.search` | Search by name, synonym, or code | ค้นหาจากชื่อ คำพ้อง หรือรหัส | |
|  | `terminology.concepts.domain` | Kind | ประเภท | |
|  | `terminology.concepts.anyDomain` | Any kind | ทุกประเภท | |
|  | `terminology.concepts.system` | System | ระบบ | |
|  | `terminology.concepts.anySystem` | Any system | ทุกระบบ | |
|  | `terminology.concepts.loading` | Loading concepts… | กำลังโหลดแนวคิด… | |
|  | `terminology.concepts.error` | The concepts could not be loaded. Try again. | โหลดแนวคิดไม่ได้ ลองอีกครั้ง | |
|  | `terminology.concepts.empty.title` | No concepts | ไม่มีแนวคิด | |
|  | `terminology.concepts.empty.description` | Nothing is loaded to look up. | ยังไม่มีสิ่งใดที่โหลดไว้ให้ค้นหา | |
|  | `terminology.concepts.noMatch.title` | No concept matches | ไม่มีแนวคิดที่ตรงกัน | |
|  | `terminology.concepts.noMatch.description` | Try other words, or remove a filter. | ลองคำอื่น หรือเอาตัวกรองออก | |
|  | `terminology.concepts.shown` | {{number}} shown | แสดง {{number}} รายการ | |
|  | `terminology.concepts.caption` | Concepts | แนวคิด | |
|  | `terminology.concepts.synonyms` | Also written | เขียนอีกแบบ | |

### Mapping review: the page

The page **Mapping review**, heading and introduction.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `mappingReview.heading` | Mapping review | ตรวจทานการจับคู่ | |
|  | `mappingReview.intro` | Check each match of a wording to a concept against the words in the document. Verify only what the document supports; reject a match that does not fit. Nothing is verified for you. | ตรวจแต่ละการจับคู่ระหว่างถ้อยคำกับแนวคิดเทียบกับถ้อยคำในเอกสาร ยืนยันเฉพาะสิ่งที่เอกสารรองรับ และปฏิเสธการจับคู่ที่ไม่เหมาะสม ไม่มีสิ่งใดถูกยืนยันให้โดยอัตโนมัติ | |

### Mapping review: the list

The page **Mapping review**, when a list is empty.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `mappingReview.filter.label` | Wording | ถ้อยคำ | |
|  | `mappingReview.filter.all` | All | ทั้งหมด | |
|  | `mappingReview.queue.label` | Mappings | การจับคู่ | |
|  | `mappingReview.queue.loading` | Loading mappings… | กำลังโหลดการจับคู่… | |
|  | `mappingReview.queue.error` | The mappings could not be loaded. Try again. | โหลดการจับคู่ไม่ได้ ลองอีกครั้ง | |
|  | `mappingReview.queue.order` | What a model suggested comes first, then what a listed synonym matched, then what matched the concept’s own words. | สิ่งที่โมเดลเสนอมาก่อน ตามด้วยสิ่งที่ตรงกับคำพ้องที่ระบุไว้ แล้วจึงสิ่งที่ตรงกับถ้อยคำของแนวคิดเอง | |
|  | `mappingReview.queue.matched` | Matched to {{concept}} | จับคู่กับ {{concept}} | |
|  | `mappingReview.queue.from` | From {{file}} · {{subject}} | จาก {{file}} · {{subject}} | |
|  | `mappingReview.empty.unverified.title` | Nothing left to review | ไม่มีรายการรอตรวจแล้ว | |
|  | `mappingReview.empty.unverified.description` | Every mapping found so far has been decided. New ones appear here after a version’s terms are matched. | การจับคู่ที่พบทั้งหมดได้รับการตัดสินแล้ว รายการใหม่จะมาแสดงที่นี่หลังจับคู่ศัพท์ของเวอร์ชันหนึ่ง | |
|  | `mappingReview.empty.verified.title` | No verified mappings | ยังไม่มีการจับคู่ที่ตรวจสอบแล้ว | |
|  | `mappingReview.empty.verified.description` | Mappings you verify are listed here, where you can reopen them. | การจับคู่ที่คุณยืนยันจะแสดงที่นี่ และเปิดใหม่ได้ | |
|  | `mappingReview.empty.rejected.title` | No rejected mappings | ยังไม่มีการจับคู่ที่ถูกปฏิเสธ | |
| ★ | `mappingReview.empty.rejected.description` | Mappings you reject are kept here for the record, where you can reopen them. | การจับคู่ที่คุณปฏิเสธจะเก็บไว้ที่นี่เป็นบันทึก และเปิดใหม่ได้ | |
|  | `mappingReview.empty.filtered.title` | None of this kind | ไม่มีรายการประเภทนี้ | |
|  | `mappingReview.empty.filtered.description` | No mapping of this kind is in this list. | ในรายการนี้ไม่มีการจับคู่ประเภทนี้ | |

### Mapping review: one mapping

The page **Mapping review**, the mapping shown on the right.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `mappingReview.detail.choose` | Choose a mapping from the list to review it. | เลือกการจับคู่จากรายการเพื่อตรวจทาน | |
|  | `mappingReview.detail.loading` | Loading the mapping… | กำลังโหลดการจับคู่… | |
|  | `mappingReview.detail.error` | The mapping could not be loaded. Try again. | โหลดการจับคู่ไม่ได้ ลองอีกครั้ง | |
| ★ | `mappingReview.detail.from` | From {{file}}, {{subject}} | จาก {{file}} {{subject}} | |
|  | `mappingReview.detail.openDocument` | Open the document | เปิดเอกสาร | |
|  | `mappingReview.detail.previous` | Previous mapping | การจับคู่ก่อนหน้า | |
|  | `mappingReview.detail.next` | Next mapping | การจับคู่ถัดไป | |
|  | `mappingReview.detail.fact` | The fact | ข้อเท็จจริง | |
|  | `mappingReview.detail.matchedWording` | The wording that was matched ({{field}}) is the title of this page. | ถ้อยคำที่นำไปจับคู่ ({{field}}) คือหัวเรื่องของหน้านี้ | |
|  | `mappingReview.detail.concept` | Matched concept | แนวคิดที่จับคู่ | |
|  | `mappingReview.detail.source` | In the document | ในเอกสาร | |
|  | `mappingReview.detail.how.exact` | The wording is the concept’s own name or code. No model took part. | ถ้อยคำตรงกับชื่อหรือรหัสของแนวคิดเอง ไม่มีโมเดลเกี่ยวข้อง | |
|  | `mappingReview.detail.how.rule` | The wording is a synonym the terminology file lists for this one concept. No model took part. | ถ้อยคำเป็นคำพ้องที่ไฟล์คลังศัพท์ระบุไว้สำหรับแนวคิดนี้เพียงแนวคิดเดียว ไม่มีโมเดลเกี่ยวข้อง | |
| ★ | `mappingReview.detail.how.ai_suggested` | Nothing matched by rule, so a model chose this concept from the list it was shown. It is a suggestion: check it against the document. | ไม่มีสิ่งใดตรงตามกฎ โมเดลจึงเลือกแนวคิดนี้จากรายการที่แสดงให้ดู นี่เป็นข้อเสนอ โปรดเทียบกับเอกสาร | |
|  | `mappingReview.detail.more` | How it was found | พบได้อย่างไร | |
|  | `mappingReview.detail.method` | Method | วิธีการ | |
|  | `mappingReview.detail.model` | Model | โมเดล | |
|  | `mappingReview.detail.prompt` | Prompt | พรอมต์ | |

### Mapping review: the decision

The page **Mapping review**, a decision that could not be made.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `mappingReview.decision.heading` | Your decision | การตัดสินของคุณ | |
| ★ | `mappingReview.decision.verify` | Verify | ยืนยัน | |
|  | `mappingReview.decision.reject` | Reject… | ปฏิเสธ… | |
|  | `mappingReview.decision.reopen` | Reopen | เปิดใหม่ | |
|  | `mappingReview.decision.undo` | Undo | เลิกทำ | |
|  | `mappingReview.decision.saving` | Saving… | กำลังบันทึก… | |
| ★ | `mappingReview.decision.hintUnverified` | Compare the concept with the words in the document. Verify only a concept that fits; if it does not, reject it. There is no way to pick another concept here. | เทียบแนวคิดกับถ้อยคำในเอกสาร ยืนยันเฉพาะแนวคิดที่เหมาะสม ถ้าไม่เหมาะให้ปฏิเสธ ที่นี่เลือกแนวคิดอื่นแทนไม่ได้ | |
| ★ | `mappingReview.decision.hintDecided` | This mapping has been decided. Reopen it to decide again; the earlier decision is kept. | การจับคู่นี้ได้รับการตัดสินแล้ว เปิดใหม่เพื่อตัดสินอีกครั้ง การตัดสินก่อนหน้ายังเก็บไว้ | |
|  | `mappingReview.decision.reason` | Reason | เหตุผล | |
|  | `mappingReview.decision.reasonHint` | Say why, in a few words. It is kept with your decision. | บอกเหตุผลสั้นๆ จะเก็บไว้พร้อมการตัดสินของคุณ | |
|  | `mappingReview.decision.reasonRequired` | Give a reason. | โปรดระบุเหตุผล | |
|  | `mappingReview.decision.tooLong` | The reason is too long. Shorten it. | เหตุผลยาวเกินไป โปรดย่อให้สั้นลง | |
| ★ | `mappingReview.decision.rejectNote` | A rejected mapping is kept for the record and left out of the usual lists. The wording stays unmapped, and it is not matched again for this revision of the fact: only correcting the fact gives it a new match. You can reopen the mapping. | การจับคู่ที่ปฏิเสธจะเก็บไว้เป็นบันทึกและไม่แสดงในรายการทั่วไป ถ้อยคำจะอยู่โดยไม่มีการจับคู่ และจะไม่ถูกจับคู่อีกสำหรับฉบับแก้ไขนี้ของข้อเท็จจริง ต้องแก้ไขข้อเท็จจริงจึงจะได้การจับคู่ใหม่ เปิดการจับคู่นี้ใหม่ได้ | |
|  | `mappingReview.decision.confirmReject` | Reject mapping | ปฏิเสธการจับคู่ | |
|  | `mappingReview.decision.cancel` | Cancel | ยกเลิก | |
|  | `mappingReview.decision.done.verify` | Verified. | ตรวจสอบแล้ว | |
|  | `mappingReview.decision.done.reject` | Rejected. It is kept for the record. | ปฏิเสธแล้ว เก็บไว้เป็นบันทึก | |
|  | `mappingReview.decision.done.reopen` | Reopened. It is unverified again. | เปิดใหม่แล้ว กลับเป็นยังไม่ได้ตรวจสอบ | |
|  | `mappingReview.error.decision_conflict` | This mapping was decided somewhere else after you opened it. The latest version is shown. | การจับคู่นี้ถูกตัดสินที่อื่นหลังจากที่คุณเปิด กำลังแสดงฉบับล่าสุด | |
|  | `mappingReview.error.invalid_transition` | That decision is not possible for the mapping as it is now. | การตัดสินนั้นทำไม่ได้กับการจับคู่ในสถานะปัจจุบัน | |

### Mapping review: history

The page **Mapping review**, the section **History**.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `mappingReview.history.heading` | History | ประวัติ | |
|  | `mappingReview.history.loading` | Loading the history… | กำลังโหลดประวัติ… | |
|  | `mappingReview.history.error` | The history could not be loaded. Try again. | โหลดประวัติไม่ได้ ลองอีกครั้ง | |
|  | `mappingReview.history.none` | Nobody has decided this mapping yet. | ยังไม่มีผู้ตัดสินการจับคู่นี้ | |
|  | `mappingReview.history.line` | {{decision}} by {{reviewer}}, {{when}} | {{decision}} โดย {{reviewer}} เมื่อ {{when}} | |
|  | `mappingReview.history.reasonLabel` | Reason | เหตุผล | |
|  | `mappingReview.history.decision.verify` | Verified | ตรวจสอบแล้ว | |
|  | `mappingReview.history.decision.reject` | Rejected | ปฏิเสธแล้ว | |
|  | `mappingReview.history.decision.reopen` | Reopened | เปิดใหม่ | |

### Messages for a failed request

A message shown in place of a result when a request fails.

| | Key | English | Thai (current) | Verdict |
|---|---|---|---|---|
|  | `errors.problem.terminology_not_loaded` | No terminology is loaded yet, so there is nothing to match to. Load it first (see the README). | ยังไม่ได้โหลดคลังศัพท์ จึงไม่มีอะไรให้จับคู่ โปรดโหลดก่อน (ดู README) | |
|  | `errors.problem.facts_required` | This version has no facts to match yet. Extract it first. | เวอร์ชันนี้ยังไม่มีข้อเท็จจริงให้จับคู่ โปรดสกัดข้อมูลก่อน | |
|  | `errors.problem.mapping_not_found` | That mapping no longer exists. | ไม่พบการจับคู่นี้แล้ว | |

## 5. Automated checks (not a review)

- Every one of the 163 keys exists in both `en.json` and `th.json`; the two files have the same 689 keys.
- The placeholders (`{{number}}`, `{{made}}`, and so on) are the same in the English and the Thai of every string: 0 mismatches.
- Every key is used by a component (the 8 that a search for the literal key did not find are built from a prefix, for example
  `mappingReview.empty.<state>.title`, and were checked by hand).
- Plural forms: Thai has none, so `terminology.systems.concepts_one` and `_other` carry the same Thai text. That is intended.
- The 163 keys are exactly the keys that `en.json` has now and did not have at the last commit before M7 (`778fd65`); and every row of
  section 4 is the current text of its key in both files, character for character (compared by a script after this file was generated).
- Three strings differ from the commit that closed M7 (`472577b`): the ones in section 1. Tests in `VersionMappings.test.tsx` and
  `MappingReview.test.tsx` pin the new text, and fail when the old text is put back (checked by doing so and restoring the files by hash).

## 6. What this document does not do

It does not translate, correct, or approve any string. It does not change the interface. It does not say the Thai is good or bad; it says
where a careful reader should look.
