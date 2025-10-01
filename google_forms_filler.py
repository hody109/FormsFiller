
#!/usr/bin/env python3
"""
Google Forms random filler (YOUR OWN FORMS ONLY). Deterministic checkbox control.
- Order: TEXT → RADIOS → CHECKBOXES (single deterministic pass, no "click all").
- Text fields: 
    • Nationality: randomized casing (proper / lower-first / all lower)
    • Brands: EXACTLY one perfume/cologne; either proper or all-lower (never mixed words)
- Checkboxes:
    • For each checkbox group, choose target size K in [--checkbox-min, --checkbox-max],
      pick a random subset of size K, and then FORCE each item to the desired state (True/False),
      verifying `aria-checked` after each toggle. No second pass, no mass-clicks.
"""

import argparse
import random
import sys
import time
from typing import List, Tuple, Optional, Callable

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException



PERFUMES = [
    "Dior", "Chanel", "Gucci", "Yves Saint Laurent", "Versace",
    "Hugo Boss", "Calvin Klein", "Armani", "Tom Ford", "Burberry"
]



# -------- Utilities --------

def rand_delay(a: float = 0.35, b: float = 0.9):
    time.sleep(random.uniform(a, b))

def scroll_into_view(driver, el):
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    except Exception:
        pass

def find_question_blocks(driver) -> List:
    return driver.find_elements(By.CSS_SELECTOR, '[role="listitem"]')

def find_multiple_choice_blocks(blocks: List) -> List:
    return [b for b in blocks if b.find_elements(By.CSS_SELECTOR, '[role="radio"]')]

def find_checkbox_blocks(blocks: List) -> List:
    return [b for b in blocks if b.find_elements(By.CSS_SELECTOR, 'div[role="checkbox"]')]

def find_text_inputs(driver) -> List:
    form = driver.find_element(By.CSS_SELECTOR, "form")
    candidates = form.find_elements(By.CSS_SELECTOR, "input[type='text'], textarea")
    return [el for el in candidates if el.is_displayed()]

# -------- Radios --------

def choose_random_radio_in_block(block) -> bool:
    options = block.find_elements(By.CSS_SELECTOR, '[role="radio"]')
    if not options:
        return False
    target = random.choice(options)
    scroll_into_view(block.parent, target)
    rand_delay()
    try:
        target.click()
        return True
    except Exception:
        try:
            block.parent.execute_script("arguments[0].click();", target)
            return True
        except Exception:
            return False

# -------- Checkboxes (deterministic) --------

def read_checked(el) -> Optional[bool]:
    try:
        val = (el.get_attribute("aria-checked") or "").lower()
        if val in ("true", "false"):
            return val == "true"
    except Exception:
        pass
    return None

def click_checkbox_anyhow(block, el):
    # Try element, then JS, then inner box, then SPACE
    try:
        el.click(); return
    except Exception:
        pass
    try:
        block.parent.execute_script("arguments[0].click();", el); return
    except Exception:
        pass
    try:
        inner = el.find_element(By.CSS_SELECTOR, ".uHMk6b, .exportInnerBox, .YEVVod")
        inner.click(); return
    except Exception:
        pass
    try:
        el.send_keys(Keys.SPACE)
    except Exception:
        pass

def force_checkbox_state(block, el, desired: bool, tries: int = 4) -> bool:
    for _ in range(tries):
        state = read_checked(el)
        if state == desired:
            return True
        scroll_into_view(block.parent, el)
        rand_delay(0.08, 0.2)
        click_checkbox_anyhow(block, el)
        rand_delay(0.08, 0.2)
    return read_checked(el) == desired


def is_checkbox_grid(block) -> bool:
    # Heuristic: multiple rows, each row containing one or more checkboxes
    rows = block.find_elements(By.CSS_SELECTOR, '[role="row"]')
    if not rows:
        rows = block.find_elements(By.CSS_SELECTOR, 'tr')
    try:
        if rows:
            count = 0
            rows_with_checks = 0
            for r in rows:
                checks = r.find_elements(By.CSS_SELECTOR, 'div[role="checkbox"]')
                if checks:
                    rows_with_checks += 1
                    count += len(checks)
            # at least 2 rows with checkboxes and more checkboxes than rows
            return rows_with_checks >= 2 and count >= rows_with_checks
    except Exception:
        pass
    return False

