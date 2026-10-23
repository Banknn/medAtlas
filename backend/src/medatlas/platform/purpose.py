"""Which subjects a list shows: the research ones, the evaluation ones, or both (ADR-0023, D2).

A subject is made for research (what a person works with) or for evaluation (what a pipeline is
measured against, usually in volume). The lists a person works from show research subjects unless
asked, so generated evaluation data does not bury them. Asking for one subject, one document, or one
fact by its id is never filtered: the purpose only decides what a list contains.
"""

from typing import Literal

SubjectPurposeFilter = Literal["research", "evaluation", "all"]

PURPOSE_FILTER_HELP = (
    "Whose records to list: `research` (the default), `evaluation` (the subjects made to measure a "
    "pipeline against), or `all`."
)
