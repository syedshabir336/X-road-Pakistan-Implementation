import json
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest

playwright_api = pytest.importorskip('playwright.sync_api')
expect = playwright_api.expect
sync_playwright = playwright_api.sync_playwright


APP_DIR = Path(__file__).resolve().parents[2]


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _api(client, method, path, **kwargs):
    response = client.request(method, path, **kwargs)
    assert response.is_success, f"{method} {path}: {response.status_code} {response.text}"
    return response.json()


def test_browser_citizen_consent_and_supervisor_review(tmp_path):
    port = _free_port()
    officer_key = "e2e-officer-" + uuid.uuid4().hex
    supervisor_key = "e2e-supervisor-" + uuid.uuid4().hex
    env = os.environ.copy()
    env.update({
        "FEDERAL_IDENTITY_DATABASE_URL": f"sqlite:///{tmp_path / 'portal-e2e.db'}",
        "NADRA_CENTRE_API_KEYS": json.dumps({
            officer_key: {"staff_id": "E2E-OFFICER", "centre_id": "E2E-CENTRE", "roles": ["ENROLMENT_OFFICER"]},
            supervisor_key: {"staff_id": "E2E-SUPERVISOR", "centre_id": "E2E-CENTRE", "roles": ["CENTRE_SUPERVISOR"]},
        }),
    })
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=APP_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    staff_headers = {"Authorization": f"Bearer {supervisor_key}"}
    officer_headers = {"Authorization": f"Bearer {officer_key}"}

    try:
        with httpx.Client(base_url=base_url, timeout=5) as api:
            for _ in range(80):
                try:
                    if api.get("/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            else:
                raise AssertionError("Identity-provider server did not become ready")

            citizens = []
            for label in ("Portal Applicant One", "Portal Applicant Two"):
                enrolment = _api(api, "POST", "/api/v1/centres/enrolments", headers=officer_headers, json={
                    "cnic": f"00000-{uuid.uuid4().int % 10000000:07d}-8",
                    "full_name": label, "date_of_birth": "1991-04-05", "gender": "OTHER",
                    "province": "Sindh", "district": "Karachi", "tehsil": "Karachi",
                    "present_address": "10 Synthetic Portal Road", "permanent_address": "11 Synthetic Portal Road",
                })
                approved = _api(api, "POST", f"/api/v1/centres/enrolments/{enrolment['application_id']}/decision",
                    headers=staff_headers, json={"decision": "APPROVE", "reason": "Synthetic browser test enrolment"})
                activation = _api(api, "POST", f"/api/v1/centres/enrolments/{enrolment['application_id']}/activation-code",
                    headers=staff_headers)
                citizens.append({"id": approved["citizen_id"], "code": activation["activation_code"]})

            second_password = "Portal-Second-Citizen-Password-82!"
            _api(api, "POST", "/api/v1/citizen-accounts/activate", json={
                "citizen_id": citizens[1]["id"], "activation_code": citizens[1]["code"],
                "password": second_password,
            })

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            try:
                page.goto(base_url, wait_until="networkidle")
                expect(page.get_by_text("SYNTHETIC DEMO", exact=True)).to_be_visible()

                page.locator("summary").get_by_text("Activate a demo account").click()
                page.locator("#activate-form input[name='citizen_id']").fill(citizens[0]["id"])
                page.locator("#activate-form input[name='activation_code']").fill(citizens[0]["code"])
                page.locator("#activate-form input[name='password']").fill("Portal-First-Citizen-Password-81!")
                page.locator("#activate-form button").click()
                expect(page.locator("#workspace-title")).to_have_text("Your services")

                page.get_by_role("button", name="Family links", exact=True).click()
                page.locator("#family-create input[name='related_citizen_id']").fill(citizens[1]["id"])
                page.locator("#family-create select[name='relationship_type']").select_option("SIBLING")
                page.locator("#family-create button").click()
                expect(page.get_by_text("Relationship request submitted.")).to_be_visible()

                page.locator("#logout").click()
                page.locator("#citizen-login input[name='citizen_id']").fill(citizens[1]["id"])
                page.locator("#citizen-login input[name='password']").fill(second_password)
                page.locator("#citizen-login button").click()
                expect(page.locator("#workspace-title")).to_have_text("Your services")
                page.get_by_role("button", name="Family links", exact=True).click()
                expect(page.get_by_text("SIBLING · Incoming")).to_be_visible()
                page.get_by_role("button", name="Accept").click()
                expect(page.get_by_text("Your response was recorded.")).to_be_visible()

                page.locator("#logout").click()
                page.get_by_role("tab", name="Centre staff").click()
                page.locator("#staff-login input[name='api_key']").fill(supervisor_key)
                page.locator("#staff-login button").click()
                expect(page.locator("#workspace-title")).to_have_text("Review workspace")
                expect(page.get_by_role("button", name="Approve")).to_be_enabled()
                page.get_by_role("button", name="View audit").click()
                expect(page.get_by_text("RELATED_PARTY_ACCEPT")).to_be_visible()
                page.get_by_role("button", name="Approve").click()
                expect(page.get_by_text("Decision recorded.")).to_be_visible()
                expect(page.get_by_text("No pending requests in your review scope.")).to_be_visible()

                page.locator("#logout").click()
                page.get_by_role("tab", name="Citizen").click()
                page.locator("#citizen-login input[name='citizen_id']").fill(citizens[0]["id"])
                page.locator("#citizen-login input[name='password']").fill("Portal-First-Citizen-Password-81!")
                page.locator("#citizen-login button").click()
                page.get_by_role("button", name="Family links", exact=True).click()
                expect(page.get_by_text("Linked synthetic citizen: " + citizens[1]["id"])).to_be_visible()
            finally:
                browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