def finalize_checkbox_grid_per_row(block, kmin: int, kmax: int, debug: bool = False) -> int:
    import time
    rows = block.find_elements(By.CSS_SELECTOR, '[role="row"]')
    if not rows:
        rows = block.find_elements(By.CSS_SELECTOR, 'tr')
    total = 0
    for r in rows:
        checks = r.find_elements(By.CSS_SELECTOR, 'div[role="checkbox"]')
        n = len(checks)
        if n == 0:
            continue
        k = max(0, min(random.randint(kmin, kmax), n))
        idxs = list(range(n))
        random.shuffle(idxs)
        target_true = set(idxs[:k])
        target_false = set(idxs[k:])
        for i in target_true:
            force_checkbox_state(block, checks[i], True)
        for i in target_false:
            force_checkbox_state(block, checks[i], False)
        time.sleep(0.05)
        states2 = [read_checked(c) for c in checks]
        final = sum(1 for s in states2 if s)
        total += final
        if debug:
            print("DBG checkbox grid:", {"row_checked": final, "row_total": n, "states": states2})
    return total

def finalize_checkbox_block_exact_k(block, k: int, debug: bool = False) -> int:
    checks = block.find_elements(By.CSS_SELECTOR, 'div[role="checkbox"]')
    n = len(checks)
    if n == 0:
        return 0
    k = max(0, min(k, n))

    # choose target indices
    idxs = list(range(n))
    random.shuffle(idxs)
    target_true = set(idxs[:k])
    target_false = set(idxs[k:])

    # apply states
    for i in target_true:
        c = checks[i]
        force_checkbox_state(block, c, True)
    for i in target_false:
        c = checks[i]
        force_checkbox_state(block, c, False)

    # verify by re-reading states twice (stability check)
    time.sleep(0.1)
    states1 = [read_checked(c) for c in checks]
    time.sleep(0.05)
    states2 = [read_checked(c) for c in checks]

    final = sum(1 for s in states2 if s)
    if debug:
        print("DBG checkbox:", {
            "target_k": k,
            "final_k": final,
            "states1": states1,
            "states2": states2
        })
    return final

# -------- Text fields --------

def start_random_case(s: str) -> str:
    mode = random.choice(["as_is", "lower_first", "all_lower"])
    if mode == "lower_first" and s:
        return s[0].lower() + s[1:]
    if mode == "all_lower":
        return s.lower()
    return s

NATIONALITIES = ["Czech","Czech","Czech","Czech","Czech","Czech",
    "Slovak","German","Polish","Austrian","Hungarian",
        "Czech", "Czech", "Czech", "Czech Republic", "Czechia", "Russian", "Russia", "German", "Germany", "French", "France", "Spanish", "Spain", "Polish", "Poland", "English", "England", "Dutch", "Netherlands", "American", "USA", "United States", "Italian", "Italy", "Austrian", "Austria", "Slovak", "Slovakia", "Hungarian", "Hungary", "Ukrainian", "Ukraine"]
PERFUME_NAMES = [
    "Christian Dior","Bleu de Chanel","Acqua di Gio","Creed Aventus","Tom Ford Oud Wood",
    "Terre d’Hermès","YSL Y","Armani Code","Paco Rabanne 1 Million","Versace Eros",
    "Prada Luna Rossa Carbon","Dior Homme","CK One","Jo Malone Wood Sage & Sea Salt",
    "Le Labo Santal 33","Byredo Gypsy Water","Chanel No.5","Gucci Bloom","Miss Dior",
    "Mugler Alien","Narciso Rodriguez For Her","Montblanc Explorer","Spicebomb",
    "Jean Paul Gaultier Le Male","CK Eternity","Boss Bottled","Givenchy Gentleman",
    "Azzaro Wanted","Amouage Reflection Man","Penhaligon’s Sartorial"
]


