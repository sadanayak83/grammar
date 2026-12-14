# Grammar Error Detection and Correction

**Problem Statement A**

This application checks English sentences and paragraphs. The Flask backend combines a local LanguageTool 6.6 installation with custom sentence segmentation, category mapping, context rules, and correction policies. The HTML, CSS, and JavaScript frontend displays the original and corrected text, highlights edits, and explains the recommendations. The application uses LanguageTool at runtime. No model was trained or fine-tuned for this project.

## Submission checklist

| Required item | File or folder |
| --- | --- |
| Flask backend and grammar engine | `app.py`, `engine.py` |
| HTML, CSS, and JavaScript frontend | `templates/index.html`, `static/style.css`, `static/app.js` |
| Application screenshots | `screenshots/` |
| Evaluation results | `evaluation/comparison.csv`, `evaluation/predictions.csv`, and detailed records in `evaluation/` |
| Technical report including the five analytical answers | `Grammar_Error_Correction_Technical_Report.pdf` and its editable `.docx` |
| Installation and execution instructions | This README, `requirements-lock.txt`, and `scripts/bootstrap_engine.py` |

## Install

Use **Python 3.12**, **Java 17 or later**, and approximately **1 GB of free disk space**. The first setup needs access to PyPI and the LanguageTool archive. Once installed, grammar checks run entirely on the computer.

From the extracted folder containing `app.py`, create a virtual environment.

```sh
python -m venv .venv
```

Activate it on macOS or Linux.

```sh
source .venv/bin/activate
```

On Windows PowerShell, activate it with this command instead.

```powershell
.\.venv\Scripts\Activate.ps1
```

Then install the dependencies and download the pinned LanguageTool release.

```sh
python -m pip install -r requirements-lock.txt
java -version
python scripts/bootstrap_engine.py
```

The bootstrap verifies the LanguageTool archive's SHA-256 and extracts it under `.runtime/`. If you already have the official LanguageTool 6.6 archive, use `python scripts/bootstrap_engine.py --archive /path/to/LanguageTool-6.6.zip`. The same hash is verified in either case. [Official LanguageTool 6.6 ZIP](https://languagetool.org/download/LanguageTool-6.6.zip)

## Run and demonstrate

1. In the first terminal, start the local LanguageTool server with `python scripts/run_engine.py`. Wait for its startup confirmation and leave the terminal open.
2. In a second terminal, activate the same virtual environment, enter the same project folder, and run `python app.py`.
3. Open the web application. Enter the sample paragraph below, choose **Conservative**, and select **Check Grammar**. Select **Clear** to reset the editor and results. [Open the local application](http://127.0.0.1:5057/)

```text
She go to college every day. I am interested on NLP. I have seen him yesterday.
I have seen him many times. The students completed their assignments.
```

The first three sentences demonstrate subject–verb agreement, preposition, and context-dependent tense corrections. The final two demonstrate valid sentences that remain unchanged. Compare the two checking modes and inspect the error categories, highlights, and explanations.

LanguageTool uses port 8081 and Flask uses port 5057 by default. For a LanguageTool port conflict, run `python scripts/run_engine.py --port 8082` and set `LANGUAGETOOL_URL=http://127.0.0.1:8082` for the Flask process. Set `PORT` for Flask if 5057 is in use. Flask and LanguageTool are bound to loopback. A Flask health response confirms the web process is reachable. A successful `POST /correct` also exercises the NLP engine.

## REST API

```sh
curl http://127.0.0.1:5057/correct \
  -H 'Content-Type: application/json' \
  -d '{"text":"She go to college every day. They was playing cricket.","mode":"guarded"}'
```

`POST /correct` accepts a nonblank string in `text` (up to 5,000 Unicode code points) and optional `mode` (`guarded` by default, or `basic`). It returns the original and corrected paragraph, per-sentence data, edits, explanations, and offsets. Sentence offsets refer to the original paragraph. Edit offsets refer to the original or corrected sentence, as labeled. The browser indexes these offsets as code points. The service returns JSON errors for invalid input (400), size limits (413), and engine outages (503). The complete example response is in `evaluation/sample_api_response.json`.

## Reproduce the evaluation

The included data contain the full JFLEG development and test splits, the 48-item authored holdout, and the 10 handout examples. `data/DATASET_NOTES.md` describes the source, licensing, and protocol. The preprocessor can rebuild the aligned data from bundled originals or obtain the originals upstream. Run `python scripts/prepare_data.py --help` for the options.

With both servers running, execute the scorer into a fresh folder and run the automated tests.

```sh
python scripts/evaluate.py --api-url http://127.0.0.1:5057 --output evaluation_reproduced
python -m pytest -q
```

The full evaluation sends the same 805 cases through Basic and Conservative mode. The sources are 747 JFLEG test sentences, 48 authored cases (30 erroneous and 18 correct controls), and 10 handout acceptance cases. `comparison.csv` contains precision, recall, F₀.₅, exact match, and control changes. `predictions.csv` and `predictions.jsonl` contain every prediction and its reference data. `failure_review.json` documents manually interpreted cases. `context_demonstration.json` records the tense context example. The report explains the custom edit scorer and its limits.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| The browser cannot reach the application | Confirm `python app.py` is running and open the matching Flask port. |
| The application reports the grammar engine is unavailable | Confirm LanguageTool finished starting and that the adapter address matches its port. |
| Java is missing | Install a Java 17+ JDK and check `java -version`. The launcher also accepts `JAVA_HOME`. |
| The archive fails its checksum | Download a clean copy of the pinned release and rerun the bootstrap. |
| An incorrect sentence stays unchanged | Check any suggestions held for review. The engine can miss errors, and Conservative mode also withholds some recommendations. |

## Data and software sources

- JFLEG is provided under CC BY-NC-SA 4.0. The package uses the authors’ source files for the corpus identified by the assignment’s Kaggle link. [Official JFLEG release](https://github.com/keisks/jfleg) · [Corpus paper](https://aclanthology.org/E17-2037/) · [Assignment’s Kaggle mirror](https://www.kaggle.com/datasets/thedevastator/jfleg-english-grammatical-error-benchmark)
- The LanguageTool download includes its license notices. [LanguageTool local server documentation](https://dev.languagetool.org/http-server.html)

Add the student name and ID to the editable report before submitting if your course requires them. Export the edited Word file to PDF for the final report upload.
