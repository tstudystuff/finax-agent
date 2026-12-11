import time
import csv
import json
import os
import re
import atexit

from datetime import date, timedelta, datetime
from urllib.parse import urljoin
from statistics import median

from selenium import webdriver
from selenium.common.exceptions import (
    TimeoutException,
    StaleElementReferenceException
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


# ============================================================
# DIRECTORY SETUP
# ============================================================

script_directory = os.path.dirname(
    os.path.abspath(__file__)
)

project_directory = os.path.dirname(
    script_directory
)

data_directory = os.path.join(
    project_directory,
    "data"
)

os.makedirs(
    data_directory,
    exist_ok=True
)

print(f"Data directory: {data_directory}")


# ============================================================
# CHROME SETUP
# ============================================================

chrome_options = webdriver.ChromeOptions()

# HEADLESS MODE DISABLED
# Uncomment this line when everything is working.
# chrome_options.add_argument("--headless=new")

chrome_options.add_argument("--window-size=1920,1080")

driver = webdriver.Chrome(
    options=chrome_options
)

wait = WebDriverWait(driver, 60)

atexit.register(driver.quit)

URL = "https://www.nasdaq.com/market-activity/dividends"

BASE_URL = "https://www.nasdaq.com"


# ============================================================
# DATE SETTINGS
# ============================================================

today = date.today()

# Available modes:
#
# "10_ex_dividend_days"
# Check 10 Monday-Friday dates.
#
# "following_friday"
# Stop on Friday of next week.

WINDOW_MODE = "10_ex_dividend_days"

BUSINESS_DAY_LEAD = 2

NUMBER_OF_DAYS = 10


# ============================================================
# DATE HELPERS
# ============================================================

def next_weekday(candidate):

    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)

    return candidate


def add_business_days(start_date, count):

    result = start_date

    for _ in range(count):

        result += timedelta(days=1)

        result = next_weekday(result)

    return result


def parse_date_text(value):

    if not value:
        return None

    value = value.strip()

    formats = [
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m/%d/%y",
        "%m-%d-%Y",
        "%m-%d-%y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%b %d %Y",
        "%B %d %Y"
    ]

    for fmt in formats:

        try:
            return datetime.strptime(
                value,
                fmt
            ).date()

        except ValueError:
            pass

    match = re.search(
        r"(\d{1,2}/\d{1,2}/\d{2,4})",
        value
    )

    if match:

        for fmt in [
            "%m/%d/%Y",
            "%m/%d/%y"
        ]:

            try:
                return datetime.strptime(
                    match.group(1),
                    fmt
                ).date()

            except ValueError:
                pass

    return None


# ============================================================
# BUILD DATE RANGE
# ============================================================

first_run_day = next_weekday(today)

first_target_date = add_business_days(
    first_run_day,
    BUSINESS_DAY_LEAD
)

first_run_week_monday = (
    first_run_day
    - timedelta(days=first_run_day.weekday())
)

following_friday = (
    first_run_week_monday
    + timedelta(days=11)
)

if WINDOW_MODE == "following_friday":

    LAST_EX_DIVIDEND_DATE = following_friday

elif WINDOW_MODE == "10_ex_dividend_days":

    LAST_EX_DIVIDEND_DATE = add_business_days(
        first_target_date,
        NUMBER_OF_DAYS - 1
    )

else:

    raise ValueError(
        f"Unknown WINDOW_MODE: {WINDOW_MODE}"
    )


def build_weekly_scrape_plan(current_date):

    current = next_weekday(current_date)

    run_days = []

    while True:

        target = add_business_days(
            current,
            BUSINESS_DAY_LEAD
        )

        if target > LAST_EX_DIVIDEND_DATE:
            break

        run_days.append({
            "run_date": current,
            "target_date": target
        })

        current = next_weekday(
            current + timedelta(days=1)
        )

    return run_days


scrape_plan = build_weekly_scrape_plan(today)


# ============================================================
# DISPLAY SCRAPE PLAN
# ============================================================

print()
print("=" * 60)
print("EX-DIVIDEND SCRAPE PLAN")
print("=" * 60)

print(f"Today: {today} ({today:%A})")

print(f"Window mode: {WINDOW_MODE}")

print(f"First simulated run date: {first_run_day}")

print(f"First ex-dividend target: {first_target_date}")

print(
    f"FINAL EX-DIVIDEND CUTOFF: "
    f"{LAST_EX_DIVIDEND_DATE} "
    f"({LAST_EX_DIVIDEND_DATE:%A})"
)

print(
    f"Planned ex-dividend weekdays: "
    f"{len(scrape_plan)}"
)

print()

for item in scrape_plan:

    print(
        f"Simulated run {item['run_date']} "
        f"-> EX-DIVIDEND TARGET "
        f"{item['target_date']}"
    )

print("=" * 60)


# ============================================================
# COOKIE POPUP
# ============================================================

def accept_cookies():

    try:

        accept_btn = WebDriverWait(
            driver,
            5
        ).until(
            EC.element_to_be_clickable(
                (
                    By.ID,
                    "onetrust-accept-btn-handler"
                )
            )
        )

        accept_btn.click()

        print("Cookie popup accepted.")

        time.sleep(1)

    except TimeoutException:

        print("No cookie popup appeared.")