# --- Typos / fuzzy output helpers ---
def maybe_typo(s: str, prob: float = 0.25) -> str:
    """With probability `prob`, introduce a small typo into the string.
    Strategies: swap adjacent letters, drop one letter, or replace one letter.
    Keeps overall length reasonable and avoids breaking empty strings."""
    import random, string
    if not s or random.random() > prob or len(s) < 3:
        return s
    strategy = random.choice(["swap", "drop", "replace"])
    i = random.randrange(1, len(s)-1)  # avoid first/last to keep readability
    if strategy == "swap" and i+1 < len(s):
        lst = list(s)
        lst[i], lst[i+1] = lst[i+1], lst[i]
        return "".join(lst)
    elif strategy == "drop":
        return s[:i] + s[i+1:]
    else:  # replace
        letters = "abcdefghijklmnopqrstuvwxyz"
        repl = random.choice(letters)
        return s[:i] + repl + s[i+1:]


def generate_nationality() -> str:
    return start_random_case(random.choice(NATIONALITIES))

def generate_one_perfume_name() -> str:
    name = random.choice(PERFUME_NAMES)
    return name if random.choice([True, False]) else name.lower()

def set_text_by_label_or_title(driver, title_substring: str, value_factory, debug=False) -> bool:
    needle = (title_substring or "").lower().strip()
    if not needle:
        return False

    # 1) Try aria-label
    inputs = find_text_inputs(driver)
    for el in inputs:
        try:
            label = (el.get_attribute("aria-label") or "").lower()
            if needle in label:
                scroll_into_view(driver, el)
                rand_delay(0.2, 0.5)
                try: el.clear()
                except Exception: pass
                el.send_keys(value_factory())
                return True
        except Exception:
            continue

    # 2) Fallback: by block title
    blocks = find_question_blocks(driver)
    for b in blocks:
        block_text = (b.text or "").lower()
        if needle in block_text:
            candidates = b.find_elements(By.CSS_SELECTOR, "input[type='text'], textarea")
            candidates = [c for c in candidates if c.is_displayed()]
            if candidates:
                el = candidates[0]
                scroll_into_view(driver, el)
                rand_delay(0.2, 0.5)
                try: el.clear()
                except Exception: pass
                el.send_keys(value_factory())
                return True

    if debug:
        print(f"[WARN] Text field not found for '{title_substring}'")
    return False

# -------- Submit & confirm --------

def submit_form(driver) -> bool:
    submit_keywords = ["Submit","Odeslat","Absenden","Enviar","Invia","Pošalji","Υποβολή","Отправить","Gönder"]
    buttons = driver.find_elements(By.CSS_SELECTOR, '[role="button"]')
    for btn in buttons:
        text = (btn.text or "") + " " + (btn.get_attribute("aria-label") or "")
        if any(k.lower() in text.lower() for k in submit_keywords):
            scroll_into_view(driver, btn)
            rand_delay()
            try:
                btn.click(); return True
            except Exception:
                try:
                    driver.execute_script("arguments[0].click();", btn); return True
                except Exception:
                    pass
    try:
        driver.execute_script("document.querySelector('form').submit();")
        return True
    except Exception:
        return False

def wait_for_confirmation(driver, timeout: int = 10) -> bool:
    try:
        WebDriverWait(driver, timeout).until(
            EC.any_of(
                EC.presence_of_element_located((By.XPATH, "//*[contains(., 'Your response has been recorded')]")),
                EC.presence_of_element_located((By.XPATH, "//*[contains(., 'Submit another response')]")),
                EC.presence_of_element_located((By.XPATH, "//*[contains(., 'Další odpověď')]")),
                EC.presence_of_element_located((By.XPATH, "//a[contains(@href,'formResponse')]"))
            )
        )
        return True
    except TimeoutException:
        return False

def open_blank_response_if_available(driver) -> bool:
    try:
        link = None
        candidates = driver.find_elements(By.XPATH, "//a[contains(., 'Submit another response') or contains(., 'Další odpověď')]")
        if candidates: link = candidates[0]
        if not link:
            links = driver.find_elements(By.XPATH, "//a[contains(@href,'viewform')]")
            if links: link = links[0]
        if link:
            scroll_into_view(driver, link)
            rand_delay(0.2, 0.6)
            link.click(); return True
        return False
    except Exception:
        return False

