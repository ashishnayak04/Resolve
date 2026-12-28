"""Run the built SPA through Uvicorn, real Chromium, and an isolated PostgreSQL schema."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from playwright.sync_api import Browser, Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.sandbox import isolated_database


def screenshot(page: Page, label: str) -> None:
    directory = os.environ.get("RESOLVE_E2E_SCREENSHOTS")
    if directory:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(path / f"{label}.png"), animations="disabled")


def local_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def await_ready(process: subprocess.Popen[bytes], root: str) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(root + "/api/ready", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.15)
    raise RuntimeError("Production-mode Resolve server did not become ready.")


def browser_routes(browser: Browser, root: str) -> None:
    """Exercise the main workflows before accepting the production build."""
    errors: list[str] = []
    outgoing: list[str] = []
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.set_default_timeout(8000)
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: outgoing.append(request.url))
    page.goto(root)
    expect(page.get_by_role("button", name="Open sample workspace")).to_be_visible()
    screenshot(page, "01-sign-in")
    page.get_by_role("button", name="Open sample workspace").click()
    expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
    assert any(cookie["httpOnly"] and cookie["secure"] for cookie in context.cookies()), (
        "Production sign-in should set an HttpOnly Secure cookie"
    )
    print("PASS desktop loads compiled SPA and signs in to isolated demo")

    # The following tests use supported UI flows and normal API response assertions.
    # Assertions are tied to user-facing controls, not CSS classes.
    expect(page.get_by_role("link", name="Open ticket", exact=True)).to_be_visible()
    screenshot(page, "01-overview")
    demo_workflow(page)
    account_workflow(browser, root, page)
    assert not errors, f"Unexpected page errors: {errors}"
    assert all(url.startswith(root + "/") for url in outgoing), "Default demo must stay on this origin"
    context.close()

    mobile = browser.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
    )
    phone = mobile.new_page()
    phone.goto(root)
    expect(phone.get_by_role("button", name="Open sample workspace")).to_be_visible()
    phone.get_by_role("button", name="Open sample workspace").click()
    expect(phone.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
        "Dashboard overflows the mobile viewport"
    )
    expect(phone.get_by_role("link", name="Open ticket", exact=True)).to_be_visible()
    screenshot(phone, "01-mobile-overview")
    phone.get_by_role("button", name="Open navigation").click()
    phone.get_by_role("navigation", name="Workspace navigation").get_by_role(
        "link", name="Ticket queue"
    ).click()
    expect(phone.get_by_role("heading", name="Ticket queue", exact=True)).to_be_visible()
    phone.get_by_role("link", name=re.compile("Checkout returning 503 after deploy")).click()
    expect(phone.get_by_role("heading", name="Checkout returning 503 after deploy")).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
        "Ticket detail overflows the mobile viewport"
    )
    screenshot(phone, "06-mobile-ticket")
    phone.get_by_role("button", name="Back to queue").click()
    phone.get_by_role("link", name=re.compile("Checkout returning 503 after deploy")).click()
    expect(phone.get_by_role("heading", name="Checkout returning 503 after deploy")).to_be_visible()
    print("PASS mobile navigation, queue and ticket detail fit 390px viewport")
    phone.get_by_role("button", name="Open navigation").click()
    phone.get_by_role("link", name="Intelligence").click()
    for tab in ("Patterns", "Knowledge graph", "Source health", "Impact"):
        phone.get_by_role("button", name=tab, exact=True).click()
        assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), tab
    screenshot(phone, "13-mobile-impact")
    mobile.close()


def demo_workflow(page: Page) -> None:
    checkout = "Checkout returning 503 after deploy"
    page.get_by_role("link", name="Open ticket", exact=True).click()
    expect(page.get_by_role("heading", name=checkout)).to_be_visible()
    screenshot(page, "02-ticket-queue")
    page.get_by_role("button", name="Run investigation").click()
    expect(page.get_by_text("Evidence found", exact=True)).to_be_visible()
    expect(page.get_by_role("meter", name="Retrieval signal")).to_be_in_viewport()
    expect(page.get_by_role("heading", name="Suggested next checks")).to_be_visible()
    source = page.get_by_role("button", name=re.compile(r"Checkout 503 after Redis"))
    expect(source).to_be_visible()
    source.click()
    expect(page.get_by_role("link", name="Open full source")).to_be_visible()
    expect(page.locator("blockquote")).to_contain_text("Redis")
    dismiss = page.get_by_role("button", name="Dismiss notification")
    if dismiss.is_visible():
        dismiss.click()
    page.locator("blockquote").scroll_into_view_if_needed()
    screenshot(page, "03-cited-diagnosis")

    page.get_by_role("button", name="Helpful", exact=True).click()
    feedback = page.get_by_role("dialog", name="Investigation feedback")
    feedback.get_by_label("Comment (optional)").fill("The synthetic checkout probe passed.")
    feedback.get_by_role("button", name="Save feedback").click()
    expect(page.get_by_text("Feedback recorded.", exact=True)).to_be_visible()

    note = "Verified the synthetic checkout after the approved rollback."
    page.get_by_label("New note").fill(note)
    page.get_by_role("button", name="Add note").click()
    expect(page.get_by_text(note, exact=True)).to_be_visible()
    # Show the previous evidence clearly marked stale, then refresh before closing.
    stale = page.get_by_text("New notes since this investigation.", exact=True)
    expect(stale).to_be_visible()
    stale.scroll_into_view_if_needed()
    screenshot(page, "04a-stale-evidence")
    page.get_by_role("button", name=re.compile(r"Run (again|investigation)")).click()
    expect(stale).to_have_count(0)
    expect(page.get_by_text("Evidence found", exact=True)).to_be_visible()
    page.get_by_role("combobox", name="Status", exact=True).select_option("resolved")
    expect(page.get_by_role("combobox", name="Status", exact=True)).to_have_value("resolved")
    selected_url = page.url
    page.reload()
    expect(page.get_by_text(note, exact=True)).to_be_visible()
    expect(page.get_by_role("combobox", name="Status", exact=True)).to_have_value("resolved")
    expect(page.get_by_text("Evidence found", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"Checkout 503 after Redis"))).to_be_visible()
    assert page.url == selected_url
    screenshot(page, "04-resolution")
    print("PASS grounded diagnosis, expandable citation, feedback, note and durable resolution")

    unknown = "Barcode scanner disconnects only on tablet"
    page.get_by_role("link", name=re.compile(unknown)).click()
    expect(page.get_by_role("heading", name=unknown)).to_be_visible()
    page.get_by_role("button", name="Run investigation").click()
    expect(page.locator(".answer-state").get_by_text("Insufficient evidence", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Suggested next checks")).to_have_count(0)
    screenshot(page, "05-abstention")
    print("PASS missing evidence produces abstention instead of a fabricated fix")
    page.get_by_role("button", name="Share verified fix").click()
    form = page.get_by_role("dialog", name="Share a verified fix")
    form.get_by_role("button", name="Fill sample fix").click()
    form.get_by_role("checkbox").check()
    screenshot(page, "07-review")
    form.get_by_role("button", name="Resolve and publish").click()
    expect(page.get_by_role("link", name="View published fix")).to_be_visible()
    page.reload()
    page.get_by_role("button", name="Create repeat incident").click()
    expect(page.get_by_role("heading", name="Second tablet reports SCAN_PWR_07")).to_be_visible()
    page.get_by_role("button", name="Run investigation").click()
    expect(page.get_by_text("Evidence found", exact=True)).to_be_visible()
    expect(page.get_by_text("Restore the approved USB power profile for the warehouse tablet.", exact=True)).to_be_visible()
    page.get_by_role("button", name=re.compile("USB barcode scanner disconnects")).click()
    page.locator("blockquote").scroll_into_view_if_needed()
    screenshot(page, "08-reuse")
    page.get_by_role("link", name="Open full source").click()
    page.get_by_role("link", name=re.compile("Open original ticket")).click()
    expect(page.get_by_role("heading", name=unknown)).to_be_visible()
    page.get_by_role("link", name="Overview", exact=True).click()
    expect(page.locator(".fix-counts strong")).to_have_text(["1", "1"])
    screenshot(page, "09-outcome")
    page.get_by_role("link", name="Ticket queue", exact=True).click()
    page.get_by_role("link", name=re.compile("Second tablet reports")).click()
    page.get_by_text(re.compile("^Incident DNA")).click()
    expect(page.locator(".history").get_by_role("link", name=re.compile("Barcode scanner"))).to_be_visible()
    page.get_by_text("Incident timeline", exact=True).click()
    page.get_by_role("button", name="Add event").click()
    modal = page.get_by_role("dialog")
    modal.get_by_label("Local date and time").fill("2025-09-12T11:30")
    modal.get_by_label("What happened?").fill("Tablet firmware upgrade")
    modal.get_by_role("button", name="Save event").click()
    expect(page.get_by_text("Tablet firmware upgrade", exact=True)).to_be_visible()
    page.get_by_role("button", name="Record outcome").click()
    modal.get_by_label("Did the fix work?").select_option("yes")
    modal.get_by_label("Minutes spent").fill("25")
    modal.get_by_role("button", name="Save outcome").click()
    expect(page.locator(".outcome-line").get_by_text("Worked in 25 min")).to_be_visible()
    page.get_by_role("link", name="Intelligence").click()
    page.locator("summary").filter(has_text="SCAN_PWR_07").click()
    expect(page.locator("details[open]").get_by_text("Next 7 days, estimated", exact=False)).to_be_visible()
    expect(page.get_by_role("heading", name="Knowledge gaps \u00b7 0")).to_be_visible()
    screenshot(page, "10-patterns")
    page.get_by_role("button", name="Knowledge graph").click()
    page.get_by_role("button", name=re.compile("^scanner ")).click()
    expect(page.locator(".graph").get_by_role("link", name=re.compile("USB barcode"))).to_be_visible()
    expect(page.locator(".graph svg path").first).to_be_attached()
    screenshot(page, "11-graph")
    page.get_by_role("button", name="Source health").click()
    expect(page.get_by_text("1 / 1 worked")).to_be_visible()
    page.get_by_role("button", name="Rules", exact=True).click()
    modal.get_by_label("Hourly cost").fill("120")
    modal.get_by_label("Baseline minutes per fix").fill("55")
    modal.get_by_role("button", name="Save rules").click()
    page.get_by_role("button", name="Impact", exact=True).click()
    expect(page.get_by_text("INR 50 estimated spend")).to_be_visible()
    page.get_by_label("Reporting period").select_option("28")
    with page.expect_download() as export:
        page.get_by_text("Download CSV").click()
    assert len(export.value.path().read_text().splitlines()) == 29
    screenshot(page, "12-impact")
    page.get_by_role("button", name="Dependencies", exact=True).click()
    page.get_by_label("Investigate service").select_option("redis")
    expect(page.locator("summary").filter(has_text="checkout").first).to_be_visible()
    page.get_by_role("button", name="Active alerts").click()
    expect(modal.get_by_text("Overdue", exact=False).first).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("link", name="Settings", exact=True).click()
    page.get_by_label("Import from").select_option("GitHub")
    page.get_by_label("JSON payload").fill('{"id":77,"title":"Checkout certificate expired","body":"Replace staging certificate"}')
    page.get_by_role("button", name="Preview import").click()
    page.get_by_role("button", name="Confirm import").click()
    page.get_by_role("link", name="Open imported ticket").click()
    expect(page.get_by_role("heading", name="Checkout certificate expired")).to_be_visible()
    print("PASS integration preview and authenticated import")
    print("PASS incident history, outcomes, patterns, graph, health, rules and impact")
    print("PASS publish a reviewed fix, cite it on a second ticket and trace it back")


def account_workflow(browser: Browser, root: str, demo: Page) -> None:
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.set_default_timeout(8000)
    page = context.new_page()
    page.goto(root)
    page.get_by_role("button", name="Create a workspace", exact=True).click()
    page.get_by_label("Your name").fill("Synthetic Operator")
    page.get_by_label("Workspace name").fill("Fresh fixture workspace")
    page.get_by_label("Email").fill("synthetic.operator@example.test")
    page.get_by_label("Password").fill("LocalFixturePassword-924!")
    page.get_by_role("button", name="Create workspace", exact=True).click()
    expect(page.get_by_text("A clean queue", exact=True)).to_be_visible()

    title = "Synthetic export queue gets HTTP 423"
    page.get_by_role("button", name="New ticket", exact=True).click()
    ticket = page.get_by_role("dialog", name="New ticket")
    ticket.get_by_label("Ticket title").fill(title)
    ticket.get_by_label("Symptoms and context").fill(
        "After reports worker restart, synthetic data exports fail with HTTP 423."
    )
    ticket.get_by_label("Severity").select_option("high")
    ticket.get_by_role("button", name="Create ticket").click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()

    ticket_id = page.url.split("#/tickets/", 1)[1]
    assert demo.request.get(root + "/api/tickets/" + ticket_id).status == 404, (
        "Separate workspaces must not expose each other's tickets"
    )
    assert page.request.get(root + "/api/tickets/" + ticket_id).ok
    print("PASS fresh registration, ticket creation and isolation between two sessions")

    knowledge_workflow(page)
    integration_workflow(browser, page, demo, root)
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in to Resolve")).to_be_visible()
    assert page.request.get(root + "/api/auth/me").status == 401

    page.get_by_label("Email").fill("synthetic.operator@example.test")
    page.get_by_label("Password").fill("intentionally incorrect")
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("alert")).to_be_visible()
    page.get_by_label("Password").fill("LocalFixturePassword-924!")
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name=re.compile(title))).to_be_visible()
    print("PASS session logout, invalid login feedback and successful retry")
    context.close()


def integration_workflow(browser: Browser, owner: Page, demo: Page, root: str) -> None:
    api = owner.request
    owner.get_by_role("navigation").get_by_role("link", name="Settings", exact=True).click()
    expect(owner.get_by_role("heading", name="Settings", exact=True)).to_be_visible()
    owner.get_by_role("button", name="Invite member").click()
    invite = owner.get_by_role("dialog", name="Invite a member")
    invite.get_by_label("Email address").fill("synthetic.viewer@example.test")
    invite.get_by_role("combobox", name="Workspace role").select_option("viewer")
    invite.get_by_role("button", name="Create invitation").click()
    ready = owner.get_by_role("dialog", name="Invitation ready")
    invitation_link = ready.get_by_label("Invitation link").input_value()
    assert invitation_link.startswith(root + "/#invite=")
    ready.get_by_role("button", name="Done").click()

    viewer = browser.new_context()
    viewer_page = viewer.new_page()
    viewer_page.goto(invitation_link)
    expect(viewer_page.get_by_role("heading", name="Accept invitation")).to_be_visible()
    viewer_page.get_by_label("Your name").fill("Synthetic Viewer")
    viewer_page.get_by_label("Email").fill("synthetic.viewer@example.test")
    viewer_page.get_by_label("Password").fill("LocalFixtureViewer-372!")
    viewer_page.get_by_role("button", name="Join workspace").click()
    expect(viewer_page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
    assert "#invite=" not in viewer_page.url
    expect(viewer_page.get_by_role("button", name="New ticket", exact=True)).to_have_count(0)
    viewer_api = viewer_page.request
    joined = viewer_api.get(root + "/api/auth/me").json()
    assert joined["role"] == "viewer"
    assert joined["organization_id"] == api.get(root + "/api/auth/me").json()["organization_id"]
    assert viewer_api.get(root + "/api/tickets").ok
    assert viewer_api.post(root + "/api/tickets", data={
        "title": "Viewer read-only check", "description": "Viewer role must not create a ticket.",
    }).status == 403
    print("PASS settings invitation UI joins exact workspace as read-only viewer")
    viewer.close()

    owner.get_by_role("button", name="Generate token").click()
    setup = owner.get_by_role("dialog", name="Generate an intake token?")
    setup.get_by_role("button", name="Generate token").click()
    reveal = owner.get_by_role("dialog", name="Copy the new intake token")
    token = reveal.get_by_label("Intake token").input_value()
    assert token.startswith("rslv_")
    reveal.get_by_role("button", name="Done").click()
    assert "token" not in api.get(root + "/api/workspace/intake").json()
    endpoint = root + "/api/intake/tickets"
    event = {
        "title": "Synthetic external notification received",
        "description": "Webhook test fixture from the approved local staging probe.",
        "severity": "low",
        "source": "resolve-e2e",
        "external_id": "resolve-e2e:event-v1",
    }
    connector = browser.new_context()
    headers = {"Authorization": "Bearer " + token}
    first = connector.request.post(endpoint, headers=headers, data=event)
    assert first.status == 201, first.text()
    ticket = first.json()
    assert ticket["duplicate"] is False
    repeated = connector.request.post(endpoint, headers=headers, data=event)
    assert repeated.status == 200 and repeated.json()["duplicate"] is True
    assert repeated.json()["id"] == ticket["id"]
    assert demo.request.get(root + "/api/tickets/" + ticket["id"]).status == 404
    assert api.get(root + "/api/tickets/" + ticket["id"]).ok
    owner.get_by_role("button", name="Revoke token").click()
    owner.get_by_role("dialog", name="Revoke intake token?").get_by_role(
        "button", name="Revoke", exact=True
    ).click()
    expect(owner.get_by_role("button", name="Generate token")).to_be_visible()
    assert connector.request.post(endpoint, headers=headers, data=event).status == 401
    connector.close()
    print("PASS scoped webhook intake, retry deduplication, and credential revocation")


def knowledge_workflow(page: Page) -> None:
    page.get_by_role("navigation", name="Workspace navigation").get_by_role(
        "link", name="Knowledge base"
    ).click()
    expect(page.get_by_role("heading", name="Knowledge base", exact=True)).to_be_visible()
    page.get_by_role("button", name="Add source", exact=True).first.click()
    form = page.get_by_role("dialog", name="Add knowledge source")
    name = "Synthetic export queue HTTP 423"
    content = (
        "Symptoms: The synthetic export queue returns HTTP 423 after the report worker restart.\n"
        "Cause: The job lease from the previous worker is still active.\n"
        "Resolution: Check the export queue lease expiry, then ask the authorized worker owner to verify a new job.\n"
        "Verification: Confirm synthetic export succeeds once the prior lease expires."
    )
    form.get_by_label("Import a text file").set_input_files({
        "name": name + ".txt", "mimeType": "text/plain", "buffer": content.encode(),
    })
    expect(form.get_by_label("Source title")).to_have_value(name)
    form.get_by_label("Source reference").fill("RUN-E2E-423")
    form.get_by_role("button", name="Add source", exact=True).click()
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
    expect(page.get_by_text(content, exact=False)).to_be_visible()
    page.get_by_label("Filter sources").fill("absent fixture")
    expect(page.get_by_text("No matching sources", exact=True)).to_be_visible()
    page.get_by_label("Filter sources").clear()

    page.get_by_role("main").get_by_role("button", name="Search evidence", exact=True).click()
    search = page.get_by_role("dialog", name="Search evidence")
    search.get_by_label("Evidence search query").fill("synthetic export queue HTTP 423 worker restart lease")
    search.get_by_role("button", name="Search", exact=True).click()
    expect(search.get_by_text("Evidence found", exact=True)).to_be_visible()
    hit = search.get_by_role("button", name=re.compile(name))
    hit.click()
    expect(search.get_by_role("link", name="Open full source")).to_be_visible()
    search.get_by_role("link", name="Open full source").click()
    expect(search).to_have_count(0)

    page.get_by_role("button", name="Delete source", exact=True).click()
    page.get_by_role("dialog", name="Delete this source?").get_by_role(
        "button", name="Delete", exact=True
    ).click()
    expect(page.get_by_text("No sources yet", exact=True)).to_be_visible()
    page.get_by_role("navigation").get_by_role("link", name="Activity log", exact=True).click()
    expect(page.get_by_role("heading", name="Activity log", exact=True)).to_be_visible()
    expect(page.get_by_text(re.compile(r"document deleted|deleted a source", re.I))).to_be_visible()
    print("PASS plain-text knowledge import, filtering, grounded search, deletion and audit log")


def main() -> None:
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise RuntimeError("Build the frontend before running browser acceptance.")
    port = local_port()
    root = f"http://localhost:{port}"
    with isolated_database() as url, tempfile.TemporaryDirectory(prefix="resolve-e2e-") as tmp:
        log_path = Path(tmp) / "server.log"
        static_dir = Path(tmp) / "dist"
        shutil.copytree(ROOT / "frontend/dist", static_dir)
        env = {
            **os.environ,
            "RESOLVE_ENV": "production",
            "RESOLVE_DEMO": "1",
            "RESOLVE_SIGNUP": "1",
            "DATABASE_URL": url,
            "RESOLVE_PUBLIC_ORIGIN": root,
            "RESOLVE_STATIC_DIR": str(static_dir),
        }
        with log_path.open("wb") as log:
            server = subprocess.Popen(
                [
                    sys.executable, "-m", "uvicorn", "backend.app:app",
                    "--host", "127.0.0.1", "--port", str(port),
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                await_ready(server, root)
                with sync_playwright() as playwright:
                    chromium_path = os.getenv("RESOLVE_CHROMIUM")
                    launch_args = {"executable_path": chromium_path} if chromium_path else {}
                    browser = playwright.chromium.launch(**launch_args)
                    try:
                        browser_routes(browser, root)
                    finally:
                        browser.close()
            except BaseException:
                print(log_path.read_text()[-8000:], file=sys.stderr)
                raise
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == "__main__":
    main()
