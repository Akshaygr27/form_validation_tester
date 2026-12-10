# Automated Form Validation Tester

A Python QA automation utility built with `Playwright` that executes data-driven test cases against web registration forms, verifies validation messages and submission outcomes, captures full-page screenshots on failures, and exports both a CSV report and an HTML report with embedded failure screenshots.

## Features

- **Data-Driven Test Cases:** Runs configurable scenarios (such as valid submissions, empty required fields, invalid email formats, weak passwords, invalid phone characters, and mismatched passwords) from JSON or built-in defaults.
- **Validation & Submission Assertions:** Checks visible error/success indicators and verifies whether invalid submissions are blocked or valid submissions succeed.
- **Failure Screenshots:** Captures full-page PNG screenshots under `screenshots/` whenever a test case fails.
- **CSV & HTML Reporting:** Generates `validation_report.csv` and `validation_report.html` (with embedded failure screenshots and pass/fail totals).

## Tech Stack

- **Python 3** (`pathlib`, `json`, `csv`, `html`, `datetime`)
- **Playwright** (`playwright.sync_api`)

## Getting Started

### Prerequisites

- Python 3.9 or higher with `playwright` installed, plus the Chromium browser binary.

### Installation & Usage

1. Clone or download the repository and install dependencies:

   ```bash
   git clone <your-repo-url>
   cd <your-repo-folder>
   pip install playwright
   playwright install chromium

2. Run 

    python form_validation_tester.py