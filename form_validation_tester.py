import csv
from datetime import datetime
import html
import json
from pathlib import Path
from playwright.sync_api import Error as PlaywrightError, Page, sync_playwright


DEFAULT_CONFIG: dict = {
    "url": "",
    "submit_selector": "button[type='submit'], #submit-btn",
    "success_selector": ".success, #form-result.success",
    "error_container_selector": ".error-msg, .error, .field-error, #form-result.fail",
    "fields": {
        "full_name": "#full_name",
        "email": "#email",
        "phone": "#phone",
        "password": "#password",
        "confirm_password": "#confirm_password",
    },
}


DEFAULT_TEST_CASES: list[dict] = [
    {
        "name": "Valid registration",
        "expected_type": "success",
        "expected_message": "successful",
        "data": {
            "full_name": "Meera Krishnan",
            "email": "meera.k@example.com",
            "phone": "+91-9876543210",
            "password": "StrongPass@123",
            "confirm_password": "StrongPass@123",
        },
    },
    {
        "name": "Empty mandatory fields",
        "expected_type": "validation_error",
        "expected_message": "required",
        "data": {
            "full_name": "",
            "email": "",
            "phone": "",
            "password": "",
            "confirm_password": "",
        },
    },
    {
        "name": "Invalid email format",
        "expected_type": "validation_error",
        "expected_message": "email",
        "data": {
            "full_name": "Arjun Menon",
            "email": "invalid-email",
            "phone": "9876543210",
            "password": "StrongPass@123",
            "confirm_password": "StrongPass@123",
        },
    },
    {
        "name": "Weak password conditions",
        "expected_type": "validation_error",
        "expected_message": "password",
        "data": {
            "full_name": "Diya Nair",
            "email": "diya.nair@example.com",
            "phone": "9876543210",
            "password": "123",
            "confirm_password": "123",
        },
    },
    {
        "name": "Invalid phone characters",
        "expected_type": "validation_error",
        "expected_message": "phone",
        "data": {
            "full_name": "Rohan Das",
            "email": "rohan.das@example.com",
            "phone": "abc-invalid-phone!",
            "password": "StrongPass@123",
            "confirm_password": "StrongPass@123",
        },
    },
    {
        "name": "Password mismatch",
        "expected_type": "validation_error",
        "expected_message": "match",
        "data": {
            "full_name": "Ananya Pillai",
            "email": "ananya.p@example.com",
            "phone": "9876543210",
            "password": "StrongPass@123",
            "confirm_password": "MismatchPassword@123",
        },
    },
]


def load_json_file(path: Path) -> object:
    """Read and parse a UTF-8 JSON file."""
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"File not found: '{path}'")
    return json.loads(path.read_text(encoding="utf-8"))


def load_config_and_cases(
    config_path: Path | None,
    cases_path: Path | None,
) -> tuple[dict, list[dict]]:
    """Load form configuration and test cases, falling back to sensible defaults."""
    config = {
        **DEFAULT_CONFIG,
        "fields": dict(DEFAULT_CONFIG["fields"]),
    }
    if config_path:
        cfg_data = load_json_file(config_path)
        if isinstance(cfg_data, dict):
            for k, v in cfg_data.items():
                if k == "fields" and isinstance(v, dict):
                    config["fields"].update(v)
                else:
                    config[k] = v

    if cases_path:
        raw_cases = load_json_file(cases_path)
        if not isinstance(raw_cases, list) or not raw_cases:
            raise ValueError("Test cases JSON must be a non-empty list of test case objects.")
        cases = raw_cases
    else:
        cases = DEFAULT_TEST_CASES

    return config, cases


def collect_visible_texts(page: Page, selector: str) -> list[str]:
    """Return non-empty trimmed text strings for visible elements matching selector."""
    if not selector:
        return []
    texts: list[str] = []
    loc = page.locator(selector)
    for i in range(loc.count()):
        item = loc.nth(i)
        try:
            if item.is_visible():
                txt = " ".join((item.inner_text() or "").split())
                if txt:
                    texts.append(txt)
        except PlaywrightError:
            continue
    return texts


