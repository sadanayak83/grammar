# Dataset provenance and evaluation protocol

## JFLEG

The bundled JFLEG files come from the corpus authors' official repository.
The assignment links to a Kaggle distribution of JFLEG.
[Official JFLEG release](https://github.com/keisks/jfleg) · [Kaggle distribution](https://www.kaggle.com/datasets/thedevastator/jfleg-english-grammatical-error-benchmark)

Run `python scripts/prepare_data.py` to verify the bundled files and
regenerate the aligned JSONL offline. Add `--refresh` to download fresh
copies of the pinned upstream files. `jfleg/manifest.json` records the
original URLs, SHA-256 digests and row counts. All ten digests match the
published corpus download checksums. JFLEG has 754 development sources and
747 test sources with four human corrections per source. JSONL preparation
groups the aligned lines and preserves case, punctuation and original
tokenization.
[Published JFLEG checksums](https://huggingface.co/datasets/jhu-clsp/jfleg/commit/355e19b07b5d3dad3d5286fe7f2bba30e93ba36f)

JFLEG is licensed under the **Creative Commons Attribution-NonCommercial-
ShareAlike 4.0 International License**:
https://creativecommons.org/licenses/by-nc-sa/4.0/
The upstream license notice is at https://github.com/keisks/jfleg#license.
These data remain under that license. The original `.src` and `.ref*` content is
unchanged; the JSONL serialization is a derived packaging format. No ownership
of the corpus is claimed.

Please cite:

Courtney Napoles, Keisuke Sakaguchi and Joel Tetreault. 2017. *JFLEG: A Fluency
Corpus and Benchmark for Grammatical Error Correction*. Proceedings of EACL,
Volume 2, pages 229–234. https://aclanthology.org/E17-2037/

Michael Heilman, Aoife Cahill, Nitin Madnani, Melissa Lopez, Matthew Mulholland,
and Joel Tetreault. 2014. *Predicting Grammaticality on an Ordinal Scale*.
Proceedings of ACL, Volume 2, pages 174–180.
https://aclanthology.org/P14-2029/

## Authored and illustrative cases

`authored_holdout.jsonl` contains 48 independently authored cases: 30 incorrect
sentences and 18 correct controls. `holdout_manifest.json` records the file hash
and freeze time before engine predictions were inspected. This set is separate
from the ten supplied illustrative sentences in `assignment_examples.jsonl`.
Some controls deliberately use accepted informal American English or verbose
style: grammaticality must not be confused with a style preference. References
are finite and not exhaustive.

No grammar model is trained or fine-tuned on either dataset. The complete JFLEG
test set and the authored holdout are used for evaluation only. The available
development split is not merged into evaluation results.

## Metrics

`scripts/evaluate.py` computes custom exact token-edit precision, recall and
F0.5 with Python `difflib.SequenceMatcher(autojunk=False)`. Edits match only if
the source-token span and replacement tokens are identical. Case and
punctuation are preserved; whitespace alone is ignored. This is not ERRANT,
M2 or GLEU. Multi-reference scoring chooses the reference maximizing sentence
F0.5, then TP, then minimizing FP+FN, then lowest reference index. This
optimistic policy is applied identically to both configurations, which can
select different references for the same sentence. As a result, the reference
edit total (TP + FN) can differ across configurations. Sentence exact-match
accuracy compares output token sequences against any available reference.

Overcorrection is the number of authored grammatical controls whose token
sequence is changed, divided by the number of such controls. JFLEG sources are
not automatically treated as correct controls. FP edits from reference matching
are only failure candidates: valid alternative phrasing may be absent from the
references. Human review is necessary before calling an edit meaning-changing.