# ============================================================
# GET TIME BELT BUTTONS
# ============================================================

def get_time_belt_buttons():

    return driver.find_elements(
        By.CSS_SELECTOR,
        ".time-belt__list .time-belt__item"
    )


# ============================================================
# GET TIME BELT DATES
# ============================================================

def get_time_belt_dates():

    buttons = get_time_belt_buttons()

    results = []

    for button in buttons:

        try:

            year = int(
                button.get_attribute("data-year")
            )

            month = int(
                button.get_attribute("data-month")
            )

            day = int(
                button.get_attribute("data-day")
            )

            button_date = date(
                year,
                month,
                day
            )

            results.append(
                (button_date, button)
            )

        except Exception:
            continue

    return results


# ============================================================
# SAVE ERROR DIAGNOSTICS
# ============================================================

def save_error_diagnostics():

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    screenshot_path = os.path.join(
        data_directory,
        f"nasdaq_error_{timestamp}.png"
    )

    html_path = os.path.join(
        data_directory,
        f"nasdaq_error_{timestamp}.html"
    )

    try:

        driver.save_screenshot(
            screenshot_path
        )

        print(
            f"Screenshot saved: "
            f"{screenshot_path}"
        )

    except Exception as error:

        print(
            f"Could not save screenshot: "
            f"{error}"
        )

    try:

        with open(
            html_path,
            "w",
            encoding="utf-8"
        ) as html_file:

            html_file.write(
                driver.page_source
            )

        print(
            f"Page HTML saved: {html_path}"
        )

    except Exception as error:

        print(
            f"Could not save HTML: {error}"
        )


# ============================================================
# RESET DIVIDEND CALENDAR
# ============================================================

def reset_dividend_calendar():

    print()
    print("=" * 60)
    print("LOADING NASDAQ DIVIDEND CALENDAR")
    print("=" * 60)

    for attempt in range(1, 4):

        print(
            f"Calendar loading attempt "
            f"{attempt} of 3"
        )

        try:

            driver.get(URL)

            time.sleep(5)

            accept_cookies()

            def time_belt_ready(browser):

                try:

                    return (
                        len(get_time_belt_dates()) > 0
                    )

                except Exception:

                    return False

            WebDriverWait(
                driver,
                60
            ).until(
                time_belt_ready
            )

            time.sleep(2)

            dates = [
                button_date
                for button_date, button
                in get_time_belt_dates()
            ]

            if dates:

                print(
                    f"Calendar loaded: "
                    f"{min(dates)} -> {max(dates)}"
                )

                return

        except TimeoutException:

            print(
                "Calendar buttons did not load."
            )

            print(
                f"Current URL: "
                f"{driver.current_url}"
            )

            print(
                f"Page title: {driver.title}"
            )

            if attempt < 3:

                print(
                    "Retrying calendar..."
                )

                time.sleep(5)

    save_error_diagnostics()

    raise RuntimeError(
        "Nasdaq calendar failed to load "
        "after three attempts."
    )


# ============================================================
# GET DIVIDEND TABLE ROWS
# ============================================================

def get_table_rows():

    table_component = driver.find_element(
        By.CSS_SELECTOR,
        "nsdq-table-sort"
    )

    shadow_root = table_component.shadow_root

    return shadow_root.find_elements(
        By.CSS_SELECTOR,
        'div[role="row"].table-row'
    )


def get_dividend_row_count():

    try:

        return len(
            get_table_rows()
        )

    except Exception:

        return 0


# ============================================================
# CHECK FOR NO REPORTS
# ============================================================

def has_no_reports_message():

    try:

        elements = driver.find_elements(
            By.CSS_SELECTOR,
            ".dividends-calendar__no-results"
        )

        for element in elements:

            try:

                if element.is_displayed():

                    text = (
                        element.text
                        .strip()
                        .lower()
                    )

                    if (
                        "there are no reports"
                        in text
                    ):

                        return True

            except StaleElementReferenceException:

                continue

    except Exception:

        pass

    return False


# ============================================================
# CLICK TIME BELT DATE
# ============================================================

def click_time_belt_date(target_date):

    for button_date, button in get_time_belt_dates():

        if button_date == target_date:

            print(
                f"Clicking date: "
                f"{target_date:%A %Y-%m-%d}"
            )

            driver.execute_script(
                "arguments[0].click();",
                button
            )

            return True

    return False


# ============================================================
# WAIT FOR ACTIVE DATE
# ============================================================

def wait_for_selected_date(target_date):

    def date_loaded(browser):

        try:

            for button_date, button in (
                get_time_belt_dates()
            ):

                if button_date == target_date:

                    classes = (
                        button.get_attribute("class")
                        or ""
                    )

                    if (
                        "time-belt__item--active"
                        in classes
                    ):

                        return True

        except Exception:

            return False

        return False

    try:

        WebDriverWait(
            driver,
            60
        ).until(
            date_loaded
        )

        time.sleep(2)

        return True

    except TimeoutException:

        print(
            f"Timed out selecting {target_date}"
        )

        return False