def evaluate_case_outcome(
    page: Page,
    test_case: dict,
    config: dict,
) -> tuple[str, str, str]:
    """
    Evaluate whether actual UI state matches expected_type ('success' or 'validation_error')
    and optional expected_message. Returns (status, expected_summary, actual_summary).
    """
    expected_type = str(test_case.get("expected_type", "validation_error")).strip().lower()
    expected_msg = str(test_case.get("expected_message", "")).strip()

    expected_summary = (
        "Successful submission"
        if expected_type == "success"
        else f"Validation error ({expected_msg})" if expected_msg else "Validation error"
    )

    success_texts = collect_visible_texts(page, str(config.get("success_selector", "")).strip())
    error_texts = collect_visible_texts(page, str(config.get("error_container_selector", "")).strip())

    # Deduplicate while preserving order
    unique_errors = list(dict.fromkeys(error_texts))
    unique_success = list(dict.fromkeys(success_texts))

    if expected_type == "success":
        submission_blocked = len(unique_errors) > 0 and len(unique_success) == 0
        if submission_blocked:
            actual_summary = f"Submission blocked with error: {' | '.join(unique_errors)}"
            return "FAIL", expected_summary, actual_summary

        if not unique_success:
            actual_summary = "No success confirmation displayed"
            return "FAIL", expected_summary, actual_summary

        combined_success = " | ".join(unique_success)
        if expected_msg and expected_msg.lower() not in combined_success.lower():
            actual_summary = f"Success shown without expected text '{expected_msg}': {combined_success}"
            return "FAIL", expected_summary, actual_summary

        return "PASS", expected_summary, f"Successful submission: {combined_success}"

    # Otherwise expected_type == "validation_error"
    if unique_success:
        actual_summary = f"Invalid submission succeeded unexpectedly: {' | '.join(unique_success)}"
        return "FAIL", expected_summary, actual_summary

    if not unique_errors:
        actual_summary = "No validation error displayed"
        return "FAIL", expected_summary, actual_summary

    combined_errors = " | ".join(unique_errors)
    if expected_msg and expected_msg.lower() not in combined_errors.lower():
        actual_summary = f"Error shown ('{combined_errors}') did not match expected '{expected_msg}'"
        return "FAIL", expected_summary, actual_summary

    return "PASS", expected_summary, f"Validation error: {combined_errors}"


def write_csv_report(results: list[dict], csv_path: Path) -> None:
    """Write test execution summary to CSV."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "Test Case",
        "Expected Result",
        "Actual Result",
        "Status",
        "Screenshot",
        "Timestamp",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)


def write_html_report(results: list[dict], html_path: Path, report_dir: Path) -> None:
    """Generate an HTML test report embedding screenshots for failed test cases."""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    total = len(results)
    passed = sum(1 for r in results if r["Status"] == "PASS")
    failed = total - passed

    rows_html: list[str] = []
    for idx, r in enumerate(results, start=1):
        status_cls = "pass" if r["Status"] == "PASS" else "fail"
        shot_cell = "—"
        if r["Status"] != "PASS" and r.get("Screenshot"):
            shot_file = Path(r["Screenshot"])
            try:
                rel_src = shot_file.resolve().relative_to(report_dir.resolve()).as_posix()
            except ValueError:
                rel_src = shot_file.as_posix()
            shot_cell = (
                f'<a href="{html.escape(rel_src)}" target="_blank">View Screenshot</a><br/>'
                f'<img src="{html.escape(rel_src)}" alt="Failure screenshot for {html.escape(r["Test Case"])}" class="shot"/>'
            )

        rows_html.append(
            f"""
            <tr class="{status_cls}">
              <td>{idx}</td>
              <td>{html.escape(str(r["Test Case"]))}</td>
              <td>{html.escape(str(r["Expected Result"]))}</td>
              <td>{html.escape(str(r["Actual Result"]))}</td>
              <td><span class="badge {status_cls}">{html.escape(str(r["Status"]))}</span></td>
              <td>{shot_cell}</td>
              <td>{html.escape(str(r["Timestamp"]))}</td>
            </tr>
            """
        )

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Automated Form Validation Report</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; color: #222; }}
    .summary {{ display: flex; gap: 16px; margin-bottom: 18px; }}
    .card {{ padding: 12px 18px; border-radius: 8px; border: 1px solid #ddd; background: #f9fafb; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ border: 1px solid #ddd; padding: 10px; text-align: left; vertical-align: top; }}
    th {{ background: #1f4e78; color: #fff; }}
    tr.fail {{ background: #fff6f6; }}
    .badge {{ padding: 3px 9px; border-radius: 4px; font-weight: bold; font-size: 12px; }}
    .badge.pass {{ background: #e6f4ea; color: #137333; }}
    .badge.fail {{ background: #fce8e6; color: #c5221f; }}
    .shot {{ margin-top: 6px; max-width: 260px; border: 1px solid #ccc; border-radius: 4px; display: block; }}
  </style>
</head>
<body>
  <h1>Automated Form Validation Test Report</h1>
  <div class="summary">
    <div class="card"><strong>Total Tests:</strong> {total}</div>
    <div class="card"><strong>Passed:</strong> {passed}</div>
    <div class="card"><strong>Failed:</strong> {failed}</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Test Case</th>
        <th>Expected Result</th>
        <th>Actual Result</th>
        <th>Status</th>
        <th>Failure Screenshot</th>
        <th>Timestamp</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
    </tbody>
  </table>
</body>
</html>
"""
    html_path.write_text(page_html, encoding="utf-8")


