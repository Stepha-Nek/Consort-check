"""Static seed data: checklist definitions, a demo manuscript and canned results.

Ported from the frontend's mock (`src/lib/api/mock-data.ts`) so the real backend
shows the same demo content.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import (
    CheckDocument,
    Checklist,
    ChecklistCode,
    ChecklistItem,
    ChecklistSection,
    ChecklistSummary,
    DocumentSection,
    Evidence,
    ItemResult,
    ItemStatus,
    Paragraph,
)

CHECKLISTS: list[ChecklistSummary] = [
    ChecklistSummary(code="consort-2025", name="CONSORT 2025", published_year=2025),
    ChecklistSummary(code="consort-2010", name="CONSORT 2010", published_year=2010),
]

SECTION_TITLES = {
    "title_abstract": "Title and abstract",
    "open_science": "Open science",
    "introduction": "Introduction",
    "methods": "Methods",
    "results": "Results",
    "discussion": "Discussion",
    "other": "Other information",
}


@dataclass(frozen=True)
class Topic:
    """What an item is about: canned demo result plus keywords for the heuristic checker."""

    status: ItemStatus
    quotes: list[tuple[str, str]]
    rationale: str
    suggestion: str | None
    confidence: float
    keywords: tuple[str, ...]
    looked_for: str
    advice: str


TOPICS: dict[str, Topic] = {
    "title": Topic("reported", [("p1", "a randomised controlled trial")], "The title explicitly identifies the study as a randomised controlled trial.", None, 0.98,
                   ("randomised", "randomized"), "the word ‘randomised’ in the title", "Identify the study as a randomised trial in the title."),
    "abstract": Topic("reported", [("p3", "parallel-group randomised trial in 24 general practices")], "A structured abstract with Background, Methods, Results and Conclusions is present, including design, setting, participants and primary outcome.", None, 0.92,
                      ("abstract", "background:", "methods:"), "a structured abstract", "Add a structured abstract following CONSORT for Abstracts."),
    "background": Topic("reported", [("p7", "We therefore hypothesised that a 12-month nurse-led telephone coaching programme would reduce HbA1c")], "The introduction gives the scientific rationale and states a specific hypothesis.", None, 0.9,
                        ("hypothes", "objective", "we aimed"), "a stated objective or hypothesis", "State the specific objectives or hypotheses."),
    "design": Topic("possible", [("p8", "pragmatic, parallel-group trial")], "The trial design is described as parallel-group, but the allocation ratio (e.g. 1:1) is not stated.", "Add the allocation ratio, e.g. “…a pragmatic, parallel-group trial with 1:1 allocation…”.", 0.71,
                    ("parallel", "factorial", "crossover", "cluster", "allocation ratio", "1:1"), "a description of trial design and allocation ratio", "Describe the trial design and allocation ratio, e.g. ‘parallel-group, 1:1’."),
    "outcomes": Topic("reported", [("p11", "The primary outcome was HbA1c (mmol/mol) measured at 12 months")], "Primary and secondary outcomes are pre-specified with measurement time points.", None, 0.95,
                      ("primary outcome", "secondary outcome"), "pre-specified primary and secondary outcomes", "Define each primary and secondary outcome, how it was measured and when."),
    "sample": Topic("reported", [("p12", "a sample of 372 participants would provide 90% power to detect a difference of 5 mmol/mol")], "The sample size calculation reports the assumed SD, target difference, power and alpha.", None, 0.96,
                    ("sample size", "power"), "a sample size calculation", "Report how the sample size was determined, with all assumptions."),
    "sequence": Topic("reported", [("p13", "computer-generated list with permuted blocks of variable size (4 and 6), stratified by practice")], "The method of sequence generation and restriction (blocking, stratification) are described.", None, 0.94,
                      ("sequence", "computer-generated", "random number", "permuted block"), "how the allocation sequence was generated", "Describe who generated the allocation sequence and how."),
    "conceal": Topic("possible", [("p13", "Allocation was concealed using envelopes prepared by the trials unit")], "Envelopes are mentioned, but not whether they were sequentially numbered, opaque and sealed, so the adequacy of concealment can't be judged.", "Describe the mechanism fully, e.g. “sequentially numbered, opaque, sealed envelopes opened only after the participant's details were recorded”.", 0.64,
                     ("conceal", "envelope", "central randomisation", "central randomization"), "how allocation was concealed", "Describe the allocation concealment mechanism."),
    "blinding": Topic("reported", [("p14", "Laboratory staff analysing HbA1c samples and the trial statistician were blinded to group allocation")], "Who was and was not blinded is stated explicitly.", None, 0.91,
                      ("blind", "masked", "masking"), "who was blinded after assignment", "State who was blinded and how; if no one was, say so."),
    "similarity": Topic("na", [], "Participants were not blinded, so describing the similarity of interventions does not apply.", None, 0.82,
                        ("placebo", "identical in appearance", "indistinguishable", "matching"), "how interventions were made to look alike", "If blinded, describe how interventions were made indistinguishable."),
    "baseline": Topic("not_found", [], "Looked for a table of baseline demographic and clinical characteristics for each group in the Results. Only a sentence saying groups were similar was found.", "Add a ‘Table 1’ reporting baseline characteristics (age, sex, diabetes duration, HbA1c, BMI, medication) for each group, without significance tests.", 0.83,
                      ("baseline characteristics", "table 1"), "a table of baseline characteristics per group", "Add a table of baseline demographic and clinical characteristics for each group."),
    "harms": Topic("not_found", [], "Looked for adverse events or unintended effects in Methods and Results (e.g. ‘adverse’, ‘harm’, ‘hypoglycaemia’). None were reported.", "Report all important harms or unintended effects in each group, e.g. “Episodes of severe hypoglycaemia occurred in X (coaching) and Y (usual care) participants”. If none occurred, say so.", 0.88,
                   ("adverse", "harm", "side effect", "serious adverse"), "adverse events or unintended effects", "Report all important harms or unintended effects in each group."),
    "registration": Topic("reported", [("p23", "prospectively registered with the ISRCTN registry (ISRCTN 48213907)")], "Registry name and registration number are given.", None, 0.99,
                          ("registered", "registration", "isrctn", "nct0", "clinicaltrials.gov"), "a trial registry name and number", "Give the trial registry name, identifier and registration date."),
    "protocol": Topic("not_found", [], "Looked for where the full trial protocol and statistical analysis plan can be accessed (Methods or Declarations). No reference or link was found.", "State where the protocol can be accessed, e.g. “The protocol is available at [URL] / published in [journal, year]”.", 0.86,
                      ("protocol", "statistical analysis plan"), "where the protocol can be accessed", "State where the trial protocol and statistical analysis plan can be accessed."),
    "funding": Topic("reported", [("p24", "funded by the National Institute for Health and Care Research (NIHR)"), ("p24", "The funder had no role in study design, data collection, analysis or the decision to publish")], "The funding source and the role of the funder are both described.", None, 0.97,
                     ("funded", "funding", "grant", "funder"), "funding sources and the role of funders", "Report sources of funding and the role of funders."),
    "datashare": Topic("not_found", [], "Looked for a data sharing statement in the Declarations. None was found.", "Add a data sharing statement, e.g. “De-identified participant data will be available on reasonable request to the corresponding author from [date]”.", 0.9,
                       ("data sharing", "data availability", "data will be available", "available on reasonable request"), "a data sharing statement", "Add a data sharing statement, even if data are not available."),
    "coi": Topic("reported", [("p25", "All authors declare no competing interests")], "A competing interests statement is present.", None, 0.95,
                 ("competing interest", "conflict of interest", "conflicts of interest"), "a competing interests statement", "Declare the authors' financial and other conflicts of interest."),
    "ppi": Topic("not_found", [], "Looked for any mention of patient or public involvement in design, conduct or reporting. None was found.", "Describe how patients or the public were involved (e.g. a lay advisory group reviewed the coaching materials), or state that there was no involvement.", 0.85,
                 ("patient and public involvement", "public involvement", "patient involvement", "lay advis"), "patient or public involvement", "Describe any patient or public involvement, or state that there was none."),
    "flow": Topic("possible", [("p16", "Of 1,186 people screened, 412 were randomised (206 to coaching, 206 to usual care)")], "Numbers screened and randomised are given, and a figure is referenced, but numbers receiving the intended intervention and analysed per group are not stated in the text.", "Report, for each group, the numbers who received the intervention and were analysed, and ensure Figure 1 is a full CONSORT flow diagram.", 0.68,
                  ("screened", "flow diagram", "were randomised", "were randomized", "analysed"), "participant numbers at each stage per group", "Report the numbers randomised, treated and analysed in each group, with a CONSORT flow diagram."),
}

# (number, section, text, guidance, allows_na, topic)
ItemDef = tuple[str, str, str, str, bool, str]

DEFS: dict[ChecklistCode, list[ItemDef]] = {
    "consort-2010": [
        ("1a", "title_abstract", "Identification as a randomised trial in the title", "The title should make clear that participants were randomly assigned, using the word ‘randomised’.", False, "title"),
        ("1b", "title_abstract", "Structured summary of trial design, methods, results, and conclusions", "Report a structured abstract following CONSORT for Abstracts.", False, "abstract"),
        ("3a", "methods", "Description of trial design (such as parallel, factorial) including allocation ratio", "Describe the design and the allocation ratio, e.g. ‘parallel-group, 1:1’.", False, "design"),
        ("6a", "methods", "Completely defined pre-specified primary and secondary outcome measures, including how and when they were assessed", "Define each outcome, how it was measured and at what time point.", False, "outcomes"),
        ("7a", "methods", "How sample size was determined", "Report the expected effect, SD, power, alpha and attrition allowance.", False, "sample"),
        ("8a", "methods", "Method used to generate the random allocation sequence", "Describe how the sequence was generated (e.g. computer-generated, random number table).", False, "sequence"),
        ("9", "methods", "Mechanism used to implement the random allocation sequence, describing any steps taken to conceal the sequence until interventions were assigned", "Describe the concealment mechanism (e.g. central web-based, sequentially numbered opaque sealed envelopes).", False, "conceal"),
        ("11a", "methods", "If done, who was blinded after assignment to interventions and how", "State who was blinded (participants, care providers, outcome assessors, analysts) and how.", True, "blinding"),
        ("11b", "methods", "If relevant, description of the similarity of interventions", "If blinding was used, describe how interventions were made to look alike.", True, "similarity"),
        ("13a", "results", "For each group, the numbers randomly assigned, receiving intended treatment, and analysed for the primary outcome", "Use a CONSORT flow diagram and report numbers per group at each stage.", False, "flow"),
        ("15", "results", "A table showing baseline demographic and clinical characteristics for each group", "Present a baseline table per group; avoid significance tests of baseline differences.", False, "baseline"),
        ("19", "results", "All important harms or unintended effects in each group", "Report harms per group, following CONSORT Harms guidance.", False, "harms"),
        ("23", "other", "Registration number and name of trial registry", "Give the registry name and trial registration number.", False, "registration"),
        ("24", "other", "Where the full trial protocol can be accessed, if available", "State where the protocol can be accessed.", False, "protocol"),
        ("25", "other", "Sources of funding and other support, role of funders", "Report funding sources and the role of funders.", False, "funding"),
    ],
    "consort-2025": [
        ("1a", "title_abstract", "Identification as a randomised trial", "The title should identify the study as a randomised trial.", False, "title"),
        ("1b", "title_abstract", "Structured summary of the trial design, methods, results, and conclusions", "Follow CONSORT for Abstracts.", False, "abstract"),
        ("2", "open_science", "Name of trial registry, identifying number, and date of registration", "Report the registry, the identifier and the registration date.", False, "registration"),
        ("3", "open_science", "Where the trial protocol and statistical analysis plan can be accessed", "Provide a link or reference to the protocol and SAP.", False, "protocol"),
        ("4", "open_science", "Where and how individual de-identified participant data, statistical code, and other materials can be accessed", "Include a data sharing statement, even if data are not available.", False, "datashare"),
        ("5a", "open_science", "Sources of funding and other support, and role of funders", "Report funders and their role in design, conduct, analysis and reporting.", False, "funding"),
        ("5b", "open_science", "Financial and other conflicts of interest of the manuscript authors", "Declare authors' conflicts of interest.", False, "coi"),
        ("8", "methods", "Details of patient or public involvement in the design, conduct, and reporting of the trial", "Describe any patient or public involvement, or state that there was none.", False, "ppi"),
        ("10", "methods", "Description of trial design including type of trial and allocation ratio", "State the design type (e.g. parallel, superiority) and allocation ratio.", False, "design"),
        ("14", "methods", "Prespecified primary and secondary outcomes, including the specific measurement variable, analysis metric, and time point", "Define each outcome fully.", False, "outcomes"),
        ("16a", "methods", "How sample size was determined, including all assumptions supporting the sample size calculation", "Report effect size, variability, power, alpha and attrition.", False, "sample"),
        ("17a", "methods", "Who generated the random allocation sequence and the method used", "State who generated the sequence and how.", False, "sequence"),
        ("18", "methods", "Mechanism used to implement the random allocation sequence, describing any steps taken to conceal the sequence until interventions were assigned", "Describe how allocation was concealed.", False, "conceal"),
        ("20a", "methods", "Who was blinded after assignment to interventions and how", "State who was blinded and how; if no one, say so.", True, "blinding"),
        ("20b", "methods", "If blinded, how any similarity of interventions was achieved", "Describe how interventions were made indistinguishable.", True, "similarity"),
        ("26", "results", "All harms and unintended effects in each group", "Report harms systematically for each group.", False, "harms"),
    ],
}


def item_id(code: ChecklistCode, number: str) -> str:
    return f"{code}-{number}"


def checklist_name(code: ChecklistCode) -> str:
    return next(c.name for c in CHECKLISTS if c.code == code)


def build_checklist(code: ChecklistCode) -> Checklist:
    sections: dict[str, ChecklistSection] = {}
    for number, section, text, guidance, allows_na, _ in DEFS[code]:
        sec = sections.setdefault(
            section, ChecklistSection(code=section, title=SECTION_TITLES.get(section, section), items=[])
        )
        sec.items.append(
            ChecklistItem(id=item_id(code, number), number=number, text=text, guidance=guidance, allows_na=allows_na)
        )
    return Checklist(code=code, name=checklist_name(code), sections=list(sections.values()))


# ---------- Demo manuscript ----------

_DEMO_RAW: list[tuple[str, str, str, list[tuple[str, int, str | None, str]]]] = [
    ("s-title", "title", "Title", [
        ("p1", 1, None, "Nurse-led telephone coaching versus usual care for glycaemic control in adults with type 2 diabetes: a randomised controlled trial"),
    ]),
    ("s-abstract", "abstract", "Abstract", [
        ("p2", 1, "Background", "Background: Many adults with type 2 diabetes do not reach recommended glycaemic targets despite regular primary care contact. We assessed whether structured telephone coaching delivered by practice nurses improves HbA1c at 12 months."),
        ("p3", 1, "Methods", "Methods: In this pragmatic, parallel-group randomised trial in 24 general practices, 412 adults with HbA1c of 58 mmol/mol or higher were randomly assigned to telephone coaching or usual care. The primary outcome was HbA1c at 12 months."),
        ("p4", 1, "Results", "Results: Mean HbA1c at 12 months was 61.2 mmol/mol in the coaching group and 64.9 mmol/mol in the usual care group (adjusted difference −3.4 mmol/mol, 95% CI −5.6 to −1.2; p=0.003)."),
        ("p5", 1, "Conclusions", "Conclusions: Nurse-led telephone coaching produced a modest but clinically relevant improvement in glycaemic control. Trial registration: ISRCTN 48213907."),
    ]),
    ("s-intro", "introduction", "Introduction", [
        ("p6", 2, None, "Type 2 diabetes affects more than 4 million people in the United Kingdom, and poor glycaemic control is strongly associated with microvascular and macrovascular complications. Self-management support is recommended in national guidelines, yet uptake of structured education remains below 10%."),
        ("p7", 2, None, "Telephone-based interventions can reach people who cannot attend group sessions. Previous trials have been small and of short duration. We therefore hypothesised that a 12-month nurse-led telephone coaching programme would reduce HbA1c compared with usual care."),
    ]),
    ("s-methods", "methods", "Methods", [
        ("p8", 3, "Trial design", "We conducted a pragmatic, parallel-group trial in 24 general practices in the North West of England between March 2021 and September 2023. There were no changes to the methods after trial commencement."),
        ("p9", 3, "Participants", "Adults aged 18 to 80 years with a diagnosis of type 2 diabetes for at least one year and a most recent HbA1c of 58 mmol/mol or higher were eligible. People receiving insulin pump therapy, those who were pregnant, and those unable to converse by telephone were excluded."),
        ("p10", 4, "Interventions", "Participants in the intervention group received up to 14 scheduled telephone calls from a trained practice nurse over 12 months, using a structured goal-setting protocol. The usual care group continued with routine diabetes reviews as provided by their practice."),
        ("p11", 4, "Outcomes", "The primary outcome was HbA1c (mmol/mol) measured at 12 months. Secondary outcomes were systolic blood pressure, body weight, diabetes distress (DDS-17) and self-reported medication adherence at 6 and 12 months."),
        ("p12", 5, "Sample size", "Assuming a standard deviation of 15 mmol/mol, a sample of 372 participants would provide 90% power to detect a difference of 5 mmol/mol at a two-sided alpha of 0.05. Allowing for 10% attrition, we aimed to recruit 412 participants."),
        ("p13", 6, "Randomisation", "The allocation sequence was generated by an independent statistician using a computer-generated list with permuted blocks of variable size (4 and 6), stratified by practice. Allocation was concealed using envelopes prepared by the trials unit."),
        ("p14", 6, "Blinding", "Owing to the nature of the intervention, participants and nurses could not be blinded. Laboratory staff analysing HbA1c samples and the trial statistician were blinded to group allocation."),
        ("p15", 7, "Statistical analysis", "The primary analysis followed the intention-to-treat principle. HbA1c at 12 months was compared using linear mixed models adjusted for baseline HbA1c and practice as a random effect. Missing data were handled by multiple imputation under a missing-at-random assumption."),
    ]),
    ("s-results", "results", "Results", [
        ("p16", 8, None, "Of 1,186 people screened, 412 were randomised (206 to coaching, 206 to usual care). Primary outcome data were available for 188 (91%) and 191 (93%) participants respectively. Reasons for withdrawal are shown in Figure 1."),
        ("p17", 8, None, "Recruitment took place between March 2021 and August 2022, and follow-up ended in September 2023. Groups were similar at baseline in age, sex, duration of diabetes and HbA1c."),
        ("p18", 9, None, "At 12 months, mean HbA1c was 61.2 mmol/mol in the coaching group and 64.9 mmol/mol in the usual care group (adjusted mean difference −3.4 mmol/mol, 95% CI −5.6 to −1.2)."),
        ("p19", 9, None, "Systolic blood pressure was lower in the coaching group (adjusted difference −2.1 mmHg, 95% CI −4.3 to 0.1). There were no meaningful differences in body weight or diabetes distress."),
    ]),
    ("s-discussion", "discussion", "Discussion", [
        ("p20", 10, None, "In this pragmatic trial, nurse-led telephone coaching reduced HbA1c by 3.4 mmol/mol at 12 months compared with usual care. Although smaller than our target difference, an effect of this size is associated with a meaningful reduction in microvascular risk at population level."),
        ("p21", 10, None, "Strengths include the pragmatic design, high retention and blinded outcome assessment. Limitations include the inability to blind participants and the predominantly White British population, which may limit generalisability."),
        ("p22", 11, None, "Our findings are consistent with smaller trials of telephone support and suggest that the programme could be implemented within existing primary care nursing roles."),
    ]),
    ("s-decl", "declarations", "Declarations", [
        ("p23", 12, "Registration", "The trial was prospectively registered with the ISRCTN registry (ISRCTN 48213907) on 2 February 2021."),
        ("p24", 12, "Funding", "This study was funded by the National Institute for Health and Care Research (NIHR) Health Technology Assessment programme (grant 19/87). The funder had no role in study design, data collection, analysis or the decision to publish."),
        ("p25", 12, "Competing interests", "All authors declare no competing interests."),
    ]),
]


def build_demo_document() -> CheckDocument:
    offset = 0
    sections = []
    for sid, kind, heading, paras in _DEMO_RAW:
        ps = []
        for pid, page, sub, text in paras:
            ps.append(Paragraph(id=pid, text=text, page=page, start=offset, end=offset + len(text), subheading=sub))
            offset += len(text) + 2
        sections.append(DocumentSection(id=sid, kind=kind, heading=heading, paragraphs=ps))  # type: ignore[arg-type]
    return CheckDocument(title=_DEMO_RAW[0][3][0][3], sections=sections)


def build_demo_results(code: ChecklistCode, document: CheckDocument) -> list[ItemResult]:
    texts = {p.id: p.text for s in document.sections for p in s.paragraphs}
    results = []
    for number, section, _text, _guidance, _na, topic_key in DEFS[code]:
        t = TOPICS[topic_key]
        evidence = []
        for pid, quote in t.quotes:
            start = texts[pid].index(quote)
            evidence.append(Evidence(paragraph_id=pid, start=start, end=start + len(quote), quote=quote))
        results.append(
            ItemResult(
                item_id=item_id(code, number), number=number, section_code=section, status=t.status,
                evidence=evidence, rationale=t.rationale, suggestion=t.suggestion, confidence=t.confidence,
                user_override=None, user_location=None,
            )
        )
    return results