# ============================================================
# CHECK WHETHER DATE HAS DIVIDENDS
# ============================================================

def date_has_dividends(target_date):

    print(
        f"Checking dividend data "
        f"for {target_date}"
    )

    def date_results_ready(browser):

        if has_no_reports_message():

            return "no_reports"

        try:

            rows = get_table_rows()

            for row in rows:

                cells = row.find_elements(
                    By.CSS_SELECTOR,
                    'div[role="cell"]'
                )

                if len(cells) >= 3:

                    row_date = parse_date_text(
                        cells[2].text
                    )

                    if row_date == target_date:

                        return "rows_found"

        except Exception:

            return False

        return False

    try:

        result = WebDriverWait(
            driver,
            60
        ).until(
            date_results_ready
        )

    except TimeoutException:

        save_error_diagnostics()

        raise RuntimeError(
            f"Could not confirm dividend results "
            f"for {target_date}."
        )

    if result == "no_reports":

        print(
            f"No dividend reports on {target_date}"
        )

        return False

    print(
        f"Dividend rows found: "
        f"{get_dividend_row_count()}"
    )

    return True


# ============================================================
# CLICK NEXT WEEK'S MONDAY
# ============================================================

def click_next_week_monday():

    current_buttons = get_time_belt_dates()

    if not current_buttons:

        raise RuntimeError(
            "Could not find time belt buttons."
        )

    current_dates = [
        button_date
        for button_date, button
        in current_buttons
    ]

    last_date = max(current_dates)

    next_monday = (
        last_date + timedelta(days=1)
    )

    while next_monday.weekday() != 0:

        next_monday += timedelta(days=1)

    print()
    print("=" * 60)

    print(
        f"Current time belt ends: "
        f"{last_date}"
    )

    print(
        f"Loading next week: "
        f"{next_monday}"
    )

    calendar_button = wait.until(
        EC.element_to_be_clickable(
            (
                By.CSS_SELECTOR,
                ".date-picker__toggle"
            )
        )
    )

    driver.execute_script(
        "arguments[0].click();",
        calendar_button
    )

    time.sleep(1)

    # Allow the calendar to advance into another
    # month if the desired Monday is not visible.

    monday_link = None

    for month_attempt in range(4):

        calendar_cells = driver.find_elements(
            By.CSS_SELECTOR,
            '.date-picker__calendar '
            'td[data-handler="selectDay"]'
        )

        for cell in calendar_cells:

            try:

                cell_year = int(
                    cell.get_attribute("data-year")
                )

                cell_month = int(
                    cell.get_attribute("data-month")
                )

                link = cell.find_element(
                    By.CSS_SELECTOR,
                    "a[data-date]"
                )

                cell_day = int(
                    link.get_attribute("data-date")
                )

                candidate = date(
                    cell_year,
                    cell_month + 1,
                    cell_day
                )

                if candidate == next_monday:

                    monday_link = link

                    break

            except Exception:

                continue

        if monday_link is not None:

            break

        if month_attempt == 3:

            break

        next_month_selectors = [
            ".date-picker__calendar .ui-datepicker-next",
            ".date-picker__calendar [data-handler='next']",
            ".ui-datepicker-next"
        ]

        next_month_button = None

        for selector in next_month_selectors:

            elements = driver.find_elements(
                By.CSS_SELECTOR,
                selector
            )

            for element in elements:

                if (
                    element.is_displayed()
                    and element.is_enabled()
                ):

                    next_month_button = element

                    break

            if next_month_button is not None:

                break

        if next_month_button is None:

            break

        driver.execute_script(
            "arguments[0].click();",
            next_month_button
        )

        time.sleep(1)

    if monday_link is None:

        save_error_diagnostics()

        raise RuntimeError(
            f"Could not find next Monday "
            f"{next_monday} in calendar."
        )

    print(
        f"Found next week's Monday: "
        f"{next_monday}"
    )

    driver.execute_script(
        "arguments[0].click();",
        monday_link
    )

    def new_time_belt_loaded(browser):

        try:

            dates = [
                button_date
                for button_date, button
                in get_time_belt_dates()
            ]

            return (
                len(dates) > 0
                and next_monday in dates
            )

        except Exception:

            return False

    WebDriverWait(
        driver,
        60
    ).until(
        new_time_belt_loaded
    )

    time.sleep(2)

    print("New time belt loaded.")


# ============================================================
# LOAD EXACT TARGET DATE
# ============================================================

