import os

from locust import HttpUser, between, task
from locust.exception import StopUser


class DashboardUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        username = os.environ.get("LOAD_TEST_USERNAME")
        password = os.environ.get("LOAD_TEST_PASSWORD")
        if not username or not password:
            raise RuntimeError("Set LOAD_TEST_USERNAME and LOAD_TEST_PASSWORD.")

        with self.client.get("/accounts/login/", catch_response=True, timeout=10) as response:
            csrf_token = response.cookies.get("csrftoken")
            login_form_loaded = response.status_code == 200 and bool(csrf_token)
            if not login_form_loaded:
                response.failure("Could not load the login form and CSRF cookie")
        if not login_form_loaded:
            raise StopUser()

        login_url = "/accounts/login/"
        with self.client.post(
            login_url,
            data={
                "username": username,
                "password": password,
                "csrfmiddlewaretoken": csrf_token,
                "next": "/dashboard/",
            },
            headers={"Referer": f"{self.client.base_url.rstrip('/')}{login_url}"},
            allow_redirects=False,
            catch_response=True,
            timeout=10,
        ) as response:
            signed_in = response.status_code == 302 and bool(response.cookies.get("sessionid"))
            if not signed_in:
                response.failure("Login did not create an authenticated session")
        if not signed_in:
            raise StopUser()

    @task
    def open_dashboard(self):
        with self.client.get(
            "/dashboard/", allow_redirects=False, catch_response=True, timeout=10
        ) as response:
            if response.status_code != 200 or "<title>Dashboard</title>" not in response.text:
                response.failure("Dashboard did not render")
            elif response.elapsed.total_seconds() >= 5:
                response.failure("Dashboard response took 5 seconds or longer")