# -------- Main flow --------

def fill_once(driver, form_url: str, args, wait_sec: int = 15) -> Tuple[bool, str]:
    driver.get(form_url)
    try:
        WebDriverWait(driver, wait_sec).until(EC.presence_of_element_located((By.CSS_SELECTOR, "form")))
    except TimeoutException:
        return False, "Form did not load."

    # TEXT first
    nat_done = set_text_by_label_or_title(driver, args.nat_label, generate_nationality, debug=args.debug_text)
    brand_done = set_text_by_label_or_title(driver, args.brand_label, generate_one_perfume_name, debug=args.debug_text)

    # RADIOS second
    blocks = find_question_blocks(driver)
    mc_blocks = find_multiple_choice_blocks(blocks)
    answered_radio = 0
    for b in mc_blocks:
        if choose_random_radio_in_block(b):
            answered_radio += 1

    # CHECKBOXES last (deterministic single pass)
    cb_blocks = find_checkbox_blocks(blocks)
    final_total = 0
    for b in cb_blocks:
        if is_checkbox_grid(b):
            final_total += finalize_checkbox_grid_per_row(b, args.checkbox_min, args.checkbox_max, debug=args.debug_checkbox)
        else:
            k = random.randint(args.checkbox_min, args.checkbox_max)
            final_total += finalize_checkbox_block_exact_k(b, k, debug=args.debug_checkbox)

    if not nat_done and not brand_done and answered_radio == 0 and final_total == 0 and not cb_blocks:
        return False, "Nothing filled."

    if not submit_form(driver):
        return False, "Submit failed."

    ok = wait_for_confirmation(driver)
    return ok, f"Submitted. Radios={answered_radio}, Checkboxes={final_total}, Nationality={nat_done}, Brands={brand_done}"

def main():
    p = argparse.ArgumentParser(description="Random filler for Google Forms (deterministic checkboxes).")
    p.add_argument("--url", required=True)
    p.add_argument("--submissions", type=int, default=1)
    p.add_argument("--gap-min", type=int, default=30)
    p.add_argument("--gap-max", type=int, default=90)
    p.add_argument("--between-min", type=int, default=None)
    p.add_argument("--between-max", type=int, default=None)
    p.add_argument("--no-headless", action="store_true")
    p.add_argument("--user-agent", default=None)

    # Text labels
    p.add_argument("--nat-label", default="Your Nationality?")
    p.add_argument("--brand-label", default="Which brand(s) do you currently use?")
    p.add_argument("--debug-text", action="store_true")

    # Checkbox control
    p.add_argument("--checkbox-min", type=int, default=1)
    p.add_argument("--checkbox-max", type=int, default=3)
    p.add_argument("--debug-checkbox", action="store_true")

    args = p.parse_args()
    if args.between_min is not None:
        args.gap_min = args.between_min
    if args.between_max is not None:
        args.gap_max = args.between_max

    if args.checkbox_min < 0 or args.checkbox_max < args.checkbox_min:
        print("ERROR: invalid checkbox range", file=sys.stderr); sys.exit(2)

    chrome_opts = webdriver.ChromeOptions()
    if not args.no_headless:
        chrome_opts.add_argument("--headless=new")
    if args.user_agent:
        chrome_opts.add_argument(f'--user-agent={args.user_agent}')
    chrome_opts.add_argument("--window-size=1200,1000")

    driver = webdriver.Chrome(service=ChromeService(ChromeDriverManager().install()), options=chrome_opts)

    successes = 0
    try:
        for i in range(1, args.submissions + 1):
            ok, msg = fill_once(driver, args.url, args)
            print(f"[{i}/{args.submissions}] {'OK' if ok else 'FAIL'}: {msg}")
            if ok: successes += 1
            if i < args.submissions:
                gap = random.randint(args.gap_min, args.gap_max)
                print(f"[PAUSE] Waiting {gap}s before next submission...")
                time.sleep(gap)
                # After waiting, prepare a fresh blank response if shortcut is available
                open_blank_response_if_available(driver)
    finally:
        driver.quit()
    print(f"Done. Successes: {successes}/{args.submissions}")

if __name__ == "__main__":
    main()