def load_exact_target_date(target_date):

    if target_date > LAST_EX_DIVIDEND_DATE:

        raise ValueError(
            f"Target date exceeds cutoff: "
            f"{target_date}"
        )

    for attempt in range(12):

        print()
        print("=" * 60)

        print(
            f"Loading target: "
            f"{target_date:%A %Y-%m-%d}"
        )

        time_belt = get_time_belt_dates()

        if not time_belt:

            raise RuntimeError(
                "Could not read Nasdaq time belt."
            )

        available_dates = [
            button_date
            for button_date, button
            in time_belt
        ]

        first_date = min(available_dates)

        last_date = max(available_dates)

        print(
            f"Current time belt: "
            f"{first_date} -> {last_date}"
        )

        if target_date not in available_dates:

            if target_date > last_date:

                click_next_week_monday()

                continue

            raise RuntimeError(
                f"Target {target_date} is outside "
                f"the displayed calendar."
            )

        if not click_time_belt_date(target_date):

            raise RuntimeError(
                f"Could not click {target_date}."
            )

        if not wait_for_selected_date(target_date):

            save_error_diagnostics()

            raise RuntimeError(
                f"Could not load {target_date}."
            )

        return date_has_dividends(target_date)

    raise RuntimeError(
        f"Unable to reach target date "
        f"{target_date}."
    )


# ============================================================
# FIND NEXT DATE WITH DIVIDENDS
# ============================================================

def find_next_dividend_date(start_date):

    candidate = next_weekday(start_date)

    while candidate <= LAST_EX_DIVIDEND_DATE:

        print()
        print("=" * 60)

        print(
            f"CHECKING SLOT DATE: "
            f"{candidate:%A %Y-%m-%d}"
        )

        print("=" * 60)

        if load_exact_target_date(candidate):

            print(
                f"Using dividend date: {candidate}"
            )

            return candidate

        print(
            f"No reports for {candidate}. "
            f"Trying next weekday."
        )

        candidate = next_weekday(
            candidate + timedelta(days=1)
        )

    print(
        f"Reached cutoff: "
        f"{LAST_EX_DIVIDEND_DATE}"
    )

    return None


# ============================================================
# EXTRACT ONE TABLE ROW
# ============================================================

def extract_dividend_row(row):

    cells = row.find_elements(
        By.CSS_SELECTOR,
        'div[role="cell"]'
    )

    if len(cells) < 6:

        return None

    ticker = cells[0].text.strip()

    company = cells[1].text.strip()

    ex_dividend_date = cells[2].text.strip()

    payment_date = cells[3].text.strip()

    amount = cells[5].text.strip()

    ticker_url = ""

    try:

        nef_link = cells[0].find_element(
            By.CSS_SELECTOR,
            "nef-link"
        )

        nef_shadow_root = nef_link.shadow_root

        ticker_link = nef_shadow_root.find_element(
            By.CSS_SELECTOR,
            "a[href]"
        )

        href = (
            ticker_link.get_attribute("href")
            or ""
        )

        ticker_url = urljoin(
            BASE_URL,
            href
        )

    except Exception:

        if ticker:

            ticker_url = (
                f"{BASE_URL}/market-activity/"
                f"stocks/{ticker.lower()}/"
                f"dividend-history"
            )

    return [
        ticker,
        company,
        ex_dividend_date,
        payment_date,
        amount,
        ticker_url
    ]


# ============================================================
# PAGINATION SIGNATURE
# ============================================================

def get_page_signature():

    try:

        rows = get_table_rows()

        return tuple(
            row.text.strip()
            for row in rows
        )

    except Exception:

        return ()


# ============================================================
# EXTRACT ALL DIVIDEND TABLE PAGES
# ============================================================

def extract_current_dividend_rows(target_date):

    print()
    print("=" * 60)
    print("DIVIDEND TABLE")
    print("=" * 60)

    collected_rows = []

    seen_rows = set()

    seen_pages = set()

    page_number = 1

    while True:

        wait.until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    "nsdq-table-sort"
                )
            )
        )

        rows = get_table_rows()

        page_signature = get_page_signature()

        if page_signature in seen_pages:

            raise RuntimeError(
                "Duplicate pagination page detected."
            )

        seen_pages.add(page_signature)

        print()
        print(
            f"Page {page_number}: "
            f"{len(rows)} rows"
        )

        if not rows:

            raise RuntimeError(
                f"Expected rows for {target_date}, "
                f"but the table is empty."
            )

        for row_index in range(len(rows)):

            values = None

            for attempt in range(3):

                try:

                    fresh_rows = get_table_rows()

                    row = fresh_rows[row_index]

                    values = extract_dividend_row(
                        row
                    )

                    break

                except StaleElementReferenceException:

                    time.sleep(1)

            if not values:

                raise RuntimeError(
                    f"Could not extract row "
                    f"{row_index} on page "
                    f"{page_number}."
                )

            actual_row_date = parse_date_text(
                values[2]
            )

            # Ensure each row belongs to the selected
            # ex-dividend date, not the previous date.

            if actual_row_date != target_date:

                save_error_diagnostics()

                raise RuntimeError(
                    f"Unexpected dividend date "
                    f"{values[2]} for ticker "
                    f"{values[0]}; expected "
                    f"{target_date}."
                )

            row_key = tuple(values)

            if row_key in seen_rows:

                continue

            seen_rows.add(row_key)

            collected_rows.append(values)

            print(values)

        # ----------------------------------------------------
        # NEXT PAGE
        # ----------------------------------------------------

        next_buttons = driver.find_elements(
            By.CSS_SELECTOR,
            "button.pagination__next"
        )

        next_button = None

        for button in next_buttons:

            if button.is_displayed():

                next_button = button

                break

        if next_button is None:

            print("No Next button found.")

            break

        if (
            not next_button.is_enabled()
            or next_button.get_attribute("disabled")
            is not None
            or next_button.get_attribute("aria-disabled")
            == "true"
        ):

            print("No more pages.")

            break

        old_signature = get_page_signature()

        print("Clicking Next page...")

        driver.execute_script(
            "arguments[0].click();",
            next_button
        )

        def next_page_loaded(browser):

            signature = get_page_signature()

            return (
                bool(signature)
                and signature != old_signature
            )

        try:

            WebDriverWait(
                driver,
                60
            ).until(
                next_page_loaded
            )

        except TimeoutException:

            save_error_diagnostics()

            raise RuntimeError(
                f"Pagination failed for "
                f"{target_date}."
            )

        time.sleep(1)

        page_number += 1

    return collected_rows


