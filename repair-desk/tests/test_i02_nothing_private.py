"""I-2: no file of the folder holds a key, a `.env`, an absolute path of a machine, an address
other than the ones the desk and its tools use, or the name of a real company or product the
desk might be mistaken for; `.gitignore` names `.env`.

The list of names below is the one place in the folder that holds them, so this file is left
out of the names check alone."""

from __future__ import annotations

import re
from pathlib import Path

import support

SKIPPED = {".venv", "venv", ".poisson", "__pycache__", ".pytest_cache", "build", "dist", ".git"}
KEY = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|sk-ant-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|xox[abp]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
KEY_ASSIGNED = re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[=:]\s*['\"][^'\"\s{}]{12,}['\"]")
ROOTS = ("/" + "Users/", "/" + "home/", "/" + "private/var/", "/" + "var/folders/", "C:" + "\\", "/" + "root/")
HOSTS_ALLOWED = ("api.openai.com", "api.anthropic.com", "example.com", "example.org", "example.test", "localhost",
                 "127.0.0.1", "github.com/poisson-labs", "poissonlabs.ai", "pypi.org/project/poisson-labs")
EMAIL_DOMAINS = ("example.com", "example.org", "example.test")
#: Real companies and products a home-repair desk might be mistaken for, or might call.
NAMES = ("TaskRabbit", "Angi", "HomeAdvisor", "Thumbtack", "Home Depot", "Lowe's", "Handy.com", "Porch.com", "Yelp",
         "Stripe", "PayPal", "Square Inc", "Twilio", "SendGrid", "Mailgun", "Gmail", "Outlook", "Calendly", "Zendesk",
         "Intercom", "Salesforce", "Shopify", "Google", "Amazon", "Microsoft", "Apple Inc", "Mr. Rooter", "Roto-Rooter",
         "ServiceTitan", "Housecall Pro", "Jobber")


def files() -> list[Path]:
    found = []
    for path in sorted(support.FOLDER.rglob("*")):
        rel = path.relative_to(support.FOLDER)
        if path.is_file() and not (set(rel.parts) & SKIPPED) and not any(p.endswith(".egg-info") for p in rel.parts):
            found.append(path)
    return found


def texts() -> list[tuple[Path, str]]:
    held = []
    for path in files():
        try:
            held.append((path, path.read_text(encoding="utf-8")))
        except UnicodeDecodeError:
            continue
    return held


def test_i02_the_folder_has_files_to_check() -> None:
    assert any(p.name == "pyproject.toml" for p in files())


def test_i02_no_file_holds_a_key() -> None:
    held = [(p.relative_to(support.FOLDER), m.group(0)[:12]) for p, t in texts() for m in [KEY.search(t) or KEY_ASSIGNED.search(t)] if m]
    assert not held, f"a key, or what looks like one: {held}"


def test_i02_no_env_file_is_in_the_folder() -> None:
    held = [p.relative_to(support.FOLDER) for p in files() if p.name == ".env" or p.name.startswith(".env.")]
    assert not held, held


def test_i02_no_file_holds_an_absolute_path_of_a_machine() -> None:
    held = [(p.relative_to(support.FOLDER), root) for p, t in texts() for root in ROOTS if root in t]
    assert not held, held


def test_i02_every_address_is_one_the_desk_or_its_tools_use() -> None:
    held = []
    for path, text in texts():
        for url in re.findall(r"https?://[^\s\"'<>)\]]+", text):
            if not any(url.split("://", 1)[1].startswith(host) for host in HOSTS_ALLOWED):
                held.append((path.relative_to(support.FOLDER), url))
        for domain in re.findall(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})", text):
            if domain.lower() not in EMAIL_DOMAINS:
                held.append((path.relative_to(support.FOLDER), domain))
    assert not held, held


def test_i02_no_file_names_a_real_company_or_product() -> None:
    this = Path(__file__).resolve()
    held = [(p.relative_to(support.FOLDER), name) for p, t in texts() if p.resolve() != this
            for name in NAMES if re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", t)]
    assert not held, held


def test_i02_gitignore_names_env() -> None:
    lines = [line.strip() for line in (support.FOLDER / ".gitignore").read_text(encoding="utf-8").splitlines()]
    assert ".env" in lines