def run_validation_suite(
    url_override: str = "",
    config_file_str: str = "validation_config.json",
    cases_file_str: str = "validation_test_cases.json",
    output_dir_str: str = "./validation_report",
    headless: bool = True,
) -> None:
    """Execute all form validation test cases and generate CSV + HTML reports."""
    cfg_path = Path(config_file_str.strip().strip('"').strip("'")).expanduser() if config_file_str.strip() else None
    cases_path = Path(cases_file_str.strip().strip('"').strip("'")).expanduser() if cases_file_str.strip() else None
    out_dir = Path(output_dir_str.strip().strip('"').strip("'")).expanduser()
    shots_dir = out_dir / "screenshots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    config, test_cases = load_config_and_cases(
        config_path=cfg_path if (cfg_path and cfg_path.exists()) else None,
        cases_path=cases_path if (cases_path and cases_path.exists()) else None,
    )

    target_url = url_override.strip() or str(config.get("url", "")).strip()
    if not target_url:
        raise ValueError("Target form URL must be provided via input or config JSON.")

    fields_map: dict[str, str] = config.get("fields", {})
    submit_selector = str(config.get("submit_selector", "button[type='submit']")).strip()

    results: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page()

        for idx, tc in enumerate(test_cases, start=1):
            case_name = str(tc.get("name", f"Test Case {idx}")).strip()
            case_data: dict = tc.get("data", {}) if isinstance(tc.get("data"), dict) else {}
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            safe_slug = "".join(c if c.isalnum() or c in {"-", "_"} else "_" for c in case_name).strip("_") or f"case_{idx}"
            shot_path = shots_dir / f"{idx:02d}_{safe_slug}.png"

            try:
                page.goto(target_url, wait_until="domcontentloaded", timeout=15000)

                for field_key, val in case_data.items():
                    selector = fields_map.get(field_key)
                    if not selector:
                        continue
                    loc = page.locator(selector).first
                    loc.wait_for(state="visible", timeout=6000)
                    loc.fill("" if val is None else str(val))

                page.locator(submit_selector).first.click(timeout=6000)
                page.wait_for_timeout(300)

                status, expected_summary, actual_summary = evaluate_case_outcome(page, test_case=tc, config=config)
                saved_shot = ""
                if status != "PASS":
                    page.screenshot(path=str(shot_path), full_page=True)
                    saved_shot = str(shot_path)

            except (PlaywrightError, ValueError, OSError) as exc:
                status = "FAIL"
                expected_summary = str(tc.get("expected_message") or tc.get("expected_type") or "Expected outcome")
                actual_summary = f"Execution error: {exc}"
                try:
                    page.screenshot(path=str(shot_path), full_page=True)
                    saved_shot = str(shot_path)
                except PlaywrightError:
                    saved_shot = ""

            results.append(
                {
                    "Test Case": case_name,
                    "Expected Result": expected_summary,
                    "Actual Result": actual_summary,
                    "Status": status,
                    "Screenshot": saved_shot,
                    "Timestamp": timestamp,
                }
            )
            print(f"[{status:<4}] {case_name} -> {actual_summary}")

        browser.close()

    csv_path = out_dir / "validation_report.csv"
    html_path = out_dir / "validation_report.html"
    write_csv_report(results, csv_path=csv_path)
    write_html_report(results, html_path=html_path, report_dir=out_dir)

    passed_cnt = sum(1 for r in results if r["Status"] == "PASS")
    failed_cnt = len(results) - passed_cnt
    print("\n--- Validation Suite Summary ---")
    print(f"Total Test Cases : {len(results)}")
    print(f"Passed           : {passed_cnt}")
    print(f"Failed           : {failed_cnt}")
    print(f"CSV Report       : {csv_path.resolve()}")
    print(f"HTML Report      : {html_path.resolve()}")


def main() -> None:
    url_in = input("Enter registration form URL (press Enter to use URL from config): ").strip()
    cfg_in = input("Enter validation config JSON path (default validation_config.json): ").strip() or "validation_config.json"
    cases_in = input("Enter test cases JSON path (default validation_test_cases.json): ").strip() or "validation_test_cases.json"
    out_in = input("Enter output directory (default ./validation_report): ").strip() or "./validation_report"
    headless_in = input("Run in headless mode? (y/n, default y): ").strip().lower()

    try:
        run_validation_suite(
            url_override=url_in,
            config_file_str=cfg_in,
            cases_file_str=cases_in,
            output_dir_str=out_in,
            headless=(headless_in != "n"),
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError, OSError) as exc:
        print(f"Validation runner error: {exc}")


if __name__ == "__main__":
    main()