# ============================================================
# DIVIDEND FREQUENCY LABELS
# ============================================================

def frequency_label(payments_per_year):

    if payments_per_year is None:

        return "Unknown"

    labels = {
        365: "Daily",
        52: "Weekly",
        26: "Bi-Weekly",
        12: "12 (Monthly)",
        6: "6 (6x/year)",
        4: "4 (Quarterly)",
        3: "3 (3x/year)",
        2: "2 (Semi-Annual)",
        1: "1 (Annual)"
    }

    return labels.get(
        payments_per_year,
        f"{payments_per_year} (x/year)"
    )


# ============================================================
# CALCULATE DIVIDEND FREQUENCY
# ============================================================

def calculate_dividend_frequency(dates):

    dates = sorted(set(dates))

    if len(dates) < 3:
        return None

    # Use the most recent 17 dividend dates.
    # This prevents older payment schedules from
    # interfering with the current frequency.

    dates = dates[-17:]

    calendar_intervals = []
    business_intervals = []

    # ========================================================
    # CALCULATE CALENDAR AND BUSINESS DAY INTERVALS
    # ========================================================

    for index in range(1, len(dates)):

        previous_date = dates[index - 1]
        current_date = dates[index]

        calendar_days = (
            current_date - previous_date
        ).days

        if calendar_days <= 0:
            continue

        calendar_intervals.append(calendar_days)

        business_days = 0

        check_date = previous_date

        while check_date < current_date:

            check_date += timedelta(days=1)

            if check_date.weekday() < 5:
                business_days += 1

        business_intervals.append(business_days)

    if not calendar_intervals:
        return None

    print()
    print("DIVIDEND FREQUENCY ANALYSIS")
    print(f"Calendar intervals: {calendar_intervals}")
    print(f"Business intervals: {business_intervals}")

    # ========================================================
    # DAILY DIVIDENDS — HIGHEST PRIORITY
    # ========================================================

    interval_count = len(business_intervals)

    consecutive_business_days = sum(
        1
        for interval in business_intervals
        if interval == 1
    )

    short_business_intervals = sum(
        1
        for interval in business_intervals
        if 1 <= interval <= 2
    )

    daily_ratio = (
        consecutive_business_days / interval_count
    )

    short_interval_ratio = (
        short_business_intervals / interval_count
    )

    # Daily dividends normally occur every business day.
    #
    # Friday to Monday = 1 business day.
    # Friday to Tuesday after a Monday holiday = 2.
    #
    # Allow occasional holidays or missing records.

    if (
        daily_ratio >= 0.60
        and short_interval_ratio >= 0.80
        and median(business_intervals) == 1
    ):

        print("Frequency detected: Daily")

        return 252

    # ========================================================
    # OTHER DIVIDEND FREQUENCIES
    # ========================================================

    schedules = [

        # Payments per year, expected interval, tolerance

        (52, 7, 2),          # Weekly
        (26, 14, 3),         # Bi-weekly
        (24, 15.22, 4),      # Semi-monthly
        (12, 30.44, 7),      # Monthly
        (6, 60.83, 12),      # Every two months
        (4, 91.25, 18),      # Quarterly
        (3, 121.67, 24),     # Three times per year
        (2, 182.5, 30),      # Semi-annual
        (1, 365.25, 45)      # Annual

    ]

    best_frequency = None
    best_score = None
    best_match_ratio = 0

    median_days = median(calendar_intervals)

    for frequency, expected_days, tolerance in schedules:

        matching_intervals = [

            interval

            for interval in calendar_intervals

            if abs(
                interval - expected_days
            ) <= tolerance

        ]

        match_ratio = (
            len(matching_intervals)
            / len(calendar_intervals)
        )

        median_error = abs(
            median_days - expected_days
        )

        if matching_intervals:

            average_error = sum(

                abs(interval - expected_days)

                for interval in matching_intervals

            ) / len(matching_intervals)

        else:

            average_error = float("inf")

        score = (

            match_ratio,
            -median_error / expected_days,
            -average_error / expected_days

        )

        if best_score is None or score > best_score:

            best_score = score
            best_frequency = frequency
            best_match_ratio = match_ratio

    # ========================================================
    # VERIFY FREQUENCY
    # ========================================================

    if best_frequency is None:

        print("Frequency detected: Unknown")

        return None

    if best_match_ratio < 0.60:

        print("Frequency detected: Unknown")
        print("Insufficient consistent dividend history.")

        return None

    print(
        f"Frequency detected: "
        f"{best_frequency} payments per year"
    )

    print(
        f"Confidence ratio: "
        f"{best_match_ratio:.2f}"
    )

    return best_frequency

# ============================================================
# MEDIAN DIVIDEND INTERVAL
# ============================================================

def calculate_median_interval(dates):

    dates = sorted(set(dates))

    if len(dates) < 2:

        return "Unknown"

    intervals = [
        (
            dates[index]
            - dates[index - 1]
        ).days

        for index in range(1, len(dates))
    ]

    intervals = [
        interval
        for interval in intervals
        if interval > 0
    ]

    if not intervals:

        return "Unknown"

    return round(
        median(intervals),
        1
    )


# ============================================================
# GET STOCK PRICE
# ============================================================

def get_stock_price(browser):

    selectors = [
        '[data-testid="quote-header-last-sale-price"]',

        ".quote-header__last-sale-price",

        ".quote-header-container .last-sale-price",

        '.quote-header-container [class*="last-sale"]',

        '.quote-header-container [class*="price"]',

        "quote-header"
    ]

    for selector in selectors:

        try:

            elements = browser.find_elements(
                By.CSS_SELECTOR,
                selector
            )

            for element in elements:

                text = element.text.strip()

                if not text:

                    continue

                match = re.search(
                    r"\$\s*([0-9,]+(?:\.[0-9]+)?)",
                    text
                )

                if match:

                    return "$" + match.group(1)

                clean = (
                    text
                    .replace(",", "")
                    .strip()
                )

                if re.fullmatch(
                    r"\d+(?:\.\d+)?",
                    clean
                ):

                    return "$" + clean

        except Exception:

            continue

    try:

        header = browser.find_element(
            By.CSS_SELECTOR,
            ".quote-header-container"
        )

        patterns = [
            r"Last Sale\s*\$?\s*([0-9,]+(?:\.[0-9]+)?)",

            r"Last Sale Price\s*\$?\s*([0-9,]+(?:\.[0-9]+)?)"
        ]

        for pattern in patterns:

            match = re.search(
                pattern,
                header.text,
                re.IGNORECASE
            )

            if match:

                return "$" + match.group(1)

    except Exception:

        pass

    try:

        quote_header = browser.find_element(
            By.CSS_SELECTOR,
            "quote-header"
        )

        shadow_root = quote_header.shadow_root

        elements = shadow_root.find_elements(
            By.CSS_SELECTOR,
            "[class*='price']"
        )

        for element in elements:

            match = re.search(
                r"\$\s*([0-9,]+(?:\.[0-9]+)?)",
                element.text
            )

            if match:

                return "$" + match.group(1)

    except Exception:

        pass

    return "Unknown"


# ============================================================
# GET DIVIDEND HISTORY
# ============================================================

def get_dividend_history_dates(browser):

    dates = []

    print()
    print("Reading dividend history...")

    try:

        WebDriverWait(
            browser,
            30
        ).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    ".dividends.loaded"
                )
            )
        )

    except TimeoutException:

        print(
            "Dividend history container "
            "did not finish loading."
        )

    time.sleep(2)

    try:

        dividends_container = browser.find_element(
            By.CSS_SELECTOR,
            ".dividends"
        )

        dividends_table = (
            dividends_container.find_element(
                By.CSS_SELECTOR,
                ".dividends-table"
            )
        )

        mercury_table = dividends_table.find_element(
            By.CSS_SELECTOR,
            "nsdq-mercury-table"
        )

        shadow_root = mercury_table.shadow_root

    except Exception as error:

        print(
            f"Could not locate dividend history: "
            f"{error}"
        )

        return []

    # --------------------------------------------------------
    # FIND HEADER CELLS
    # --------------------------------------------------------

    headers = []

    try:

        headers = shadow_root.find_elements(
            By.CSS_SELECTOR,
            '[role="cell"].table-header-cell'
        )

    except Exception:

        pass

    if not headers:

        try:

            headers = shadow_root.find_elements(
                By.CSS_SELECTOR,
                ".table-header-cell"
            )

        except Exception:

            headers = []

    print(
        f"Header cells found: "
        f"{len(headers)}"
    )

    ex_date_index = None

    for index, header in enumerate(headers):

        try:

            text = header.text.strip()

            normalized = (
                text
                .lower()
                .replace(" ", "")
                .replace("/", "")
            )

            print(
                f"Header {index}: {text}"
            )

            if (
                "exeffdate" in normalized
                or "exdividenddate" in normalized
            ):

                ex_date_index = index

                break

        except Exception:

            continue

    if ex_date_index is None:

        print(
            "Could not find Ex/EFF Date column."
        )

        return []

    print(
        f"Found Ex/EFF Date column: "
        f"{ex_date_index}"
    )

    # --------------------------------------------------------
    # FIND HISTORY ROWS
    # --------------------------------------------------------

    rows = []

    selectors = [
        '[role="row"].table-row',
        '[role="row"]',
        ".table-row"
    ]

    for selector in selectors:

        try:

            rows = shadow_root.find_elements(
                By.CSS_SELECTOR,
                selector
            )

            if rows:

                break

        except Exception:

            continue

    print(
        f"Dividend history rows: "
        f"{len(rows)}"
    )

    # --------------------------------------------------------
    # EXTRACT EX/EFF DATES
    # --------------------------------------------------------

    for row_index, row in enumerate(rows):

        try:

            cells = row.find_elements(
                By.CSS_SELECTOR,
                '[role="cell"]'
            )

            if len(cells) <= ex_date_index:

                continue

            value = cells[
                ex_date_index
            ].text.strip()

            parsed_date = parse_date_text(value)

            if parsed_date:

                dates.append(parsed_date)

                print(
                    f"Ex/EFF {row_index}: "
                    f"{parsed_date}"
                )

        except StaleElementReferenceException:

            continue

        except Exception as error:

            print(
                f"Could not read history row "
                f"{row_index}: {error}"
            )

    dates = sorted(set(dates))

    print(
        f"Ex/EFF dates collected: "
        f"{len(dates)}"
    )

    return dates


# ============================================================
# GET TICKER PRICE AND FREQUENCY
# ============================================================

def get_ticker_extra_data(
    browser,
    ticker,
    ticker_url
):

    if not ticker_url:

        return "Unknown", "Unknown"

    print()
    print("-" * 60)
    print(f"LOOKING UP: {ticker}")
    print(f"URL: {ticker_url}")
    print("-" * 60)

    try:

        browser.get(ticker_url)

        time.sleep(4)

        price = get_stock_price(browser)

        history_dates = (
            get_dividend_history_dates(browser)
        )

        payments_per_year = (
            calculate_dividend_frequency(
                history_dates
            )
        )

        frequency = frequency_label(
            payments_per_year
        )

        median_interval = (
            calculate_median_interval(
                history_dates
            )
        )

        print()
        print(f"Price: {price}")
        print(f"Frequency: {frequency}")
        print(f"Median interval: {median_interval}")

        return price, frequency

    except Exception as error:

        print(
            f"Could not get extra data for "
            f"{ticker}: {error}"
        )

        return "Unknown", "Unknown"


# ============================================================
# COLLECT ALL PLANNED DIVIDEND DATES
# ============================================================

weekly_batches = []

previous_actual_target = None

reset_dividend_calendar()

for item in scrape_plan:

    run_date = item["run_date"]

    planned_target = item["target_date"]

    candidate_start = planned_target

    if previous_actual_target is not None:

        day_after_previous = next_weekday(
            previous_actual_target
            + timedelta(days=1)
        )

        if day_after_previous > candidate_start:

            candidate_start = day_after_previous

    if candidate_start > LAST_EX_DIVIDEND_DATE:

        print("Reached final dividend cutoff.")

        break

    print()
    print("#" * 60)

    print(
        f"RUN DAY {run_date:%A %Y-%m-%d}"
    )

    print(
        f"NORMAL TARGET: {planned_target}"
    )

    print(
        f"SEARCH START: {candidate_start}"
    )

    print("#" * 60)

    actual_target = find_next_dividend_date(
        candidate_start
    )

    if actual_target is None:

        print(
            "No more report dates "
            "inside the configured window."
        )

        break

    rows_for_date = extract_current_dividend_rows(
        actual_target
    )

    if not rows_for_date:

        raise RuntimeError(
            f"No dividend rows extracted for "
            f"{actual_target}."
        )

    weekly_batches.append({
        "run_date": run_date,
        "planned_target_date": planned_target,
        "target_date": actual_target,
        "dividends": rows_for_date
    })

    previous_actual_target = actual_target

    print()
    print(
        f"Collected {len(rows_for_date)} "
        f"dividends for {actual_target}"
    )


# ============================================================
# VERIFY COLLECTION
# ============================================================

if not weekly_batches:

    save_error_diagnostics()

    raise RuntimeError(
        "No dividend datasets were collected. "
        "No empty CSV or JSON exports will be written."
    )

print()
print("=" * 60)
print("CALENDAR COLLECTION COMPLETE")
print("=" * 60)

for batch in weekly_batches:

    print(
        f"{batch['target_date']} | "
        f"{len(batch['dividends'])} dividends"
    )


# ============================================================
# LOOK UP STOCK PRICE AND FREQUENCY
# ============================================================

all_rows = []

extra_data_cache = {}

for batch in weekly_batches:

    updated_rows = []

    for values in batch["dividends"]:

        if len(values) < 6:

            print(
                f"Skipping malformed row: "
                f"{values}"
            )

            continue

        ticker = values[0]

        company = values[1]

        ex_dividend_date = values[2]

        payment_date = values[3]

        amount = values[4]

        ticker_url = values[5]

        cache_key = (
            ticker,
            ticker_url
        )

        if cache_key in extra_data_cache:

            price, dividend_frequency = (
                extra_data_cache[cache_key]
            )

            print(
                f"Using cached data for "
                f"{ticker}"
            )

        else:

            price, dividend_frequency = (
                get_ticker_extra_data(
                    driver,
                    ticker,
                    ticker_url
                )
            )

            extra_data_cache[cache_key] = (
                price,
                dividend_frequency
            )

        new_values = [
            ticker,
            price,
            dividend_frequency,
            amount,
            company,
            payment_date,
            ex_dividend_date,
            ticker_url
        ]

        updated_rows.append(new_values)

        all_rows.append(new_values)

        print(
            f"{ticker} | "
            f"{price} | "
            f"{dividend_frequency} | "
            f"{amount}"
        )

    batch["dividends"] = updated_rows


# ============================================================
# CREATE UNIQUE OUTPUT FILE NAMES
# ============================================================

run_timestamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S"
)

output_stem = (
    f"next_divs_through_"
    f"{LAST_EX_DIVIDEND_DATE.isoformat()}_"
    f"{run_timestamp}"
)

output_suffix = 0

while True:

    if output_suffix == 0:

        unique_stem = output_stem

    else:

        unique_stem = (
            f"{output_stem}_{output_suffix}"
        )

    csv_filename = os.path.join(
        data_directory,
        f"{unique_stem}.csv"
    )

    json_filename = os.path.join(
        data_directory,
        f"{unique_stem}.json"
    )

    if (
        not os.path.exists(csv_filename)
        and not os.path.exists(json_filename)
    ):

        break

    output_suffix += 1


# ============================================================
# SAVE CSV
# ============================================================

print()
print("=" * 60)
print("SAVING CSV")
print("=" * 60)

with open(
    csv_filename,
    "x",
    newline="",
    encoding="utf-8"
) as csvfile:

    writer = csv.writer(csvfile)

    writer.writerow([
        "Ticker",
        "Share Price",
        "Frequency",
        "Dividend Amount",
        "Company",
        "Payment Date",
        "Ex-Dividend Date",
        "Ticker URL"
    ])

    writer.writerows(all_rows)

print("CSV saved successfully.")

print(
    f"Rows written: "
    f"{len(all_rows)}"
)

print(csv_filename)


# ============================================================
# BUILD JSON
# ============================================================

dividends = []

weekly_days = []

for batch in weekly_batches:

    day_dividends = []

    for values in batch["dividends"]:

        if len(values) < 8:

            continue

        dividend = {
            "ticker": values[0],
            "price": values[1],
            "dividend_frequency": values[2],
            "amount": values[3],
            "company": values[4],
            "payment_date": values[5],
            "ex_dividend_date": values[6],
            "ticker_url": values[7]
        }

        day_dividends.append(dividend)

        dividends.append(dividend)

    weekly_days.append({

        "run_date":
            batch["run_date"].isoformat(),

        "run_weekday":
            batch["run_date"].strftime("%A"),

        "planned_target_date":
            batch["planned_target_date"].isoformat(),

        "target_date":
            batch["target_date"].isoformat(),

        "target_weekday":
            batch["target_date"].strftime("%A"),

        "dividends":
            day_dividends

    })


first_collected_date = (
    weekly_batches[0]["target_date"].isoformat()
)

json_data = {

    "date":
        first_collected_date,

    "generated_on":
        today.isoformat(),

    "cutoff_date":
        LAST_EX_DIVIDEND_DATE.isoformat(),

    "dividends":
        dividends,

    "days":
        weekly_days

}


# ============================================================
# SAVE JSON
# ============================================================

print()
print("=" * 60)
print("SAVING JSON")
print("=" * 60)

with open(
    json_filename,
    "x",
    encoding="utf-8"
) as jsonfile:

    json.dump(
        json_data,
        jsonfile,
        indent=4
    )

print("JSON saved successfully.")

print(
    f"Dividends written: "
    f"{len(dividends)}"
)

print(
    f"Weekly datasets written: "
    f"{len(weekly_days)}"
)

print(json_filename)


# ============================================================
# FINAL VERIFICATION
# ============================================================

print()
print("=" * 60)
print("FINAL VERIFICATION")
print("=" * 60)

print(
    f"Requested cutoff: "
    f"{LAST_EX_DIVIDEND_DATE}"
)

print(
    f"Datasets collected: "
    f"{len(weekly_batches)}"
)

print()

for batch in weekly_batches:

    planned = batch["planned_target_date"]

    actual = batch["target_date"]

    shift_text = ""

    if actual != planned:

        shift_text = (
            f" [shifted from {planned}]"
        )

    print(
        f"{actual:%A %Y-%m-%d} | "
        f"{len(batch['dividends'])} dividends"
        f"{shift_text}"
    )

print()
print(f"Total rows: {len(all_rows)}")
print(f"JSON dividends: {len(dividends)}")

print()
print("=" * 60)
print("OUTPUT FILES READY")
print("=" * 60)

print()
print("CSV FILE:")
print(csv_filename)

print()
print("JSON FILE:")
print(json_filename)

print()
print("Previous exports remain untouched.")


# ============================================================
# CLOSE BROWSER
# ============================================================

input(
    "\nScrape complete. "
    "Press ENTER to close Chrome..."
)

driver.quit()